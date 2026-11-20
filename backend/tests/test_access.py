"""Spec 0010 / 0011 / ADR 0027 access rules over the HTTP API (docs/rbac-matrix.md §5 negative tests)."""

from __future__ import annotations

import io
import json
import zipfile
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.identity.dependencies import Identity, build_principal, touch_person
from sscc.models import Application, AuditEvent, Finding, Person, UserAccess, UserRole
from tests.conftest import GOLD_OWNER, RULE_PICKLE, RULE_SQL, Importer, as_user, semgrep

T0 = datetime(2026, 11, 2, 2, 0, tzinfo=UTC)


@pytest.fixture
def data(importer: Importer, world: Session) -> dict[str, int]:
    importer.run(
        "datafabric2",
        "ci",
        {"semgrep.sarif": semgrep((RULE_SQL, "src/a.py", 3, "q1"), (RULE_PICKLE, "src/b.py", 4, "p1"))},
        T0,
    )
    importer.run(
        "gold-bar", "ci", {"semgrep.sarif": semgrep((RULE_SQL, "src/g.py", 9, "g1"))}, T0 + timedelta(hours=1)
    )
    rows = {f.application_id + ":" + (f.location or ""): f.id for f in world.scalars(select(Finding))}
    return {
        "df2": rows["datafabric2:src/a.py:3"],
        "df2b": rows["datafabric2:src/b.py:4"],
        "gold": rows["gold-bar:src/g.py:9"],
    }


@pytest.mark.parametrize(
    ("user", "pages", "gateway"),
    [
        ("dashboard-admin", ["overview", "findings", "applications", "reports"], True),
        ("it-head", ["overview", "findings", "reports"], False),
        ("sec-admin", ["overview", "findings", "reports"], False),
        ("df2-owner", ["applications", "reports"], False),
    ],
)
def test_role_page_bundles(client: TestClient, user: str, pages: list[str], gateway: bool) -> None:
    me = client.get("/api/me", headers=as_user(user)).json()
    assert me["pages"] == pages and me["gateway"] is gateway


def test_owner_scope_is_owned_applications(client: TestClient) -> None:
    me = client.get("/api/me", headers=as_user("df2-owner")).json()
    assert me["home"] == "applications"
    assert me["scope"] == {"all": False, "application_ids": ["datafabric2", "research-flow"]}


def test_no_role_identity_is_refused(client: TestClient) -> None:
    r = client.get("/api/me", headers=as_user("no-role"))
    assert r.status_code == 403 and r.json()["detail"] == "access_not_granted"


@pytest.mark.parametrize(
    ("user", "url"),
    [
        ("df2-owner", "/api/overview"),
        ("df2-owner", "/api/findings/groups"),
        ("df2-owner", "/api/scan-runs/groups"),
        ("it-head", "/api/applications/remediation-dashboard"),
        ("sec-admin", "/api/applications/datafabric2"),
        ("it-head", "/api/gateway/users"),
    ],
)
def test_pages_outside_the_bundle_do_not_exist(
    client: TestClient, data: dict[str, int], user: str, url: str
) -> None:
    assert client.get(url, headers=as_user(user)).status_code in (403, 404)


def test_owner_opens_only_own_finding_detail(client: TestClient, data: dict[str, int]) -> None:
    assert client.get(f"/api/findings/{data['df2']}", headers=as_user("df2-owner")).status_code == 200
    assert client.get(f"/api/findings/{data['gold']}", headers=as_user("df2-owner")).status_code == 404
    assert client.get("/api/applications/gold-bar", headers=as_user("df2-owner")).status_code == 404


def test_owner_reports_and_audit_are_limited_to_own_applications(
    client: TestClient, data: dict[str, int], world: Session
) -> None:
    h = as_user("df2-owner")
    assert client.get("/api/reports?application_id=gold-bar", headers=h).status_code == 404
    assert client.get("/api/reports/export?format=csv&application_id=gold-bar", headers=h).status_code == 404
    assert client.get("/api/audit-events?application_id=gold-bar", headers=h).status_code == 404
    rep = client.get("/api/reports", headers=h).json()
    assert {a["id"] for a in rep["applications"]} == {"datafabric2", "research-flow"}
    # another user's sign-in (no application) and gold-bar work must stay invisible
    client.get("/api/me", headers=as_user("gold-owner"))
    for key, user in (("gold", "gold-owner"), ("df2", "dashboard-admin")):
        rv = client.get(f"/api/findings/{data[key]}", headers=as_user(user)).json()["row_version"]
        r = client.patch(
            f"/api/findings/{data[key]}",
            json={"row_version": rv, "work_note": f"{key} note"},
            headers=as_user(user),
        )
        assert r.status_code == 200
    events = client.get("/api/audit-events?limit=100", headers=h).json()["items"]
    apps = {e["application"]["id"] for e in events if e["application"]}
    assert apps <= {"datafabric2", "research-flow"} and "datafabric2" in apps
    assert all(e["actor"]["oid"] != GOLD_OWNER for e in events)


