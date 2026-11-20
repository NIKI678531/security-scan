"""KPI arithmetic shared by Overview, Applications, Reports and the per-Application rows (Spec 0010 / 0011).

* To do / severity counts / Overdue: state at the end of the period.
* 整改率 = Done in period ÷ (To do at the start + first appearances in period + reappearances in period);
  a zero denominator is ``None`` (shown as —).
* 人均整改耗时 = Σ per Owner of the days of every cycle Done in the period ÷ Owners with at least one Done.
  A cycle counts for every Owner its Application had when it was confirmed Done (two Owners → both).
* Due soon: only for a period that ends today — To do within 3 HK working days of its due date.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta

from sscc.analytics.dataset import Fact
from sscc.analytics.filters import DateRange
from sscc.domain import GRADED_SEVERITIES, SEVERITY_WEIGHT
from sscc.findings.sla import BusinessCalendar, hk_today

SEVERITIES = GRADED_SEVERITIES
_EPS = timedelta(microseconds=1)


@dataclass
class Kpis:
    to_do: int = 0
    by_severity: dict[str, int] = field(default_factory=lambda: dict.fromkeys(SEVERITIES, 0))
    overdue: int = 0
    overdue_by_severity: dict[str, int] = field(default_factory=lambda: dict.fromkeys(SEVERITIES, 0))
    due_soon: int | None = None
    opening: int = 0
    new: int = 0
    reappeared: int = 0
    done: int = 0
    owner_days: dict[str, float] = field(default_factory=dict)

    @property
    def denominator(self) -> int:
        return self.opening + self.new + self.reappeared

    @property
    def rate(self) -> float | None:
        return self.done / self.denominator if self.denominator else None

    @property
    def owners(self) -> int:
        return len(self.owner_days)

    @property
    def total_days(self) -> float:
        return round(sum(self.owner_days.values()), 1)

    @property
    def per_owner_days(self) -> float | None:
        return round(sum(self.owner_days.values()) / len(self.owner_days), 1) if self.owner_days else None

    def as_dict(self) -> dict[str, object]:
        return {
            "to_do": self.to_do,
            "critical": self.by_severity["critical"],
            "high": self.by_severity["high"],
            "medium": self.by_severity["medium"],
            "low": self.by_severity["low"],
            "overdue": self.overdue,
            "overdue_by_severity": dict(self.overdue_by_severity),
            "due_soon": self.due_soon,
            "opening": self.opening,
            "new": self.new,
            "reappeared": self.reappeared,
            "done_in_period": self.done,
            "remediation_rate": {"done": self.done, "denominator": self.denominator, "rate": self.rate},
            "remediation_time_per_owner": {
                "total_days": self.total_days,
                "owners": self.owners,
                "per_owner_days": self.per_owner_days,
                "done": self.done,
            },
        }


def compute(
    facts: Iterable[Fact], rng: DateRange, calendar: BusinessCalendar, *, today: date | None = None
) -> Kpis:
    today = today or hk_today()
    start, end = rng.start_at, rng.end_at
    is_current = rng.end >= today
    ref_day = today if is_current else rng.end
    k = Kpis(due_soon=0 if is_current else None)
    owner_days: dict[str, float] = defaultdict(float)
    probe = end - _EPS
    for fact in facts:
        if fact.severity not in SEVERITIES:
            continue
        open_cycle = fact.cycle_at(probe)
        if open_cycle is not None:
            k.to_do += 1
            k.by_severity[fact.severity] += 1
            due = fact.finding.due_date if open_cycle.done_at is None else open_cycle.due_date
            if due is not None and due < ref_day:
                k.overdue += 1
                k.overdue_by_severity[fact.severity] += 1
            elif is_current and due is not None and calendar.working_days_between(today, due) <= 3:
                k.due_soon = (k.due_soon or 0) + 1
        if fact.todo_at(start - _EPS):
            k.opening += 1
        for c in fact.cycles:
            if start <= c.started_at < end:
                if c.no == 1:
                    k.new += 1
                else:
                    k.reappeared += 1
            if c.done_at is not None and start <= c.done_at < end:
                k.done += 1
                days = (c.done_at - c.started_at).total_seconds() / 86400
                for oid in c.owner_oids:
                    owner_days[oid] += days
    k.owner_days = dict(owner_days)
    return k


def risk_score(facts: Iterable[Fact], today: date) -> int:
    """Risk-first ordering: severity weights of open Findings, +3 for each overdue one."""
    score = 0
    for f in facts:
        if f.is_todo:
            score += SEVERITY_WEIGHT.get(f.severity, 0)
            if f.finding.due_date is not None and f.finding.due_date < today:
                score += 3
    return score
