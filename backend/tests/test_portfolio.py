"""Portfolio metrics, Run health, Findings groups and Owner workloads (spec 0002 acceptance 7-9)."""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc import samples
from sscc.identity.dev import DEV_PERSONAS
from sscc.models import Application, Finding, ScanRun, StatusHistory
from sscc.overview.portfolio import build_portfolio, owner_workloads, progress_30d
from sscc.overview.run_health import run_health
from sscc.seed import WF_CI
from sscc.timeutil import frozen_time
from tests.conftest import Importer, as_user, utc

NOW = utc(2026, 11, 4, 4)
LONG_AGO = utc(2026, 9, 1)
SQL = samples.SEMGREP_RESULTS[0]


def _finding(
    session: Session,
    key: str,
    first_seen: datetime,
    status: str,
    history: list[tuple[datetime, str]] = (),  # type: ignore[assignment]
    *,
    priority: str = "high",
    closed_at: datetime | None = None,
    fix_due_at: datetime | None = None,
    app: str = "datafabric2",
) -> Finding:
    """Test fixture rows: a Finding plus the status history it went through (timestamps controlled)."""
    finding = Finding(
        application_id=app,
        finding_type="sast",
        scanner="semgrep",
        title=key,
        fingerprint=key,
        fingerprint_version="t",
        scanner_severity=priority,
        status=status,
        first_seen_at=first_seen,
        last_seen_at=first_seen,
        closed_at=closed_at,
        fix_due_at=fix_due_at,
    )
    session.add(finding)
    session.flush()
    previous: str | None = None
    for ts, to_status in [(first_seen, "new"), *history]:
        session.add(
            StatusHistory(
                finding_id=finding.id, from_status=previous, to_status=to_status, actor="t", created_at=ts
            )
        )
        previous = to_status
    session.commit()
    return finding


def test_progress_30d_counts_open_at_start_plus_new_and_only_closed_as_done(registry: Session) -> None:
    s = registry
    in_window, before_window = utc(2026, 10, 20), utc(2026, 9, 20)
    _finding(s, "A open at start, closed in window", LONG_AGO, "closed", [(in_window, "closed")])
    _finding(s, "B open at start, still open", LONG_AGO, "triage", [(utc(2026, 9, 2), "triage")])
    _finding(s, "C closed before the window", LONG_AGO, "closed", [(before_window, "closed")])
    _finding(
        s, "D first seen in window, closed", utc(2026, 10, 25), "closed", [(utc(2026, 10, 30), "closed")]
    )
    _finding(
        s,
        "E closed before window, reopened in window",
        LONG_AGO,
        "reopened",
        [(before_window, "closed"), (utc(2026, 10, 25), "reopened")],
    )
    _finding(
        s,
        "F closed then reopened in window",
        LONG_AGO,
        "reopened",
        [(utc(2026, 10, 10), "closed"), (utc(2026, 10, 25), "reopened")],
    )
    _finding(s, "G risk accepted in window", LONG_AGO, "risk_accepted", [(in_window, "risk_accepted")])
    _finding(
        s,
        "H legacy Assigned at start",
        LONG_AGO,
        "in_remediation",
        [(utc(2026, 9, 2), "triage"), (utc(2026, 9, 3), "assigned"), (utc(2026, 10, 10), "in_remediation")],
    )
    progress = progress_30d(s, ["datafabric2", "payments-portal"], NOW)
    # In scope: A, B, D, F, G, H (C and E were closed when the window opened). Done: A, D.
    assert (progress["datafabric2"].completed, progress["datafabric2"].total) == (2, 6)
    assert progress["datafabric2"].out().rate == round(2 / 6, 4)
    assert progress["payments-portal"].out().rate is None  # zero denominator -> null, shown as "—"


