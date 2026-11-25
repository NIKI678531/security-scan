"""Spec 0016: manual upload (file / report / manual entry) → pending draft → confirm, the manual series rules
(「确认后将转为已完成的问题」, 0 rows, late reports), Asset Scope by location, voiding, file safety, and
adding, removing and restoring Applications."""

from __future__ import annotations

import io
import json
import zipfile
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc import samples
from sscc.config import Settings
from sscc.models import (
    Application,
    AuditEvent,
    Environment,
    Finding,
    FindingScanBinding,
    ManualUpload,
    ManualUploadFile,
    Notification,
    Repository,
    ScanRun,
)
from sscc.timeutil import utcnow
from tests.conftest import DF2_OWNER, RULE_SQL, Importer, as_user, semgrep

DA = as_user("dashboard-admin")
CP = "https://client-portal.example.com"
DF2_UAT = "https://datafabric2-uat.example.internal"


def meta(app: str = "datafabric2", test_type: str = "pentest", **extra: Any) -> dict[str, Any]:
    return {
        "application_id": app,
        "method": "manual_entry",
        "test_type": test_type,
        "test_completed_on": (date.today() - timedelta(days=1)).isoformat(),
        **extra,
    }


def entry(title: str, severity: str = "high", **extra: Any) -> dict[str, Any]:
    return {"title": title, "severity": severity, **extra}


PENTEST = [
    entry(
        "Stored cross-site scripting", cwe="CWE-79", endpoint=f"{DF2_UAT}/api/messages", http_method="POST"
    ),
    entry("Brute force login", "medium", cwe="CWE-307", endpoint=f"{DF2_UAT}/api/login", http_method="POST"),
    entry("Server version disclosed", "low", vendor_issue_id="ACME-INFO-03"),
]


def create(client: TestClient, user: str = "dashboard-admin", **kw: Any) -> dict[str, Any]:
    items = kw.pop("items", PENTEST)
    r = client.post("/api/manual-uploads", json={**meta(**kw), "items": items}, headers=as_user(user))
    assert r.status_code == 201, r.text
    body: dict[str, Any] = r.json()
    return body


def confirm(client: TestClient, draft: dict[str, Any], user: str = "dashboard-admin") -> Any:
    ids = [f["id"] for f in draft["closing_findings"]]
    return client.post(
        f"/api/manual-uploads/{draft['id']}/confirm",
        json={"row_version": draft["row_version"], "closing_finding_ids": ids},
        headers=as_user(user),
    )


def upload_file(client: TestClient, name: str, data: bytes, user: str = "dashboard-admin", **kw: Any) -> Any:
    method = kw.pop("method", "file")
    body = {**meta(method=method, **kw)}
    return client.post(
        "/api/manual-uploads",
        files={"file": (name, data, "application/octet-stream")},
        data={"metadata": json.dumps(body)},
        headers=as_user(user),
    )


def findings(world: Session, app: str = "datafabric2") -> list[Finding]:
    world.expire_all()
    return list(world.scalars(select(Finding).where(Finding.application_id == app).order_by(Finding.id)))


def group(client: TestClient, app: str) -> dict[str, Any] | None:
    body = client.get("/api/findings/groups?state=all", headers=DA).json()
    return next((g for g in body["groups"] + body["rest"] if g["application"]["id"] == app), None)


# --------------------------------------------------------------------------- file → draft → confirm


