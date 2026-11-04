"""System / Data Sync (spec 0001): RBAC, status shape, manual sync, dead-letter retry, backup."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.config import get_settings
from sscc.ingestion import queue
from sscc.models import AuditEvent, Job
from sscc.system import service as system
from sscc.timeutil import utcnow
from tests.conftest import as_user

ADMIN_URLS = ["/api/admin/sync-status", "/api/admin/jobs"]


@pytest.mark.parametrize("user", ["df2-owner", "df2-dev", "auditor"])
def test_system_endpoints_require_security_admin(client: TestClient, user: str) -> None:
    for url in ADMIN_URLS:
        assert client.get(url, headers=as_user(user)).status_code == 403
    assert client.post("/api/admin/sync", json={}, headers=as_user(user)).status_code == 403
    assert client.post("/api/admin/jobs/1/retry", headers=as_user(user)).status_code == 403
    assert client.post("/api/admin/backup", headers=as_user(user)).status_code == 403
    # the health badge is for everyone in scope
    assert client.get("/api/system/health", headers=as_user(user)).status_code == 200


def test_sync_status_never_synced_reports_status_not_zero(client: TestClient) -> None:
    body = client.get("/api/admin/sync-status", headers=as_user("sec-admin")).json()
    assert body["github"] == {
        "credential": "none",
        "configured": False,
        "org": "csop-ai",
        "rate_limit_remaining": None,
        "last_error": None,
    }
    assert body["sync"]["last_reconcile_at"] is None
    assert body["sync"]["health"] == "never"
    assert body["sync"]["consecutive_failures"] == 0
    assert body["storage"]["engine"] == "sqlite"
    assert body["storage"]["database_path"].endswith("test.db")
    assert body["storage"]["database_bytes"] > 0
    assert body["storage"]["last_backup_at"] is None


def test_sync_now_requires_github_and_is_idempotent(client: TestClient, session: Session) -> None:
    resp = client.post("/api/admin/sync", json={"lookback_hours": 48}, headers=as_user("sec-admin"))
    assert resp.status_code == 409  # GitHub not configured in tests
    assert session.scalar(select(Job).where(Job.kind == queue.RECONCILE)) is None

    settings = get_settings()
    settings.github_app_id = "1"
    settings.github_private_key = SecretStr("not-a-real-key")
    try:
        first = client.post("/api/admin/sync", json={"lookback_hours": 168}, headers=as_user("sec-admin"))
        second = client.post("/api/admin/sync", json={"lookback_hours": 168}, headers=as_user("sec-admin"))
        assert first.status_code == 202 and second.status_code == 202
        assert first.json()["id"] == second.json()["id"]
        job = session.get(Job, first.json()["id"])
        assert job is not None and job.payload["lookback_hours"] == 168
        audits = session.scalars(select(AuditEvent).where(AuditEvent.action == "admin.sync_requested")).all()
        assert len(audits) == 2
    finally:
        settings.github_app_id = ""
        settings.github_private_key = SecretStr("")


def test_health_thresholds() -> None:
    now = datetime(2026, 11, 4, 8, tzinfo=UTC)
    assert system.sync_health(None, 0, 15, now) == "never"
    assert system.sync_health(now - timedelta(minutes=20), 0, 15, now) == "healthy"
    assert system.sync_health(now - timedelta(hours=3), 0, 15, now) == "delayed"
    assert system.sync_health(now - timedelta(hours=30), 0, 15, now) == "failing"
    assert system.sync_health(now - timedelta(minutes=1), 3, 15, now) == "failing"


def test_health_endpoint_reflects_sync_state(client: TestClient, session: Session) -> None:
    system.set_state(session, system.KEY_LAST_RECONCILE_AT, (utcnow() - timedelta(minutes=5)).isoformat())
    session.commit()
    body = client.get("/api/system/health", headers=as_user("df2-dev")).json()
    assert body["health"] == "healthy"
    system.set_state(session, system.KEY_RECONCILE_FAILURES, "3")
    session.commit()
    assert client.get("/api/system/health", headers=as_user("df2-dev")).json()["health"] == "failing"


def test_dead_letter_listing_and_retry(client: TestClient, session: Session) -> None:
    job = queue.enqueue(session, queue.INGEST_RUN, {"repository_id": 1, "github_run_id": 42}, dedupe_key="x")
    job.status = "dead"
    job.attempts = 6
    job.last_error = "boom"
    job.finished_at = utcnow()
    running = queue.enqueue(session, queue.INGEST_RUN, {"repository_id": 1, "github_run_id": 43})
    session.commit()

    body = client.get("/api/admin/jobs", headers=as_user("sec-admin")).json()
    assert body["counts"] == {"pending": 1, "running": 0, "done": 0, "dead": 1}
    assert [d["id"] for d in body["dead"]] == [job.id]
    assert body["dead"][0]["last_error"] == "boom"

    assert client.post(f"/api/admin/jobs/{running.id}/retry", headers=as_user("sec-admin")).status_code == 409
    assert client.post("/api/admin/jobs/999999/retry", headers=as_user("sec-admin")).status_code == 404
    resp = client.post(f"/api/admin/jobs/{job.id}/retry", headers=as_user("sec-admin"))
    assert resp.status_code == 200
    assert resp.json()["status"] == "pending" and resp.json()["attempts"] == 0
    session.expire_all()
    assert session.get(Job, job.id).status == "pending"  # type: ignore[union-attr]
    assert session.scalar(select(AuditEvent).where(AuditEvent.action == "admin.job_retried")) is not None


def test_backup_is_consistent_and_pruned(client: TestClient, session: Session, tmp_path: Path) -> None:
    settings = get_settings()
    settings.backup_dir = str(tmp_path / "backups")
    settings.backup_keep = 2
    try:
        for i in range(3):
            result = system.backup_database(session, settings, now=utcnow() + timedelta(seconds=i))
            assert result.bytes > 0
        files = sorted(p.name for p in Path(settings.backup_dir).glob("sscc-*.db"))
        assert len(files) == 2 and len(result.removed) == 1
        with sqlite3.connect(f"file:{result.path}?mode=ro", uri=True) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert conn.execute("SELECT count(*) FROM applications").fetchone()[0] == 2

        resp = client.post("/api/admin/backup", headers=as_user("sec-admin"))
        assert resp.status_code == 200 and Path(resp.json()["path"]).exists()
        status = client.get("/api/admin/sync-status", headers=as_user("sec-admin")).json()["storage"]
        assert status["last_backup_path"] == resp.json()["path"]
        assert status["last_backup_bytes"] == resp.json()["bytes"]
        audited = select(AuditEvent).where(AuditEvent.action == "admin.backup_requested")
        assert session.scalar(audited) is not None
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
        assert session.get(Job, job.id).status == "done"  # type: ignore[union-attr]
        assert list(Path(settings.backup_dir).glob("sscc-*.db"))
        assert system.state(session, system.KEY_LAST_BACKUP_AT) is not None
    finally:
        settings.backup_dir = "./backups"
