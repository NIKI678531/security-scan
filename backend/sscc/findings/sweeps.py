"""Scheduled sweeps (Spec 0010 §通知, PRD §10.4): SLA reminders and stale workflows.

* Due soon (within 3 HK working days): daily digest to the Application Owners.
* Overdue: on the day it becomes overdue, immediately to the Owners only; still To do after
  ``SSCC_ESCALATION_STEP_BUSINESS_DAYS`` HK working days, to every Admin whose scope covers the Application
  (Spec 0015 §通知). Each level is sent once per cycle and due date.
* Removed Applications and withdrawn Findings send nothing (Spec 0016).
* A required workflow that has not run for twice its cadence notifies the platform team.
Deliveries are de-duplicated per Finding × window and their results are audited by the dispatcher.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.analytics.dataset import app_info, series_slots
from sscc.analytics.runs import anomalies
from sscc.config import get_settings
from sscc.domain import FindingState, NotificationEvent
from sscc.findings.sla import BusinessCalendar, hk_date, sla_state
from sscc.models import Application, Finding
from sscc.notifications import service as notify
from sscc.timeutil import utcnow

log = logging.getLogger(__name__)


@dataclass
class SweepStats:
    overdue: int = 0
    escalated: int = 0
    due_soon: int = 0
    stale_workflows: int = 0


def run_sweep(session: Session, now: datetime | None = None) -> SweepStats:
    now = now or utcnow()
    today = hk_date(now)
    calendar = BusinessCalendar.load(session)
    stats = SweepStats()
    step = get_settings().escalation_step_business_days
    apps = {
        a.id: a
        for a in session.scalars(
            select(Application).where(Application.status != "retired", Application.removed_at.is_(None))
        )
    }
    todo = select(Finding).where(Finding.state == FindingState.TO_DO, Finding.withdrawn_at.is_(None))
    for f in session.scalars(todo):
        app = apps.get(f.application_id)
        if app is None or not app.is_onboarded or f.due_date is None:
            continue
        state = sla_state(f, today, calendar)
        if state == "overdue":
            stats.overdue += notify.notify_finding(
                session,
                NotificationEvent.SLA_OVERDUE,
                f,
                app,
                headline="SLA overdue",
                window=f"overdue:{f.cycle_no}:{f.due_date.isoformat()}",
            )
            if calendar.working_days_between(f.due_date, today) >= step:
                stats.escalated += notify.notify_finding(
                    session,
                    NotificationEvent.SLA_ESCALATED,
                    f,
                    app,
                    headline=f"SLA overdue for {step}+ working days",
                    window=f"escalated:{f.cycle_no}:{f.due_date.isoformat()}",
                    recipients=notify.admin_recipients(session, app.id),
                )
        elif state == "due_soon":
            stats.due_soon += notify.notify_finding(
                session,
                NotificationEvent.SLA_DUE_SOON,
                f,
                app,
                headline="SLA due soon",
                window=f"due_soon:{f.cycle_no}:{f.due_date.isoformat()}",
            )
    slots = series_slots(session)
    infos = [app_info(a, slots) for a in apps.values()]
    for a in anomalies(session, infos, now=now):
        if a.kind != "stale":
            continue
        app = apps[a.app.id]
        stats.stale_workflows += notify.emit(
            session,
            NotificationEvent.WORKFLOW_STALE,
            application=app,
            recipients=notify.platform_recipients(app),
            subject=f"[SSCC] Workflow not run recently: {app.name} / {a.workflow.name}",
            body=f"{a.pipeline.upper()} workflow {a.workflow.name} has not run for {a.days or 0} days.",
            window=f"stale:{a.workflow.id}:{today.isoformat()}",
        )
    session.commit()
    return stats
