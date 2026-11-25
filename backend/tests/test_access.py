"""Spec 0015 access rules over the HTTP API (docs/rbac-matrix.md §6 negative tests): three roles, permission ×
Application checks, role defaults and personal adjustments, data scope, Owners from two entries, Admin console
tabs."""

from __future__ import annotations

import io
import json
import random
import zipfile
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.authorization.roles import build_grants
from sscc.domain import ALL_PERMISSIONS, DEFAULT_ROLE_PERMISSIONS, OWNER_LOCKED_PERMISSIONS, Role
from sscc.identity.principal import SYSTEM
from sscc.models import (
    Application,
    ApplicationOwner,
    AuditEvent,
    Finding,
    Person,
    PersonPermissionOverride,
    RolePermissionSet,
    UserRole,
)
from sscc.ownership.service import set_owners
from tests.conftest import (
    DF2_OWNER,
    GOLD_OWNER,
    RULE_PICKLE,
    RULE_SQL,
    SELECTED_ADMIN,
    Importer,
    as_user,
    principal,
    semgrep,
)

T0 = datetime(2026, 11, 2, 2, 0, tzinfo=UTC)
DA = as_user("dashboard-admin")
SLA_DAYS = {"critical": 2, "high": 10, "medium": 20, "low": 40}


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


def me(client: TestClient, user: str) -> dict[str, Any]:
    body: dict[str, Any] = client.get("/api/me", headers=as_user(user)).json()
    return body


def version_of(world: Session, app_id: str) -> int:
    world.expire_all()
    app = world.get(Application, app_id)
    assert app is not None
    return app.row_version


def person_version(client: TestClient, oid: str) -> int:
    users = client.get("/api/gateway/users", headers=DA).json()["users"]
    return int(next(u for u in users if u["oid"] == oid)["row_version"])


def sla_request(world: Session, *apps: str, days: int = 10, reason: str = "contract") -> dict[str, Any]:
    return {
        "items": [{"application_id": a, "row_version": version_of(world, a)} for a in apps],
        "days": {**SLA_DAYS, "high": days},
        "clock_start": {"mode": "first_seen"},
        "reason": reason,
    }


# --------------------------------------------------------------------------- pages, console, permissions


@pytest.mark.parametrize(
    ("user", "console"),
    [
        ("dashboard-admin", ["people", "roles", "applications"]),
        ("admin", ["applications"]),
        ("admin-selected", ["applications"]),
        ("df2-owner", []),
    ],
)
def test_pages_derive_from_view_permissions(client: TestClient, user: str, console: list[str]) -> None:
    body = me(client, user)
    assert body["pages"] == ["overview", "findings", "reports"] and body["home"] == "overview"
    assert body["admin_console"] == console
    assert "active_role" not in body and "capabilities" not in body


def test_default_permissions_follow_adr_0034_and_0035(client: TestClient) -> None:
    da = me(client, "dashboard-admin")["permissions"]
    assert set(da) == set(ALL_PERMISSIONS) and all(p["all"] for p in da.values())
    admin = me(client, "admin")["permissions"]
    assert set(admin) == set(DEFAULT_ROLE_PERMISSIONS[Role.ADMIN])
    owner = me(client, "df2-owner")["permissions"]
    assert set(owner) == set(DEFAULT_ROLE_PERMISSIONS[Role.APPLICATION_OWNER])
    assert owner["upload_scan_results"] == {"all": False, "application_ids": ["datafabric2", "research-flow"]}
    for perms in (da, admin, owner):
        assert not {"update_work_fields", "view_audit"} & set(perms)
    assert "manage_access" not in admin and not {"set_priority", "set_application_sla"} & set(owner)


def test_selected_scope_admin_sees_only_the_list(client: TestClient, data: dict[str, int]) -> None:
    body = me(client, "admin-selected")
    assert body["roles"] == [
        {"role": "admin", "scope_rule": "selected", "application_ids": ["gold-bar"], "derived": False}
    ]
    h = as_user("admin-selected")
    assert client.get(f"/api/findings/{data['gold']}", headers=h).status_code == 200
    assert client.get(f"/api/findings/{data['df2']}", headers=h).status_code == 404
    groups = client.get("/api/findings/groups", headers=h).json()
    assert [g["application"]["id"] for g in groups["groups"]] == ["gold-bar"]
    assert client.get("/api/reports?application_id=datafabric2", headers=h).status_code == 404


