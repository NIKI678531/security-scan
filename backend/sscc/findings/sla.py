"""SLA in Hong Kong working days (PRD §10.3) with the per-Application SLA setting (ADR 0024 D13).

* Company default: Critical 1, High 5, Medium 15, Low 30 Hong Kong working days; Info is backlog only.
* The clock of each Response cycle starts on its first presence (HKT calendar date); an Application SLA
  setting may move the clock start later (``max(first seen date, clock start)``) and change the days.
* Due date = the N-th working day after the clock-start date (weekends, HK general holidays and company
  holidays excluded). Overdue = today (HKT) is after the due date. Due soon = due within 3 working days.
* Severity raised → recomputed (may be overdue at once); lowered → the existing date is never extended.
* An Application SLA change re-dates current To do Findings; Done cycles keep the date they closed with.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.config import get_settings
from sscc.domain import GRADED_SEVERITIES, SEVERITY_RANK, FindingState
from sscc.models import Application, Finding, Holiday
from sscc.timeutil import HKT, utcnow

DEFAULT_SLA_DAYS: dict[str, int] = {"critical": 1, "high": 5, "medium": 15, "low": 30}
MIN_SLA_DAYS = 1
MAX_SLA_DAYS = 365


class BusinessCalendar:
    def __init__(self, holidays: Iterable[date]):
        self.holidays = frozenset(holidays)

    @classmethod
    def load(cls, session: Session) -> BusinessCalendar:
        return cls(session.scalars(select(Holiday.day)).all())

    def is_business_day(self, day: date) -> bool:
        return day.weekday() < 5 and day not in self.holidays

    def add_business_days(self, start: date, days: int) -> date:
        """The ``days``-th HK working day strictly after ``start``."""
        current = start
        remaining = days
        while remaining > 0:
            current += timedelta(days=1)
            if self.is_business_day(current):
                remaining -= 1
        return current

    def working_days_between(self, start: date, end: date) -> int:
        """Working days in (start, end]; negative when end < start."""
        if end == start:
            return 0
        sign = 1
        lo, hi = start, end
        if end < start:
            lo, hi, sign = end, start, -1
        count = 0
        current = lo
        while current < hi:
            current += timedelta(days=1)
            if self.is_business_day(current):
                count += 1
        return count * sign


def hk_date(value: datetime) -> date:
    return value.astimezone(HKT).date()


def hk_today() -> date:
    return hk_date(utcnow())


def policy_days(app: Application) -> dict[str, int]:
    days = dict(DEFAULT_SLA_DAYS)
    if app.sla_days:
        days.update({k: int(v) for k, v in app.sla_days.items() if k in DEFAULT_SLA_DAYS})
    return days


def is_adjusted(app: Application) -> bool:
    return bool(app.sla_clock_start) or (app.sla_days is not None and policy_days(app) != DEFAULT_SLA_DAYS)


def compute_due_date(
    cycle_start: datetime,
    severity: str,
    calendar: BusinessCalendar,
    *,
    days: dict[str, int] | None = None,
    clock_start: date | None = None,
) -> date | None:
    if severity not in GRADED_SEVERITIES:
        return None
    start = hk_date(cycle_start)
    if clock_start is not None and clock_start > start:
        start = clock_start
    n = (days or DEFAULT_SLA_DAYS)[severity]
    return calendar.add_business_days(start, n)


def due_for(finding: Finding, app: Application, calendar: BusinessCalendar) -> date | None:
    return compute_due_date(
        finding.response_started_at,
        finding.severity,
        calendar,
        days=policy_days(app),
        clock_start=app.sla_clock_start,
    )


def apply_severity_change(
    finding: Finding, app: Application, calendar: BusinessCalendar, new_severity: str
) -> None:
    old = finding.severity
    finding.severity = new_severity
    if finding.state != FindingState.TO_DO:
        return
    new_due = due_for(finding, app, calendar)
    if SEVERITY_RANK.get(new_severity, 0) < SEVERITY_RANK.get(old, 0) and finding.due_date is not None:
        finding.due_date = (
            min(d for d in (finding.due_date, new_due) if d is not None) if new_due else finding.due_date
        )
    else:
        finding.due_date = new_due


def sla_state(finding: Finding, today: date, calendar: BusinessCalendar) -> str:
    """``done`` · ``overdue`` · ``due_soon`` · ``on_track`` · ``none`` (Info: no deadline)."""
    if finding.state == FindingState.DONE:
        return "done"
    if finding.due_date is None:
        return "none"
    if today > finding.due_date:
        return "overdue"
    if calendar.working_days_between(today, finding.due_date) <= get_settings().sla_due_soon_days:
        return "due_soon"
    return "on_track"


def overdue_days(finding: Finding, today: date) -> int:
    return (today - finding.due_date).days if finding.due_date and today > finding.due_date else 0