def test_sarif_upload_is_a_draft_until_confirmed(client: TestClient, world: Session) -> None:
    doc = semgrep((RULE_SQL, "src/a.py", 3, "q1"), (RULE_SQL, "src/b.py", 7, "q2"))
    r = upload_file(client, "trivy.sarif", json.dumps(doc).encode(), test_type="sca")
    assert r.status_code == 201, r.text
    draft = r.json()
    assert draft["counts"] == {"total": 2, "included": 2} and draft["raw_count"] == 2
    assert draft["status"] == "draft" and draft["tool_vendor"] is None and draft["closing_findings"] == []
    assert draft["files"][0]["sha256"] and draft["run_label"] == "M-000001"
    assert findings(world) == [] and group(client, "datafabric2")["todo"]["total"] == 0  # type: ignore[index]
    assert client.get("/api/overview", headers=DA).json()["kpis"]["to_do"] == 0
    before = utcnow()
    r = confirm(client, draft)
    assert r.status_code == 200 and r.json()["run_label"] == "M-000001"
    rows = findings(world)
    assert len(rows) == 2 and all(f.response_started_at >= before - timedelta(seconds=1) for f in rows)
    runs = client.get("/api/scan-runs?source=manual_upload", headers=DA).json()["items"]
    assert runs[0]["label"] == "M-000001" and runs[0]["manual"]["status"] == "confirmed"
    detail = client.get(f"/api/scan-runs/{draft['scan_run_id']}", headers=DA).json()
    assert (
        detail["stages"] == ["ok"] * 4
        and detail["related_total"] == 2
        and detail["files"][0]["name"] == "trivy.sarif"
    )
    actions = {e.action: e for e in world.scalars(select(AuditEvent))}
    assert {"scan.manual_uploaded", "scan.manual_confirmed"} <= set(actions)
    assert (
        actions["scan.manual_confirmed"].category == "upload"
        and actions["scan.manual_confirmed"].application_id == "datafabric2"
    )


def test_metadata_needs_only_application_type_and_date(client: TestClient) -> None:
    bad = client.post(
        "/api/manual-uploads", json={**meta(), "test_type": "retest", "items": PENTEST}, headers=DA
    )
    assert bad.status_code == 422
    future = meta(test_completed_on=(date.today() + timedelta(days=5)).isoformat())
    assert (
        client.post("/api/manual-uploads", json={**future, "items": PENTEST}, headers=DA).status_code == 422
    )
    draft = create(client)
    assert (
        draft["tool_vendor"] is None
        and "scope" not in json.dumps(draft)
        and "retest" not in json.dumps(draft)
    )


def test_discarded_draft_changes_nothing(client: TestClient, world: Session) -> None:
    draft = create(client)
    r = client.post(
        f"/api/manual-uploads/{draft['id']}/discard", json={"row_version": draft["row_version"]}, headers=DA
    )
    assert r.status_code == 200 and r.json()["status"] == "discarded"
    assert findings(world) == []
    assert client.get(f"/api/manual-uploads/{draft['id']}", headers=DA).status_code == 404
    assert client.get("/api/scan-runs?source=manual_upload", headers=DA).json()["items"] == []


# --------------------------------------------------------------------------- series rules


def test_next_upload_of_the_series_closes_what_it_does_not_report(client: TestClient, world: Session) -> None:
    first = create(client, tool_vendor="Vendor A")
    assert confirm(client, first).status_code == 200
    assert len([f for f in findings(world) if f.state == "to_do"]) == 3
    sast = create(client, test_type="sast", items=[entry("Hard-coded key", file_path="src/k.py")])
    assert sast["closing_findings"] == []  # another series never closes pentest findings
    assert confirm(client, sast).status_code == 200
    retest = create(client, tool_vendor="Vendor B", items=PENTEST[:2])
    assert [f["title"] for f in retest["closing_findings"]] == ["Server version disclosed"]
    assert confirm(client, retest).status_code == 200
    states = {f.title: f.state for f in findings(world)}
    assert states == {
        "Stored cross-site scripting": "to_do",
        "Brute force login": "to_do",
        "Server version disclosed": "done",
        "Hard-coded key": "to_do",
    }


def test_editing_the_draft_recomputes_the_closing_list(client: TestClient, world: Session) -> None:
    assert confirm(client, create(client)).status_code == 200
    draft = create(client)
    assert draft["closing_findings"] == []
    r = client.patch(
        f"/api/manual-uploads/{draft['id']}/items/1",
        json={"row_version": draft["row_version"], "changes": {"included": False}},
        headers=DA,
    )
    assert r.status_code == 200 and [f["title"] for f in r.json()["closing_findings"]] == [
        "Stored cross-site scripting"
    ]
    stale = client.patch(
        f"/api/manual-uploads/{draft['id']}/items/2",
        json={"row_version": draft["row_version"], "changes": {"included": False}},
        headers=DA,
    )
    assert stale.status_code == 409
    preview = client.post(
        "/api/manual-uploads/closing-preview",
        json={
            "application_id": "datafabric2",
            "test_type": "pentest",
            "test_completed_on": date.today().isoformat(),
            "items": PENTEST[1:],
        },
        headers=DA,
    ).json()
    assert [f["title"] for f in preview["closing_findings"]] == ["Stored cross-site scripting"]
    # another upload of the same series confirmed first: this draft's list changed → 409, nothing written
    other = create(client, items=PENTEST[1:])
    assert confirm(client, other).status_code == 200
    changed = confirm(client, r.json())
    assert changed.status_code == 409 and changed.json()["detail"]["code"] == "closing_changed"


