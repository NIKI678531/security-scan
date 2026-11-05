"""Scan Runs (plan 12.2, spec 0002): list (shown inside Findings groups), detail with artifacts/parsers/DQ,
and idempotent admin replay. The UI lives under /findings since ADR 0013; this API path is unchanged."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select
from sqlalchemy.sql.elements import ColumnElement

from sscc.audit import service as audit
from sscc.authorization.policy import Cap, can, not_found, require, require_view, visible_application_ids
from sscc.db import get_session
from sscc.domain import DQStatus, IngestStatus
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.ingestion import queue
from sscc.ingestion.engine import active_observation_filter
from sscc.models import Application, Finding, Observation, Repository, ScanRun, Workflow
from sscc.overview.metrics import artifact_counts, problem_run_filter, scan_run_out
from sscc.overview.portfolio import build_portfolio, risk_order
from sscc.schemas import (
    ArtifactOut,
    DQMessage,
    JobOut,
    Page,
    ParseOut,
    ReplayRequest,
    RunApplicationGroupOut,
    ScanRunDetailOut,
    ScanRunOut,
)
from sscc.timeutil import HKT, utcnow

router = APIRouter(prefix="/api/scan-runs", tags=["scan-runs"])

SORTS: dict[str, Any] = {
    "completed_at": ScanRun.gh_completed_at,
    "started_at": ScanRun.gh_started_at,
    "dq_status": ScanRun.dq_status,
    "workflow": ScanRun.workflow_id,
}

CONCLUSIONS = {"success", "failure", "timed_out", "cancelled", "skipped", "in_progress"}
IMPORT_STATES: dict[str, tuple[str, ...]] = {
    "imported": (IngestStatus.IMPORTED,),
    "pending": (IngestStatus.QUEUED, IngestStatus.WAITING_ARTIFACTS),
    "failed": (IngestStatus.ERROR, IngestStatus.QUARANTINED),
    "skipped": (IngestStatus.SKIPPED,),
}


def _csv(value: str | None) -> list[str]:
    return [part.strip() for part in (value or "").split(",") if part.strip()]


def _day(value: str | None, end: bool = False) -> datetime | None:
    if not value:
        return None
    try:
        day = date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(422, "dates must be YYYY-MM-DD") from exc
    return datetime.combine(day + timedelta(days=1) if end else day, time.min, tzinfo=HKT)


def _validated(values: list[str], allowed: set[str], label: str) -> list[str]:
    invalid = sorted(set(values) - allowed)
    if invalid:
        raise HTTPException(422, f"invalid {label}: {', '.join(invalid)}")
    return values


def _run_query(
    request: Request,
    principal: Principal,
    *,
    within_days: int | None,
    required_only: bool = False,
) -> Select[Any]:
    """Build the shared, authorised Run query used by the list and Application groups."""

    p = request.query_params
    stmt = cast(
        Select[Any],
        select(ScanRun, Repository.application_id.label("_application_id"))
        .join(Repository, Repository.id == ScanRun.repository_id)
        .join(Workflow, Workflow.id == ScanRun.workflow_id)
    )
    visible = visible_application_ids(principal)
    if visible is not None:
        stmt = stmt.where(Repository.application_id.in_(visible or {"-"}))
    if required_only:
        stmt = stmt.where(
            Repository.active.is_(True),
            Workflow.active.is_(True),
            Workflow.required.is_(True),
        )
    if apps := _csv(p.get("application_id")):
        stmt = stmt.where(Repository.application_id.in_(apps))
    if wf := p.get("workflow_id"):
        if not wf.isdigit():
            raise HTTPException(422, "workflow_id must be an integer")
        stmt = stmt.where(ScanRun.workflow_id == int(wf))
    if dq := _csv(p.get("dq_status")):
        allowed_dq = {status.value for status in DQStatus}
        stmt = stmt.where(ScanRun.dq_status.in_(_validated(dq, allowed_dq, "dq_status")))
    if conclusions := _csv(p.get("conclusion")):
        _validated(conclusions, CONCLUSIONS, "conclusion")
        exact = [value for value in conclusions if value != "in_progress"]
        conditions: list[ColumnElement[bool]] = []
        if exact:
            conditions.append(ScanRun.conclusion.in_(exact))
        if "in_progress" in conclusions:
            conditions.append(or_(ScanRun.status.is_(None), ScanRun.status != "completed"))
        stmt = stmt.where(or_(*conditions))
    if import_states := _csv(p.get("import_state")):
        _validated(import_states, set(IMPORT_STATES), "import_state")
        statuses = {status for category in import_states for status in IMPORT_STATES[category]}
        stmt = stmt.where(ScanRun.ingest_status.in_(statuses))
    if branch := p.get("branch"):
        stmt = stmt.where(ScanRun.head_branch == branch)
    if p.get("default_branch_only") == "true":
        stmt = stmt.where(ScanRun.is_default_branch.is_(True))
    if p.get("problem_only") == "true":
        stmt = stmt.where(problem_run_filter())

    start = _day(p.get("date_from"))
    end = _day(p.get("date_to"), end=True)
    if start or end:
        if start and end and start >= end:
            raise HTTPException(422, "date_from must be on or before date_to")
        run_time = func.coalesce(ScanRun.gh_completed_at, ScanRun.gh_created_at)
        if start:
            stmt = stmt.where(run_time >= start)
        if end:
            stmt = stmt.where(run_time < end)
    elif within_days is not None:
        since = utcnow() - timedelta(days=within_days)
        stmt = stmt.where(func.coalesce(ScanRun.gh_completed_at, ScanRun.gh_created_at) >= since)

    if q := (p.get("q") or "").strip()[:100]:
        like = f"%{q}%"
        conds: list[ColumnElement[bool]] = [
            Workflow.name.ilike(like),
            ScanRun.head_sha.ilike(f"{q}%"),
            ScanRun.head_branch.ilike(like),
            Repository.name.ilike(like),
        ]
        if q.isdigit():
            conds += [ScanRun.github_run_id == int(q), ScanRun.run_number == int(q)]
        stmt = stmt.where(or_(*conds))
    return stmt


@router.get("", response_model=Page[ScanRunOut])
def list_runs(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    within_days: int | None = Query(default=None, ge=1, le=365),
    problem_only: bool = Query(default=False),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> Page[ScanRunOut]:
    # Keep ``problem_only`` declared for FastAPI validation and backwards compatibility. The
    # shared query reads it from ``request.query_params`` together with the other filters.
    _ = problem_only
    p = request.query_params
    stmt = _run_query(request, principal, within_days=within_days)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    sort = p.get("sort") or "-completed_at"
    column = SORTS.get(sort.lstrip("-"), ScanRun.gh_completed_at)
    stmt = stmt.order_by(column.desc() if sort.startswith("-") else column.asc(), ScanRun.id.desc())
    runs = session.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    counts = artifact_counts(session, [r.id for r in runs])
    return Page(
        items=[scan_run_out(r, counts.get(r.id, 0)) for r in runs],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/groups", response_model=Page[RunApplicationGroupOut])
def run_groups(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    within_days: int | None = Query(default=None, ge=1, le=365),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> Page[RunApplicationGroupOut]:
    """Group matching required-workflow Runs by Application (spec 0004)."""

    matched_q = _run_query(
        request,
        principal,
        within_days=within_days,
        required_only=True,
    ).subquery()
    matched = {
        app_id: count
        for app_id, count in session.execute(
            select(matched_q.c._application_id, func.count()).group_by(matched_q.c._application_id)
        )
    }
    requested = set(_csv(request.query_params.get("application_id")))
    visible = visible_application_ids(principal)
    ids = set(matched) | requested
    if visible is not None:
        ids &= visible
    apps = list(session.scalars(select(Application).where(Application.id.in_(ids or {"-"}))))
    items, _ = build_portfolio(session, apps)
    groups = sorted(
        (
            RunApplicationGroupOut(application=item, matched=matched.get(item.id, 0))
            for item in items
        ),
        key=lambda group: (
            *risk_order(group.application)[:3],
            -group.matched,
            group.application.name.lower(),
        ),
    )
    start = (page - 1) * page_size
    return Page(
        items=groups[start : start + page_size],
        total=len(groups),
        page=page,
        page_size=page_size,
    )


def _load(session: Session, principal: Principal, run_id: int) -> ScanRun:
    run = session.get(ScanRun, run_id)
    if run is None:
        raise not_found()
    require_view(principal, run.repository.application_id)
    return run


@router.get("/{run_id}", response_model=ScanRunDetailOut)
def get_run(
    run_id: int, principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> ScanRunDetailOut:
    run = _load(session, principal, run_id)
    severity_counts = dict(
        session.execute(
            select(Observation.normalized_severity, func.count(Observation.id))
            .where(Observation.scan_run_id == run.id, active_observation_filter())
            .group_by(Observation.normalized_severity)
        ).all()
    )
    new_findings = (
        session.scalar(
            select(func.count(Finding.id)).where(
                Finding.application_id == run.repository.application_id,
                Finding.first_seen_at == run.gh_completed_at,
                Finding.repository_id == run.repository_id,
            )
        )
        or 0
    )
    base = scan_run_out(run)
    return ScanRunDetailOut(
        **base.model_dump(),
        actor=run.actor,
        pull_requests=run.pull_requests or [],
        dq_messages=[DQMessage.model_validate(m) for m in (run.dq_messages or [])],
        artifacts=[
            ArtifactOut(
                id=a.id,
                github_artifact_id=a.github_artifact_id,
                name=a.name,
                size_bytes=a.size_bytes,
                sha256=a.sha256,
                download_status=a.download_status,
                download_error=a.download_error,
                expired=a.expired,
                gh_created_at=a.gh_created_at,
                gh_expires_at=a.gh_expires_at,
                parses=[ParseOut.model_validate(p) for p in a.parses],
            )
            for a in run.artifacts
        ],
        severity_counts=severity_counts if run.ingest_status == "imported" else {},
        new_finding_count=new_findings,
        can_replay=can(principal, Cap.REPLAY, run.repository.application_id),
    )


@router.post("/{run_id}/replay", response_model=JobOut, status_code=202)
def replay(
    run_id: int,
    body: ReplayRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> JobOut:
    run = _load(session, principal, run_id)
    require(principal, Cap.REPLAY, run.repository.application_id)
    job = queue.enqueue(
        session,
        queue.PROCESS_RUN,
        {
            "scan_run_id": run.id,
            "reason": body.reason,
            "actor_oid": principal.oid,
            "actor_name": principal.name,
        },
        dedupe_key=f"replay:{run.id}",
    )
    audit.record(
        session,
        principal,
        "scan_run.replay_requested",
        "scan_run",
        run.id,
        application_id=run.repository.application_id,
        details={"reason": body.reason, "job_id": job.id},
    )
    session.commit()
    return JobOut(id=job.id, kind=job.kind, status=job.status)
