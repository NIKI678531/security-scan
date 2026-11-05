"""SLA policy (plan section 10).

* Acknowledgement deadline: N Hong Kong business days, ending 23:59:59 HKT on the Nth business day after
  the clock start (weekends, HK general holidays and admin-maintained company holidays excluded).
* Remediation deadline: N Hong Kong business days, ending 23:59:59 HKT.
* Clock starts: acknowledgement from first discovery for every type; remediation from first discovery,
  except AI Review findings, whose remediation clock starts when Security/IT confirms them.
* Priority raised -> deadlines recomputed with the stricter policy (may become overdue immediately).
  Priority lowered -> existing deadlines are never extended.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.domain import OPEN_STATUSES, SEVERITY_RANK, FindingStatus, FindingType, Severity
from sscc.models import Finding, Holiday
from sscc.timeutil import HKT


@dataclass(frozen=True)
class SlaPolicy:
    ack_business_days: int | None
    fix_business_days: int | None


SLA_POLICIES: dict[str, SlaPolicy] = {
    Severity.CRITICAL: SlaPolicy(1, 1),
    Severity.HIGH: SlaPolicy(3, 5),
    Severity.MEDIUM: SlaPolicy(7, 15),
    Severity.LOW: SlaPolicy(14, 30),
    Severity.INFO: SlaPolicy(None, None),  # managed as backlog
}


class BusinessCalendar:
    def __init__(self, holidays: Iterable[date]):
        self.holidays = frozenset(holidays)

    @classmethod
    def load(cls, session: Session) -> BusinessCalendar:
        return cls(session.scalars(select(Holiday.day)).all())

    def is_business_day(self, day: date) -> bool:
        return day.weekday() < 5 and day not in self.holidays

    def add_business_days(self, start: datetime, days: int) -> datetime:
        """End of the ``days``-th HK business day strictly after the start's HKT date."""
        current = start.astimezone(HKT).date()
        remaining = days
        while remaining > 0:
            current += timedelta(days=1)
            if self.is_business_day(current):
                remaining -= 1
        return datetime.combine(current, time(23, 59, 59), tzinfo=HKT)


def effective_priority(finding: Finding) -> str:
    return finding.business_priority or finding.scanner_severity


def fix_clock_start(finding: Finding) -> datetime | None:
    if finding.fix_clock_started_at is not None:
        return finding.fix_clock_started_at
    if finding.finding_type == FindingType.AI_REVIEW:
        return finding.confirmed_at
    return finding.first_seen_at


def compute_deadlines(
    finding: Finding, calendar: BusinessCalendar, clock_start: datetime | None = None
) -> tuple[datetime | None, datetime | None]:
    """``clock_start`` overrides discovery time (used when a closed finding is reopened)."""
    policy = SLA_POLICIES[effective_priority(finding)]
    ack_start = clock_start or finding.first_seen_at
    ack_due = (
        calendar.add_business_days(ack_start, policy.ack_business_days)
        if policy.ack_business_days is not None
        else None
    )
    start = clock_start if clock_start and fix_clock_start(finding) else fix_clock_start(finding)
    fix_due = (
        calendar.add_business_days(start, policy.fix_business_days)
        if policy.fix_business_days is not None and start is not None
        else None
    )
    return ack_due, fix_due


def apply_deadlines(
    finding: Finding,
    calendar: BusinessCalendar,
    *,
    previous_priority: str | None,
    clock_start: datetime | None = None,
) -> None:
    """Recompute deadlines; on a priority decrease keep the earlier (stricter) existing deadlines."""
    policy = SLA_POLICIES[effective_priority(finding)]
    existing_start = fix_clock_start(finding)
    if policy.fix_business_days is not None and existing_start is not None:
        finding.fix_clock_started_at = clock_start or existing_start
    ack_due, fix_due = compute_deadlines(finding, calendar, clock_start)
    lowered = (
        previous_priority is not None
        and SEVERITY_RANK[effective_priority(finding)] < SEVERITY_RANK[previous_priority]
    )
    if lowered:
        finding.ack_due_at = _earliest(finding.ack_due_at, ack_due)
        finding.fix_due_at = _earliest(finding.fix_due_at, fix_due)
    else:
        finding.ack_due_at = ack_due
        finding.fix_due_at = fix_due


def _earliest(a: datetime | None, b: datetime | None) -> datetime | None:
    if a is None:
        return b
    if b is None:
        return a
    return min(a, b)


def sla_state(finding: Finding, now: datetime, due_soon_days: int = 3) -> tuple[str, int | None]:
    """Return (state, overdue_days). States: on_track|due_soon|overdue|paused|met|missed|none."""
    due = finding.fix_due_at
    if finding.status == FindingStatus.CLOSED:
        if due is None or finding.closed_at is None:
            return "none", None
        return ("met", None) if finding.closed_at <= due else ("missed", None)
    if finding.status not in OPEN_STATUSES:
        return "paused", None
    # Acknowledgement deadline applies until the finding has been triaged.
    if finding.triaged_at is None and finding.ack_due_at is not None and now > finding.ack_due_at:
        return "overdue", max(1, (now - finding.ack_due_at).days)
    if due is None:
        return "none", None
    if now > due:
        return "overdue", max(1, (now - due).days)
    if due - now <= timedelta(days=due_soon_days):
        return "due_soon", None
    return "on_track", None
