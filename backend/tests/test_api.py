"""API-level authorization, concurrency, validation and webhook tests (plan 11, 19.3 #8-#10, 19.5)."""

from __future__ import annotations

import hashlib
import hmac
import json

from fastapi.testclient import TestClient
from sqlalchemy import select

from sscc import samples
from sscc.config import AuthMode, Settings, get_settings
from sscc.models import Finding, Job, WebhookDelivery
from sscc.seed import DF2_REPO_ID, INSTALLATION_ID, WF_CI
from tests.conftest import Importer, as_user, utc

SQL = samples.SEMGREP_RESULTS[0]


def _finding(importer: Importer) -> Finding:
    importer.ci(utc(2026, 10, 5), [SQL])
    return importer.session.scalars(select(Finding).where(Finding.finding_type == "sast")).one()


def test_8_owner_cannot_read_other_application(client: TestClient, importer: Importer) -> None:
    f = _finding(importer)
    assert client.get(f"/api/findings/{f.id}", headers=as_user("df2-owner")).status_code == 200
    # payments-portal owner: 404 (not 403) so IDs cannot be probed
    assert client.get(f"/api/findings/{f.id}", headers=as_user("pay-owner")).status_code == 404
    assert client.get("/api/applications/datafabric2", headers=as_user("pay-owner")).status_code == 404
    listed = client.get("/api/findings?open_only=false", headers=as_user("pay-owner")).json()
    assert listed["total"] == 0
    apps = [a["id"] for a in client.get("/api/applications", headers=as_user("pay-owner")).json()]
    assert apps == ["payments-portal"]


def test_9_exports_respect_scope_and_exclude_code(client: TestClient, importer: Importer) -> None:
    _finding(importer)
    other = client.get("/api/reports/findings?format=csv&open_only=false", headers=as_user("pay-owner"))
    assert other.status_code == 200
    assert "loader.py" not in other.text
    admin = client.get("/api/reports/findings?format=csv&open_only=false", headers=as_user("sec-admin"))
    assert "loader.py" in admin.text
    assert "cursor.execute" not in admin.text  # sensitive code excluded by default
    assert admin.text.lstrip("﻿").startswith("# Internal Confidential")
    # A former Assignee has no role any more (ADR 0014): nothing to export.
    dev = client.get("/api/reports/findings?format=csv&open_only=false", headers=as_user("df2-dev"))
    assert "loader.py" not in dev.text
    owners = client.get("/api/reports/findings?format=csv&open_only=false", headers=as_user("df2-coowner"))
    assert "loader.py" in owners.text and "Daniel Chan + Priya Nair" in owners.text
    pdf = client.get("/api/reports/monthly-management?format=pdf", headers=as_user("sec-admin"))
    assert pdf.content.startswith(b"%PDF")
    audit = client.get("/api/audit-events?action=report.exported", headers=as_user("sec-admin")).json()
    assert audit["total"] >= 4


def test_role_capabilities_enforced_server_side(client: TestClient, importer: Importer) -> None:
    f = _finding(importer)
    body = {"row_version": f.row_version, "priority": "critical", "reason": "owner wants it higher"}
    assert (
        client.post(f"/api/findings/{f.id}/priority", json=body, headers=as_user("df2-owner")).status_code
        == 403
    )
    # Owners cannot triage; Security/IT does, then either Owner may start remediation.
    triage = {"row_version": f.row_version, "to_status": "triage"}
    owner_triage = client.post(f"/api/findings/{f.id}/transition", json=triage, headers=as_user("df2-owner"))
    assert owner_triage.status_code == 403
    admin = client.post(f"/api/findings/{f.id}/transition", json=triage, headers=as_user("sec-admin")).json()
    start = {"row_version": admin["row_version"], "to_status": "in_remediation"}
    assert (
        client.post(f"/api/findings/{f.id}/transition", json=start, headers=as_user("auditor")).status_code
        == 403
    )
    # Former Assignee / engineer: no role, the finding does not exist for them.
    assert client.get(f"/api/findings/{f.id}", headers=as_user("df2-dev")).status_code == 404
    ok = client.post(f"/api/findings/{f.id}/transition", json=start, headers=as_user("df2-coowner"))
    assert ok.status_code == 200 and ok.json()["status"] == "in_remediation"
    assert ok.json()["permissions"]["close"] is False
    assert "assign" not in ok.json()["permissions"]
    assert [o["name"] for o in ok.json()["owners"]] == ["Daniel Chan", "Priya Nair"]
    # The Assign endpoint is gone.
    assign = {"row_version": f.row_version, "assignee_oid": "x", "assignee_name": "X"}
    assert (
        client.post(f"/api/findings/{f.id}/assign", json=assign, headers=as_user("sec-admin")).status_code
        == 404
    )


def test_bulk_close_and_false_positive_are_impossible(client: TestClient, importer: Importer) -> None:
    f = _finding(importer)
    for action in ("close", "false_positive", "risk_accepted", "assign"):
        resp = client.post(
            "/api/findings/bulk",
            json={"action": action, "finding_ids": [f.id], "reason": "bulk try"},
            headers=as_user("sec-admin"),
        )
        assert resp.status_code == 422


