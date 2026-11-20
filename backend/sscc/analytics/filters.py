"""Page filters (ADR 0024 D14): every business page has its own time / Application / Owner / severity / state.

The server keeps no cross-page filter state; each page sends its own values. Periods are HKT calendar days.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from fastapi import HTTPException, Query, status

from sscc.findings.sla import hk_today
from sscc.timeutil import HKT, utcnow

PERIODS = ("month", "14d", "week", "custom")
STATES = ("all", "to_do", "done")


@dataclass(frozen=True)
class DateRange:
    start: date
    end: date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def previous(self) -> DateRange:
        return DateRange(self.start - timedelta(days=self.days), self.start - timedelta(days=1))

    @property
    def start_at(self) -> datetime:
        return datetime.combine(self.start, time(0, 0), tzinfo=HKT)

    @property
    def end_at(self) -> datetime:
        """Exclusive end instant: midnight after ``end`` (HKT), or now for the current day."""
        end = datetime.combine(self.end + timedelta(days=1), time(0, 0), tzinfo=HKT)
        return min(end, utcnow().astimezone(HKT)) if self.end >= hk_today() else end

    def contains(self, moment: datetime) -> bool:
        return self.start_at <= moment < self.end_at


@dataclass
class PageFilter:
    period: str = "month"
    date_from: date | None = None
    date_to: date | None = None
    application_ids: list[str] = field(default_factory=list)
    owner: str | None = None
    severity: str | None = None
    state: str = "all"

    def range(self, today: date | None = None) -> DateRange:
        today = today or hk_today()
        if self.period == "14d":
            return DateRange(today - timedelta(days=13), today)
        if self.period == "week":
            return DateRange(today - timedelta(days=today.weekday()), today)
        if self.period == "custom" and self.date_from and self.date_to:
            end = min(self.date_to, today)
            if self.date_from <= end:
                return DateRange(self.date_from, end)
        return DateRange(today.replace(day=1), today)

    def as_dict(self) -> dict[str, object]:
        return {
            "period": self.period,
            "from": self.date_from.isoformat() if self.date_from else None,
            "to": self.date_to.isoformat() if self.date_to else None,
            "application_id": self.application_ids,
            "owner": self.owner,
            "severity": self.severity,
            "state": self.state,
        }


def page_filter(
    period: str = Query("month"),
    date_from: date | None = Query(None, alias="from"),
    date_to: date | None = Query(None, alias="to"),
    application_id: list[str] = Query(default_factory=list),
    owner: str | None = Query(None, max_length=80),
    severity: str | None = Query(None),
    state: str = Query("all"),
) -> PageFilter:
    if period not in PERIODS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"period must be one of {PERIODS}")
    if state not in STATES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"state must be one of {STATES}")
    if period == "custom" and date_from and date_to and (date_from > date_to or date_from > hk_today()):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "custom period must start on or before today"
        )
    if severity in ("", "all"):
        severity = None
    if severity is not None and severity not in ("critical", "high", "medium", "low"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "severity must be critical|high|medium|low")
    ids = [a for raw in application_id for a in raw.split(",") if a and a != "all"]
    return PageFilter(
        period, date_from, date_to, ids, owner if owner not in ("", "all") else None, severity, state
    )
