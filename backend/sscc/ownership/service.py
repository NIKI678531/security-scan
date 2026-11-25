"""Read and replace Application Owners. Every write path (API, Registry, seed) goes through ``set_owners`` so
the 1-2 rule, the ``row_version`` bump and the ``application.owners_changed`` audit event are applied the same
way (ADR 0014)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.domain import MAX_OWNERS, MIN_OWNERS
from sscc.identity.principal import Principal
from sscc.models import Application, ApplicationOwner, Person
from sscc.timeutil import utcnow


class OwnerValidationError(ValueError):
    pass


class OwnershipConflict(ValueError):
    """A per-person ownership change would give an Application a third Owner or none (Spec 0015)."""

    def __init__(self, code: str, app: Application) -> None:
        super().__init__(code)
        self.code = code
        self.application_id = app.id
        self.application_name = app.name
        self.owners = [o.person.display_name for o in app.owners]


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
    if before == owner_oids:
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


def upsert_person(
    session: Session, oid: str, name: str, email: str | None, *, source: str = "registry"
) -> Person:
    """Directory entry for a Registry-declared owner; sign-in later refreshes it."""
    person = session.get(Person, oid)
    if person is None:
        person = Person(entra_oid=oid, display_name=name, email=email, source=source, last_seen_at=utcnow())
        session.add(person)
    else:
        person.display_name = name
        if email:
            person.email = email
    session.flush()
    return person


def set_person_ownership(
    session: Session, actor: Principal, person: Person, application_ids: list[str], *, source: str
) -> list[str]:
    """Make ``person`` an Owner of exactly ``application_ids`` (live Applications), writing the same
    ``application_owners`` data as the per-Application editor. Validates every Application before writing
    anything: ``owners_full`` / ``owners_empty`` raise :class:`OwnershipConflict`. Returns changed IDs."""
    wanted = list(dict.fromkeys(application_ids))
    apps = {
        a.id: a
        for a in session.scalars(
            select(Application).where(Application.status != "retired", Application.removed_at.is_(None))
        )
    }
    if any(a not in apps for a in wanted):
        raise KeyError("unknown application")
    current = [a for a in apps.values() if any(o.person_oid == person.entra_oid for o in a.owners)]
    plan: list[tuple[Application, list[str]]] = []
    for app in current:
        if app.id not in wanted:
            remaining = [o.person_oid for o in app.owners if o.person_oid != person.entra_oid]
            if len(remaining) < MIN_OWNERS:
                raise OwnershipConflict("owners_empty", app)
            plan.append((app, remaining))
    held = {a.id for a in current}
    for app_id in wanted:
        if app_id in held:
            continue
        app = apps[app_id]
        owners = [o.person_oid for o in app.owners]
        if len(owners) >= MAX_OWNERS:
            raise OwnershipConflict("owners_full", app)
        plan.append((app, [*owners, person.entra_oid]))
    changed: list[str] = []
    for app, owner_oids in sorted(plan, key=lambda item: item[0].name):
        if set_owners(session, actor, app, owner_oids, source=source, details={"person": person.entra_oid}):
            changed.append(app.id)
    return changed
