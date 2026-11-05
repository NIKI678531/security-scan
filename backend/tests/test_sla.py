"""SLA policy and Hong Kong business-day calendar (plan 10)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from sscc.findings.holidays import HK_GENERAL_HOLIDAYS
from sscc.findings.sla import BusinessCalendar, apply_deadlines, compute_deadlines, sla_state
from sscc.models import Finding
from sscc.timeutil import HKT

CAL = BusinessCalendar(HK_GENERAL_HOLIDAYS)


def finding(**kw: object) -> Finding:
    base = dict(
        finding_type="sast",
        scanner_severity="high",
        business_priority=None,
        status="new",
        first_seen_at=datetime(2026, 9, 24, 3, tzinfo=UTC),
        triaged_at=None,
        confirmed_at=None,
    )
    base.update(kw)
    return Finding(**base)


def test_business_days_skip_weekend_and_hk_holidays() -> None:
    # Thu 24 Sep 2026 HKT; Fri 25 business day; Sat 26 holiday+weekend; Thu 1 Oct National Day.
    start = datetime(2026, 9, 24, 11, tzinfo=HKT)
    assert CAL.add_business_days(start, 1).date() == date(2026, 9, 25)
    assert CAL.add_business_days(start, 3).date() == date(2026, 9, 29)
    assert CAL.add_business_days(start, 5).date() == date(2026, 10, 2)  # skips 1 Oct
    assert CAL.add_business_days(start, 1).hour == 23


def test_critical_ack_and_fix_are_one_business_day() -> None:
    f = finding(scanner_severity="critical", first_seen_at=datetime(2026, 10, 30, 2, tzinfo=UTC))  # Fri HKT
    ack, fix = compute_deadlines(f, CAL)
    assert ack is not None and ack.astimezone(HKT).date() == date(2026, 11, 2)  # next Monday
    assert fix is not None and fix.astimezone(HKT).date() == date(2026, 11, 2)
    assert fix.astimezone(HKT).time().isoformat() == "23:59:59"


@pytest.mark.parametrize(
    ("priority", "business_days", "expected"),
    [
        ("high", 5, date(2026, 10, 2)),
        ("medium", 15, date(2026, 10, 16)),
        ("low", 30, date(2026, 11, 9)),  # also skips Chung Yeung on 19 Oct
    ],
)
def test_fix_deadlines_use_hk_business_days(priority: str, business_days: int, expected: date) -> None:
    # Thu 24 Sep; calculations skip weekends, Mid-Autumn 26 Sep and National Day 1 Oct.
    f = finding(scanner_severity=priority, first_seen_at=datetime(2026, 9, 24, 3, tzinfo=UTC))
    _, fix = compute_deadlines(f, CAL)
    assert fix is not None and fix.astimezone(HKT).date() == expected
    assert CAL.add_business_days(f.first_seen_at, business_days).date() == expected


def test_info_has_no_mandatory_deadlines() -> None:
    assert compute_deadlines(finding(scanner_severity="info"), CAL) == (None, None)


def test_priority_decrease_never_extends_deadline() -> None:
    f = finding(scanner_severity="high")
    apply_deadlines(f, CAL, previous_priority=None)
    original = f.fix_due_at
    f.business_priority = "low"
    apply_deadlines(f, CAL, previous_priority="high")
    assert f.fix_due_at == original


def test_priority_increase_tightens_deadline() -> None:
    f = finding(scanner_severity="medium")
    apply_deadlines(f, CAL, previous_priority=None)
    assert f.fix_due_at == CAL.add_business_days(f.first_seen_at, 15)
    f.business_priority = "critical"
    apply_deadlines(f, CAL, previous_priority="medium")
    assert f.fix_due_at == CAL.add_business_days(f.first_seen_at, 1)


def test_ai_review_fix_clock_starts_at_security_confirmation() -> None:
    f = finding(finding_type="ai_review", scanner_severity="high")
    ack, fix = compute_deadlines(f, CAL)
    assert ack is not None and fix is None
    f.confirmed_at = f.first_seen_at + timedelta(days=4)
    _, fix = compute_deadlines(f, CAL)
    assert fix == CAL.add_business_days(f.confirmed_at, 5)


def test_sla_states() -> None:
    f = finding(status="in_remediation", triaged_at=datetime(2026, 9, 24, 4, tzinfo=UTC))
    apply_deadlines(f, CAL, previous_priority=None)
    assert f.fix_due_at is not None
    assert sla_state(f, f.fix_due_at - timedelta(days=10))[0] == "on_track"
    assert sla_state(f, f.fix_due_at - timedelta(days=1))[0] == "due_soon"
    state, days = sla_state(f, f.fix_due_at + timedelta(days=3, hours=1))
    assert (state, days) == ("overdue", 3)
    f.status = "risk_accepted"
    assert sla_state(f, f.fix_due_at + timedelta(days=3))[0] == "paused"


def test_unacknowledged_finding_is_overdue_after_ack_deadline() -> None:
    f = finding(scanner_severity="critical", status="new")
    apply_deadlines(f, CAL, previous_priority=None)
    assert f.ack_due_at is not None
    assert sla_state(f, f.ack_due_at + timedelta(hours=1))[0] == "overdue"
