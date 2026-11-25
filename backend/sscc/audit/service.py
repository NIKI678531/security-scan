"""Append-only audit trail with a tamper-evident hash chain.

Each event's hash covers its content plus the previous event's hash. The chain head lives in
``sync_state`` and is updated in the same transaction under a row lock, so concurrent writers serialise.
On Azure SQL, triggers additionally reject UPDATE/DELETE on ``audit_events`` (see migrations).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.context import client_ip_var, request_id_var
from sscc.domain import audit_category
from sscc.identity.principal import Principal
from sscc.models import AuditEvent, SyncState
from sscc.timeutil import utcnow

CHAIN_HEAD_KEY = "audit_chain_head"
GENESIS = "0" * 64


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str, ensure_ascii=False)


def digest(value: Any) -> str | None:
    if value is None:
        return None
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def _event_hash(prev_hash: str, created_at: datetime, fields: dict[str, Any]) -> str:
    material = canonical({"prev": prev_hash, "ts": created_at.isoformat(), **fields})
    return hashlib.sha256(material.encode()).hexdigest()


def _hash_fields(event: AuditEvent) -> dict[str, Any]:
    return {
        "actor_oid": event.actor_oid,
        "actor_name": event.actor_name,
        "actor_role": event.actor_role,
        "action": event.action,
        "category": event.category,
        "target_type": event.target_type,
        "target_id": event.target_id,
        "application_id": event.application_id,
        "before": event.before_digest,
        "after": event.after_digest,
        "details": event.details,
        "request_id": event.request_id,
        "client_ip": event.client_ip,
    }


def record(
    session: Session,
    actor: Principal,
    action: str,
    target_type: str,
    target_id: str | int | None,
    *,
    application_id: str | None = None,
    before: Any = None,
    after: Any = None,
    details: dict[str, Any] | None = None,
    actor_name: str | None = None,
) -> AuditEvent:
    """Add an audit event to the current transaction (caller commits with the business change)."""
    head = session.execute(
        select(SyncState).where(SyncState.key == CHAIN_HEAD_KEY).with_for_update()
    ).scalar_one_or_none()
    if head is None:
        head = SyncState(key=CHAIN_HEAD_KEY, value=GENESIS)
        session.add(head)
        session.flush()  # sessions run with autoflush off: make the head visible to the next record()
    created_at = utcnow()
    event = AuditEvent(
        created_at=created_at,
        actor_oid=actor.oid,
        actor_name=actor_name or actor.name,
        actor_role=actor.primary_role,
        action=action,
        category=audit_category(action),
        target_type=target_type,
        target_id=None if target_id is None else str(target_id),
        application_id=application_id,
        before_digest=digest(before),
        after_digest=digest(after),
        details=json.loads(canonical(details or {})),  # JSON-safe (datetimes -> ISO strings)
        request_id=request_id_var.get(),
        client_ip=client_ip_var.get(),
        prev_hash=head.value,
        hash="",
    )
    event.hash = _event_hash(head.value, created_at, _hash_fields(event))
    head.value = event.hash
    session.add(event)
    return event


@dataclass
class ChainVerification:
    ok: bool
    checked: int
    first_bad_event_id: int | None = None
    reason: str | None = None


def verify_chain(session: Session, batch: int = 5000) -> ChainVerification:
    prev = GENESIS
    checked = 0
    last_id = 0
    while True:
        events = session.scalars(
            select(AuditEvent).where(AuditEvent.id > last_id).order_by(AuditEvent.id).limit(batch)
        ).all()
        if not events:
            break
        for event in events:
            if event.prev_hash != prev:
                return ChainVerification(False, checked, event.id, "prev_hash does not match predecessor")
            expected = _event_hash(prev, event.created_at, _hash_fields(event))
            if expected != event.hash:
                return ChainVerification(False, checked, event.id, "content hash mismatch")
            prev = event.hash
            checked += 1
            last_id = event.id
    head = session.get(SyncState, CHAIN_HEAD_KEY)
    if head is not None and checked and head.value != prev:
        return ChainVerification(False, checked, None, "chain head does not match last event (truncation?)")
    return ChainVerification(True, checked)
