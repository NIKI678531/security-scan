"""System health after ADR 0013: the manual System endpoints are gone, the health badge and the Worker's
backup remain."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from sscc.config import get_settings
from sscc.ingestion import queue
from sscc.models import Job
from sscc.system import service as system
from sscc.timeutil import utcnow
from tests.conftest import as_user

REMOVED = [
    ("get", "/api/admin/sync-status"),
    ("post", "/api/admin/sync"),
    ("get", "/api/admin/jobs"),
    ("post", "/api/admin/jobs/1/retry"),
    ("post", "/api/admin/backup"),
    ("get", "/api/admin/audit-chain"),
    ("get", "/api/admin/holidays"),
    ("post", "/api/admin/holidays"),
    ("delete", "/api/admin/holidays/2026-12-25"),
]


@pytest.mark.parametrize(("method", "url"), REMOVED)
def test_manual_system_endpoints_are_removed(client: TestClient, method: str, url: str) -> None:
    kwargs = {"json": {}} if method == "post" else {}
    resp = getattr(client, method)(url, headers=as_user("sec-admin"), **kwargs)
    assert resp.status_code == 404


@pytest.mark.parametrize(("user", "code"), [("dashboard-admin", 200), ("sec-admin", 403), ("df2-owner", 403)])
def test_platform_health_is_dashboard_admin_only(client: TestClient, user: str, code: int) -> None:
    assert client.get("/api/system/health", headers=as_user(user)).status_code == code


def test_health_thresholds() -> None:
    now = datetime(2026, 11, 4, 8, tzinfo=UTC)
    assert system.sync_health(None, 0, 15, now) == "never"
    assert system.sync_health(now - timedelta(minutes=20), 0, 15, now) == "healthy"
    assert system.sync_health(now - timedelta(hours=3), 0, 15, now) == "delayed"
    assert system.sync_health(now - timedelta(hours=30), 0, 15, now) == "failing"
    assert system.sync_health(now - timedelta(minutes=1), 3, 15, now) == "failing"


def test_health_endpoint_reflects_sync_state(client: TestClient, session: Session) -> None:
    assert client.get("/api/system/health", headers=as_user("dashboard-admin")).json()["health"] == "never"
    system.set_state(session, system.KEY_LAST_RECONCILE_AT, (utcnow() - timedelta(minutes=5)).isoformat())
    session.commit()
    body = client.get("/api/system/health", headers=as_user("dashboard-admin")).json()
    assert body["health"] == "healthy"
    system.set_state(session, system.KEY_RECONCILE_FAILURES, "3")
    session.commit()
    assert client.get("/api/system/health", headers=as_user("dashboard-admin")).json()["health"] == "failing"


def test_backup_is_consistent_and_pruned(world: Session, tmp_path: Path) -> None:
    settings = get_settings()
    settings.backup_dir = str(tmp_path / "backups")
    settings.backup_keep = 2
    try:
        for i in range(3):
            result = system.backup_database(world, settings, now=utcnow() + timedelta(seconds=i))
            assert result.bytes > 0
        files = sorted(p.name for p in Path(settings.backup_dir).glob("sscc-*.db"))
        assert len(files) == 2 and len(result.removed) == 1
        with closing(sqlite3.connect(f"file:{result.path}?mode=ro", uri=True)) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert conn.execute("SELECT count(*) FROM applications").fetchone()[0] == 3
            assert conn.execute("SELECT count(*) FROM application_owners").fetchone()[0] == 3
        assert system.state(world, system.KEY_LAST_BACKUP_PATH) == result.path
    finally:
        settings.backup_dir = "./backups"
        settings.backup_keep = 30


def test_backup_job_kind_is_handled_by_worker(session: Session, tmp_path: Path) -> None:
    from sscc.worker import handle_job

    settings = get_settings()
    settings.backup_dir = str(tmp_path / "wb")
    try:
        job = queue.enqueue(session, queue.BACKUP, {}, dedupe_key="backup:test")
        session.commit()
        claimed = queue.claim(session)
        assert claimed is not None and claimed.id == job.id
        handle_job(session, settings, claimed, None)
        session.expire_all()
        done = session.get(Job, job.id)
        assert done is not None and done.status == "done"
        assert list(Path(settings.backup_dir).glob("sscc-*.db"))
        assert system.state(session, system.KEY_LAST_BACKUP_AT) is not None
    finally:
        settings.backup_dir = "./backups"


def test_worker_cli_keeps_backup_and_audit_chain(world: Session, tmp_path: Path) -> None:
    from sscc.worker import main

    settings = get_settings()
    settings.backup_dir = str(tmp_path / "cli")
    try:
        assert main(["backup"]) == 0
        assert main(["verify-audit-chain"]) == 0
        assert main(["verify-projection"]) == 0
        assert list(Path(settings.backup_dir).glob("sscc-*.db"))
    finally:
        settings.backup_dir = "./backups"
