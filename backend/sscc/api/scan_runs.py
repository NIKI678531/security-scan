"""Scan Runs inside Findings (Spec 0010, Spec 0016): Application × CI / UAT / CD plus the latest manual
upload, run history, Run Detail with the four processing stages (manual uploads: draft, files, closed
Findings, void), Dashboard Admin replay and security-gate decisions. Read-only towards GitHub."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from sscc.analytics import dataset as data
from sscc.analytics.filters import PageFilter
from sscc.analytics.insights import finding_name
from sscc.analytics.runs import (
    MANUAL_DISCARDED,
    anomalies,
    counted,
    error_summary,
    failed_stage,
    latest_manual_runs,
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
    not_found,
    require,
    require_page,
    require_view,
    visible_application_ids,
)
from sscc.db import get_session
from sscc.domain import PIPELINES
from sscc.findings.query import app_header
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.ingestion import queue
from sscc.manual.service import upload_of_run, withdrawn_by
from sscc.models import (
    Finding,
    Job,
    ManualUpload,
    Observation,
    ScanRun,
    ScanSeries,
    SecurityGateDecision,
    Workflow,
)
from sscc.timeutil import utcnow

router = APIRouter(prefix="/api", tags=["scan-runs"])


class ReplayRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=64)


class GateDecision(BaseModel):
    decision: str = Field(pattern=r"^(approve|reject)$")
    reason: str = Field(min_length=3, max_length=1000)


def application_of(run: ScanRun) -> str:
    if run.application_id:
        return run.application_id
    return run.repository.application_id if run.repository else ""


def manual_info(upload: ManualUpload | None) -> dict[str, Any] | None:
    if upload is None:
        return None
    return {
        "upload_id": upload.id,
        "status": upload.status,
        "method": upload.method,
        "test_type": upload.test_type,
        "tool_vendor": upload.tool_vendor,
        "test_completed_on": upload.test_completed_on.isoformat(),
        "version_ref": upload.version_ref,
        "notes": upload.notes,
        "uploaded_by": upload.uploaded_by,
        "uploaded_at": upload.uploaded_at,
        "confirmed_by": upload.confirmed_by,
        "confirmed_at": upload.confirmed_at,
        "voided_by": upload.voided_by,
        "voided_at": upload.voided_at,
        "void_reason": upload.void_reason,
        "row_version": upload.row_version,
    }


def run_summary(
    run: ScanRun, wf: Workflow | None = None, *, latest: bool = False, upload: ManualUpload | None = None
) -> dict[str, Any]:
    wf = wf or run.workflow
    return {
        "id": run.id,
        "label": run_label(run),
        "source": run.source,
        "manual_number": run.manual_key,
        "github_run_id": run.github_run_id,
        "pipeline": wf.pipeline if wf else ("manual" if run.is_manual else None),
        "workflow": wf.name if wf else None,
        "completed_at": run_time(run),
        "conclusion": run.conclusion,
        "dq_status": run.dq_status,
        "ingest_status": run.ingest_status,
        "counted": counted(run),
        "results": run.imported_observation_count if counted(run) else None,
        "raw": run.raw_record_count,
        "stages": stages(run),
        "status": pipeline_status(run, wf, latest=latest) if not run.is_manual else run.ingest_status,
        "failed_stage": failed_stage(run),
        "error": error_summary(run),
        "branch": run.head_branch,
        "sha": (run.head_sha or "")[:7] or None,
        "manual": manual_info(upload) if run.is_manual else None,
    }


def series_label(session: Session, series: ScanSeries) -> dict[str, Any]:
    """How a Series is named on Finding Detail: a GitHub pipeline / workflow, or a manual test type."""
    if series.source == "manual" or series.workflow_id is None:
        return {"pipeline": "manual", "workflow": None, "source": "manual", "test_type": series.test_type}
    wf = session.get(Workflow, series.workflow_id)
    return {
        "pipeline": wf.pipeline if wf else None,
        "workflow": wf.name if wf else None,
        "source": "github",
        "test_type": None,
    }


def uploads_by_run(session: Session, runs: list[ScanRun]) -> dict[int, ManualUpload]:
    ids = [r.id for r in runs if r.is_manual]
    if not ids:
        return {}
    return {
        u.scan_run_id: u
        for u in session.scalars(select(ManualUpload).where(ManualUpload.scan_run_id.in_(ids)))
        if u.scan_run_id is not None
    }


@router.get("/scan-runs/groups")
def run_groups(
    principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> dict[str, Any]:
    require_page(principal, Cap.VIEW_SCAN_RUNS)
    ds = data.load(session, principal, PageFilter(), permission=Cap.VIEW_SCAN_RUNS)
    latest = latest_runs(session, ds.onboarded)
    manual = latest_manual_runs(session, [a.id for a in ds.apps])
    uploads = uploads_by_run(session, list(manual.values()))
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
        last_manual = manual.get(app.id)
        rows.append(
            {
                "application": app_header(app),
                "pipelines": cells if app.onboarded else None,
                "manual_only": not app.workflows,
                "manual": run_summary(last_manual, upload=uploads.get(last_manual.id))
                if last_manual
                else None,
                "anomalies": [{"pipeline": a.pipeline, "kind": a.kind} for a in anoms if a.app.id == app.id],
                "permissions": {
                    "upload": can(principal, Cap.UPLOAD_SCAN_RESULTS, app.id),
                    "remove": can(principal, Cap.MAINTAIN_APPLICATION, app.id),
                },
            }
        )
    return {
        "rows": rows,
        "permissions": {
            "upload": can(principal, Cap.UPLOAD_SCAN_RESULTS),
            "add_application": can(principal, Cap.MAINTAIN_APPLICATION),
        },
        "data_updated_at": utcnow(),
    }


@router.get("/scan-runs")
def run_history(
    application_id: str | None = Query(None),
    pipeline: str | None = Query(None),
    source: str | None = Query(None, pattern=r"^(github|manual_upload)$"),
    limit: int = Query(20, ge=1, le=200),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Run history of one Application (Application Detail) or the manual upload list (Scan Runs)."""
    if application_id:
        require_view(principal, application_id)
    else:
        require_page(principal, Cap.VIEW_SCAN_RUNS)
    stmt = (
        select(ScanRun)
        .where(ScanRun.ingest_status != MANUAL_DISCARDED)
        .order_by(ScanRun.created_at.desc(), ScanRun.id.desc())
    )
    if application_id:
        stmt = stmt.where(ScanRun.application_id == application_id)
    if pipeline == "manual":
        stmt = stmt.where(ScanRun.source == "manual_upload")
    elif pipeline:
        stmt = stmt.join(Workflow, Workflow.id == ScanRun.workflow_id).where(Workflow.pipeline == pipeline)
    if source:
        stmt = stmt.where(ScanRun.source == source)
    visible = (
        visible_application_ids(principal)
        if application_id
        else visible_application_ids(principal, Cap.VIEW_SCAN_RUNS)
    )
    if visible is not None:
        stmt = stmt.where(ScanRun.application_id.in_(visible))
    excluded = principal.excluded
    if excluded:
        stmt = stmt.where(or_(ScanRun.application_id.is_(None), ScanRun.application_id.not_in(excluded)))
    runs = list(session.scalars(stmt.limit(limit)))
    uploads = uploads_by_run(session, runs)
    return {
        "items": [
            {**run_summary(run, upload=uploads.get(run.id)), "application_id": application_of(run)}
            for run in runs
        ]
    }


