"""Read and replace Application Owners. Every write path (API, Registry, migration CLI, seed) goes through
``set_owners`` so the 1-2 rule, the ``row_version`` bump and the ``application.owners_changed`` audit event
are applied the same way."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.domain import MAX_OWNERS, MIN_OWNERS
from sscc.identity.principal import Principal
from sscc.models import Application, ApplicationOwner, Person
from sscc.schemas import OwnerOut
from sscc.timeutil import utcnow


class OwnerValidationError(ValueError):
    pass


def owners_of(session: Session, app_ids: Iterable[str]) -> dict[str, list[OwnerOut]]:
    """Owners per Application in display order (missing key = no owners)."""
    ids = list(app_ids)
    out: dict[str, list[OwnerOut]] = defaultdict(list)
    if not ids:
        return out
    rows = session.execute(
        select(ApplicationOwner.application_id, Person)
        .join(Person, Person.entra_oid == ApplicationOwner.person_oid)
        .where(ApplicationOwner.application_id.in_(ids))
        .order_by(ApplicationOwner.application_id, ApplicationOwner.display_order, ApplicationOwner.id)
    ).all()
    for app_id, person in rows:
        out[app_id].append(OwnerOut(oid=person.entra_oid, name=person.display_name, email=person.email))
    return out


def owner_emails(session: Session, app_id: str) -> list[str]:
    """Distinct owner e-mail addresses (notification recipients)."""
    emails = [o.email for o in owners_of(session, [app_id]).get(app_id, []) if o.email]
    return list(dict.fromkeys(e.lower() for e in emails))


def validate_owner_oids(session: Session, owner_oids: list[str]) -> list[Person]:
    if not MIN_OWNERS <= len(owner_oids) <= MAX_OWNERS:
        raise OwnerValidationError(f"An application needs {MIN_OWNERS} or {MAX_OWNERS} owners")
    if len(set(owner_oids)) != len(owner_oids):
        raise OwnerValidationError("The same person cannot be an owner twice")
    people = {p.entra_oid: p for p in session.scalars(select(Person).where(Person.entra_oid.in_(owner_oids)))}
    missing = [oid for oid in owner_oids if oid not in people]
    if missing:
        raise OwnerValidationError(f"Unknown person: {', '.join(missing)}")
    return [people[oid] for oid in owner_oids]


def set_owners(
    session: Session,
    actor: Principal,
    app: Application,
    owner_oids: list[str],
    *,
    source: str,
    details: dict[str, object] | None = None,
) -> bool:
    """Replace the Owners of ``app``. Returns False when nothing changed. Raises OwnerValidationError."""
    people = validate_owner_oids(session, owner_oids)
    before = [o.person_oid for o in app.owners]
    before_names = [o.person.display_name for o in app.owners]
    if before == owner_oids and not app.owner_migration_required:
        return False
    existing = {o.person_oid: o for o in app.owners}
    kept: list[ApplicationOwner] = []
    for order, person in enumerate(people):
        link = existing.get(person.entra_oid)
        if link is None:
            link = ApplicationOwner(person_oid=person.entra_oid, added_by=actor.label())
            link.person = person
        link.display_order = order
        kept.append(link)
    app.owners = kept  # delete-orphan removes owners that are no longer listed
    app.owner_migration_required = False
    app.updated_at = utcnow()  # owners are part of the Application's state: bump row_version
    session.flush()
    audit.record(
        session,
        actor,
        "application.owners_changed",
        "application",
        app.id,
        application_id=app.id,
        before=before,
        after=owner_oids,
        details={
            "source": source,
            "before": before,
            "after": owner_oids,
            "before_names": before_names,
            "after_names": [p.display_name for p in people],
            **(details or {}),
        },
    )
    return True


def as_http_error(exc: OwnerValidationError) -> HTTPException:
    return HTTPException(422, str(exc))


def upsert_person(session: Session, oid: str, name: str, email: str | None) -> Person:
    """Directory cache entry for a Registry-declared owner; sign-in later refreshes it."""
    person = session.get(Person, oid)
    if person is None:
        person = Person(entra_oid=oid, display_name=name, email=email, last_seen_at=utcnow())
        session.add(person)
    else:
        person.display_name = name
        if email:
            person.email = email
    session.flush()
    return person
