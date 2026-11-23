"""FastAPI dependencies that turn a request into a fully-resolved :class:`Principal`.

Identity comes from the auth mode (Entra bearer token, ``password`` session cookie, dev persona header, or
the anonymous local mode). Roles, page bundle and Application Scope always come from the database
(Auth Gateway grants, ``application_owners``) and are resolved on every request (Spec 0010). A disabled
person (ADR 0029 D7) is refused on every request.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.config import AuthMode, Settings, get_settings
from sscc.db import get_session
from sscc.domain import GRANTABLE_ROLES, ROLE_ORDER, ROLE_PAGES, Role
from sscc.identity.dev import DEV_PERSONAS
from sscc.identity.entra import APP_ROLES, TokenError, validate_bearer_token
from sscc.identity.principal import Principal
from sscc.identity.sessions import find_session
from sscc.models import (
    Application,
    ApplicationOwner,
    AuthSession,
    LocalCredential,
    Person,
    UserAccess,
    UserRole,
)
from sscc.timeutil import utcnow

DEV_USER_HEADER = "X-SSCC-Dev-User"
ROLE_HEADER = "X-SSCC-Role"
CSRF_HEADER = "X-SSCC-Request"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass(frozen=True)
class Identity:
    oid: str
    name: str
    email: str | None
    idp_roles: frozenset[str]
    auth_mode: str
    session_row: AuthSession | None = None


class AccessNotGranted(Exception):
    """A valid identity without any role or page (ADR 0026 D5)."""


def owned_application_ids(session: Session, oid: str) -> set[str]:
    return set(
        session.scalars(
            select(ApplicationOwner.application_id)
            .join(Application, Application.id == ApplicationOwner.application_id)
            .where(ApplicationOwner.person_oid == oid, Application.status != "retired")
        ).all()
    )


def granted_roles(session: Session, oid: str) -> set[str]:
    return {
        r
        for r in session.scalars(
            select(UserRole.role).where(UserRole.person_oid == oid, UserRole.revoked_at.is_(None))
        ).all()
        if r in GRANTABLE_ROLES
    }


def effective_roles(
    session: Session, oid: str, idp_roles: frozenset[str] = frozenset()
) -> tuple[set[str], set[str]]:
    roles = set(idp_roles) | granted_roles(session, oid)
    owned = owned_application_ids(session, oid)
    if owned:
        roles.add(Role.APPLICATION_OWNER)
    return roles, owned


def build_principal(
    session: Session, ident: Identity, requested_role: str | None, settings: Settings | None = None
) -> Principal:
    roles, owned = effective_roles(session, ident.oid, ident.idp_roles)
    access = session.get(UserAccess, ident.oid)
    ordered = [r for r in ROLE_ORDER if r in roles]
    usable = [r for r in ordered if _pages_for(r, access)]
    if not usable:
        raise AccessNotGranted(ident.oid)
    active = requested_role if requested_role in usable else usable[0]
    pages = _pages_for(active, access)
    if active == Role.APPLICATION_OWNER:
        scope_all, scope = False, frozenset(owned)
    elif active == Role.DASHBOARD_ADMIN or access is None:
        scope_all, scope = True, frozenset()
    else:
        scope_all, scope = access.scope_all, frozenset(access.application_ids or [])
    row = ident.session_row
    return Principal(
        oid=ident.oid,
        name=ident.name,
        email=ident.email,
        roles=frozenset(usable),
        active_role=active,
        scope_all=scope_all,
        scope=scope,
        owned=frozenset(owned),
        pages=pages,
        auth_mode=ident.auth_mode,
        session_id=row.id if row else None,
        session_expires_at=row.expires_at if row else None,
    )


def _pages_for(role: str, access: UserAccess | None) -> tuple[str, ...]:
    pages = ROLE_PAGES.get(role, ())
    if access is None or access.pages is None:
        return pages
    return tuple(p for p in pages if p in access.pages)


def touch_person(session: Session, ident: Identity) -> None:
    person = session.get(Person, ident.oid)
    now = utcnow()
    if person is None:
        source = "local" if ident.auth_mode == AuthMode.PASSWORD else "entra"
        person = Person(
            entra_oid=ident.oid,
            display_name=ident.name,
            email=ident.email,
            source=source,
            last_seen_at=now,
        )
        session.add(person)
        if ident.auth_mode == "entra":
            _adopt_gateway_placeholder(session, person)
    elif now - person.last_seen_at > timedelta(hours=1):
        person.last_seen_at = now
    else:
        return
    session.commit()


def _adopt_gateway_placeholder(session: Session, person: Person) -> None:
    """A person added in the Auth Gateway (or by ``sscc-auth``) has a placeholder record until the first SSO
    sign-in with the same e-mail; that sign-in takes over the placeholder's role grants, page / scope access,
    Application ownership and account status. The match is on ``people.email`` because the placeholder ID is
    opaque and survives e-mail changes (Spec 0013); its password is dropped (Entra replaces it, D12)."""
    if not person.email:
        return
    placeholder = session.scalars(
        select(Person)
        .where(
            func.lower(Person.email) == person.email.lower(),
            Person.source.in_(("gateway", "local")),
            Person.entra_oid != person.entra_oid,
        )
        .order_by(Person.entra_oid)
    ).first()
    if placeholder is None:
        return
    old = placeholder.entra_oid
    person.added_by, person.added_at = placeholder.added_by, placeholder.added_at
    person.disabled_at, person.disabled_by = placeholder.disabled_at, placeholder.disabled_by
    session.flush()
    for grant in session.scalars(select(UserRole).where(UserRole.person_oid == old)):
        grant.person_oid = person.entra_oid
    for owner in session.scalars(select(ApplicationOwner).where(ApplicationOwner.person_oid == old)):
        owner.person_oid = person.entra_oid
    for row in session.scalars(select(AuthSession).where(AuthSession.person_oid == old)):
        row.person_oid = person.entra_oid
    access = session.get(UserAccess, old)
    if access is not None:
        session.add(
            UserAccess(
                person_oid=person.entra_oid,
                pages=access.pages,
                scope_all=access.scope_all,
                application_ids=access.application_ids,
                updated_by=access.updated_by,
                updated_at=access.updated_at,
                row_version=access.row_version + 1,
            )
        )
        session.delete(access)
    credential = session.get(LocalCredential, old)
    if credential is not None:
        session.delete(credential)
    session.flush()
    session.delete(placeholder)
    actor = Principal(oid=person.entra_oid, name=person.display_name, email=person.email)
    audit.record(session, actor, "access.identity_linked", "person", person.entra_oid, details={"from": old})


def person_for_email(session: Session, email: str) -> Person | None:
    """Case-insensitive: Registry / Entra rows may keep mixed-case addresses; sign-in input is lowercased."""
    return session.scalars(
        select(Person).where(func.lower(Person.email) == email.lower()).order_by(Person.entra_oid)
    ).first()


def _session_identity(request: Request, session: Session, settings: Settings) -> Identity:
    row = find_session(session, request.cookies.get(settings.session_cookie_name))
    if row is None or row.revoked_at is not None:
        # The holder of a session ended by disabling the account is told why (ADR 0029 D7).
        disabled = row is not None and row.revoke_reason == "disabled"
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "account_disabled" if disabled else "not_signed_in")
    now = utcnow()
    if row.expires_at <= now:
        row.revoked_at, row.revoke_reason = now, "expired"
        person = session.get(Person, row.person_oid)
        actor = Principal(
            oid=row.person_oid, name=person.display_name if person else row.email, email=row.email
        )
        audit.record(
            session, actor, "auth.session_expired", "session", None, details={"auth_mode": row.auth_mode}
        )
        session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session_expired")
    if request.method not in SAFE_METHODS and request.headers.get(CSRF_HEADER) != "1":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "missing request header")
    if now - row.last_seen_at > timedelta(minutes=5):
        row.last_seen_at = now
        session.commit()
    person = session.get(Person, row.person_oid)
    return Identity(
        row.person_oid,
        person.display_name if person else row.email,
        row.email,
        frozenset(),
        row.auth_mode,
        row,
    )


def identity_from_request(request: Request, session: Session, settings: Settings) -> Identity:
    if settings.auth_mode is AuthMode.NONE:
        return Identity("anonymous", "Local admin", None, frozenset({Role.DASHBOARD_ADMIN}), "none")
    if settings.auth_mode is AuthMode.PASSWORD:
        return _session_identity(request, session, settings)
    if settings.auth_mode is AuthMode.DEV:
        key = request.headers.get(DEV_USER_HEADER, "dashboard-admin")
        persona = DEV_PERSONAS.get(key)
        if persona is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unknown dev persona")
        return Identity(persona.oid, persona.name, persona.email, frozenset(persona.roles), "dev")
    auth = request.headers.get("Authorization", "")
    scheme, _, token = auth.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "not_signed_in", headers={"WWW-Authenticate": "Bearer"}
        )
    try:
        tok = validate_bearer_token(token, settings)
    except TokenError as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, str(exc), headers={"WWW-Authenticate": "Bearer"}
        ) from exc
    roles = {APP_ROLES[r] for r in tok.app_roles if r in APP_ROLES}
    for role, groups in settings.role_groups().items():
        if tok.groups & groups:
            roles.add(role)
    return Identity(tok.oid, tok.name, tok.email, frozenset(roles), "entra")


def _refuse_disabled(session: Session, ident: Identity) -> None:
    """ADR 0029 D7: a disabled person keeps no session. Disabling already ends sessions; this is the
    per-request backstop (and the only check for bearer-token sign-ins)."""
    person = session.get(Person, ident.oid)
    if person is None or person.disabled_at is None:
        return
    row = ident.session_row
    if row is not None:
        row.revoked_at, row.revoke_reason = utcnow(), "disabled"
        session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "account_disabled")
    raise HTTPException(status.HTTP_403_FORBIDDEN, "account_disabled")


def get_principal(
    request: Request,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Principal:
    ident = identity_from_request(request, session, settings)
    touch_person(session, ident)
    _refuse_disabled(session, ident)
    try:
        principal = build_principal(session, ident, request.headers.get(ROLE_HEADER), settings)
    except AccessNotGranted as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "access_not_granted") from exc
    request.state.principal = principal
    return principal