def test_owner_editor_rules(client: TestClient, data: dict[str, int], world: Session) -> None:
    app = world.get(Application, "datafabric2")
    assert app is not None
    rv = app.row_version
    body = {"row_version": rv, "owner_oids": [GOLD_OWNER]}
    assert (
        client.put("/api/applications/datafabric2/owners", json=body, headers=as_user("it-head")).status_code
        == 403
    )
    assert (
        client.put(
            "/api/applications/datafabric2/owners",
            json={**body, "row_version": rv - 1},
            headers=as_user("dashboard-admin"),
        ).status_code
        == 409
    )
    assert (
        client.put(
            "/api/applications/datafabric2/owners",
            json={**body, "owner_oids": []},
            headers=as_user("dashboard-admin"),
        ).status_code
        == 422
    )
    r = client.put("/api/applications/datafabric2/owners", json=body, headers=as_user("dashboard-admin"))
    assert r.status_code == 200 and r.json()["owners"][0]["oid"] == GOLD_OWNER
    # the removed Owner loses access on the next request
    assert client.get(f"/api/findings/{data['df2']}", headers=as_user("df2-owner")).status_code == 404
    assert client.get(f"/api/findings/{data['df2']}", headers=as_user("gold-owner")).status_code == 200


def sla_body(
    world: Session, *ids: str, days: int = 10, reason: str = "contract renegotiated"
) -> dict[str, object]:
    items = []
    for i in ids:
        app = world.get(Application, i)
        assert app is not None
        world.refresh(app)
        items.append({"application_id": i, "row_version": app.row_version})
    return {
        "items": items,
        "days": {"critical": 2, "high": days, "medium": 20, "low": 40},
        "clock_start": {"mode": "first_seen"},
        "reason": reason,
    }


def test_sla_setting_roles_and_validation(client: TestClient, data: dict[str, int], world: Session) -> None:
    assert (
        client.put(
            "/api/applications/sla-policy", json=sla_body(world, "datafabric2"), headers=as_user("df2-owner")
        ).status_code
        == 403
    )
    assert (
        client.put(
            "/api/applications/sla-policy", json=sla_body(world, "gold-bar"), headers=as_user("df2-owner")
        ).status_code
        == 404
    )
    assert (
        client.put(
            "/api/applications/sla-policy",
            json=sla_body(world, "datafabric2", days=0),
            headers=as_user("sec-admin"),
        ).status_code
        == 422
    )
    assert (
        client.put(
            "/api/applications/sla-policy",
            json=sla_body(world, "datafabric2", reason=" "),
            headers=as_user("sec-admin"),
        ).status_code
        == 422
    )
    assert (
        client.put(
            "/api/applications/sla-policy",
            json=sla_body(world, "research-flow"),
            headers=as_user("sec-admin"),
        ).status_code
        == 422
    )


def test_sla_bulk_is_all_or_nothing_and_redates_to_do(
    client: TestClient, data: dict[str, int], world: Session
) -> None:
    body = sla_body(world, "datafabric2", "gold-bar")
    stale = json.loads(json.dumps(body))
    stale["items"][1]["row_version"] -= 1
    assert (
        client.put("/api/applications/sla-policy", json=stale, headers=as_user("it-head")).status_code == 409
    )
    world.expire_all()
    app = world.get(Application, "datafabric2")
    assert app is not None and app.sla_days is None  # nothing changed
    preview = client.get(
        "/api/applications/sla-policy/preview?application_ids=datafabric2,gold-bar&critical=2&high=10&medium=20&low=40",
        headers=as_user("it-head"),
    ).json()
    assert preview["affected"]["high"] == 2 and preview["applications"] == 2
    r = client.put("/api/applications/sla-policy", json=body, headers=as_user("it-head"))
    assert r.status_code == 200 and len(r.json()["audit_events"]) == 2
    world.expire_all()
    f = world.get(Finding, data["df2"])
    assert (
        f is not None and f.due_date is not None and f.due_date.isoformat() == "2026-11-16"
    )  # Mon + 10 working days
    groups = client.get("/api/findings/groups?state=all", headers=as_user("sec-admin")).json()["groups"]
    assert all(g["application"]["sla_policy"]["adjusted"] for g in groups)
    changes = world.scalars(
        select(AuditEvent).where(AuditEvent.action == "application.sla_policy_changed")
    ).all()
    assert {c.application_id for c in changes} == {"datafabric2", "gold-bar"}
    assert len({c.request_id for c in changes}) == 1