def test_portfolio_counts_medium_sla_and_scans(importer: Importer) -> None:
    s = importer.session
    importer.ci(utc(2026, 10, 28), samples.SEMGREP_RESULTS)
    importer.ci(utc(2026, 9, 1), [SQL], run_id=4_001)  # outside the 30-day run window
    _finding(
        s,
        "closed on time",
        LONG_AGO,
        "closed",
        [(utc(2026, 10, 1), "closed")],
        closed_at=utc(2026, 10, 1),
        fix_due_at=utc(2026, 10, 15),
    )
    _finding(
        s,
        "closed late",
        LONG_AGO,
        "closed",
        [(utc(2026, 10, 20), "closed")],
        closed_at=utc(2026, 10, 20),
        fix_due_at=utc(2026, 10, 15),
    )
    apps = list(s.scalars(select(Application).order_by(Application.id)))
    items, metrics = build_portfolio(s, apps, NOW)
    df2 = items[0]
    assert df2.id == "datafabric2"
    open_findings = s.scalars(
        select(Finding).where(Finding.application_id == "datafabric2", Finding.status == "new")
    ).all()
    assert df2.open_medium == sum(f.scanner_severity == "medium" for f in open_findings) > 0
    assert df2.open_critical + df2.open_high + df2.open_medium <= df2.backlog
    assert (df2.sla.met, df2.sla.total, df2.sla.rate) == (1, 2, 0.5)
    assert df2.closed_30d == 1
    assert df2.scans.runs_30d == 1
    assert df2.scans.required_total == 3
    assert df2.scans.healthy_required == 1  # CI fresh; CD and Daily never imported
    assert df2.scans.freshness == "missing"
    assert [o.name for o in df2.owners] == ["Daniel Chan", "Priya Nair"]


def test_run_health_reports_status_not_zero_for_dq_problems(importer: Importer) -> None:
    s = importer.session
    importer.ci(utc(2026, 10, 30), [SQL])
    app = s.get_one(Application, "datafabric2")
    ci = next(i for i in run_health(s, [app], NOW) if i.workflow_name == "CI Security Build Pipeline")
    assert ci.latest is not None and ci.latest.result_status == "counted"
    assert ci.latest.result is not None and ci.latest.result.high + ci.latest.result.critical >= 0
    assert ci.latest.progress.model_dump() == {
        "workflow": "done",
        "artifact": "done",
        "ingest": "done",
        "dq": "done",
    }

    broken = Importer.ci_package([SQL], strip_rule_defaults=True)
    importer.run(WF_CI, {"ci-security-reports-package": broken}, utc(2026, 11, 2))
    importer.run(WF_CI, {"ci-security-reports-package": broken}, utc(2026, 11, 3))
    ci = next(i for i in run_health(s, [app], NOW) if i.workflow_name == "CI Security Build Pipeline")
    assert ci.latest is not None and ci.latest.dq_status == "failed"
    assert ci.latest.result is None and ci.latest.result_status == "not_counted"
    assert ci.latest.progress.dq == "failed"
    assert [r.dq_status for r in ci.recent_problems] == ["failed"]  # the latest itself is not repeated
    never = next(i for i in run_health(s, [app], NOW) if i.workflow_name.startswith("Daily"))
    assert never.latest is None and never.freshness == "missing"


def test_overview_matrix_order_and_run_health(client: TestClient, importer: Importer) -> None:
    importer.ci(utc(2026, 10, 30), samples.SEMGREP_RESULTS)
    with frozen_time(NOW):
        data = client.get("/api/overview", headers=as_user("sec-admin")).json()
    assert set(data) == {"generated_at", "scope_application_ids", "kpis", "applications", "run_health"}
    assert data["kpis"]["open_high"] == data["applications"][0]["open_high"]
    assert {r["workflow_name"] for r in data["run_health"]} == {
        "CI Security Build Pipeline",
        "CD Security Scan Release Pipeline",
        "Daily UAT Security Scan and pentest pipeline",
    }


def test_finding_groups_filter_paginate_and_scope(client: TestClient, importer: Importer) -> None:
    importer.ci(utc(2026, 10, 30), samples.SEMGREP_RESULTS)
    groups = client.get("/api/findings/groups?open_only=true", headers=as_user("sec-admin")).json()
    assert groups["total"] == 1
    assert groups["items"][0]["application"]["id"] == "datafabric2"
    assert groups["items"][0]["matched"] == groups["items"][0]["application"]["backlog"]

    critical = client.get("/api/findings/groups?priority=critical", headers=as_user("sec-admin")).json()
    expected = client.get(
        "/api/findings?priority=critical&application_id=datafabric2", headers=as_user("sec-admin")
    ).json()["total"]
    assert critical["items"][0]["matched"] == expected

    # An explicitly named application is listed even with no match, so a drill-down can expand it.
    both = client.get(
        "/api/findings/groups?application_id=datafabric2,payments-portal&page_size=1&page=2",
        headers=as_user("sec-admin"),
    ).json()
    assert both["total"] == 2 and both["items"][0]["application"]["id"] == "payments-portal"
    assert both["items"][0]["matched"] == 0

    # Out of scope applications never leak, even when asked for by id.
    other = client.get(
        "/api/findings/groups?application_id=datafabric2,payments-portal", headers=as_user("pay-owner")
    ).json()
    assert [g["application"]["id"] for g in other["items"]] == ["payments-portal"]