def test_no_role_identity_is_refused(client: TestClient) -> None:
    r = client.get("/api/me", headers=as_user("no-role"))
    assert r.status_code == 403 and r.json()["detail"] == "access_not_granted"


def test_owner_opens_only_own_records(client: TestClient, data: dict[str, int]) -> None:
    h = as_user("df2-owner")
    assert client.get(f"/api/findings/{data['df2']}", headers=h).status_code == 200
    assert client.get(f"/api/findings/{data['gold']}", headers=h).status_code == 404
    assert client.get("/api/applications/gold-bar", headers=h).status_code == 404
    assert client.get("/api/reports?application_id=gold-bar", headers=h).status_code == 404
    assert client.get("/api/reports/export?format=csv&application_id=gold-bar", headers=h).status_code == 404
    rep = client.get("/api/reports", headers=h).json()
    assert {a["id"] for a in rep["applications"]} == {"datafabric2", "research-flow"}


def test_retired_endpoints_are_gone(client: TestClient, data: dict[str, int]) -> None:
    assert client.post("/api/me/active-role", json={"role": "admin"}, headers=DA).status_code == 404
    assert client.get("/api/audit-events", headers=DA).status_code == 404
    assert client.put("/api/gateway/users/x/manager", json={}, headers=DA).status_code == 404
    assert client.post("/api/findings/bulk", json={"items": []}, headers=DA).status_code == 404
    patch = client.patch(
        f"/api/findings/{data['df2']}", json={"row_version": 1, "work_note": "x"}, headers=DA
    )
    assert patch.status_code == 405


def test_role_header_is_ignored(client: TestClient) -> None:
    headers = {**as_user("df2-owner"), "X-SSCC-Role": "dashboard_admin"}
    assert client.get("/api/gateway/users", headers=headers).status_code == 403


# --------------------------------------------------------------------------- multi-role, owners, settings


def test_admin_on_a_plus_owner_of_b_combines_per_application(client: TestClient, world: Session) -> None:
    world.add(
        UserRole(
            person_oid=DF2_OWNER,
            role="admin",
            scope_rule="selected",
            application_ids=["gold-bar"],
            granted_by="t",
        )
    )
    world.commit()
    h = as_user("df2-owner")
    body = me(client, "df2-owner")
    assert [r["role"] for r in body["roles"]] == ["admin", "application_owner"]
    assert body["admin_console"] == ["applications"]
    ok = client.put("/api/applications/sla-policy", json=sla_request(world, "gold-bar"), headers=h)
    assert ok.status_code == 200, ok.text
    denied = client.put("/api/applications/sla-policy", json=sla_request(world, "datafabric2"), headers=h)
    assert denied.status_code == 403
    listed = client.get("/api/applications?manage=true", headers=h).json()["items"]
    assert [a["id"] for a in listed] == ["gold-bar"]


def test_owner_editor_needs_maintain_owners(client: TestClient, data: dict[str, int], world: Session) -> None:
    rv = version_of(world, "gold-bar")
    body = {"row_version": rv, "owner_oids": [GOLD_OWNER, DF2_OWNER]}
    url = "/api/applications/gold-bar/owners"
    assert client.put(url, json=body, headers=as_user("gold-owner")).status_code == 403
    other = client.put("/api/applications/datafabric2/owners", json=body, headers=as_user("admin-selected"))
    assert other.status_code == 404
    h = as_user("admin-selected")
    assert client.put(url, json={**body, "row_version": rv - 1}, headers=h).status_code == 409
    assert client.put(url, json={**body, "owner_oids": []}, headers=h).status_code == 422
    r = client.put(url, json=body, headers=h)
    assert r.status_code == 200 and [o["oid"] for o in r.json()["owners"]] == [GOLD_OWNER, DF2_OWNER]
    assert client.get(f"/api/findings/{data['gold']}", headers=as_user("df2-owner")).status_code == 200


