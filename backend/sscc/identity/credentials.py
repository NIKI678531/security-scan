"""Admin-managed passwords (ADR 0029 / Spec 0013): set a password, derive its status, end sessions and guard
the last Dashboard Admin. Plaintext never leaves the caller; only the argon2id hash is stored."""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sscc.config import Settings
from sscc.domain import Role
from sscc.identity.passwords import hash_password
from sscc.identity.sessions import clear_failures, keyed_hash
from sscc.models import AuthSession, LocalCredential, Person, UserRole
from sscc.timeutil import utcnow

INITIAL = "initial"
USER_SET = "user_set"


def new_person_oid() -> str:
    """Opaque ID for a person created before any SSO sign-in (Auth Gateway or ``sscc-auth``)."""
    return f"gateway:{uuid4().hex}"


def password_status(cred: LocalCredential | None, now: datetime | None = None) -> str:
    """``none`` · ``initial`` · ``initial_expired`` · ``user_set`` (shown instead of the password, D2)."""
    if cred is None:
        return "none"
    if cred.kind == USER_SET:
        return USER_SET
    if cred.expires_at is not None and cred.expires_at <= (now or utcnow()):
        return "initial_expired"
    return INITIAL


def set_password(
    session: Session, settings: Settings, person_oid: str, password: str, *, kind: str, set_by: str
) -> LocalCredential:
    """Store a new hash. ``initial`` passwords must be replaced at first sign-in and lapse after N days."""
    now = utcnow()
    cred = session.get(LocalCredential, person_oid)
    if cred is None:
        cred = LocalCredential(person_oid=person_oid)
        session.add(cred)
    cred.password_hash = hash_password(password)
    cred.kind = kind
    cred.set_at = now
    cred.set_by = set_by
    cred.expires_at = now + timedelta(days=settings.initial_password_days) if kind == INITIAL else None
    return cred


def revoke_sessions(session: Session, person_oid: str, reason: str, *, keep: str | None = None) -> int:
    """End every open session of a person (except ``keep``, the caller's own session)."""
    now = utcnow()
    count = 0
    rows = session.scalars(
        select(AuthSession).where(AuthSession.person_oid == person_oid, AuthSession.revoked_at.is_(None))
    )
    for row in rows:
        if row.id == keep:
            continue
        row.revoked_at, row.revoke_reason = now, reason
        count += 1
    return count


def clear_account_lock(session: Session, settings: Settings, email: str) -> None:
    clear_failures(session, {"account": keyed_hash(settings, email)})


def last_sign_in(session: Session, person_oid: str) -> datetime | None:
    return session.scalar(
        select(func.max(AuthSession.created_at)).where(AuthSession.person_oid == person_oid)
    )


def active_admin_oids(session: Session) -> set[str]:
    """People holding an active Dashboard Admin grant whose account is not disabled."""
    return set(
        session.scalars(
            select(UserRole.person_oid)
            .join(Person, Person.entra_oid == UserRole.person_oid)
            .where(
                UserRole.role == Role.DASHBOARD_ADMIN,
                UserRole.revoked_at.is_(None),
                Person.disabled_at.is_(None),
            )
        ).all()
    )
