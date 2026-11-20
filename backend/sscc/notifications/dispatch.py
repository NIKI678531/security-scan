"""Notification delivery: providers, retries and the daily e-mail digest."""

from __future__ import annotations

import logging
import os
import re
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.config import Settings
from sscc.identity.principal import SYSTEM
from sscc.models import Application, Notification, SyncState
from sscc.timeutil import HKT, utcnow

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
DIGEST_HOUR_HKT = 9
DIGEST_STATE_KEY = "notification_digest_last_date"


class DeliveryError(Exception):
    pass


class Provider(Protocol):
    def send(self, channel: str, recipient: str, subject: str, body: str) -> None: ...


class LogProvider:
    """Development / UAT dry-run provider: records the delivery in the application log only."""

    def send(self, channel: str, recipient: str, subject: str, body: str) -> None:
        log.info("notification channel=%s recipient=%s subject=%s", channel, recipient, subject)


class LiveProvider:
    """Teams via incoming-webhook / Workflows URL; e-mail via Microsoft Graph sendMail (managed identity)."""

    def __init__(self, settings: Settings, session: Session):
        self.settings = settings
        self.session = session
        self._graph_token: tuple[str, float] | None = None

    def _teams_url(self, recipient: str) -> str:
        if recipient == "security":
            return self.settings.security_teams_webhook_url.get_secret_value()
        app_id = recipient.removeprefix("app:")
        app = self.session.get(Application, app_id)
        if not app or not app.teams_webhook_secret_name:
            raise DeliveryError(f"no Teams channel configured for {recipient}")
        # Key Vault secret surfaced to the container as an environment variable (see infra/README.md).
        env_name = "SSCC_SECRET_" + re.sub(r"[^A-Z0-9]", "_", app.teams_webhook_secret_name.upper())
        url = os.environ.get(env_name, "")
        if not url:
            raise DeliveryError(f"Teams webhook secret {env_name} not mounted")
        return url

    def _graph(self) -> str:
        import time

        if self._graph_token and self._graph_token[1] - 120 > time.time():
            return self._graph_token[0]
        from azure.identity import DefaultAzureCredential

        token = DefaultAzureCredential().get_token("https://graph.microsoft.com/.default")
        self._graph_token = (token.token, float(token.expires_on))
        return token.token

    def send(self, channel: str, recipient: str, subject: str, body: str) -> None:
        if channel == "teams":
            resp = httpx.post(
                self._teams_url(recipient), json={"text": f"**{subject}**\n\n{body}"}, timeout=15
            )
        elif channel == "email":
            if not self.settings.email_sender:
                raise DeliveryError("SSCC_EMAIL_SENDER is not configured")
            message = {
                "message": {
                    "subject": subject,
                    "body": {"contentType": "Text", "content": body + "\n\n-- Internal Confidential --"},
                    "toRecipients": [{"emailAddress": {"address": recipient}}],
                },
                "saveToSentItems": False,
            }
            resp = httpx.post(
                f"https://graph.microsoft.com/v1.0/users/{self.settings.email_sender}/sendMail",
                json=message,
                headers={"Authorization": f"Bearer {self._graph()}"},
                timeout=30,
            )
        else:
            raise DeliveryError(f"unknown channel {channel}")
        if resp.status_code >= 300:
            raise DeliveryError(f"{channel} delivery failed with HTTP {resp.status_code}")


def _audit_sent(session: Session, n: Notification, outcome: str) -> None:
    """Spec 0010 §通知: every delivery result is audited (event type 「提醒」)."""
    audit.record(
        session,
        SYSTEM,
        "notification.sent" if outcome == "sent" else "notification.failed",
        "notification",
        n.id,
        application_id=n.application_id,
        details={
            "event": n.event_type,
            "channel": n.channel,
            "recipient": n.recipient,
            "subject": n.subject[:200],
        },
    )


def _record_failure(n: Notification, error: str, now: datetime) -> None:
    n.attempts += 1
    n.last_error = error[:1000]
    if n.attempts >= MAX_ATTEMPTS:
        n.status = "abandoned"
    else:
        n.status = "failed"
        n.next_attempt_at = now + timedelta(minutes=2**n.attempts)


def dispatch(session: Session, provider: Provider, now: datetime | None = None) -> dict[str, int]:
    now = now or utcnow()
    counts = {"sent": 0, "failed": 0, "digests": 0}
    due = session.scalars(
        select(Notification)
        .where(
            Notification.immediate.is_(True),
            Notification.status.in_(("pending", "failed")),
        )
        .order_by(Notification.id)
        .limit(500)
    ).all()
    for n in due:
        if n.next_attempt_at and n.next_attempt_at > now:
            continue
        try:
            provider.send(n.channel, n.recipient, n.subject, n.body)
            n.status, n.sent_at = "sent", now
            _audit_sent(session, n, "sent")
            counts["sent"] += 1
        except (DeliveryError, httpx.HTTPError) as exc:
            _record_failure(n, str(exc), now)
            if n.status == "abandoned":
                _audit_sent(session, n, "failed")
            counts["failed"] += 1
    session.commit()

    local = now.astimezone(HKT)
    state = session.get(SyncState, DIGEST_STATE_KEY)
    if local.hour >= DIGEST_HOUR_HKT and (state is None or state.value != local.date().isoformat()):
        counts["digests"] = _send_digests(session, provider, now)
        if state is None:
            session.add(SyncState(key=DIGEST_STATE_KEY, value=local.date().isoformat()))
        else:
            state.value = local.date().isoformat()
        session.commit()
    return counts


def _send_digests(session: Session, provider: Provider, now: datetime) -> int:
    pending = session.scalars(
        select(Notification)
        .where(Notification.immediate.is_(False), Notification.status.in_(("pending", "failed")))
        .order_by(Notification.recipient, Notification.id)
    ).all()
    grouped: dict[tuple[str, str], list[Notification]] = defaultdict(list)
    for n in pending:
        grouped[(n.channel, n.recipient)].append(n)
    sent = 0
    for (channel, recipient), items in grouped.items():
        body = "\n\n".join(f"- {n.subject}\n{n.body}" for n in items[:100])
        try:
            provider.send(channel, recipient, f"[SSCC] Daily digest - {len(items)} update(s)", body)
            for n in items:
                n.status, n.sent_at = "sent", now
                _audit_sent(session, n, "sent")
            sent += 1
        except (DeliveryError, httpx.HTTPError) as exc:
            for n in items:
                _record_failure(n, str(exc), now)
    return sent