def test_sla_setting_permission_and_validation(
    client: TestClient, data: dict[str, int], world: Session
) -> None:
    owner, admin, url = as_user("df2-owner"), as_user("admin"), "/api/applications/sla-policy"
    assert client.put(url, json=sla_request(world, "datafabric2"), headers=owner).status_code == 403
    assert client.put(url, json=sla_request(world, "gold-bar"), headers=owner).status_code == 404
    assert client.put(url, json=sla_request(world, "datafabric2", days=0), headers=admin).status_code == 422
    assert (
        client.put(url, json=sla_request(world, "datafabric2", reason=" "), headers=admin).status_code == 422
    )
    assert client.put(url, json=sla_request(world, "research-flow"), headers=admin).status_code == 422
    r = client.put(url, json=sla_request(world, "datafabric2"), headers=admin)
    assert r.status_code == 200 and len(r.json()["audit_events"]) == 1


def test_sla_bulk_is_all_or_nothing(client: TestClient, data: dict[str, int], world: Session) -> None:
    body = sla_request(world, "datafabric2", "gold-bar")
    stale = json.loads(json.dumps(body))
    stale["items"][1]["row_version"] -= 1
    assert client.put("/api/applications/sla-policy", json=stale, headers=as_user("admin")).status_code == 409
    world.expire_all()
    app = world.get(Application, "datafabric2")
    assert app is not None and app.sla_days is None
    r = client.put("/api/applications/sla-policy", json=body, headers=as_user("admin"))
    assert r.status_code == 200 and len(r.json()["audit_events"]) == 2
    world.expire_all()
    f = world.get(Finding, data["df2"])
    assert f is not None and f.due_date is not None and f.due_date.isoformat() == "2026-11-16"
    changes = world.scalars(
        select(AuditEvent).where(AuditEvent.action == "application.sla_policy_changed")
    ).all()
    assert {c.application_id for c in changes} == {"datafabric2", "gold-bar"}
    assert len({c.request_id for c in changes}) == 1


def test_replay_and_gate_are_dashboard_admin_only(client: TestClient, data: dict[str, int]) -> None:
    run_id = client.get("/api/scan-runs?application_id=datafabric2", headers=DA).json()["items"][0]["id"]
    body = {"reason": "parser upgrade"}
    replay = f"/api/scan-runs/{run_id}/replay"
    assert client.post(replay, json=body, headers=as_user("admin")).status_code == 403
    first = client.post(replay, json=body, headers=DA).json()
    again = client.post(replay, json=body, headers=DA).json()
    assert first["job_id"] == again["job_id"] and again["duplicate"] is True
    gate = {"decision": "approve", "reason": "accepted for release"}
    url = f"/api/security-gates/{run_id}/decision"
    assert client.post(url, json=gate, headers=DA).status_code == 201
    assert client.post(url, json=gate, headers=as_user("admin")).status_code == 403


def test_run_history_is_scoped_in_the_query(client: TestClient, importer: Importer) -> None:
    gold = importer.run("gold-bar", "ci", {"semgrep.sarif": semgrep()}, T0)
    for day in range(1, 6):
        importer.run("datafabric2", "ci", {"semgrep.sarif": semgrep()}, T0 + timedelta(days=day))
    items = client.get("/api/scan-runs?limit=1", headers=as_user("admin-selected")).json()["items"]
    assert [(r["id"], r["application_id"]) for r in items] == [(gold.id, "gold-bar")]


# --------------------------------------------------------------------------- role defaults and adjustments


