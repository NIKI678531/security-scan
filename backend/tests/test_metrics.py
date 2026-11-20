"""Spec 0010 / 0011 KPI arithmetic: 整改率 and 人均整改耗时 (strictly per Owner), period boundaries."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sscc.analytics.dataset import CycleFact, Fact
from sscc.analytics.filters import DateRange
from sscc.analytics.metrics import compute
from sscc.findings.sla import BusinessCalendar
from sscc.models import Finding

CAL = BusinessCalendar([])
TODAY = date(2026, 11, 20)
NOV = DateRange(date(2026, 11, 1), date(2026, 11, 20))


def at(day: int, month: int = 11) -> datetime:
    return datetime(2026, month, day, 4, 0, tzinfo=UTC)  # 12:00 HKT


def fact(
    fid: int,
    cycles: list[tuple[datetime, datetime | None]],
    owners: list[str],
    severity: str = "high",
    due: date | None = None,
    app: str = "a",
) -> Fact:
    last_done = cycles[-1][1]
    f = Finding(
        id=fid,
        application_id=app,
        severity=severity,
        state="done" if last_done else "to_do",
        due_date=due,
        first_seen_at=cycles[0][0],
        response_started_at=cycles[-1][0],
        done_at=last_done,
        finding_type="sast",
        rule_id="r",
        title="t",
    )
    return Fact(
        f, [CycleFact(i + 1, s, d, due, owners if d else []) for i, (s, d) in enumerate(cycles)], "code"
    )


def test_remediation_time_per_owner_matches_the_worked_example() -> None:
    # Owner A finished two Findings (5 d and 9 d) = 14 d; Owner B one (6 d) = 6 d → (14 + 6) / 2 = 10.0 d
    facts = [
        fact(1, [(at(1), at(6))], ["A"]),
        fact(2, [(at(2), at(11))], ["A"]),
        fact(3, [(at(3), at(9))], ["B"], app="b"),
    ]
    k = compute(facts, NOV, CAL, today=TODAY)
    assert k.done == 3
    assert k.owner_days == {"A": 14.0, "B": 6.0}
    assert k.per_owner_days == 10.0
    assert k.owners == 2


def test_two_owner_finding_counts_for_both_owners() -> None:
    facts = [fact(1, [(at(1), at(6))], ["A", "B"]), fact(2, [(at(1), at(3))], ["B"], app="other")]
    k = compute(facts, NOV, CAL, today=TODAY)
    assert k.owner_days == {"A": 5.0, "B": 7.0}
    assert k.per_owner_days == 6.0
    assert k.done == 2  # combined counts never double-count


def test_no_done_means_no_remediation_time() -> None:
    k = compute([fact(1, [(at(1), None)], ["A"])], NOV, CAL, today=TODAY)
    assert k.per_owner_days is None and k.owners == 0


def test_remediation_rate_formula_and_zero_denominator() -> None:
    facts = [
        fact(1, [(at(20, 10), None)], ["A"]),  # opening To do
        fact(2, [(at(3), at(10))], ["A"]),  # new and done in period
        fact(3, [(at(1, 9), at(5, 10)), (at(4), None)], ["A"]),  # reappeared in period
    ]
    k = compute(facts, NOV, CAL, today=TODAY)
    assert (k.opening, k.new, k.reappeared, k.done) == (1, 1, 1, 1)
    assert k.denominator == 3 and abs((k.rate or 0) - 1 / 3) < 1e-9
    assert compute([], NOV, CAL, today=TODAY).rate is None


def test_overdue_and_due_soon_use_due_dates() -> None:
    facts = [
        fact(1, [(at(1), None)], ["A"], severity="critical", due=TODAY - timedelta(days=1)),
        fact(2, [(at(1), None)], ["A"], severity="medium", due=TODAY + timedelta(days=1)),
        fact(3, [(at(1), None)], ["A"], severity="low", due=TODAY + timedelta(days=30)),
    ]
    k = compute(facts, NOV, CAL, today=TODAY)
    assert (k.to_do, k.overdue, k.due_soon) == (3, 1, 1)
    assert k.overdue_by_severity["critical"] == 1
    assert k.by_severity == {"critical": 1, "high": 0, "medium": 1, "low": 1}


def test_previous_period_has_no_due_soon_and_reads_history() -> None:
    facts = [fact(1, [(at(20, 10), at(5))], ["A"])]
    previous = compute(facts, NOV.previous(), CAL, today=TODAY)
    assert previous.due_soon is None
    assert previous.to_do == 1  # it was open at the end of the previous period
