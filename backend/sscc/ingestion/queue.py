"""Durable job queue backed by the ``jobs`` table (transactional outbox, ADR-0002).

Jobs are enqueued in the same transaction as the change that caused them, are idempotent by
``dedupe_key`` while pending/running, retry with exponential back-off, and are dead-lettered after
``SSCC_JOB_MAX_ATTEMPTS``. When ``SSCC_QUEUE_BACKEND=azure`` an Azure Storage Queue message is sent as a
wake-up signal only; the table remains the source of truth.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from sscc.config import Settings, get_settings
from sscc.models import Job
from sscc.timeutil import utcnow

log = logging.getLogger(__name__)

INGEST_RUN = "ingest_run"
PROCESS_RUN = "process_run"  # parse stored artifacts (also used for replay)
RECONCILE = "reconcile"
CONSISTENCY_CHECK = "consistency_check"
BACKUP = "backup"  # SQLite VACUUM INTO (ADR-0010)

LOCK_DURATION = timedelta(minutes=15)


def enqueue(
    session: Session,
    kind: str,
    payload: dict[str, Any],
    *,
    dedupe_key: str | None = None,
    delay: timedelta | None = None,
) -> Job:
    if dedupe_key:
        existing = session.scalars(
            select(Job).where(Job.dedupe_key == dedupe_key, Job.status.in_(("pending", "running")))
        ).first()
        if existing is not None:
            return existing
    job = Job(
        kind=kind, payload=payload, dedupe_key=dedupe_key, available_at=utcnow() + (delay or timedelta())
    )
    session.add(job)
    session.flush()
    _signal(get_settings(), job)
    return job


def _signal(settings: Settings, job: Job) -> None:
    if settings.queue_backend != "azure":
        return
    try:
        from azure.identity import DefaultAzureCredential
        from azure.storage.queue import QueueClient

        QueueClient(
            settings.queue_account_url, settings.queue_name, credential=DefaultAzureCredential()
        ).send_message(str(job.id))
    except Exception:  # noqa: BLE001 - the signal is best effort; workers also poll the table
        log.warning("queue wake-up signal failed for job %s", job.id, exc_info=True)


def claim(session: Session) -> Job | None:
    now = utcnow()
    # Recover jobs whose worker died mid-flight.
    session.execute(
        update(Job)
        .where(Job.status == "running", Job.locked_until < now)
        .values(status="pending", last_error="lock expired; worker presumed dead")
    )
    candidate = session.scalars(
        select(Job)
        .where(Job.status == "pending", Job.available_at <= now)
        .order_by(Job.available_at, Job.id)
        .limit(1)
    ).first()
    if candidate is None:
        session.commit()
        return None
    claimed = session.execute(
        update(Job)
        .where(Job.id == candidate.id, Job.status == "pending")
        .values(status="running", locked_until=now + LOCK_DURATION, attempts=Job.attempts + 1)
    )
    session.commit()
    if getattr(claimed, "rowcount", 0) != 1:  # another worker won the race
        return None
    session.refresh(candidate)
    return candidate


def complete(session: Session, job: Job) -> None:
    job.status = "done"
    job.finished_at = utcnow()
    job.locked_until = None
    session.commit()


def retry_later(session: Session, job: Job, delay: timedelta, note: str) -> None:
    """Re-schedule without counting as a failure (e.g. artifacts not uploaded yet)."""
    job.status = "pending"
    job.attempts = max(0, job.attempts - 1)
    job.available_at = utcnow() + delay
    job.locked_until = None
    job.last_error = note
    session.commit()


def fail(session: Session, job: Job, error: str, settings: Settings) -> bool:
    """Record a failure. Returns True when the job is dead-lettered."""
    job.last_error = error[:4000]
    job.locked_until = None
    if job.attempts >= settings.job_max_attempts:
        job.status = "dead"
        job.finished_at = utcnow()
        session.commit()
        return True
    job.status = "pending"
    job.available_at = utcnow() + timedelta(minutes=2**job.attempts)
    session.commit()
    return False