def test_zero_rows_need_open_findings_in_the_series(client: TestClient, world: Session) -> None:
    empty = client.post("/api/manual-uploads", json={**meta(), "items": []}, headers=DA).json()
    assert empty["can_confirm"] is False
    r = confirm(client, empty)
    assert r.status_code == 422 and r.json()["detail"] == "draft_empty"
    assert confirm(client, create(client)).status_code == 200
    clean = client.post("/api/manual-uploads", json={**meta(), "items": []}, headers=DA).json()
    assert clean["can_confirm"] is True and len(clean["closing_findings"]) == 3
    assert confirm(client, clean).status_code == 200
    assert {f.state for f in findings(world)} == {"done"}


def test_late_report_changes_no_current_state(client: TestClient, world: Session) -> None:
    assert confirm(client, create(client)).status_code == 200
    assert confirm(client, create(client, items=PENTEST[:1])).status_code == 200
    states = {f.title: f.state for f in findings(world)}
    old = (date.today() - timedelta(days=20)).isoformat()
    late = create(client, items=PENTEST, test_completed_on=old)
    assert late["closing_findings"] == []
    assert confirm(client, late).status_code == 200
    assert {f.title: f.state for f in findings(world)} == states


def test_github_series_keeps_a_finding_open(client: TestClient, importer: Importer, world: Session) -> None:
    zap = samples.zap_json()
    importer.run("datafabric2", "uat", {"zap.json": zap}, datetime.now(UTC) - timedelta(days=2))
    github = {f.id for f in findings(world)}
    assert github
    first = upload_file(client, "zap.json", json.dumps(zap).encode(), test_type="pentest").json()
    assert confirm(client, first).status_code == 200
    assert {f.id for f in findings(world)} == github  # same scope and triple: merged, no duplicates
    nothing = client.post("/api/manual-uploads", json={**meta(), "items": []}, headers=DA).json()
    assert nothing["closing_findings"] == []  # the GitHub UAT series still reports them
    assert confirm(client, nothing).status_code == 200
    assert {f.state for f in findings(world)} == {"to_do"}


# --------------------------------------------------------------------------- identity and Asset Scope


def test_manual_fingerprint_rule_order(client: TestClient, world: Session) -> None:
    rows = [
        entry("Outdated library", cve="CVE-2024-28219", file_path="requirements.txt"),
        entry("Missing CSRF token", cwe="cwe-352", endpoint=f"{CP}/form", http_method="post"),
        entry("Weak password policy"),
    ]
    assert confirm(client, create(client, items=rows)).status_code == 200
    by_title = {f.title: f for f in findings(world)}
    assert by_title["Outdated library"].canonical_rule == "CVE-2024-28219"
    assert by_title["Missing CSRF token"].canonical_rule == "CWE-352"
    assert by_title["Missing CSRF token"].asset_scope_key == "app:datafabric2|host:client-portal.example.com"
    weak = by_title["Weak password policy"]
    assert weak.canonical_rule.startswith("title:") and weak.canonical_finding == "manual"
    assert weak.asset_scope_key == "app:datafabric2" and weak.identity_quality == "fallback_review"
    assert by_title["Outdated library"].asset_scope_key.startswith("repo:")  # one registered repository