def test_role_permission_editor_rules(client: TestClient) -> None:
    roles = {r["role"]: r for r in client.get("/api/gateway/roles", headers=DA).json()["roles"]}
    owner = roles["application_owner"]
    assert owner["editable"] and set(owner["locked"]) == {"manage_access", *OWNER_LOCKED_PERMISSIONS}
    assert roles["dashboard_admin"]["editable"] is False and owner["holders"] == 2
    url = "/api/gateway/roles/{role}/permissions"
    locked = client.put(
        url.format(role="dashboard_admin"), json={"row_version": 0, "permissions": []}, headers=DA
    )
    assert locked.json()["detail"] == "role_locked"
    for role, perm in (
        ("admin", "manage_access"),
        ("application_owner", "maintain_owners"),
        ("application_owner", "maintain_application"),
    ):
        body = {"row_version": 0, "permissions": [*owner["permissions"], perm]}
        r = client.put(url.format(role=role), json=body, headers=DA)
        assert r.status_code == 422 and r.json()["detail"] == "permission_locked", (role, perm)
    for retired in ("update_work_fields", "view_audit"):
        r = client.put(
            url.format(role="admin"), json={"row_version": 0, "permissions": [retired]}, headers=DA
        )
        assert r.json()["detail"] == "unknown_permission"
    body = {"row_version": 0, "permissions": []}
    assert client.put(url.format(role="admin"), json=body, headers=as_user("admin")).status_code == 403


def test_granting_sla_to_owners_works_on_next_request(
    client: TestClient, data: dict[str, int], world: Session
) -> None:
    perms = [*DEFAULT_ROLE_PERMISSIONS[Role.APPLICATION_OWNER], "set_application_sla"]
    url = "/api/gateway/roles/application_owner/permissions"
    r = client.put(url, json={"row_version": 0, "permissions": perms}, headers=DA)
    assert r.status_code == 200 and r.json()["row_version"] == 1
    h = as_user("df2-owner")
    assert (
        client.put(
            "/api/applications/sla-policy", json=sla_request(world, "datafabric2"), headers=h
        ).status_code
        == 200
    )
    assert (
        client.put("/api/applications/sla-policy", json=sla_request(world, "gold-bar"), headers=h).status_code
        == 404
    )
    event = world.scalars(
        select(AuditEvent).where(AuditEvent.action == "access.role_permissions_changed")
    ).one()
    assert (
        "set_application_sla" in event.details["after"]
        and "set_application_sla" not in event.details["before"]
    )


def test_personal_adjustment_applies_to_one_person_and_survives_role_changes(
    client: TestClient, data: dict[str, int], world: Session
) -> None:
    url = f"/api/gateway/users/{DF2_OWNER}/permissions"
    adj = {"role": "application_owner", "permission": "set_application_sla", "granted": True}
    r = client.put(
        url, json={"row_version": person_version(client, DF2_OWNER), "adjustments": [adj]}, headers=DA
    )
    assert r.status_code == 200 and r.json()["has_adjustments"] is True
    assert "set_application_sla" in me(client, "df2-owner")["permissions"]
    assert "set_application_sla" not in me(client, "gold-owner")["permissions"]
    roles = client.get("/api/gateway/roles", headers=DA).json()["roles"]
    assert next(x for x in roles if x["role"] == "application_owner")["adjusted"] == 1
    base = list(DEFAULT_ROLE_PERMISSIONS[Role.APPLICATION_OWNER])
    rp = "/api/gateway/roles/application_owner/permissions"
    with_sla = {"row_version": 0, "permissions": [*base, "set_application_sla"]}
    assert client.put(rp, json=with_sla, headers=DA).status_code == 200
    assert client.put(rp, json={"row_version": 1, "permissions": base}, headers=DA).status_code == 200
    assert "set_application_sla" in me(client, "df2-owner")["permissions"]
    assert "set_application_sla" not in me(client, "gold-owner")["permissions"]
    version = person_version(client, DF2_OWNER)
    for bad, code in (
        ({"role": "application_owner", "permission": "manage_access", "granted": True}, "permission_locked"),
        (
            {"role": "application_owner", "permission": "maintain_owners", "granted": True},
            "permission_locked",
        ),
        ({"role": "admin", "permission": "set_priority", "granted": False}, "role_not_held"),
        (
            {"role": "application_owner", "permission": "update_work_fields", "granted": True},
            "unknown_permission",
        ),
    ):
        r = client.put(url, json={"row_version": version, "adjustments": [bad]}, headers=DA)
        assert r.status_code == 422 and r.json()["detail"] == code, bad
    assert (
        client.put(url, json={"row_version": version - 1, "adjustments": []}, headers=DA).status_code == 409
    )
    events = world.scalars(
        select(AuditEvent).where(AuditEvent.action == "access.person_permissions_changed")
    ).all()
    assert len(events) == 1 and events[0].details["after"] == {
        "application_owner": {"set_application_sla": True}
    }


