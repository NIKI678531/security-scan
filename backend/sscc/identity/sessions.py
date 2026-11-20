"""Cookie sessions and failed sign-in throttling (ADR 0026 D7 / D8)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.config import Settings
from sscc.models import AuthAttempt, AuthSession
from sscc.timeutil import utcnow


def keyed_hash(settings: Settings, value: str) -> str:
    """Account / source identifiers are stored and audited only as keyed hashes."""
    key = settings.secret_fingerprint_key.get_secret_value().encode()
    return hmac.new(key, value.lower().encode(), hashlib.sha256).hexdigest()


def token_id(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(
    session: Session, settings: Settings, *, person_oid: str, email: str, auth_mode: str
) -> tuple[str, AuthSession]:
    token = secrets.token_urlsafe(32)
    now = utcnow()
    row = AuthSession(
        id=token_id(token),
        person_oid=person_oid,
        email=email,
        auth_mode=auth_mode,
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(hours=settings.session_hours),
    )
    session.add(row)
    return token, row


def find_session(session: Session, token: str | None) -> AuthSession | None:
    if not token:
        return None
    return session.get(AuthSession, token_id(token))


@dataclass
class LockState:
    locked: bool
    retry_after_seconds: int = 0
    failures: int = 0


def _attempt(session: Session, kind: str, key_hash: str) -> AuthAttempt:
    row = session.scalars(
        select(AuthAttempt).where(AuthAttempt.kind == kind, AuthAttempt.key_hash == key_hash)
    ).first()
    if row is None:
        row = AuthAttempt(kind=kind, key_hash=key_hash, failures=0)
        session.add(row)
        session.flush()
    return row


def lock_state(session: Session, keys: dict[str, str], now: datetime | None = None) -> LockState:
    now = now or utcnow()
    worst = LockState(False)
    for kind, key in keys.items():
        row = session.scalars(
            select(AuthAttempt).where(AuthAttempt.kind == kind, AuthAttempt.key_hash == key)
        ).first()
        if row is None:
            continue
        if row.locked_until is not None and row.locked_until <= now:
            row.failures, row.locked_until = 0, None  # lock expired: start counting again
        if row.locked_until is not None and row.locked_until > now:
            seconds = int((row.locked_until - now).total_seconds()) + 1
            worst = LockState(True, max(worst.retry_after_seconds, seconds), row.failures)
    return worst


def record_failure(session: Session, settings: Settings, keys: dict[str, str]) -> LockState:
    now = utcnow()
    result = LockState(False)
    for kind, key in keys.items():
        row = _attempt(session, kind, key)
        row.failures += 1
        if row.failures >= settings.login_lock_after:
            row.locked_until = now + timedelta(minutes=settings.login_lock_minutes)
            result = LockState(True, settings.login_lock_minutes * 60, row.failures)
        elif kind == "account":
            result.failures = max(result.failures, row.failures)
    return result


def clear_failures(session: Session, keys: dict[str, str]) -> None:
    for kind, key in keys.items():
        row = session.scalars(
            select(AuthAttempt).where(AuthAttempt.kind == kind, AuthAttempt.key_hash == key)
        ).first()
        if row is not None:
            session.delete(row)