def test_asset_scope_by_location(client: TestClient, importer: Importer, world: Session) -> None:
    doc = semgrep((RULE_SQL, "src/a.py", 3, "q1"))
    importer.run("datafabric2", "ci", {"semgrep.sarif": doc}, datetime.now(UTC) - timedelta(days=2))
    assert len(findings(world)) == 1
    same = upload_file(client, "semgrep.sarif", json.dumps(doc).encode(), test_type="sast").json()
    assert confirm(client, same).status_code == 200
    rows = findings(world)
    assert len(rows) == 1  # same repository scope and triple: one Finding with two series bindings
    world.expire_all()
    assert (
        len(
            world.scalars(select(FindingScanBinding).where(FindingScanBinding.finding_id == rows[0].id)).all()
        )
        == 2
    )
    env = world.scalars(select(Environment).where(Environment.application_id == "datafabric2")).one()
    url_row = [entry("IDOR", cwe="CWE-639", endpoint=f"{DF2_UAT}/api/reports/1", http_method="GET")]
    assert confirm(client, create(client, items=url_row)).status_code == 200
    idor = next(f for f in findings(world) if f.title == "IDOR")
    assert idor.asset_scope_key == f"app:datafabric2|env:{env.id}" and idor.environment_id == env.id
    world.add(
        Repository(
            installation_id=1,
            github_repo_id=42,
            org="csop-ai",
            name="df2-extra",
            application_id="datafabric2",
        )
    )
    world.commit()
    second = upload_file(client, "semgrep.sarif", json.dumps(doc).encode(), test_type="sca").json()
    assert confirm(client, second).status_code == 200
    scopes = {f.asset_scope_key for f in findings(world) if f.location == "src/a.py:3"}
    assert scopes == {"repo:812345678", "app:datafabric2"}  # two repositories: not merged


# --------------------------------------------------------------------------- reports and file safety


def test_unrecognised_reports_are_kept_as_evidence(client: TestClient, world: Session) -> None:
    pdf = b"%PDF-1.4\n% vendor report\n%%EOF\n"
    r = upload_file(client, "acme.pdf", pdf, method="report")
    assert r.status_code == 201
    draft = r.json()
    assert draft["parse_status"] == "unrecognised" and draft["items"] == []
    assert draft["messages"][0]["code"] == "report_unrecognised" and len(draft["files"][0]["sha256"]) == 64
    docx = io.BytesIO()
    with zipfile.ZipFile(docx, "w") as zf:
        zf.writestr("word/document.xml", "<w:document/>")
    assert (
        upload_file(client, "acme.docx", docx.getvalue(), method="report").json()["parse_status"]
        == "unrecognised"
    )
    legacy = upload_file(client, "acme.doc", b"\xd0\xcf\x11\xe0", method="report")
    assert legacy.status_code == 422 and legacy.json()["detail"]["code"] == "unsupported_format"
    added = client.post(
        f"/api/manual-uploads/{draft['id']}/items",
        json={"row_version": draft["row_version"], "changes": entry("XSS from page 4", evidence_page=4)},
        headers=DA,
    )
    assert added.status_code == 201 and added.json()["items"][0]["evidence_page"] == 4
    assert confirm(client, added.json()).status_code == 200
    f = findings(world)[0]
    dl = client.get(f"/api/manual-uploads/{draft['id']}/files/{draft['files'][0]['id']}", headers=DA)
    assert (
        dl.status_code == 200
        and dl.headers["content-disposition"].startswith("attachment")
        and dl.content == pdf
    )
    pkg = client.post("/api/applications/datafabric2/remediation-package", json={}, headers=DA).json()
    archive = zipfile.ZipFile(io.BytesIO(client.get(pkg["download_url"], headers=DA).content))
    evidence = json.loads(archive.read(f"report-evidence/{f.key}.json"))
    assert evidence["manual"] == {"upload": draft["run_label"], "report_page": 4}
    # Finding Detail names the manual source, the stored report and its page, and lists the upload's run.
    detail = client.get(f"/api/findings/{f.id}", headers=DA).json()
    assert detail["manual"] == {
        "upload_id": draft["id"],
        "run_id": draft["scan_run_id"],
        "run_label": draft["run_label"],
        "test_type": "pentest",
        "tool_vendor": None,
        "file": "acme.pdf",
        "page": 4,
    }
    assert [r["label"] for r in detail["related_runs"]] == [draft["run_label"]]
    assert detail["bindings"][0]["source"] == "manual"


def test_ai_extraction_cannot_be_switched_on() -> None:
    with pytest.raises(ValueError, match="D8"):
        Settings(pdf_ai_extraction="on")  # type: ignore[arg-type]