def test_scan_runs_within_days_and_problem_only(client: TestClient, importer: Importer) -> None:
    importer.ci(utc(2026, 10, 30), [SQL])
    importer.ci(utc(2026, 8, 1), [SQL], run_id=4_002)
    broken = Importer.ci_package([SQL], strip_rule_defaults=True)
    importer.run(WF_CI, {"ci-security-reports-package": broken}, utc(2026, 11, 1))
    with frozen_time(NOW):
        recent = client.get(
            "/api/scan-runs?application_id=datafabric2&within_days=30", headers=as_user("sec-admin")
        ).json()
        problems = client.get(
            "/api/scan-runs?application_id=datafabric2&within_days=30&problem_only=true",
            headers=as_user("sec-admin"),
        ).json()
    assert recent["total"] == 2
    assert problems["total"] == 1 and problems["items"][0]["dq_status"] == "failed"
    assert importer.session.scalar(select(ScanRun).where(ScanRun.github_run_id == 4_002)) is not None


def test_scan_run_groups_and_monitoring_filters(client: TestClient, importer: Importer) -> None:
    success = importer.ci(utc(2026, 10, 30), [SQL])
    broken = Importer.ci_package([SQL], strip_rule_defaults=True)
    failed = importer.run(WF_CI, {"ci-security-reports-package": broken}, utc(2026, 11, 2))
    failed.conclusion = "failure"
    importer.session.commit()

    with frozen_time(NOW):
        groups = client.get(
            "/api/scan-runs/groups?within_days=30", headers=as_user("sec-admin")
        ).json()
        failures = client.get(
            "/api/scan-runs?within_days=30&conclusion=failure&import_state=failed",
            headers=as_user("sec-admin"),
        ).json()
        explicit_zero = client.get(
            "/api/scan-runs/groups?within_days=1&application_id=payments-portal",
            headers=as_user("sec-admin"),
        ).json()

    assert groups["total"] == 1
    assert groups["items"][0]["application"]["id"] == "datafabric2"
    assert groups["items"][0]["matched"] == 2
    assert failures["total"] == 1 and failures["items"][0]["id"] == failed.id
    assert explicit_zero["items"][0]["application"]["id"] == "payments-portal"
    assert explicit_zero["items"][0]["matched"] == 0

    # Custom HKT dates override the relative window and include the end date.
    with frozen_time(NOW):
        dated = client.get(
            "/api/scan-runs?within_days=1&date_from=2026-10-30&date_to=2026-10-30",
            headers=as_user("sec-admin"),
        ).json()
    assert [item["id"] for item in dated["items"]] == [success.id]
    assert (
        client.get(
            "/api/scan-runs?date_from=2026-11-03&date_to=2026-11-02",
            headers=as_user("sec-admin"),
        ).status_code
        == 422
    )

    # Application scoping applies to both the groups and the Run list.
    scoped = client.get(
        "/api/scan-runs/groups?within_days=30&application_id=datafabric2,payments-portal",
        headers=as_user("pay-owner"),
    ).json()
    assert [item["application"]["id"] for item in scoped["items"]] == ["payments-portal"]


def test_owner_workloads_count_a_shared_application_once(client: TestClient, registry: Session) -> None:
    owner, co_owner = DEV_PERSONAS["df2-owner"].oid, DEV_PERSONAS["df2-coowner"].oid
    _finding(registry, "df2 critical", LONG_AGO, "triage", priority="critical")
    _finding(registry, "pay high", LONG_AGO, "triage", priority="high", app="payments-portal")
    pay = next(
        a
        for a in client.get("/api/applications", headers=as_user("sec-admin")).json()
        if a["id"] == "payments-portal"
    )
    resp = client.put(
        "/api/applications/payments-portal/owners",
        json={
            "row_version": pay["row_version"],
            "owner_oids": [co_owner, owner],
        },  # reversed order: same group
        headers=as_user("sec-admin"),
    )
    assert resp.status_code == 200
    rows = client.get("/api/applications/owner-workloads", headers=as_user("sec-admin")).json()
    assert len(rows) == 1
    row = rows[0]
    assert row["key"] == ",".join(sorted([owner, co_owner]))
    assert row["applications"] == 2 and sorted(row["application_ids"]) == ["datafabric2", "payments-portal"]
    assert (row["open_critical"], row["open_high"]) == (1, 1)
    assert [o["name"] for o in row["owners"]] == ["Daniel Chan", "Priya Nair"]

    items, _ = build_portfolio(registry, list(registry.scalars(select(Application))), NOW + timedelta(days=1))
    assert sum(w.applications for w in owner_workloads(items)) == len(items)