def test_removing_view_permissions_hides_the_findings_page(client: TestClient, data: dict[str, int]) -> None:
    keep = ("view_findings", "view_scan_runs")
    base = [p for p in DEFAULT_ROLE_PERMISSIONS[Role.APPLICATION_OWNER] if p not in keep]
    url = "/api/gateway/roles/application_owner/permissions"
    assert client.put(url, json={"row_version": 0, "permissions": base}, headers=DA).status_code == 200
    h = as_user("df2-owner")
    assert me(client, "df2-owner")["pages"] == ["overview", "reports"]
    assert client.get("/api/findings", headers=h).status_code == 404
    assert client.get("/api/findings/groups", headers=h).status_code == 404
    assert client.get("/api/scan-runs/groups", headers=h).status_code == 404


# --------------------------------------------------------------------------- people: roles, scope, ownership


def test_gateway_add_user_and_grant_admin_scope(client: TestClient, world: Session) -> None:
    r = client.post("/api/gateway/users", json={"account": "kelvin.wong"}, headers=DA)
    assert r.status_code == 201 and r.json()["name"] == "Kelvin Wong" and r.json()["no_role"] is True
    oid, version = r.json()["oid"], r.json()["row_version"]
    url = f"/api/gateway/users/{oid}/access"
    for roles, code in (
        ([{"role": "admin", "scope_rule": "owned"}], "scope_rule_invalid"),
        ([{"role": "admin", "scope_rule": "owned_and_reports"}], "scope_rule_invalid"),
        (
            [{"role": "admin", "scope_rule": "selected", "application_ids": []}],
            "selected_requires_applications",
        ),
        ([{"role": "it_head"}], "unknown_role"),
    ):
        bad = client.put(url, json={"row_version": version, "roles": roles}, headers=DA)
        assert bad.status_code == 422 and bad.json()["detail"] == code, roles
    selected = [{"role": "admin", "scope_rule": "selected", "application_ids": ["gold-bar"]}]
    granted = client.put(url, json={"row_version": version, "roles": selected}, headers=DA)
    assert granted.status_code == 200 and granted.json()["roles"][0]["application_ids"] == ["gold-bar"]
    row = world.scalars(select(UserRole).where(UserRole.person_oid == oid)).one()
    assert (row.role, row.scope_rule) == ("admin", "selected")
    assert client.put(url, json={"row_version": version, "roles": selected}, headers=DA).status_code == 409
    event = world.scalars(select(AuditEvent).where(AuditEvent.action == "access.changed")).one()
    assert event.details["after"]["roles"][0]["scope_rule"] == "selected" and "reason" not in event.details


def test_all_scope_admin_sees_new_applications_at_once(client: TestClient, world: Session) -> None:
    app = Application(id="new-app", name="New App", importance="medium", status="active")
    world.add(app)
    world.flush()
    set_owners(world, SYSTEM, app, [GOLD_OWNER], source="test")
    world.commit()
    assert "new-app" in {a["id"] for a in me(client, "admin")["applications"]}
    assert "new-app" not in {a["id"] for a in me(client, "admin-selected")["applications"]}


def test_people_tab_sets_ownership_like_the_application_editor(client: TestClient, world: Session) -> None:
    oid = client.post("/api/gateway/users", json={"account": "wong.kaho"}, headers=DA).json()["oid"]
    body = {
        "row_version": person_version(client, oid),
        "roles": [],
        "owned_application_ids": ["datafabric2", "gold-bar"],
    }
    r = client.put(f"/api/gateway/users/{oid}/access", json=body, headers=DA)
    assert r.status_code == 200 and r.json()["owned_application_ids"] == ["datafabric2", "gold-bar"]
    for app_id in ("datafabric2", "gold-bar"):
        detail = client.get(f"/api/applications/{app_id}", headers=DA).json()
        assert oid in [o["oid"] for o in detail["owners"]]
    events = world.scalars(
        select(AuditEvent.action).where(
            AuditEvent.action.in_(("access.changed", "application.owners_changed")),
            AuditEvent.actor_oid != "system",
        )
    ).all()
    assert events.count("access.changed") == 1 and events.count("application.owners_changed") == 2