def test_upload_limits(client: TestClient) -> None:
    big = upload_file(client, "big.sarif", b"x" * (50 * 1024 * 1024 + 10))
    assert big.status_code == 422
    zipped = io.BytesIO()
    with zipfile.ZipFile(zipped, "w") as zf:
        zf.writestr("../escape.sarif", "{}")
    unsafe = upload_file(client, "results.zip", zipped.getvalue())
    assert unsafe.status_code == 422 and unsafe.json()["detail"]["code"] == "unsafe_archive"
    assert upload_file(client, "notes.txt", b"hello").json()["detail"]["code"] == "unsupported_format"


# --------------------------------------------------------------------------- void and permissions


def test_void_withdraws_and_reopens(client: TestClient, world: Session) -> None:
    assert confirm(client, create(client)).status_code == 200
    retest = create(client, items=PENTEST[:2] + [entry("New finding", file_path="src/x.py")])
    assert confirm(client, retest).status_code == 200
    states = {f.title: f.state for f in findings(world)}
    assert states["Server version disclosed"] == "done" and states["New finding"] == "to_do"
    run_id = retest["scan_run_id"]
    no_reason = client.post(
        f"/api/scan-runs/{run_id}/void", json={"row_version": 99, "reason": " "}, headers=DA
    )
    assert no_reason.status_code == 422 and no_reason.json()["detail"] == "reason_required"
    version = client.get(f"/api/scan-runs/{run_id}", headers=DA).json()["manual"]["row_version"]
    world.expire_all()
    assert (
        version
        == world.scalars(select(ManualUpload).where(ManualUpload.scan_run_id == run_id)).one().row_version
    )
    r = client.post(
        f"/api/scan-runs/{run_id}/void",
        json={"row_version": version, "reason": "wrong report"},
        headers=as_user("df2-owner"),
    )
    assert r.status_code == 200, r.text
    world.expire_all()
    by_title = {f.title: f for f in findings(world)}
    assert by_title["Server version disclosed"].state == "to_do"  # reopened from the earlier snapshot
    assert by_title["New finding"].withdrawn_at is not None  # only this upload reported it
    titles = [c["title"] for c in group(client, "datafabric2")["todo"]["items"]]  # type: ignore[index]
    assert "New finding" not in titles and "Server version disclosed" in titles
    again = client.post(
        f"/api/scan-runs/{run_id}/void", json={"row_version": version + 1, "reason": "x"}, headers=DA
    )
    assert again.status_code == 422 and again.json()["detail"] == "already_voided"
    detail = client.get(f"/api/scan-runs/{run_id}", headers=DA).json()
    assert detail["stages"][3] == "void" and detail["manual"]["void_reason"] == "wrong report"
    assert detail["permissions"]["void"] is False and detail["withdrawn"] == 1
    assert (
        world.scalars(select(AuditEvent).where(AuditEvent.action == "scan.manual_voided"))
        .one()
        .application_id
        == "datafabric2"
    )


def test_owner_uploads_and_voids_only_own_applications(client: TestClient, world: Session) -> None:
    draft = create(client, "df2-owner")
    assert confirm(client, draft, "df2-owner").status_code == 200
    other = client.post(
        "/api/manual-uploads", json={**meta(app="gold-bar"), "items": PENTEST}, headers=as_user("df2-owner")
    )
    assert other.status_code == 404
    gold = create(client, app="gold-bar")
    assert confirm(client, gold).status_code == 200
    world.expire_all()
    version = (
        world.scalars(select(ManualUpload).where(ManualUpload.scan_run_id == gold["scan_run_id"]))
        .one()
        .row_version
    )
    denied = client.post(
        f"/api/scan-runs/{gold['scan_run_id']}/void",
        json={"row_version": version, "reason": "x"},
        headers=as_user("df2-owner"),
    )
    assert denied.status_code == 404
    from sscc.models import PersonPermissionOverride

    world.add(
        PersonPermissionOverride(
            person_oid=DF2_OWNER,
            role="application_owner",
            permission="void_manual_upload",
            granted=False,
            updated_by="t",
        )
    )
    world.commit()
    world.expire_all()
    version = (
        world.scalars(select(ManualUpload).where(ManualUpload.scan_run_id == draft["scan_run_id"]))
        .one()
        .row_version
    )
    forbidden = client.post(
        f"/api/scan-runs/{draft['scan_run_id']}/void",
        json={"row_version": version, "reason": "x"},
        headers=as_user("df2-owner"),
    )
    assert forbidden.status_code == 403
    detail = client.get(f"/api/scan-runs/{draft['scan_run_id']}", headers=as_user("df2-owner")).json()
    assert detail["permissions"]["void"] is False


