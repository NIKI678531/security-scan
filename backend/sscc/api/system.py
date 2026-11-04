"""System / Data Sync (spec 0001): sync status, manual sync, job queue, backup. Security Admin only,
except ``/api/system/health`` which feeds the Overview badge for every signed-in user."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from sscc import telemetry
from sscc.audit import service as audit
from sscc.authorization.policy import Cap, require
from sscc.config import Settings, get_settings
from sscc.db import get_session
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.ingestion import queue
from sscc.models import Job
from sscc.schemas import (
    AdminJobOut,
    BackupOut,
    JobOut,
    JobQueueOut,
    SyncHealthOut,
    SyncRequest,
    SystemStatusOut,
)
from sscc.system import service as system

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/system/health", response_model=SyncHealthOut)
def health(
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> SyncHealthOut:
    return SyncHealthOut.model_validate(system.health_summary(session, settings))


@router.get("/admin/sync-status", response_model=SystemStatusOut)
def sync_status(
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> SystemStatusOut:
    require(principal, Cap.CONFIGURE_POLICY, None)
    return SystemStatusOut.model_validate(system.sync_status(session, settings))


@router.post("/admin/sync", response_model=JobOut, status_code=202)
def sync_now(
    body: SyncRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> JobOut:
    require(principal, Cap.CONFIGURE_POLICY, None)
    if settings.github_credential == "none":
        raise HTTPException(
            409, "GitHub is not configured; set SSCC_GITHUB_APP_ID and SSCC_GITHUB_PRIVATE_KEY"
        )
    job = queue.enqueue(
        session,
        queue.RECONCILE,
        {"lookback_hours": body.lookback_hours, "actor_oid": principal.oid},
        dedupe_key=f"reconcile:manual:{body.lookback_hours}",
    )
    audit.record(
        session,
        principal,
        "admin.sync_requested",
        "job",
        job.id,
        details={"lookback_hours": body.lookback_hours},
    )
    session.commit()
    telemetry.emit("admin.sync_requested", job_id=job.id, lookback_hours=body.lookback_hours)
    return JobOut.model_validate(job)


@router.get("/admin/jobs", response_model=JobQueueOut)
def jobs(
    principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> JobQueueOut:
    require(principal, Cap.CONFIGURE_POLICY, None)
    return JobQueueOut.model_validate(system.job_summary(session))


@router.post("/admin/jobs/{job_id}/retry", response_model=AdminJobOut)
def retry_job(
    job_id: int, principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> AdminJobOut:
    require(principal, Cap.CONFIGURE_POLICY, None)
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "not found")
    if job.status != "dead":
        raise HTTPException(409, f"only dead-lettered jobs can be retried (status is {job.status})")
    system.retry_dead_job(job)
    audit.record(
        session,
        principal,
        "admin.job_retried",
        "job",
        job.id,
        details={"kind": job.kind, "dedupe_key": job.dedupe_key, "last_error": job.last_error},
    )
    session.commit()
    return AdminJobOut.model_validate(job)


@router.post("/admin/backup", response_model=BackupOut)
def backup(
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> BackupOut:
    require(principal, Cap.CONFIGURE_POLICY, None)
    try:
        result = system.backup_database(session, settings)
    except system.BackupUnavailable as exc:
        raise HTTPException(409, str(exc)) from exc
    audit.record(
        session,
        principal,
        "admin.backup_requested",
        "backup",
        result.path,
        details={"bytes": result.bytes, "removed": result.removed},
    )
    session.commit()
    return BackupOut(path=result.path, bytes=result.bytes, removed=result.removed)
