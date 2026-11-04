"""Scheduled sweeps: SLA reminders, Risk Acceptance expiry and workflow staleness (plan 9.2, 14.1)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc import telemetry
from sscc.audit import service as audit
from sscc.config import get_settings
from sscc.domain import OPEN_STATUSES, ExceptionStatus, ExceptionType, FindingStatus, NotificationEvent
from sscc.findings.lifecycle import change_status
from sscc.findings.sla import BusinessCalendar, apply_deadlines, effective_priority, sla_state
from sscc.identity.principal import SYSTEM
from sscc.models import Application, ExceptionRequest, Finding
from sscc.notifications import service as notify
from sscc.overview.metrics import workflow_coverage
from sscc.timeutil import utcnow

log = logging.getLogger(__name__)

RA_WARNING_DAYS = (14, 3)
ESCALATE_AFTER_OVERDUE_DAYS = 7  # Medium/Low; Critical/High copy the escalation contact at once


@dataclass
class SweepStats:
    overdue: int = 0
    due_soon: int = 0
    escalated: int = 0
    ra_expired: int = 0
    ra_expiring: int = 0
    stale_workflows: int = 0
    notes: list[str] = field(default_factory=list)


def run_sweep(session: Session, now: datetime | None = None) -> SweepStats:
    now = now or utcnow()
    stats = SweepStats()
    apps = {a.id: a for a in session.scalars(select(Application))}
    settings = get_settings()

    for f in session.scalars(select(Finding).where(Finding.status.in_(OPEN_STATUSES))):
        app = apps[f.application_id]
        state, overdue_days = sla_state(f, now, settings.sla_due_soon_days)
        due = f.fix_due_at or f.ack_due_at
        if state == "overdue" and due is not None:
            stats.overdue += (
                notify.notify_finding(
                    session,
                    NotificationEvent.SLA_OVERDUE,
                    f,
                    app,
                    headline="SLA overdue",
                    window=f"overdue:{due.date()}",
                    include_security=True,
                )
                > 0
            )
            urgent = effective_priority(f) in ("critical", "high")
            if app.escalation_contact_email and (
                urgent or (overdue_days or 0) >= ESCALATE_AFTER_OVERDUE_DAYS
            ):
                stats.escalated += (
                    notify.emit(
                        session,
                        NotificationEvent.SLA_OVERDUE,
                        application=app,
                        recipients=[notify.Recipient("email", app.escalation_contact_email)],
                        subject=f"[SSCC][ESCALATION] {f.key} overdue by {overdue_days} days",
                        body=f"{f.key} {f.title} in {app.name} is {overdue_days} days overdue.\n\n"
                        f"{notify.finding_link(f)}",
                        window=f"escalate:{due.date()}",
                        finding=f,
                    )
                    > 0
                )
        elif state == "due_soon" and f.fix_due_at is not None:
            stats.due_soon += (
                notify.notify_finding(
                    session,
                    NotificationEvent.SLA_DUE_SOON,
                    f,
                    app,
                    headline="SLA due soon",
                    window=f"due_soon:{f.fix_due_at.date()}",
                )
                > 0
            )

    calendar = BusinessCalendar.load(session)
    accepted = session.scalars(
        select(Finding).where(
            Finding.status == FindingStatus.RISK_ACCEPTED, Finding.risk_accepted_until.is_not(None)
        )
    )
    for f in accepted:
        app = apps[f.application_id]
        assert f.risk_accepted_until is not None
        if f.risk_accepted_until <= now:
            change_status(
                session,
                f,
                FindingStatus.TRIAGE,
                SYSTEM,
                f"Risk acceptance expired {f.risk_accepted_until.isoformat()}",
            )
            for exc in session.scalars(
                select(ExceptionRequest).where(
                    ExceptionRequest.finding_id == f.id,
                    ExceptionRequest.type == ExceptionType.RISK_ACCEPTED,
                    ExceptionRequest.status == ExceptionStatus.APPROVED,
                )
            ):
                exc.status = ExceptionStatus.EXPIRED
            expired_at = f.risk_accepted_until
            f.risk_accepted_until = None
            apply_deadlines(f, calendar, previous_priority=None, clock_start=now)
            audit.record(
                session,
                SYSTEM,
                "finding.risk_acceptance_expired",
                "finding",
                f.id,
                application_id=f.application_id,
                details={"expired_at": expired_at},
            )
            notify.notify_finding(
                session,
                NotificationEvent.RISK_ACCEPTANCE_EXPIRED,
                f,
                app,
                headline="Risk acceptance expired - back to Triage",
                window=f"expired:{expired_at.date()}",
                include_security=True,
            )
            stats.ra_expired += 1
        else:
            remaining = f.risk_accepted_until - now
            for days in RA_WARNING_DAYS:  # one reminder per threshold crossed: 14 and 3 days before expiry
                if remaining <= timedelta(days=days):
                    stats.ra_expiring += (
                        notify.notify_finding(
                            session,
                            NotificationEvent.RISK_ACCEPTANCE_EXPIRING,
                            f,
                            app,
                            headline=f"Risk acceptance expires {f.risk_accepted_until.date()}",
                            window=f"expiring{days}d:{f.risk_accepted_until.date()}",
                            include_security=True,
                        )
                        > 0
                    )

    official = [a.id for a in apps.values() if a.tracking_mode == "official" and a.status != "retired"]
    for item in workflow_coverage(session, official, now):
        if item.required and item.freshness in ("stale", "missing"):
            app = next(
                a for a in apps.values() if any(r.full_name == item.repository for r in a.repositories)
            )
            telemetry.emit(
                "workflow.stale",
                application_id=app.id,
                workflow=item.name,
                freshness=item.freshness,
                last_import_at=item.last_import_at,
            )
            stats.stale_workflows += (
                notify.emit(
                    session,
                    NotificationEvent.WORKFLOW_STALE,
                    application=app,
                    recipients=notify.platform_recipients(app),
                    subject=f"[SSCC] Workflow {item.freshness}: {app.name} / {item.name}",
                    body=f"Required workflow {item.name} ({item.repository}) has no successful import "
                    f"within its expected cadence of {item.expected_cadence_hours}h. "
                    f"Last import: {item.last_import_at or 'never'}.",
                    window=f"{item.workflow_id}:{item.last_import_at}",
                )
                > 0
            )
    session.commit()
    return stats