# ------------------------------------------------------------------------ add / remove / restore Applications


def test_new_manual_application_onboards_with_its_first_upload(client: TestClient, world: Session) -> None:
    body = {"name": "Client Portal", "importance": "high", "owner_oids": [DF2_OWNER]}
    assert client.post("/api/applications", json=body, headers=as_user("df2-owner")).status_code == 403
    r = client.post("/api/applications", json=body, headers=as_user("admin-selected"))
    assert r.status_code == 201 and r.json()["id"] == "client-portal"
    dup = client.post("/api/applications", json=body, headers=DA)
    assert dup.status_code == 422 and dup.json()["detail"] == "name_taken"
    me = client.get("/api/me", headers=as_user("admin-selected")).json()
    assert me["roles"][0]["application_ids"] == ["client-portal", "gold-bar"]
    app = client.get("/api/applications/client-portal", headers=DA).json()
    assert app["onboarding_status"] == "not_onboarded" and app["onboarding_source"] == "manual"
    draft = create(client, "admin-selected", app="client-portal", items=[entry("XSS", endpoint=f"{CP}/x")])
    assert confirm(client, draft, "admin-selected").status_code == 200
    app = client.get("/api/applications/client-portal", headers=DA).json()
    assert app["onboarding_status"] == "onboarded" and app["sources"] == {"github": False, "manual": True}
    assert app["history"][0]["manual"]["status"] == "confirmed"  # the run history names manual uploads
    rows = client.get("/api/scan-runs/groups", headers=DA).json()["rows"]
    cp = next(r for r in rows if r["application"]["id"] == "client-portal")
    assert cp["manual_only"] is True and cp["anomalies"] == [] and cp["manual"]["label"] == draft["run_label"]
    created = world.scalars(select(AuditEvent).where(AuditEvent.action == "application.created")).one()
    assert created.details["added_to_selected_scope_of"] and created.category == "upload"
    assert world.scalars(select(AuditEvent).where(AuditEvent.action == "application.onboarded_manual")).one()


def test_manual_findings_show_where_they_are(client: TestClient, world: Session) -> None:
    """Cards, detail and packages show the location typed for a manual item: endpoint with method, or
    path:line."""
    both = entry("Open redirect", endpoint=f"{DF2_UAT}/go", file_path="src/go.py")  # identity uses the URL
    items = [*PENTEST[:1], entry("Hard-coded key", file_path="src/keys.py", line=7), both]
    assert confirm(client, create(client, items=items)).status_code == 200
    locations = {f.title: f.location for f in findings(world)}
    assert locations == {
        "Stored cross-site scripting": f"POST {DF2_UAT}/api/messages",
        "Hard-coded key": "src/keys.py:7",
        "Open redirect": f"GET {DF2_UAT}/go",
    }


def test_registry_application_waits_for_onboarding(client: TestClient, world: Session) -> None:
    """An Application with a GitHub repository is onboarded by a Dashboard Admin (ADR 0025), not by an upload
    (ADR 0032 D10); until then its Findings stay out of every list, so the run shows no count for them
    either."""
    app = world.get(Application, "gold-bar")
    assert app is not None
    app.onboarding_status = "not_onboarded"
    world.commit()
    draft = create(client, app="gold-bar", items=[entry("XSS", file_path="src/x.py")])
    assert confirm(client, draft).status_code == 200
    assert client.get("/api/applications/gold-bar", headers=DA).json()["onboarding_status"] == "not_onboarded"
    run = client.get(f"/api/scan-runs/{draft['scan_run_id']}", headers=DA).json()
    assert run["related_findings"] == [] and run["related_total"] == 0