def test_remediation_board_groups_finding_statuses_and_orders_risk(
    client: TestClient, registry: Session
) -> None:
    critical = _finding(
        registry,
        "critical todo",
        LONG_AGO,
        "new",
        priority="critical",
        fix_due_at=utc(2026, 11, 10),
    )
    overdue_high = _finding(
        registry,
        "overdue high todo",
        LONG_AGO,
        "triage",
        priority="high",
        fix_due_at=utc(2026, 11, 1),
    )
    working = _finding(
        registry,
        "working",
        LONG_AGO,
        "in_remediation",
        priority="medium",
        fix_due_at=utc(2026, 11, 8),
    )
    ready = _finding(
        registry,
        "ready",
        LONG_AGO,
        "ready_for_retest",
        priority="high",
        fix_due_at=utc(2026, 11, 7),
    )
    closed = _finding(
        registry,
        "closed",
        LONG_AGO,
        "closed",
        priority="critical",
        closed_at=utc(2026, 11, 3),
        fix_due_at=utc(2026, 11, 2),
    )
    accepted = _finding(
        registry,
        "accepted",
        LONG_AGO,
        "risk_accepted",
        priority="low",
        fix_due_at=utc(2026, 12, 1),
    )

    with frozen_time(NOW):
        response = client.get(
            "/api/applications/remediation-board?application_id=datafabric2",
            headers=as_user("sec-admin"),
        )
    assert response.status_code == 200
    page = response.json()
    assert page["total"] == 1
    board = page["items"][0]
    assert board["application"]["next_due_at"] == overdue_high.fix_due_at.isoformat().replace("+00:00", "Z")
    assert board["application"]["remediation"] == {"to_do": 2, "in_progress": 2, "done": 2}
    assert [i["id"] for i in board["to_do"]["items"]] == [critical.id, overdue_high.id]
    assert [i["id"] for i in board["in_progress"]["items"]] == [ready.id, working.id]
    assert [i["id"] for i in board["done"]["items"]] == [closed.id, accepted.id]
    assert (board["to_do"]["total"], board["in_progress"]["total"], board["done"]["total"]) == (
        2,
        2,
        2,
    )

    critical_only = client.get(
        "/api/applications/remediation-board?application_id=datafabric2&priority=critical",
        headers=as_user("sec-admin"),
    ).json()["items"][0]
    assert critical_only["to_do"]["total"] == 1
    assert critical_only["in_progress"]["total"] == 0
    assert critical_only["done"]["total"] == 1

    triage_only = client.get(
        "/api/applications/remediation-board?application_id=datafabric2&status=triage",
        headers=as_user("sec-admin"),
    ).json()["items"][0]
    assert triage_only["to_do"]["total"] == 1
    assert triage_only["in_progress"]["total"] == 0
    assert triage_only["done"]["total"] == 0

    scoped = client.get(
        "/api/applications/remediation-board?application_id=datafabric2,payments-portal",
        headers=as_user("pay-owner"),
    ).json()
    assert [item["application"]["id"] for item in scoped["items"]] == ["payments-portal"]


def test_remediation_lane_load_more_keeps_total_and_stable_order(
    client: TestClient, registry: Session
) -> None:
    findings = [
        _finding(
            registry,
            f"todo {index:02d}",
            LONG_AGO + timedelta(minutes=index),
            "new",
            priority="high",
        )
        for index in range(22)
    ]
    response = client.get(
        "/api/applications/datafabric2/remediation-lanes/to_do?page=2&page_size=20",
        headers=as_user("sec-admin"),
    )
    assert response.status_code == 200
    page = response.json()
    assert page["total"] == 22 and page["page"] == 2
    assert [item["id"] for item in page["items"]] == [findings[20].id, findings[21].id]
    assert (
        client.get(
            "/api/applications/datafabric2/remediation-lanes/unknown",
            headers=as_user("sec-admin"),
        ).status_code
        == 422
    )