def test_people_tab_ownership_conflicts_save_nothing(client: TestClient, world: Session) -> None:
    oid = client.post("/api/gateway/users", json={"account": "wong.kaho"}, headers=DA).json()["oid"]
    app = world.get(Application, "gold-bar")
    assert app is not None
    set_owners(world, SYSTEM, app, [GOLD_OWNER, DF2_OWNER], source="test")
    world.commit()
    body = {
        "row_version": person_version(client, oid),
        "roles": [{"role": "admin"}],
        "owned_application_ids": ["gold-bar"],
    }
    full = client.put(f"/api/gateway/users/{oid}/access", json=body, headers=DA)
    assert full.status_code == 422
    detail = full.json()["detail"]
    assert detail["code"] == "owners_full" and detail["application_name"] == "Gold Bar management system"
    assert set(detail["owners"]) == {"Priya Nair", "Daniel Chan"}
    world.expire_all()
    assert world.scalars(select(UserRole).where(UserRole.person_oid == oid)).all() == []  # role not saved
    left = {"row_version": person_version(client, GOLD_OWNER), "roles": [], "owned_application_ids": []}
    assert client.put(f"/api/gateway/users/{GOLD_OWNER}/access", json=left, headers=DA).status_code == 200
    alone = {"row_version": person_version(client, DF2_OWNER), "roles": [], "owned_application_ids": []}
    empty = client.put(f"/api/gateway/users/{DF2_OWNER}/access", json=alone, headers=DA)
    assert empty.status_code == 422 and empty.json()["detail"]["code"] == "owners_empty"


def test_console_applications_tab_scope(client: TestClient) -> None:
    listed = client.get("/api/applications?manage=true", headers=as_user("admin-selected")).json()
    assert [a["id"] for a in listed["items"]] == ["gold-bar"] and listed["permissions"]["restore"] is False
    assert client.get("/api/gateway/users", headers=as_user("admin-selected")).status_code == 403
    assert client.get("/api/applications?manage=true", headers=as_user("df2-owner")).status_code == 403
    assert client.get("/api/applications?removed=true", headers=as_user("admin")).status_code == 404
    everything = client.get("/api/applications?manage=true", headers=DA).json()
    assert len(everything["items"]) == 3 and everything["permissions"]["restore"] is True


def test_importance_change_is_its_own_audit_event(client: TestClient, world: Session) -> None:
    r = client.patch(
        "/api/applications/gold-bar",
        json={"row_version": version_of(world, "gold-bar"), "importance": "critical"},
        headers=as_user("admin-selected"),
    )
    assert r.status_code == 200 and r.json()["importance"] == "critical"
    events = world.scalars(
        select(AuditEvent).where(
            AuditEvent.application_id == "gold-bar", AuditEvent.actor_oid == SELECTED_ADMIN
        )
    ).all()
    assert [e.action for e in events] == ["application.importance_changed"]
    assert events[0].details == {
        "before": "high",
        "after": "critical",
        "application": "Gold Bar management system",
    }
    denied = client.patch(
        "/api/applications/datafabric2",
        json={"row_version": version_of(world, "datafabric2"), "importance": "critical"},
        headers=as_user("df2-owner"),
    )
    assert denied.status_code == 403


def test_own_dashboard_admin_role_cannot_be_removed(client: TestClient, world: Session) -> None:
    niki = principal(world, "dashboard-admin")
    body = {"row_version": person_version(client, niki.oid), "roles": []}
    r = client.put(f"/api/gateway/users/{niki.oid}/access", json=body, headers=DA)
    assert r.status_code == 422 and r.json()["detail"] == "cannot_remove_own_admin_role"


