"""System / Data Sync status, job queue administration and SQLite backup (spec 0001).

State keys written by the worker live in ``sync_state``; this module only reads them and adds the
filesystem facts (database size, artifact directory, backups) that the worker never records.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from sscc.config import Settings
from sscc.models import Job, SyncState
from sscc.timeutil import utcnow

log = logging.getLogger(__name__)

# ``sync_state`` keys. The worker owns the writes; keep the names in one place.
KEY_LAST_RECONCILE_AT = "last_reconcile_at"
KEY_LAST_RECONCILE_ERROR = "last_reconcile_error"
KEY_RECONCILE_FAILURES = "github_sync_consecutive_failures"
KEY_GITHUB_RATE_REMAINING = "github_rate_remaining"
KEY_LAST_CONSISTENCY_AT = "last_consistency_check_at"
KEY_LAST_CONSISTENCY_RESULT = "last_consistency_result"
KEY_LAST_BACKUP_AT = "last_backup_at"
KEY_LAST_BACKUP_PATH = "last_backup_path"
KEY_LAST_BACKUP_BYTES = "last_backup_bytes"

HEALTH_FAILING_FAILURES = 3


def state(session: Session, key: str) -> str | None:
    row = session.get(SyncState, key)
    return row.value if row else None


def set_state(session: Session, key: str, value: str) -> None:
    row = session.get(SyncState, key)
    if row is None:
        session.add(SyncState(key=key, value=value))
    else:
        row.value = value


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


# --------------------------------------------------------------------------- health


def sync_health(
    last_success_at: datetime | None, consecutive_failures: int, interval_minutes: int, now: datetime
) -> str:
    """``healthy`` within 2 cycles, ``delayed`` within 24 h, otherwise ``failing``; 3 failures = failing."""
    if consecutive_failures >= HEALTH_FAILING_FAILURES:
        return "failing"
    if last_success_at is None:
        return "never"
    age = now - last_success_at
    if age <= timedelta(minutes=2 * interval_minutes):
        return "healthy"
    if age <= timedelta(hours=24):
        return "delayed"
    return "failing"


def health_summary(session: Session, settings: Settings) -> dict[str, Any]:
    last = _dt(state(session, KEY_LAST_RECONCILE_AT))
    failures = int(state(session, KEY_RECONCILE_FAILURES) or 0)
    return {
        "last_sync_at": last,
        "health": sync_health(last, failures, settings.reconcile_interval_minutes, utcnow()),
    }


# --------------------------------------------------------------------------- status


def _dir_usage(path: Path) -> tuple[int, int]:
    if not path.exists():
        return 0, 0
    total = count = 0
    for p in path.rglob("*"):
        if p.is_file():
            count += 1
            total += p.stat().st_size
    return total, count


def _file_size(path: Path | None) -> int | None:
    if path is None or not path.exists():
        return None
    return path.stat().st_size


def _schema_version(session: Session) -> str | None:
    try:
        return session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except SQLAlchemyError:
        session.rollback()
        return None


def sync_status(session: Session, settings: Settings) -> dict[str, Any]:
    now = utcnow()
    last = _dt(state(session, KEY_LAST_RECONCILE_AT))
    failures = int(state(session, KEY_RECONCILE_FAILURES) or 0)
    rate = state(session, KEY_GITHUB_RATE_REMAINING)
    consistency_raw = state(session, KEY_LAST_CONSISTENCY_RESULT)
    db_path = Path(settings.sqlite_path) if settings.sqlite_path else None
    artifact_bytes, artifact_files = (
        _dir_usage(Path(settings.blob_local_dir)) if settings.blob_backend == "local" else (0, 0)
    )
    backup_bytes = state(session, KEY_LAST_BACKUP_BYTES)
    return {
        "github": {
            "credential": settings.github_credential,
            "configured": settings.github_credential != "none",
            "org": settings.github_org,
            "rate_limit_remaining": int(rate) if rate is not None else None,
            "last_error": state(session, KEY_LAST_RECONCILE_ERROR) or None,
        },
        "sync": {
            "last_reconcile_at": last,
            "next_reconcile_at": (
                last + timedelta(minutes=settings.reconcile_interval_minutes) if last else None
            ),
            "interval_minutes": settings.reconcile_interval_minutes,
            "lookback_hours": settings.reconcile_lookback_hours,
            "consecutive_failures": failures,
            "health": sync_health(last, failures, settings.reconcile_interval_minutes, now),
            "last_consistency_check_at": _dt(state(session, KEY_LAST_CONSISTENCY_AT)),
            "last_consistency_result": json.loads(consistency_raw) if consistency_raw else None,
        },
        "storage": {
            "engine": "sqlite" if settings.is_sqlite else "sql",
            "database_path": str(db_path) if db_path else None,
            "database_bytes": _file_size(db_path),
            "wal_bytes": _file_size(db_path.with_name(db_path.name + "-wal")) if db_path else None,
            "schema_version": _schema_version(session),
            "artifact_dir": settings.blob_local_dir if settings.blob_backend == "local" else None,
            "artifact_bytes": artifact_bytes,
            "artifact_files": artifact_files,
            "backup_dir": settings.backup_dir if settings.is_sqlite else None,
            "last_backup_at": _dt(state(session, KEY_LAST_BACKUP_AT)),
            "last_backup_path": state(session, KEY_LAST_BACKUP_PATH),
            "last_backup_bytes": int(backup_bytes) if backup_bytes else None,
        },
        "generated_at": now,
    }


# --------------------------------------------------------------------------- jobs


def job_summary(session: Session) -> dict[str, Any]:
    counts = dict(session.execute(select(Job.status, func.count(Job.id)).group_by(Job.status)).all())
    oldest = session.scalar(select(func.min(Job.available_at)).where(Job.status == "pending"))
    dead = session.scalars(select(Job).where(Job.status == "dead").order_by(Job.finished_at.desc())).all()
    return {
        "counts": {k: int(counts.get(k, 0)) for k in ("pending", "running", "done", "dead")},
        "oldest_pending_age_s": round((utcnow() - oldest).total_seconds()) if oldest else None,
        "dead": dead,
    }


def retry_dead_job(job: Job) -> None:
    job.status = "pending"
    job.attempts = 0
    job.available_at = utcnow()
    job.locked_until = None
    job.finished_at = None


# --------------------------------------------------------------------------- backup


class BackupUnavailable(Exception):
    pass


@dataclass(frozen=True)
class BackupResult:
    path: str
    bytes: int
    removed: list[str]


def backup_database(session: Session, settings: Settings, now: datetime | None = None) -> BackupResult:
    """Consistent online copy of the SQLite file via ``VACUUM INTO`` (never a raw copy; WAL would be lost).

    Keeps the newest ``SSCC_BACKUP_KEEP`` files. Other engines rely on Azure SQL PITR.
    """
    if not settings.sqlite_path:
        raise BackupUnavailable("backup is only implemented for SQLite; Azure SQL uses PITR/LTR")
    now = now or utcnow()
    source = Path(settings.sqlite_path)
    if not source.exists():
        raise BackupUnavailable(f"database file not found: {source}")
    target_dir = Path(settings.backup_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"sscc-{now.strftime('%Y%m%d-%H%M%S')}.db"
    if target.exists():
        target.unlink()
    # Separate connection: VACUUM INTO cannot run inside a transaction.
    with sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True) as conn:
        conn.execute("VACUUM INTO ?", (target.as_posix(),))
    with sqlite3.connect(f"file:{target.as_posix()}?mode=ro", uri=True) as check:
        if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            target.unlink(missing_ok=True)
            raise BackupUnavailable("backup failed integrity_check")
    size = target.stat().st_size
    removed: list[str] = []
    others = sorted(
        (p for p in target_dir.glob("sscc-*.db") if p != target), key=lambda p: p.name, reverse=True
    )
    for old in others[max(settings.backup_keep - 1, 0) :]:
        old.unlink(missing_ok=True)
        removed.append(old.name)
    set_state(session, KEY_LAST_BACKUP_AT, now.isoformat())
    set_state(session, KEY_LAST_BACKUP_PATH, str(target))
    set_state(session, KEY_LAST_BACKUP_BYTES, str(size))
    session.commit()
    log.info("backup written %s (%d bytes, %d pruned)", target, size, len(removed))
    return BackupResult(path=str(target), bytes=size, removed=removed)