def test_removed_application_disappears_and_can_be_restored(
    client: TestClient, importer: Importer, world: Session
) -> None:
    importer.run(
        "gold-bar",
        "ci",
        {"semgrep.sarif": semgrep((RULE_SQL, "src/g.py", 9, "g1"))},
        datetime.now(UTC) - timedelta(days=1),
    )
    world.expire_all()
    version = world.get(Application, "gold-bar").row_version  # type: ignore[union-attr]
    # The 「删除应用」 confirmation names what stays: every Finding and how many are still To do.
    detail = client.get("/api/applications/gold-bar", headers=DA).json()
    assert detail["finding_counts"] == {"total": 1, "to_do": 1}
    assert (
        client.post(
            "/api/applications/gold-bar/remove", json={"row_version": version}, headers=as_user("gold-owner")
        ).status_code
        == 403
    )
    r = client.post(
        "/api/applications/gold-bar/remove", json={"row_version": version}, headers=as_user("admin")
    )
    assert r.status_code == 200
    assert "gold-bar" not in {a["id"] for a in client.get("/api/overview", headers=DA).json()["applications"]}
    assert group(client, "gold-bar") is None
    assert client.get("/api/applications/gold-bar", headers=DA).status_code == 404
    assert client.get("/api/reports?application_id=gold-bar", headers=DA).status_code == 404
    assert (
        client.post(
            "/api/manual-uploads", json={**meta(app="gold-bar"), "items": PENTEST}, headers=DA
        ).status_code
        == 404
    )
    assert "gold-bar" not in {a["id"] for a in client.get("/api/scope", headers=DA).json()["applications"]}
    assert client.get("/api/me", headers=as_user("gold-owner")).status_code == 403  # owns nothing live
    assert findings(world, "gold-bar")  # history kept
    with pytest.raises(ValueError, match="removed"):
        importer.run("gold-bar", "ci", {"semgrep.sarif": semgrep()}, datetime.now(UTC))
    removed = client.get("/api/applications?removed=true", headers=DA).json()["items"]
    assert removed[0]["id"] == "gold-bar" and removed[0]["findings"] == 1 and removed[0]["to_do"] == 1
    assert (
        client.post(
            "/api/applications/gold-bar/restore",
            json={"row_version": removed[0]["row_version"]},
            headers=as_user("admin"),
        ).status_code
        == 404
    )
    back = client.post(
        "/api/applications/gold-bar/restore", json={"row_version": removed[0]["row_version"]}, headers=DA
    )
    assert back.status_code == 200
    assert group(client, "gold-bar")["todo"]["total"] == 1  # type: ignore[index]
    actions = [
        e.action for e in world.scalars(select(AuditEvent).where(AuditEvent.application_id == "gold-bar"))
    ]
    assert "application.removed" in actions and "application.restored" in actions


def test_drafts_never_notify(client: TestClient, world: Session) -> None:
    app = world.get(Application, "datafabric2")
    assert app is not None
    app.tracking_mode = "official"
    world.commit()
    create(client, items=[entry("Critical thing", "critical")])
    assert world.scalars(select(Notification)).all() == []


def test_manual_run_files_are_counted(world: Session, client: TestClient) -> None:
    upload_file(client, "a.sarif", json.dumps(semgrep((RULE_SQL, "src/a.py", 3, "q1"))).encode())
    assert len(world.scalars(select(ManualUploadFile)).all()) == 1
    assert world.scalars(select(ScanRun).where(ScanRun.source == "manual_upload")).one().manual_number == 1


def test_rows_added_in_one_session_are_numbered_in_order(world: Session) -> None:
    from sscc.config import get_settings
    from sscc.identity.principal import SYSTEM
    from sscc.ingestion.blobstore import get_blob_store
    from sscc.manual import service

    app = world.get(Application, "datafabric2")
    assert app is not None
    upload = service.create_upload(
        world,
        SYSTEM,
        app,
        service.UploadMeta("datafabric2", "manual_entry", "pentest", date.today(), None, None, None),
        store=get_blob_store(get_settings()),
        settings=get_settings(),
        rows=[entry("First")],
    )
    service.add_item(world, SYSTEM, upload, entry("Second"))
    service.add_item(world, SYSTEM, upload, entry("Third"))
    world.flush()
    world.refresh(upload)
    assert [(i.seq, i.title) for i in upload.items] == [(1, "First"), (2, "Second"), (3, "Third")]