def _load_run(session: Session, principal: Principal, run_id: int) -> ScanRun:
    run = session.get(ScanRun, run_id)
    if run is None:
        raise not_found()
    require_view(principal, application_of(run))
    return run


def _related(
    session: Session, finding_ids: list[int], facts: dict[int, data.Fact], lang: str
) -> list[dict[str, Any]]:
    """The first 50 visible Findings of the run (filtered before the cut, like ``related_total``)."""
    visible = [facts[fid] for fid in finding_ids if fid in facts][:50]
    return [
        {
            "id": fact.id,
            "key": fact.finding.key,
            "name": finding_name(fact, lang),
            "severity": fact.severity,
            "state": fact.finding.state,
            "location": fact.finding.location,
        }
        for fact in visible
    ]


def _manual_detail(
    session: Session, principal: Principal, run: ScanRun, app_id: str, facts: dict[int, data.Fact], lang: str
) -> dict[str, Any]:
    upload = upload_of_run(session, run)
    observed = list(
        dict.fromkeys(
            fid
            for fid in session.scalars(
                select(Observation.finding_id).where(
                    Observation.scan_run_id == run.id, Observation.finding_id.is_not(None)
                )
            ).all()
            if fid is not None
        )
    )
    closed = list(upload.closing_finding_ids or []) if upload else []
    keys = (
        {f.id: f.key for f in session.scalars(select(Finding).where(Finding.id.in_(closed)))}
        if closed
        else {}
    )
    return {
        "manual": manual_info(upload),
        "files": [
            {
                "id": f.id,
                "name": f.filename,
                "size": f.size,
                "sha256": f.sha256,
                "content_type": f.content_type,
            }
            for f in (upload.files if upload else [])
        ],
        "series": {"key": f"manual|{app_id}|{upload.test_type}", "test_type": upload.test_type}
        if upload
        else None,
        "draft_count": len(upload.items) if upload and upload.status == "draft" else None,
        "related_findings": _related(session, observed, facts, lang),
        "related_total": sum(1 for fid in observed if fid in facts),
        "closed_findings": [{"id": fid, "key": keys.get(fid, f"F-{fid:06d}")} for fid in closed],
        "withdrawn": withdrawn_by(session, upload) if upload and upload.status == "voided" else 0,
        "permissions": {
            "continue": bool(upload and upload.status == "draft")
            and can(principal, Cap.UPLOAD_SCAN_RESULTS, app_id),
            "void": bool(upload and upload.status == "confirmed")
            and can(principal, Cap.VOID_MANUAL_UPLOAD, app_id),
            "replay": False,
            "gate": False,
        },
    }