def test_optimistic_concurrency_conflict(client: TestClient, importer: Importer) -> None:
    f = _finding(importer)
    stale = f.row_version
    body = {"row_version": stale, "priority": "critical", "reason": "first edit"}
    assert (
        client.post(f"/api/findings/{f.id}/priority", json=body, headers=as_user("sec-admin")).status_code
        == 200
    )
    body2 = {"row_version": stale, "priority": "low", "reason": "second edit on stale copy"}
    assert (
        client.post(f"/api/findings/{f.id}/priority", json=body2, headers=as_user("sec-admin")).status_code
        == 409
    )


def test_close_requires_confirmation_and_blockers(client: TestClient, importer: Importer) -> None:
    f = _finding(importer)
    detail = client.get(f"/api/findings/{f.id}", headers=as_user("sec-admin")).json()
    resp = client.post(
        f"/api/findings/{f.id}/transition",
        headers=as_user("sec-admin"),
        json={
            "row_version": detail["row_version"],
            "to_status": "closed",
            "reason": "trying to close early",
            "confirm": True,
        },
    )
    assert resp.status_code == 422


def test_evidence_rejects_script_urls(client: TestClient, importer: Importer) -> None:
    f = _finding(importer)
    resp = client.post(
        f"/api/findings/{f.id}/evidence",
        headers=as_user("sec-admin"),
        json={"type": "pull_request", "uri": "javascript:alert(1)"},
    )
    assert resp.status_code == 422


def test_security_headers_and_request_id(client: TestClient) -> None:
    resp = client.get("/api/me", headers=as_user("sec-admin"))
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Cache-Control"] == "no-store"
    assert len(resp.headers["X-Request-ID"]) >= 8
    assert resp.json()["global_role"] == "security_admin"


def test_none_auth_mode_needs_no_login_or_headers(client: TestClient) -> None:
    settings = Settings(auth_mode=AuthMode.NONE)
    client.app.dependency_overrides[get_settings] = lambda: settings
    try:
        config = client.get("/api/config")
        assert config.status_code == 200
        assert config.json()["auth_mode"] == "none"

        me = client.get("/api/me")
        assert me.status_code == 200
        assert me.json()["oid"] == "anonymous"
        assert me.json()["global_role"] == "security_admin"
    finally:
        client.app.dependency_overrides.pop(get_settings, None)


def test_overview_excludes_dry_run_apps(client: TestClient, importer: Importer) -> None:
    _finding(importer)
    data = client.get("/api/overview", headers=as_user("sec-admin")).json()
    assert data["scope_application_ids"] == ["datafabric2"]
    assert [a["id"] for a in data["applications"]] == ["datafabric2"]
    assert data["applications"][0]["backlog"] == 1 + len(samples.TRIVY_VULNS)
    assert set(data["kpis"]) == {"open_critical", "open_high", "overdue", "due_soon"}
    # Explicitly selected dry-run application: visible in the matrix, never in the KPIs.
    dry = client.get("/api/overview?application_id=payments-portal", headers=as_user("sec-admin")).json()
    assert [a["id"] for a in dry["applications"]] == ["payments-portal"]
    assert dry["kpis"] is None


# --------------------------------------------------------------------------- webhook


def _sign(body: bytes) -> str:
    return "sha256=" + hmac.new(b"test-webhook-secret", body, hashlib.sha256).hexdigest()


def _payload(run_id: int = 99) -> bytes:
    return json.dumps(
        {
            "action": "completed",
            "installation": {"id": INSTALLATION_ID},
            "repository": {"id": DF2_REPO_ID},
            "workflow_run": {"id": run_id, "workflow_id": WF_CI, "run_attempt": 1},
        }
    ).encode()


def test_webhook_rejects_bad_signature(client: TestClient) -> None:
    body = _payload()
    resp = client.post(
        "/api/webhooks/github",
        content=body,
        headers={
            "X-GitHub-Event": "workflow_run",
            "X-GitHub-Delivery": "d-1",
            "X-Hub-Signature-256": "sha256=deadbeef",
        },
    )
    assert resp.status_code == 401


def test_10_duplicate_webhook_not_double_enqueued(client: TestClient, registry) -> None:  # type: ignore[no-untyped-def]
    body = _payload()
    headers = {
        "X-GitHub-Event": "workflow_run",
        "X-GitHub-Delivery": "d-2",
        "X-Hub-Signature-256": _sign(body),
    }
    assert client.post("/api/webhooks/github", content=body, headers=headers).json()["status"] == "enqueued"
    assert client.post("/api/webhooks/github", content=body, headers=headers).json()["status"] == "duplicate"
    headers["X-GitHub-Delivery"] = "d-3"  # GitHub redelivery with a new ID for the same run
    assert client.post("/api/webhooks/github", content=body, headers=headers).json()["status"] == "enqueued"
    registry.expire_all()
    assert len(registry.scalars(select(Job)).all()) == 1  # job dedupe by run + attempt
    assert len(registry.scalars(select(WebhookDelivery)).all()) == 2


def test_webhook_ignores_unregistered_workflow(client: TestClient) -> None:
    body = json.dumps(
        {
            "action": "completed",
            "installation": {"id": INSTALLATION_ID},
            "repository": {"id": DF2_REPO_ID},
            "workflow_run": {"id": 5, "workflow_id": 123},
        }
    ).encode()
    resp = client.post(
        "/api/webhooks/github",
        content=body,
        headers={
            "X-GitHub-Event": "workflow_run",
            "X-GitHub-Delivery": "d-4",
            "X-Hub-Signature-256": _sign(body),
        },
    )
    assert resp.json()["status"] == "ignored"
