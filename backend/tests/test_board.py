"""Spec 0014: Findings groups with To do | Done columns, card sort and lane paging, Priority per Application ×
severity, the Overview Application list (columns and importance order) and Application Detail."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.findings.sla import hk_today
from sscc.models import Application, AuditEvent, Finding
from sscc.timeutil import utcnow
from tests.conftest import Importer, as_user, semgrep
from tests.test_pages import walk_keys

DA = as_user("dashboard-admin")
RULES = [
    "python.lang.security.audit.formatted-sql-query.formatted-sql-query",
    "python.lang.security.deserialization.pickle.avoid-pickle",
    "python.lang.security.audit.subprocess-shell-true.subprocess-shell-true",
    "python.flask.security.audit.debug-enabled.debug-enabled",
]


@pytest.fixture
def many(importer: Importer, world: Session) -> None:
    """Datafabric2 with 8 To do and 2 Done in this period; Gold Bar with 1 To do."""
    t0 = utcnow() - timedelta(days=6)
    first = [(RULES[i % 4], f"src/m{i}.py", 10 + i, f"k{i}") for i in range(10)]
    importer.run("datafabric2", "ci", {"semgrep.sarif": semgrep(*first)}, t0)
    importer.run("datafabric2", "ci", {"semgrep.sarif": semgrep(*first[:8])}, t0 + timedelta(days=1))
    importer.run("gold-bar", "ci", {"semgrep.sarif": semgrep((RULES[0], "src/g.py", 9, "g1"))}, t0)


def group(body: dict[str, Any], app_id: str) -> dict[str, Any]:
    found: dict[str, Any] = next(g for g in body["groups"] if g["application"]["id"] == app_id)
    return found


def test_columns_show_five_cards_and_totals(client: TestClient, many: None) -> None:
    body = client.get("/api/findings/groups", headers=DA).json()
    assert body["lanes"] == ["todo", "done"]
    df2 = group(body, "datafabric2")
    assert df2["todo"]["total"] == 8 and len(df2["todo"]["items"]) == 5
    assert df2["done"]["total"] == 2 and len(df2["done"]["items"]) == 2
    assert df2["package_count"] == 8 and df2["permissions"]["package"] is True
    rest = client.get("/api/findings/groups/datafabric2/lane/todo", headers=DA).json()
    assert rest["total"] == 8 and len(rest["items"]) == 3
    seen = {c["id"] for c in df2["todo"]["items"]} | {c["id"] for c in rest["items"]}
    assert len(seen) == 8
    assert client.get("/api/findings/groups/datafabric2/lane/other", headers=DA).status_code == 404
    hidden = client.get("/api/findings/groups/datafabric2/lane/todo", headers=as_user("admin-selected"))
    assert hidden.status_code == 404


def test_state_and_quick_views_pick_the_columns(client: TestClient, many: None) -> None:
    todo = client.get("/api/findings/groups?state=to_do", headers=DA).json()
    assert todo["lanes"] == ["todo"] and group(todo, "datafabric2")["done"]["total"] == 0
    done = client.get("/api/findings/groups?state=done", headers=DA).json()
    assert done["lanes"] == ["done"] and group(done, "datafabric2")["todo"]["total"] == 0
    overdue = client.get("/api/findings/groups?preset=overdue", headers=DA).json()
    assert overdue["lanes"] == ["todo"]
    recent = client.get("/api/findings/groups?preset=done", headers=DA).json()
    assert recent["lanes"] == ["done"] and group(recent, "datafabric2")["done"]["total"] == 2
    both = client.get("/api/findings/groups?preset=ch", headers=DA).json()
    assert both["lanes"] == ["todo", "done"]


def test_multi_application_filter(client: TestClient, many: None) -> None:
    body = client.get(
        "/api/findings/groups?application_id=datafabric2&application_id=gold-bar&state=all", headers=DA
    ).json()
    assert {g["application"]["id"] for g in body["groups"]} == {"datafabric2", "gold-bar"}
    one = client.get("/api/findings/groups?application_id=gold-bar", headers=DA).json()
    assert [g["application"]["id"] for g in one["groups"]] == ["gold-bar"]


def test_package_count_ignores_the_page_filters(client: TestClient, many: None) -> None:
    body = client.get("/api/findings/groups?severity=critical", headers=DA).json()
    for g in body["groups"] + body["rest"]:
        if g["application"]["id"] == "datafabric2":
            assert g["package_count"] == 8
    owner = client.get("/api/findings/groups", headers=as_user("gold-owner")).json()
    assert group(owner, "gold-bar")["permissions"] == {
        "package": True,
        "owners": False,
        "upload": True,
        "sla": False,
        "priority": False,
    }


def test_card_sort_by_due_date_and_by_priority(client: TestClient, many: None, world: Session) -> None:
    body = client.get("/api/findings/groups?card_sort=due", headers=DA).json()
    items = group(body, "datafabric2")["todo"]["items"]
    dues = [c["due_date"] for c in items]
    assert dues == sorted(dues)
    assert client.get("/api/findings/groups?card_sort=bogus", headers=DA).status_code == 422
    app = world.get(Application, "datafabric2")
    assert app is not None
    app.priority_policy = {"critical": "P3", "high": "P3", "medium": "P0", "low": "P3"}
    world.commit()
    body = client.get("/api/findings/groups?card_sort=priority", headers=DA).json()
    items = group(body, "datafabric2")["todo"]["items"]
    order = [c["business_priority"] for c in items]
    assert order == sorted(order) and order[0] == "P0"


def put_priority(client: TestClient, world: Session, user: str, apps: list[str], high: str = "P0") -> Any:
    world.expire_all()
    body = {
        "applications": [{"id": a, "row_version": world.get(Application, a).row_version} for a in apps],  # type: ignore[union-attr]
        "priorities": {"critical": "P0", "high": high, "medium": "P2", "low": "P3"},
    }
    return client.put("/api/applications/priority-policy", json=body, headers=as_user(user))


def test_priority_setting_relabels_without_moving_dates(
    client: TestClient, many: None, world: Session
) -> None:
    before = {f.id: (f.due_date, f.state) for f in world.scalars(select(Finding))}
    kpis = client.get("/api/overview", headers=DA).json()["kpis"]
    r = put_priority(client, world, "admin", ["datafabric2", "gold-bar"])
    assert r.status_code == 200 and len(r.json()["audit_events"]) == 2
    world.expire_all()
    assert {f.id: (f.due_date, f.state) for f in world.scalars(select(Finding))} == before
    assert client.get("/api/overview", headers=DA).json()["kpis"] == kpis
    body = client.get("/api/findings/groups?card_sort=priority", headers=DA).json()
    gold = group(body, "gold-bar")["todo"]["items"][0]
    assert gold["severity"] == "high" and gold["business_priority"] == "P0"
    events = world.scalars(
        select(AuditEvent).where(AuditEvent.action == "application.priority_policy_changed")
    ).all()
    assert {e.application_id for e in events} == {"datafabric2", "gold-bar"} and len(
        {e.request_id for e in events}
    ) == 1
    assert events[0].category == "work" and events[0].details["before"]["high"] == "P1"
    detail = client.get(f"/api/findings/{gold['id']}", headers=DA).json()
    assert detail["business_priority"] == "P0" and "work" not in detail


def test_priority_setting_rules(client: TestClient, many: None, world: Session) -> None:
    assert put_priority(client, world, "df2-owner", ["datafabric2"]).status_code == 403
    assert put_priority(client, world, "admin-selected", ["datafabric2"]).status_code == 404
    assert put_priority(client, world, "admin", ["datafabric2"], high="P4").status_code == 422
    world.expire_all()
    stale = {
        "applications": [
            {"id": "datafabric2", "row_version": world.get(Application, "datafabric2").row_version},  # type: ignore[union-attr]
            {"id": "gold-bar", "row_version": 0},
        ],
        "priorities": {"critical": "P0", "high": "P0", "medium": "P2", "low": "P3"},
    }
    assert (
        client.put("/api/applications/priority-policy", json=stale, headers=as_user("admin")).status_code
        == 409
    )
    world.expire_all()
    assert world.get(Application, "datafabric2").priority_policy is None  # type: ignore[union-attr]
    empty = {"applications": [], "priorities": stale["priorities"]}
    assert (
        client.put("/api/applications/priority-policy", json=empty, headers=as_user("admin")).status_code
        == 422
    )


def test_overview_list_columns_and_importance_order(client: TestClient, many: None, world: Session) -> None:
    body = client.get("/api/overview", headers=DA).json()
    rows = body["applications"]
    assert [r["id"] for r in rows][-1] == "research-flow"  # not onboarded last
    df2 = next(r for r in rows if r["id"] == "datafabric2")
    assert df2["importance"] == "high"
    m = df2["metrics"]
    assert m["to_do"] == 8 and m["done_in_period"] == 2
    assert {"remediation_rate", "remediation_time_per_owner", "critical", "high", "medium"} <= set(m)
    assert m["remediation_time_per_owner"]["owners"] == 1
    for app_id, importance in (("gold-bar", "critical"), ("datafabric2", "medium")):
        app = world.get(Application, app_id)
        assert app is not None
        app.importance = importance
    world.commit()
    ordered = [r["id"] for r in client.get("/api/overview", headers=DA).json()["applications"]]
    assert ordered == ["gold-bar", "datafabric2", "research-flow"]
    by_risk = [r["id"] for r in client.get("/api/overview?app_sort=risk", headers=DA).json()["applications"]]
    assert by_risk == ["datafabric2", "gold-bar", "research-flow"]
    assert client.get("/api/overview?app_sort=nope", headers=DA).status_code == 422
    keys = set(walk_keys(client.get("/api/overview", headers=DA).json()))
    assert not {"board", "sections", "pipelines", "run_health"} & keys


def test_application_detail_shows_the_columns_and_permissions(client: TestClient, many: None) -> None:
    body = client.get("/api/applications/datafabric2", headers=as_user("admin")).json()
    assert body["lanes"]["todo"]["total"] == 8 and len(body["lanes"]["todo"]["items"]) == 8
    assert body["lanes"]["done"]["total"] == 2 and body["package_count"] == 8
    assert body["permissions"] == {
        "configure": True,
        "owners": True,
        "package": True,
        "upload": True,
        "onboard": False,
    }
    assert body["history"][0]["label"].startswith("RUN-") and body["priority_policy"]["high"] == "P1"


def test_due_dates_never_depend_on_priority(client: TestClient, many: None, world: Session) -> None:
    put_priority(client, world, "admin", ["datafabric2"], high="P3")
    world.expire_all()
    f = world.scalars(
        select(Finding).where(Finding.application_id == "datafabric2", Finding.state == "to_do")
    ).first()
    assert f is not None and f.due_date is not None and f.due_date >= hk_today() - timedelta(days=30)