# --------------------------------------------------------------------------- property check of the grants


def test_owner_role_never_holds_the_two_maintain_permissions(world: Session) -> None:
    rng = random.Random(20261125)
    apps = ["datafabric2", "gold-bar", "research-flow"]
    for i in range(40):
        oid = f"prop-{i}"
        world.add(Person(entra_oid=oid, display_name=oid, source="test"))
        world.flush()
        if rng.random() < 0.5:
            rule = rng.choice(["all", "selected"])
            ids = rng.sample(apps, rng.randint(1, 3)) if rule == "selected" else []
            world.add(
                UserRole(person_oid=oid, role="admin", scope_rule=rule, application_ids=ids, granted_by="t")
            )
        for app_id in rng.sample(apps, rng.randint(0, 2)):
            world.add(ApplicationOwner(application_id=app_id, person_oid=oid, added_by="t"))
        for role in ("admin", "application_owner"):
            for perm in rng.sample(list(ALL_PERMISSIONS), 3):
                world.add(
                    PersonPermissionOverride(
                        person_oid=oid, role=role, permission=perm, granted=rng.random() < 0.6, updated_by="t"
                    )
                )
        world.flush()
        grants, owned, _ = build_grants(world, oid)
        for g in grants:
            assert "manage_access" not in g.permissions
            if g.role == Role.APPLICATION_OWNER:
                assert not OWNER_LOCKED_PERMISSIONS & g.permissions and g.application_ids == owned
            if g.role == Role.ADMIN and g.scope_rule == "selected":
                assert not g.scope_all and g.application_ids
    world.rollback()


def test_role_permission_rows_override_the_defaults(world: Session) -> None:
    world.add(RolePermissionSet(role="admin", permissions=["view_overview"], updated_by="t"))
    world.commit()
    p = principal(world, "admin")
    assert p.can("view_overview", "gold-bar") and not p.can("view_findings", "gold-bar")


# -------------------------------------------------------------------------- package (Spec 0014 / ADR 0035 D5)


def test_remediation_package_is_one_per_application(
    client: TestClient, data: dict[str, int], world: Session
) -> None:
    url = "/api/applications/datafabric2/remediation-package"
    assert client.post(url, json={}, headers=as_user("admin-selected")).status_code == 404
    gold = client.post(
        "/api/applications/gold-bar/remediation-package", json={}, headers=as_user("df2-owner")
    )
    assert gold.status_code == 404
    picked = client.post(url, json={"finding_ids": [data["df2"]]}, headers=as_user("df2-owner"))
    assert picked.status_code == 422 and picked.json()["detail"] == "finding_ids_not_supported"
    r = client.post(url, json={}, headers={**as_user("df2-owner"), "Accept-Language": "en"})
    assert r.status_code == 201, r.text
    pkg = r.json()
    assert set(pkg["findings"]) == {f"F-{data['df2']:06d}", f"F-{data['df2b']:06d}"}
    dl = client.get(pkg["download_url"], headers=as_user("df2-owner"))
    assert dl.status_code == 200 and dl.headers["X-Content-SHA256"] == pkg["sha256"]
    archive = zipfile.ZipFile(io.BytesIO(dl.content))
    expected = {
        "README.md",
        "findings.json",
        "findings.csv",
        "remediation-guide.md",
        "AI_PROMPT.md",
        "manifest.json",
    }
    assert expected <= set(archive.namelist())
    rows = json.loads(archive.read("findings.json"))
    assert {r["priority"] for r in rows} <= {"P0", "P1", "P2", "P3"}
    assert {"package.generated", "package.downloaded"} <= {
        e.action for e in world.scalars(select(AuditEvent))
    }


def test_package_without_to_do_is_refused(
    client: TestClient, importer: Importer, data: dict[str, int]
) -> None:
    importer.run("gold-bar", "ci", {"semgrep.sarif": semgrep()}, T0 + timedelta(days=1))
    r = client.post("/api/applications/gold-bar/remediation-package", json={}, headers=DA)
    assert r.status_code == 422 and r.json()["detail"] == "package_empty"
