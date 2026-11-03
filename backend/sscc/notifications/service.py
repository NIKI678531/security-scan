"""Notification events, recipients and de-duplication (plan section 14).

The SSCC database is the authoritative record of every notification; Teams and e-mail are delivery
channels. Dedupe key = event + target + recipient + window, so an unchanged state never re-sends.
Teams messages are immediate; e-mail is immediate for Critical items, approvals and escalations and is
otherwise rolled into a daily digest. Dry-run Applications never notify.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.config import get_settings
from sscc.domain import NotificationEvent, Severity
from sscc.models import Application, Finding, Notification, Person, ScanRun

IMMEDIATE_EMAIL_EVENTS = {
    NotificationEvent.SLA_OVERDUE,
    NotificationEvent.EXCEPTION_DECISION_NEEDED,
    NotificationEvent.RISK_ACCEPTANCE_EXPIRED,
    NotificationEvent.GITHUB_SYNC_FAILING,
}


@dataclass(frozen=True)
class Recipient:
    channel: str  # email | teams
    address: str  # e-mail address, or "security" / "app:<id>" for Teams channels


def dedupe_key(event: str, target: str, recipient: Recipient, window: str) -> str:
    material = f"{event}|{target}|{recipient.channel}:{recipient.address}|{window}"
    return hashlib.sha256(material.encode()).hexdigest()


def finding_recipients(
    session: Session, finding: Finding, app: Application, *, include_security: bool
) -> list[Recipient]:
    settings = get_settings()
    out: list[Recipient] = []
    if finding.assignee_oid:
        person = session.get(Person, finding.assignee_oid)
        if person and person.email:
            out.append(Recipient("email", person.email))
    if app.technical_owner_email:
        out.append(Recipient("email", app.technical_owner_email))
    if include_security and settings.security_team_email:
        out.append(Recipient("email", settings.security_team_email))
    if app.teams_webhook_secret_name:
        out.append(Recipient("teams", f"app:{app.id}"))
    if include_security and settings.security_teams_webhook_url.get_secret_value():
        out.append(Recipient("teams", "security"))
    return list(dict.fromkeys(out))


def platform_recipients(app: Application | None) -> list[Recipient]:
    settings = get_settings()
    out = [Recipient("email", settings.security_team_email)] if settings.security_team_email else []
    if settings.security_teams_webhook_url.get_secret_value():
        out.append(Recipient("teams", "security"))
    if app and app.technical_owner_email:
        out.append(Recipient("email", app.technical_owner_email))
    return out


def emit(
    session: Session,
    event: NotificationEvent,
    *,
    application: Application | None,
    recipients: list[Recipient],
    subject: str,
    body: str,
    window: str,
    finding: Finding | None = None,
    run: ScanRun | None = None,
    critical: bool = False,
) -> int:
    """Queue one notification per recipient unless an identical one already exists. Returns count queued."""
    if application is not None and application.tracking_mode != "official":
        return 0
    target = (
        f"finding:{finding.id}"
        if finding
        else f"run:{run.id}"
        if run
        else f"app:{application.id if application else '-'}"
    )
    queued = 0
    for recipient in recipients:
        key = dedupe_key(event, target, recipient, window)
        if session.scalar(select(Notification.id).where(Notification.dedupe_key == key)) is not None:
            continue
        immediate = recipient.channel == "teams" or critical or event in IMMEDIATE_EMAIL_EVENTS
        session.add(
            Notification(
                event_type=event.value,
                finding_id=finding.id if finding else None,
                scan_run_id=run.id if run else None,
                application_id=application.id if application else None,
                recipient=recipient.address,
                channel=recipient.channel,
                immediate=immediate,
                dedupe_key=key,
                subject=subject[:300],
                body=body,
            )
        )
        session.flush()
        queued += 1
    return queued


def finding_link(finding: Finding) -> str:
    return f"{get_settings().app_base_url.rstrip('/')}/findings/{finding.id}"


def notify_finding(
    session: Session,
    event: NotificationEvent,
    finding: Finding,
    app: Application,
    *,
    headline: str,
    window: str,
    include_security: bool = False,
) -> int:
    priority = finding.business_priority or finding.scanner_severity
    subject = f"[SSCC][{priority.upper()}] {headline}: {finding.key} {finding.title}"[:300]
    body = (
        f"{headline}\n\nFinding: {finding.key} - {finding.title}\nApplication: {app.name}\n"
        f"Priority: {priority}\nStatus: {finding.status}\n"
        f"Due: {finding.fix_due_at.isoformat() if finding.fix_due_at else 'n/a'}\n\n{finding_link(finding)}"
    )
    return emit(
        session,
        event,
        application=app,
        recipients=finding_recipients(session, finding, app, include_security=include_security),
        subject=subject,
        body=body,
        window=window,
        finding=finding,
        critical=priority == Severity.CRITICAL,
    )