def test_remediation_package_scope_and_content(
    client: TestClient, data: dict[str, int], world: Session
) -> None:
    url = "/api/applications/datafabric2/remediation-package"
    assert (
        client.post(url, json={"finding_ids": [data["df2"]]}, headers=as_user("sec-admin")).status_code == 403
    )
    assert (
        client.post(
            "/api/applications/gold-bar/remediation-package",
            json={"finding_ids": [data["gold"]]},
            headers=as_user("df2-owner"),
        ).status_code
        == 404
    )
    assert (
        client.post(
            url, json={"finding_ids": [data["df2"], data["gold"]]}, headers=as_user("dashboard-admin")
        ).status_code
        == 404
    )
    r = client.post(
        url,
        json={"finding_ids": [data["df2"], data["df2b"]]},
        headers={**as_user("df2-owner"), "Accept-Language": "en"},
    )
    assert r.status_code == 201, r.text
    pkg = r.json()
    dl = client.get(pkg["download_url"], headers=as_user("df2-owner"))
    assert dl.status_code == 200 and dl.headers["X-Content-SHA256"] == pkg["sha256"]
    names = set(zipfile.ZipFile(io.BytesIO(dl.content)).namelist())
    assert {
        "README.md",
        "findings.json",
        "findings.csv",
        "remediation-guide.md",
        "AI_PROMPT.md",
        "manifest.json",
    } <= names
    assert any(n.startswith("report-evidence/") for n in names)
    guide = zipfile.ZipFile(io.BytesIO(dl.content)).read("remediation-guide.md").decode()
    assert "How to fix" in guide
    assert {"package.generated", "package.downloaded"} <= {
        e.action for e in world.scalars(select(AuditEvent))
    }


def test_work_fields_never_touch_state(client: TestClient, data: dict[str, int]) -> None:
    h = as_user("sec-admin")
    assert (
        client.post(
            "/api/findings/bulk",
            json={"items": [{"id": data["df2"], "row_version": 1}], "state": "done"},
            headers=h,
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/findings/{data['df2']}", json={"row_version": 99, "work_note": "x"}, headers=h
        ).status_code
        == 409
    )
    versions = {
        fid: client.get(f"/api/findings/{fid}", headers=h).json()["row_version"]
        for fid in (data["df2"], data["gold"])
    }
    items = [{"id": fid, "row_version": v} for fid, v in versions.items()]
    stale = [
        {"id": data["df2"], "row_version": versions[data["df2"]]},
        {"id": data["gold"], "row_version": 99},
    ]
    conflict = client.post("/api/findings/bulk", json={"items": stale, "work_note": "x"}, headers=h)
    assert conflict.status_code == 409  # all or nothing: the fresh row is not written either
    assert client.get(f"/api/findings/{data['df2']}", headers=h).json()["work"]["work_note"] is None
    r = client.post(
        "/api/findings/bulk",
        json={"items": items, "business_priority": "P0", "processing": True},
        headers=h,
    )
    assert r.json() == {"updated": 2, "requested": 2}
    detail = client.get(f"/api/findings/{data['df2']}", headers=h).json()
    assert detail["state"] == "to_do" and detail["work"]["business_priority"] == "P0"
    owner = as_user("df2-owner")
    assert (
        client.patch(
            f"/api/findings/{data['df2']}",
            json={"row_version": detail["row_version"], "business_priority": "P3"},
            headers=owner,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/findings/{data['df2']}",
            json={"row_version": detail["row_version"], "work_note": "fixing"},
            headers=owner,
        ).status_code
        == 200
    )


def test_replay_and_gate_are_dashboard_admin_only(
    client: TestClient, data: dict[str, int], world: Session
) -> None:
    run_id = client.get(
        "/api/scan-runs?application_id=datafabric2", headers=as_user("dashboard-admin")
    ).json()["items"][0]["id"]
    body = {"reason": "parser upgrade"}
    assert (
        client.post(f"/api/scan-runs/{run_id}/replay", json=body, headers=as_user("sec-admin")).status_code
        == 403
    )
    first = client.post(
        f"/api/scan-runs/{run_id}/replay", json=body, headers=as_user("dashboard-admin")
    ).json()
    again = client.post(
        f"/api/scan-runs/{run_id}/replay", json=body, headers=as_user("dashboard-admin")
    ).json()
    assert first["job_id"] == again["job_id"] and again["duplicate"] is True
    assert (
        client.post(
            f"/api/scan-runs/{run_id}/replay", json={"reason": ""}, headers=as_user("dashboard-admin")
        ).status_code
        == 422
    )
    gate = client.post(
        f"/api/security-gates/{run_id}/decision",
        json={"decision": "approve", "reason": "accepted for release"},
        headers=as_user("dashboard-admin"),
    )
    assert gate.status_code == 201
    assert (
        client.post(
            f"/api/security-gates/{run_id}/decision",
            json={"decision": "approve", "reason": "x y z"},
            headers=as_user("it-head"),
        ).status_code
        == 403
    )