@router.get("/scan-runs/{run_id:int}")
def run_detail(
    run_id: int,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
) -> dict[str, Any]:
    run = _load_run(session, principal, run_id)
    app_id = application_of(run)
    ds = data.load(session, principal, PageFilter(application_ids=[app_id]))
    app = ds.app(app_id)
    facts = {f.id: f for f in ds.all_facts}
    upload = upload_of_run(session, run) if run.is_manual else None
    base = {
        **run_summary(run, upload=upload),
        "application": app_header(app) if app else {"id": app_id},
    }
    if run.is_manual:
        return {**base, **_manual_detail(session, principal, run, app_id, facts, lang)}
    assert run.workflow is not None and run.repository is not None
    finding_ids = list(
        dict.fromkeys(
            session.scalars(
                select(Observation.finding_id).where(
                    Observation.scan_run_id == run.id, Observation.finding_id.is_not(None)
                )
            ).all()
        )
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
        **base,
        **run_summary(run, latest=newer is None),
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
        "related_findings": _related(session, [f for f in finding_ids if f is not None], facts, lang),
        "related_total": sum(1 for fid in finding_ids if fid in facts),
        "gate_decisions": [
            {"decision": g.decision, "reason": g.reason, "actor": g.actor_name, "at": g.created_at}
            for g in gates
        ],
        "permissions": {
            "replay": can(principal, Cap.REPLAY, app_id),
            "gate": can(principal, Cap.DECIDE_GATE, app_id),
            "continue": False,
            "void": False,
        },
    }


def _github_run(session: Session, principal: Principal, run_id: int) -> ScanRun:
    run = _load_run(session, principal, run_id)
    if run.is_manual:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "not_github")
    return run


@router.post("/scan-runs/{run_id:int}/replay", status_code=status.HTTP_202_ACCEPTED)
def replay(
    run_id: int,
    body: ReplayRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Re-parse the archived originals; GitHub Actions is not re-run. Idempotent per run + key."""
    run = _github_run(session, principal, run_id)
    app_id = application_of(run)
    require(principal, Cap.REPLAY, app_id)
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
        application_id=app_id,
        details={"reason": body.reason, "run": run_label(run), "idempotency_key": dedupe},
    )
    session.commit()
    return {"job_id": job.id, "status": job.status, "duplicate": False}


@router.post("/security-gates/{run_id:int}/decision", status_code=status.HTTP_201_CREATED)
def gate_decision(
    run_id: int,
    body: GateDecision,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Dashboard Admin security-gate decision; audited and never changes Finding State."""
    run = _github_run(session, principal, run_id)
    app_id = application_of(run)
    require(principal, Cap.DECIDE_GATE, app_id)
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
        application_id=app_id,
        details={"decision": body.decision, "reason": body.reason, "run": run_label(run)},
    )
    session.commit()
    return {"id": decision.id, "decision": decision.decision}
