"""Scan Runs inside Findings (Spec 0010): Application × CI / UAT / CD overview, history, Run Detail with the
four processing stages, Dashboard Admin replay and security-gate decisions. Read-only towards GitHub."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.analytics import dataset as data
from sscc.analytics.filters import PageFilter
from sscc.analytics.insights import finding_name
from sscc.analytics.runs import (
    anomalies,
    counted,
    error_summary,
    failed_stage,
    latest_runs,
    pipeline_status,
    run_label,
    run_time,
    stages,
)
from sscc.api.deps import language
from sscc.audit import service as audit
from sscc.authorization.policy import (
    Cap,
    can,
    require,
    require_finding_view,
    require_page,
    visible_application_ids,
)
from sscc.db import get_session
from sscc.domain import PIPELINES
from sscc.findings.query import app_header
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.ingestion import queue
from sscc.models import Job, Observation, Repository, ScanRun, SecurityGateDecision, Workflow
from sscc.timeutil import utcnow

router = APIRouter(prefix="/api", tags=["scan-runs"])


class ReplayRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=64)


class GateDecision(BaseModel):
    decision: str = Field(pattern=r"^(approve|reject)$")
    reason: str = Field(min_length=3, max_length=1000)


def run_summary(run: ScanRun, wf: Workflow | None = None, *, latest: bool = False) -> dict[str, Any]:
    wf = wf or run.workflow
    return {
        "id": run.id,
        "label": run_label(run),
        "github_run_id": run.github_run_id,
        "pipeline": wf.pipeline if wf else None,
        "workflow": wf.name if wf else None,
        "completed_at": run_time(run),
        "conclusion": run.conclusion,
        "dq_status": run.dq_status,
        "ingest_status": run.ingest_status,
        "counted": counted(run),
        "results": run.imported_observation_count if counted(run) else None,
        "raw": run.raw_record_count,
        "stages": stages(run),
        "status": pipeline_status(run, wf, latest=latest),
        "failed_stage": failed_stage(run),
        "error": error_summary(run),
        "branch": run.head_branch,
        "sha": (run.head_sha or "")[:7] or None,
    }


@router.get("/scan-runs/groups")
def run_groups(
    principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> dict[str, Any]:
    require_page(principal, Cap.VIEW_FINDINGS)
    ds = data.load(session, principal, PageFilter())
    latest = latest_runs(session, ds.onboarded)
    anoms = anomalies(session, ds.apps)
    rows = []
    for app in ds.apps:
        cells: dict[str, Any] = {}
        if app.onboarded:
            for p in PIPELINES:
                run = latest.get((app.id, p))
                wf = app.workflows.get(p)
                cells[p] = (
                    run_summary(run, wf, latest=True)
                    if run
                    else ({"workflow": wf.name, "status": "none"} if wf else None)
                )
        rows.append(
            {
                "application": app_header(app),
                "pipelines": cells if app.onboarded else None,
                "anomalies": [{"pipeline": a.pipeline, "kind": a.kind} for a in anoms if a.app.id == app.id],
            }
        )
    return {"rows": rows, "data_updated_at": utcnow()}


@router.get("/scan-runs")
def run_history(
    application_id: str | None = Query(None),
    pipeline: str | None = Query(None),
    limit: int = Query(20, ge=1, le=200),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    if application_id:
        require_finding_view(principal, application_id)
    elif not can(principal, Cap.VIEW_FINDINGS):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    stmt = (
        select(ScanRun, Workflow, Repository.application_id)
        .join(Workflow, Workflow.id == ScanRun.workflow_id)
        .join(Repository, Repository.id == ScanRun.repository_id)
        .order_by(ScanRun.gh_created_at.desc(), ScanRun.id.desc())
    )
    if application_id:
        stmt = stmt.where(Repository.application_id == application_id)
    if pipeline:
        stmt = stmt.where(Workflow.pipeline == pipeline)
    visible = visible_application_ids(principal)
    if visible is not None:
        stmt = stmt.where(Repository.application_id.in_(visible))
    items = [
        {**run_summary(run, wf), "application_id": app_id}
        for run, wf, app_id in session.execute(stmt.limit(limit))
    ]
    return {"items": items}


def _load_run(session: Session, principal: Principal, run_id: int) -> ScanRun:
    run = session.get(ScanRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    require_finding_view(principal, run.repository.application_id)
    return run


@router.get("/scan-runs/{run_id}")
def run_detail(
    run_id: int,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
) -> dict[str, Any]:
    run = _load_run(session, principal, run_id)
    app_id = run.repository.application_id
    ds = data.load(session, principal, PageFilter(application_ids=[app_id]))
    app = ds.app(app_id)
    facts = {f.id: f for f in ds.all_facts}
    finding_ids = list(
        dict.fromkeys(
            session.scalars(
                select(Observation.finding_id).where(
                    Observation.scan_run_id == run.id, Observation.finding_id.is_not(None)
                )
            ).all()
        )
    )
    related = []
    for fid in finding_ids[:50]:
        fact = facts.get(fid) if fid is not None else None
        if fact is None:
            continue
        related.append(
            {
                "id": fact.id,
                "key": fact.finding.key,
                "name": finding_name(fact, lang),
                "severity": fact.severity,
                "state": fact.finding.state,
                "location": fact.finding.location,
            }
        )
    gates = session.scalars(
        select(SecurityGateDecision)
        .where(SecurityGateDecision.scan_run_id == run.id)
        .order_by(SecurityGateDecision.id.desc())
    ).all()
    newer = (
        session.scalar(
            select(ScanRun.id)
            .where(ScanRun.workflow_id == run.workflow_id, ScanRun.gh_created_at > run.gh_created_at)
            .limit(1)
        )
        if run.gh_created_at is not None
        else None
    )
    blocked = 0
    if not counted(run):
        blocked = sum(1 for f in ds.all_facts if f.finding.pipeline == run.workflow.pipeline and f.is_todo)
    return {
        **run_summary(run, latest=newer is None),
        "application": app_header(app) if app else {"id": app_id},
        "repository": run.repository.full_name,
        "html_url": run.html_url,
        "event": run.event,
        "actor": run.actor,
        "started_at": run.gh_started_at,
        "display_title": run.display_title,
        "dq_messages": run.dq_messages[:50],
        "artifacts": [
            {
                "name": a.name,
                "size_bytes": a.size_bytes,
                "status": a.download_status,
                "sha256": a.sha256,
                "parses": [
                    {
                        "file": p.file_path,
                        "parser": f"{p.parser_name} {p.parser_version}",
                        "status": p.status,
                        "raw": p.raw_count,
                        "parsed": p.parsed_count,
                    }
                    for p in a.parses
                ],
            }
            for a in run.artifacts
        ],
        "impact": {
            "application": app.name if app else app_id,
            "pipeline": run.workflow.pipeline,
            "state_not_updated": blocked if not counted(run) else 0,
            "counted": counted(run),
        },
        "related_findings": related,
        "related_total": len(finding_ids),
        "gate_decisions": [
            {"decision": g.decision, "reason": g.reason, "actor": g.actor_name, "at": g.created_at}
            for g in gates
        ],
        "permissions": {
            "replay": can(principal, Cap.REPLAY, app_id),
            "gate": can(principal, Cap.DECIDE_GATE, app_id),
        },
    }


@router.post("/scan-runs/{run_id}/replay", status_code=status.HTTP_202_ACCEPTED)
def replay(
    run_id: int,
    body: ReplayRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Re-parse the archived originals; GitHub Actions is not re-run. Idempotent per run + key."""
    run = _load_run(session, principal, run_id)
    require(principal, Cap.REPLAY, run.repository.application_id)
    dedupe = f"replay:{run.id}:{body.idempotency_key or 'default'}"
    existing = session.scalars(
        select(Job).where(Job.dedupe_key == dedupe, Job.status.in_(("pending", "running")))
    ).first()
    if existing is not None:
        return {"job_id": existing.id, "status": existing.status, "duplicate": True}
    job = queue.enqueue(
        session,
        queue.PROCESS_RUN,
        {
            "scan_run_id": run.id,
            "reason": body.reason,
            "actor_oid": principal.oid,
            "actor_name": principal.name,
        },
        dedupe_key=dedupe,
    )
    audit.record(
        session,
        principal,
        "scan_run.replay_requested",
        "scan_run",
        run.id,
        application_id=run.repository.application_id,
        details={"reason": body.reason, "run": run_label(run), "idempotency_key": dedupe},
    )
    session.commit()
    return {"job_id": job.id, "status": job.status, "duplicate": False}


@router.post("/security-gates/{run_id}/decision", status_code=status.HTTP_201_CREATED)
def gate_decision(
    run_id: int,
    body: GateDecision,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Dashboard Admin security-gate decision; audited and never changes Finding State."""
    run = _load_run(session, principal, run_id)
    require(principal, Cap.DECIDE_GATE, run.repository.application_id)
    decision = SecurityGateDecision(
        scan_run_id=run.id,
        decision=body.decision,
        reason=body.reason,
        actor_oid=principal.oid,
        actor_name=principal.name,
    )
    session.add(decision)
    audit.record(
        session,
        principal,
        "security_gate.decided",
        "scan_run",
        run.id,
        application_id=run.repository.application_id,
        details={"decision": body.decision, "reason": body.reason, "run": run_label(run)},
    )
    session.commit()
    return {"id": decision.id, "decision": decision.decision}
