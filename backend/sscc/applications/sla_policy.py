"""Application SLA setting (ADR 0024 D13, Spec 0011 §应用 SLA 设置).

Days per severity (HK working days, 1-365) and an optional overdue clock-start date for one or more
Applications in one transaction. Current To do Findings are re-dated (due = clock start + days, where the
clock starts at max(first seen date, clock-start date)); Done cycles keep the date they closed with. One audit
event per Application, sharing the request ID.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.config import get_settings
from sscc.findings.sla import DEFAULT_SLA_DAYS, BusinessCalendar, compute_due_date, hk_today, policy_days
from sscc.identity.principal import Principal
from sscc.models import Application, Finding
from sscc.timeutil import utcnow

SEVERITIES = ("critical", "high", "medium", "low")


@dataclass(frozen=True)
class Policy:
    days: dict[str, int]
    clock_start: date | None

    @property
    def is_default(self) -> bool:
        return self.clock_start is None and self.days == DEFAULT_SLA_DAYS


def current_policy(app: Application) -> Policy:
    return Policy(policy_days(app), app.sla_clock_start)


@dataclass
class Preview:
    affected: dict[str, int]
    overdue_before: int
    overdue_after: int
    due_soon_before: int
    due_soon_after: int
    applications: int

    def as_dict(self) -> dict[str, object]:
        return {
            "applications": self.applications,
            "affected": self.affected,
            "overdue": {"before": self.overdue_before, "after": self.overdue_after},
            "due_soon": {"before": self.due_soon_before, "after": self.due_soon_after},
        }


def _bucket(due: date | None, today: date, calendar: BusinessCalendar) -> str:
    if due is None:
        return "none"
    if today > due:
        return "overdue"
    soon = get_settings().sla_due_soon_days  # same threshold as findings.sla.sla_state
    return "due_soon" if calendar.working_days_between(today, due) <= soon else "on_track"


def todo_findings(session: Session, app_ids: list[str]) -> list[Finding]:
    if not app_ids:
        return []
    return list(
        session.scalars(
            select(Finding).where(
                Finding.application_id.in_(app_ids), Finding.state == "to_do", Finding.withdrawn_at.is_(None)
            )
        )
    )


def preview(session: Session, apps: list[Application], policy: Policy, calendar: BusinessCalendar) -> Preview:
    today = hk_today()
    out = Preview(dict.fromkeys(SEVERITIES, 0), 0, 0, 0, 0, len(apps))
    for f in todo_findings(session, [a.id for a in apps]):
        if f.severity in out.affected:
            out.affected[f.severity] += 1
        before = _bucket(f.due_date, today, calendar)
        after = _bucket(
            compute_due_date(
                f.response_started_at, f.severity, calendar, days=policy.days, clock_start=policy.clock_start
            ),
            today,
            calendar,
        )
        out.overdue_before += before == "overdue"
        out.overdue_after += after == "overdue"
        out.due_soon_before += before == "due_soon"
        out.due_soon_after += after == "due_soon"
    return out


def apply(
    session: Session,
    actor: Principal,
    apps: list[Application],
    policy: Policy,
    reason: str,
    calendar: BusinessCalendar,
) -> list[int]:
    """Write the setting to every Application and re-date their To do Findings. Returns audit event IDs."""
    events: list[int] = []
    now = utcnow()
    for app in apps:
        before = current_policy(app)
        app.sla_days = None if policy.days == DEFAULT_SLA_DAYS else dict(policy.days)
        app.sla_clock_start = policy.clock_start
        app.sla_reason = reason
        app.sla_changed_by = actor.name
        app.sla_changed_at = now
        app.updated_at = now
        redated = 0
        for f in todo_findings(session, [app.id]):
            due = compute_due_date(
                f.response_started_at, f.severity, calendar, days=policy.days, clock_start=policy.clock_start
            )
            if due != f.due_date:
                f.due_date = due
                redated += 1
        session.flush()
        event = audit.record(
            session,
            actor,
            "application.sla_policy_changed",
            "application",
            app.id,
            application_id=app.id,
            before={"days": before.days, "clock_start": before.clock_start},
            after={"days": policy.days, "clock_start": policy.clock_start},
            details={
                "before": {"days": before.days, "clock_start": before.clock_start},
                "after": {"days": policy.days, "clock_start": policy.clock_start},
                "reason": reason,
                "redated_to_do": redated,
                "application": app.name,
            },
        )
        session.flush()
        events.append(event.id)
    return events
