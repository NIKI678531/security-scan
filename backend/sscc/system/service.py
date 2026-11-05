"""Sync health and SQLite backup (spec 0001; manual System page removed by ADR 0013).

State keys written by the worker live in ``sync_state``; the Overview badge reads the reconcile keys and the
Worker / CLI run the backup.
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from sscc.config import Settings
from sscc.models import SyncState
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
    # Separate connection: VACUUM INTO cannot run inside a transaction. ``closing`` matters: sqlite3's own
    # context manager only ends the transaction, and an open handle blocks pruning on Windows.
    with closing(sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True)) as conn:
        conn.execute("VACUUM INTO ?", (target.as_posix(),))
    with closing(sqlite3.connect(f"file:{target.as_posix()}?mode=ro", uri=True)) as check:
        healthy = check.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    if not healthy:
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
