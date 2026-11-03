"""Liveness and readiness probes (plan 13.2)."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from sscc.config import Settings, get_settings
from sscc.db import get_session
from sscc.ingestion.blobstore import get_blob_store
from sscc.models import Holiday, Job
from sscc.timeutil import HKT, utcnow

router = APIRouter(tags=["health"])


@router.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
def ready(
    response: Response, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)
) -> dict[str, object]:
    checks: dict[str, object] = {}
    healthy = True
    try:
        session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001 - readiness must report, not raise
        checks["database"] = f"error: {exc.__class__.__name__}"
        healthy = False
    try:
        get_blob_store(settings).exists("health/probe")
        checks["blob"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["blob"] = f"error: {exc.__class__.__name__}"
        healthy = False
    if healthy:
        now = utcnow()
        checks["queue_backlog"] = session.scalar(
            select(func.count(Job.id)).where(
                Job.status == "pending", Job.available_at < now - timedelta(minutes=30)
            )
        )
        checks["dead_letter_jobs"] = session.scalar(select(func.count(Job.id)).where(Job.status == "dead"))
        horizon = (now + timedelta(days=60)).astimezone(HKT).date()
        covered = session.scalar(
            select(func.count(Holiday.day)).where(
                Holiday.day >= horizon.replace(month=1, day=1),
                Holiday.day <= horizon.replace(month=12, day=31),
            )
        )
        checks["holiday_calendar"] = (
            "ok" if covered else f"warning: no holidays configured for {horizon.year}"
        )
    response.status_code = 200 if healthy else 503
    return {"status": "ok" if healthy else "degraded", "checks": checks}
