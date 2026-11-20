"""Page API contracts (Spec 0010 / 0011): Overview without Run health, risk series, Findings groups and
summary, Applications dashboard totals, Reports, exports and the Audit view."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.analytics.filters import PageFilter
from sscc.findings.sla import hk_today
from sscc.models import AuditEvent, Finding
from sscc.timeutil import utcnow
from tests.conftest import RULE_PICKLE, RULE_SQL, Importer, as_user, semgrep


@pytest.fixture
def seeded(importer: Importer, world: Session) -> None:
    now = utcnow()
    t0 = now - timedelta(days=12)
    importer.run(
        "datafabric2",
        "ci",
        {"semgrep.sarif": semgrep((RULE_SQL, "src/a.py", 3, "q1"), (RULE_PICKLE, "src/b.py", 4, "p1"))},
        t0,
    )
    importer.run(
        "gold-bar", "ci", {"semgrep.sarif": semgrep((RULE_SQL, "src/g.py", 9, "g1"))}, t0 + timedelta(hours=1)
    )
    importer.run(
        "datafabric2",
        "ci",
        {"semgrep.sarif": semgrep((RULE_SQL, "src/a.py", 3, "q1"))},
        t0 + timedelta(days=4),
    )
    importer.run(
        "datafabric2",
        "uat",
        {"zap.json": {"@programName": "ZAP", "@version": "2.15", "site": []}},
        now - timedelta(hours=2),
    )


def walk_keys(value: object) -> set[str]:
    keys: set[str] = set()
    if isinstance(value, dict):
        for k, v in value.items():
            keys.add(str(k))
            keys |= walk_keys(v)
    elif isinstance(value, list):
        for item in value:
            keys |= walk_keys(item)
    return keys


def test_overview_has_no_run_health_or_pipeline_status(client: TestClient, seeded: None) -> None:
    body = client.get("/api/overview", headers=as_user("sec-admin")).json()
    keys = walk_keys(body)
    assert not {"run_health", "pipelines", "workflow_health", "run_progress"} & keys
    assert set(body) >= {"kpis", "applications", "ai_summary", "hotspots", "run_anomalies", "data_updated_at"}
    kpis = body["kpis"]
    assert kpis["to_do"] == 2 and kpis["done_in_period"] == 1
    assert kpis["remediation_rate"]["denominator"] == 3
    assert kpis["previous"]["to_do"] is not None
    pending = next(a for a in body["applications"] if a["id"] == "research-flow")
    assert pending["onboarding_status"] == "not_onboarded" and pending["metrics"] is None


def test_custom_period_must_not_start_in_the_future(client: TestClient, seeded: None) -> None:
    h = as_user("it-head")
    soon = hk_today() + timedelta(days=10)
    future = client.get(f"/api/overview?period=custom&from={soon}&to={soon + timedelta(days=5)}", headers=h)
    assert future.status_code == 422
    reversed_range = client.get(
        f"/api/overview?period=custom&from={hk_today()}&to={hk_today() - timedelta(days=3)}", headers=h
    )
    assert reversed_range.status_code == 422
    assert PageFilter("custom", soon, soon).range().days >= 1


def test_overview_numbers_follow_the_page_filter(client: TestClient, seeded: None) -> None:
    body = client.get("/api/overview?application_id=gold-bar", headers=as_user("sec-admin")).json()
    assert body["kpis"]["to_do"] == 1
    assert [a["id"] for a in body["applications"]] == ["gold-bar"]
    none = client.get("/api/overview?application_id=research-flow", headers=as_user("sec-admin")).json()
    assert none["kpis"] is None  # not onboarded: every number is —, never 0


def test_ai_summary_sentences_cite_records_and_follow_language(client: TestClient, seeded: None) -> None:
    zh = client.get("/api/overview", headers=as_user("sec-admin")).json()["ai_summary"]
    en = client.get("/api/overview", headers={**as_user("sec-admin"), "Accept-Language": "en"}).json()[
        "ai_summary"
    ]
    zh_text = "".join(str(s.get("v", s.get("label", ""))) for s in zh["lead"]["segments"])
    en_text = "".join(str(s.get("v", s.get("label", ""))) for s in en["lead"]["segments"])
    assert "个待整改问题" in zh_text and "open Findings" in en_text
    assert {i["key"] for i in zh["items"]} >= {"change", "next", "blind"}
    blind = next(i for i in zh["items"] if i["key"] == "blind")
    assert any(s.get("v") == "ResearchFlow" for s in blind["segments"])  # not onboarded is a blind spot
    cited = [c for item in zh["items"] for c in item["citations"]]
    assert all(c["type"] in ("finding", "run", "app") and c["label"] for c in cited)


def test_risk_series_omits_not_onboarded_and_keeps_slots(client: TestClient, seeded: None) -> None:
    body = client.get("/api/overview/risk-series?range=4w&metric=to_do", headers=as_user("sec-admin")).json()
    ids = [s["application_id"] for s in body["series"]]
    assert "research-flow" not in ids and set(ids) == {"datafabric2", "gold-bar"}
    filtered = client.get(
        "/api/overview/risk-series?range=4w&application_id=gold-bar", headers=as_user("sec-admin")
    ).json()
    slot = {s["application_id"]: s["series_slot"] for s in body["series"]}
    assert filtered["series"][0]["series_slot"] == slot["gold-bar"]  # colour does not move when filtering
    latest = body["series"][ids.index("datafabric2")]["values"][-1]
    assert latest["high"] == 1


def test_findings_groups_and_not_onboarded_last(client: TestClient, seeded: None) -> None:
    body = client.get("/api/findings/groups?state=to_do", headers=as_user("sec-admin")).json()
    assert [g["application"]["id"] for g in body["groups"]][0] in ("datafabric2", "gold-bar")
    assert [p["id"] for p in body["not_onboarded"]] == ["research-flow"]
    df2 = next(g for g in body["groups"] if g["application"]["id"] == "datafabric2")
    assert df2["application"]["counts"]["to_do"] == 1 and df2["matched"] == 1
    item = df2["items"][0]
    assert item["name"] == "SQL 语句拼接（注入风险）" and item["title"]  # KB short name, scanner text kept
    done = client.get("/api/findings/groups?state=done", headers=as_user("sec-admin")).json()
    assert sum(g["matched"] for g in done["groups"]) == 1


def test_findings_summary_concentrated_and_blind_spots(client: TestClient, seeded: None) -> None:
    body = client.get("/api/findings/summary", headers=as_user("sec-admin")).json()
    cards = body["concentrated"]["cards"]
    assert cards and cards[0]["applications"] == 2 and cards[0]["fix"]
    assert [a["id"] for a in body["blind_spots"]["not_onboarded"]] == ["research-flow"]


def test_finding_detail_explains_in_plain_language(client: TestClient, seeded: None, world: Session) -> None:
    fid = world.scalars(select(Finding.id).where(Finding.location == "src/a.py:3")).one()
    body = client.get(f"/api/findings/{fid}", headers=as_user("sec-admin")).json()
    assert body["explanation"]["source"] == "kb" and body["explanation"]["fix"]
    assert "自动" in body["explanation"]["acceptance"]
    assert [e["kind"] for e in body["lifecycle"]] == ["appeared"]
    assert body["bindings"][0]["presence"] == "present"


def test_remediation_dashboard_sums_the_applied_applications(client: TestClient, seeded: None) -> None:
    both = client.get(
        "/api/applications/remediation-dashboard?application_id=datafabric2&application_id=gold-bar",
        headers=as_user("dashboard-admin"),
    ).json()
    one = client.get(
        "/api/applications/remediation-dashboard?application_id=gold-bar", headers=as_user("dashboard-admin")
    ).json()
    assert both["kpis"]["to_do"] == 2 and one["kpis"]["to_do"] == 1
    assert both["kpis"]["due_soon"] is not None
    assert [s["application"]["id"] for s in both["sections"]] == ["datafabric2", "gold-bar"] or both[
        "sections"
    ][0]["onboarded"]
    everything = client.get(
        "/api/applications/remediation-dashboard", headers=as_user("dashboard-admin")
    ).json()
    assert everything["sections"][-1]["application"]["id"] == "research-flow"
    board = client.get("/api/applications/datafabric2/remediation-board", headers=as_user("df2-owner")).json()
    assert len(board["to_do"]) == 1 and len(board["done"]) == 1
    assert board["to_do"][0]["explanation"]["fix"] and board["ai"]["lead"]["segments"]


def test_scan_run_groups_show_pipelines_and_anomalies(client: TestClient, seeded: None) -> None:
    rows = client.get("/api/scan-runs/groups", headers=as_user("sec-admin")).json()["rows"]
    df2 = next(r for r in rows if r["application"]["id"] == "datafabric2")
    assert df2["pipelines"]["ci"]["status"] == "stale"  # last CI run 8 days ago, cadence 24 h
    assert df2["pipelines"]["uat"]["status"] == "ok" and df2["pipelines"]["uat"]["stages"] == ["ok"] * 4
    assert {"pipeline": "ci", "kind": "stale"} in df2["anomalies"]
    pending = next(r for r in rows if r["application"]["id"] == "research-flow")
    assert pending["pipelines"] is None


def test_only_the_latest_run_of_a_pipeline_can_be_stale(client: TestClient, seeded: None) -> None:
    h = as_user("sec-admin")
    history = client.get("/api/scan-runs?application_id=datafabric2&pipeline=ci", headers=h).json()["items"]
    latest, older = history[0], history[1]
    assert [r["status"] for r in history] == ["ok", "ok"]
    assert client.get(f"/api/scan-runs/{latest['id']}", headers=h).json()["status"] == "stale"
    assert client.get(f"/api/scan-runs/{older['id']}", headers=h).json()["status"] == "ok"


def test_report_view_export_and_audit(client: TestClient, seeded: None, world: Session) -> None:
    h = as_user("it-head")
    rep = client.get("/api/reports", headers=h).json()
    assert rep["current"]["to_do"] == 2 and rep["previous"] is not None
    csv_file = client.get("/api/reports/export?format=csv", headers=h)
    assert csv_file.status_code == 200 and "to_do" in csv_file.text
    pdf = client.get("/api/reports/export?format=pdf", headers={**h, "Accept-Language": "zh-CN"})
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    exported = world.scalars(select(AuditEvent).where(AuditEvent.action == "export.report")).all()
    assert len(exported) == 2 and exported[0].category == "export"
    audit = client.get("/api/audit-events?days=7", headers=h).json()
    assert {i["category"] for i in audit["items"]} <= {
        "access",
        "work",
        "package",
        "export",
        "notify",
        "replay",
    }
    assert audit["by_category"]["export"] == 2 and len(audit["by_day"]) == 7


def test_csv_export_neutralises_formulas(client: TestClient, importer: Importer, world: Session) -> None:
    importer.run(
        "datafabric2",
        "ci",
        {"semgrep.sarif": semgrep((RULE_SQL, "=cmd.py", 3, "x"))},
        datetime.now(UTC) - timedelta(days=1),
    )
    body = client.get("/api/findings/export?state=all", headers=as_user("sec-admin")).text
    assert "=cmd.py" not in body.replace("'=cmd.py", "")
