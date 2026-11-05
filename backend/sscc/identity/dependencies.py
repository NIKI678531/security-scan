"""FastAPI dependencies that turn a request into a fully-resolved :class:`Principal`."""

from __future__ import annotations

from datetime import timedelta

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.config import AuthMode, Settings, get_settings
from sscc.db import get_session
from sscc.domain import AppRole, GlobalRole
from sscc.identity.dev import DEV_GROUP_AUDITOR, DEV_GROUP_SECURITY_ADMIN, DEV_PERSONAS
from sscc.identity.entra import (
    APP_ROLE_AUDITOR,
    APP_ROLE_SECURITY_ADMIN,
    TokenError,
    TokenIdentity,
    validate_bearer_token,
)
from sscc.identity.principal import Principal
from sscc.models import Application, ApplicationOwner, Person, UserRole
from sscc.timeutil import utcnow

DEV_USER_HEADER = "X-SSCC-Dev-User"


def resolve_principal(session: Session, ident: TokenIdentity, settings: Settings) -> Principal:
    """Map Entra groups/app roles + explicit grants to the global role and Application scopes."""
    admin_groups = set(settings.security_admin_groups)
    auditor_groups = set(settings.auditor_groups)
    if settings.auth_mode is AuthMode.DEV:
        admin_groups.add(DEV_GROUP_SECURITY_ADMIN)
        auditor_groups.add(DEV_GROUP_AUDITOR)

    grants = session.scalars(
        select(UserRole).where(UserRole.entra_oid == ident.oid, UserRole.revoked_at.is_(None))
    ).all()
    global_grants = {g.role for g in grants if g.application_id is None}

    if (
        ident.groups & admin_groups
        or APP_ROLE_SECURITY_ADMIN in ident.app_roles
        or GlobalRole.SECURITY_ADMIN in global_grants
    ):
        global_role = GlobalRole.SECURITY_ADMIN
    elif (
        ident.groups & auditor_groups
        or APP_ROLE_AUDITOR in ident.app_roles
        or GlobalRole.AUDITOR in global_grants
    ):
        global_role = GlobalRole.AUDITOR
    else:
        global_role = GlobalRole.NONE

    app_roles: dict[str, set[str]] = {}
    # Application Owners are the only source of the Owner role (ADR 0014): resolved per request, so adding or
    # removing an owner takes effect immediately.
    owned = session.scalars(
        select(ApplicationOwner.application_id)
        .join(Application, Application.id == ApplicationOwner.application_id)
        .where(ApplicationOwner.person_oid == ident.oid, Application.status != "retired")
    ).all()
    for app_id in owned:
        app_roles.setdefault(app_id, set()).add(AppRole.OWNER)
    if ident.groups:
        auditor_apps = session.scalars(
            select(Application.id).where(
                Application.status != "retired", Application.auditor_group_id.in_(ident.groups)
            )
        ).all()
        for app_id in auditor_apps:
            app_roles.setdefault(app_id, set()).add(AppRole.AUDITOR)
    for grant in grants:
        # Retired grant roles (assignee, app_owner) no longer authorise anything.
        if grant.application_id is not None and grant.role == AppRole.AUDITOR:
            app_roles.setdefault(grant.application_id, set()).add(AppRole.AUDITOR)

    return Principal(
        oid=ident.oid,
        name=ident.name,
        email=ident.email,
        groups=ident.groups,
        global_role=global_role,
        app_roles={k: frozenset(v) for k, v in app_roles.items()},
        auth_mode=settings.auth_mode.value,
    )


def _identity_from_request(request: Request, settings: Settings) -> TokenIdentity:
    if settings.auth_mode is AuthMode.NONE:
        return TokenIdentity(
            "anonymous",
            "Anonymous",
            None,
            frozenset(),
            frozenset({APP_ROLE_SECURITY_ADMIN}),
        )
    if settings.auth_mode is AuthMode.DEV:
        key = request.headers.get(DEV_USER_HEADER, "sec-admin")
        persona = DEV_PERSONAS.get(key)
        if persona is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unknown dev persona")
        return TokenIdentity(persona.oid, persona.name, persona.email, frozenset(persona.groups), frozenset())

    auth = request.headers.get("Authorization", "")
    scheme, _, token = auth.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "missing bearer token", headers={"WWW-Authenticate": "Bearer"}
        )
    try:
        return validate_bearer_token(token, settings)
    except TokenError as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, str(exc), headers={"WWW-Authenticate": "Bearer"}
        ) from exc


def _touch_person(session: Session, ident: TokenIdentity) -> None:
    person = session.get(Person, ident.oid)
    now = utcnow()
    if person is None:
        session.add(Person(entra_oid=ident.oid, display_name=ident.name, email=ident.email, last_seen_at=now))
    elif now - person.last_seen_at > timedelta(hours=1) or person.display_name != ident.name:
        person.display_name = ident.name
        person.email = ident.email
        person.last_seen_at = now
    else:
        return
    session.commit()


def get_principal(
    request: Request,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Principal:
    ident = _identity_from_request(request, settings)
    _touch_person(session, ident)
    principal = resolve_principal(session, ident, settings)
    request.state.principal = principal
    return principal