def test_gateway_add_user_and_grant(client: TestClient, world: Session) -> None:
    h = as_user("dashboard-admin")
    r = client.post("/api/gateway/users", json={"account": "kelvin.wong"}, headers=h)
    assert r.status_code == 201 and r.json()["name"] == "Kelvin Wong" and r.json()["no_role"] is True
    assert (
        client.post(
            "/api/gateway/users", json={"account": "kelvin.wong@csopasset.com"}, headers=h
        ).status_code
        == 409
    )
    assert client.post("/api/gateway/users", json={"account": "x@gmail.com"}, headers=h).status_code == 422
    oid = r.json()["oid"]
    granted = client.put(
        f"/api/gateway/users/{oid}/access",
        json={
            "row_version": 0,
            "roles": ["it_head"],
            "pages": None,
            "scope_all": False,
            "application_ids": ["gold-bar"],
        },
        headers=h,
    )
    assert granted.status_code == 200 and granted.json()["roles"] == ["it_head"]
    assert world.scalars(select(UserRole).where(UserRole.person_oid == oid)).one().role == "it_head"
    assert {"access.user_added", "access.changed"} <= {e.action for e in world.scalars(select(AuditEvent))}


def test_run_history_is_scoped_in_the_query(client: TestClient, importer: Importer, world: Session) -> None:
    t0 = datetime(2026, 11, 2, 2, tzinfo=UTC)
    gold = importer.run("gold-bar", "ci", {"semgrep.sarif": semgrep()}, t0)
    for day in range(1, 6):
        importer.run("datafabric2", "ci", {"semgrep.sarif": semgrep()}, t0 + timedelta(days=day))
    oid = "00000000-0000-4000-8000-00000000a002"
    world.add(
        UserAccess(
            person_oid=oid, pages=None, scope_all=False, application_ids=["gold-bar"], updated_by="test"
        )
    )
    world.commit()
    items = client.get("/api/scan-runs?limit=1", headers=as_user("it-head")).json()["items"]
    assert [(r["id"], r["application_id"]) for r in items] == [(gold.id, "gold-bar")]


def test_first_sso_sign_in_takes_over_a_gateway_placeholder(client: TestClient, world: Session) -> None:
    h = as_user("dashboard-admin")
    oid = client.post("/api/gateway/users", json={"account": "alice.chan"}, headers=h).json()["oid"]
    body = {
        "row_version": 0,
        "roles": ["security_admin"],
        "pages": None,
        "scope_all": False,
        "application_ids": ["gold-bar"],
    }
    assert client.put(f"/api/gateway/users/{oid}/access", json=body, headers=h).status_code == 200
    ident = Identity("entra-oid-alice", "Alice Chan", "Alice.Chan@csopasset.com", frozenset(), "entra")
    touch_person(world, ident)
    principal = build_principal(world, ident, None)
    assert principal.active_role == "security_admin" and principal.scope == frozenset({"gold-bar"})
    assert world.get(Person, oid) is None
    alice = world.get(Person, "entra-oid-alice")
    assert alice is not None and alice.source == "entra" and alice.added_by is not None
    linked = world.scalars(select(AuditEvent).where(AuditEvent.action == "access.identity_linked")).one()
    assert linked.target_id == "entra-oid-alice" and linked.details["from"] == oid


def test_multi_role_user_switches_view(client: TestClient, world: Session) -> None:
    from tests.conftest import DF2_OWNER

    world.add(UserRole(person_oid=DF2_OWNER, role="it_head", granted_by="test"))
    world.commit()
    me = client.get("/api/me", headers=as_user("df2-owner")).json()
    assert me["roles"] == ["it_head", "application_owner"] and me["active_role"] == "it_head"
    owner_view = client.post(
        "/api/me/active-role", json={"role": "application_owner"}, headers=as_user("df2-owner")
    ).json()
    assert owner_view["pages"] == ["applications", "reports"]
    assert (
        client.get("/api/me", headers=as_user("df2-owner", "application_owner")).json()["active_role"]
        == "application_owner"
    )
    assert (
        world.scalars(select(AuditEvent).where(AuditEvent.action == "me.role_switched")).first() is not None
    )
