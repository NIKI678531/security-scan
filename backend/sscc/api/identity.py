"""Identity endpoints: client config, current user, role switch, filter scope and the people directory."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from sscc.analytics.dataset import scope_applications
from sscc.audit import service as audit
from sscc.authorization.policy import Cap, capabilities, require
from sscc.config import AuthMode, Settings, get_settings
from sscc.db import get_session
from sscc.domain import ROLE_ORDER, Page
from sscc.identity.dependencies import AccessNotGranted, Identity, build_principal, get_principal
from sscc.identity.dev import DEV_PERSONAS
from sscc.identity.principal import Principal
from sscc.models import Finding, Person

router = APIRouter(prefix="/api", tags=["identity"])


class RoleSwitch(BaseModel):
    role: str


@router.get("/config")
def client_config(settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    return {
        "auth_mode": settings.auth_mode.value,
        "environment": settings.environment.value,
        "domain": settings.auth_domain,
        "entra_tenant_id": settings.entra_tenant_id or None,
        "entra_client_id": settings.entra_spa_client_id or None,
        "entra_api_scope": f"{settings.entra_api_audience}/access_as_user"
        if settings.entra_api_audience
        else None,
        "dev_personas": [
            {"key": p.key, "name": p.name, "description": p.description} for p in DEV_PERSONAS.values()
        ]
        if settings.auth_mode is AuthMode.DEV
        else [],
    }


def me_payload(session: Session, principal: Principal) -> dict[str, Any]:
    apps = scope_applications(session, principal)
    return {
        "oid": principal.oid,
        "name": principal.name,
        "email": principal.email,
        "roles": [r for r in ROLE_ORDER if r in principal.roles],
        "active_role": principal.active_role,
        "pages": list(principal.pages),
        "home": Page.APPLICATIONS
        if principal.active_role == "application_owner"
        else (principal.pages[0] if principal.pages else None),
        "gateway": Cap.MANAGE_ACCESS.value in capabilities(principal),
        "capabilities": capabilities(principal),
        "scope": {"all": principal.scope_all, "application_ids": sorted(principal.scope)},
        "applications": [
            {
                "id": a.id,
                "name": a.name,
                "onboarding_status": a.onboarding_status,
                "onboarded_at": a.onboarded_at,
            }
            for a in apps
        ],
        "auth_mode": principal.auth_mode,
        "session_expires_at": principal.session_expires_at,
    }


@router.get("/me")
def me(
    principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> dict[str, Any]:
    return me_payload(session, principal)


@router.post("/me/active-role")
def switch_role(
    body: RoleSwitch,
    request: Request,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Multi-role users switch view; navigation, pages and Application Scope are recomputed (Spec 0010)."""
    if body.role not in principal.roles:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "role not held")
    ident = Identity(principal.oid, principal.name, principal.email, frozenset(), principal.auth_mode)
    try:
        switched = build_principal(session, _with_idp_roles(ident, principal), body.role, settings)
    except AccessNotGranted as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "access_not_granted") from exc
    audit.record(
        session,
        switched,
        "me.role_switched",
        "person",
        principal.oid,
        details={"from": principal.active_role, "to": switched.active_role},
    )
    session.commit()
    return me_payload(session, switched)


def _with_idp_roles(ident: Identity, principal: Principal) -> Identity:
    """Keep IdP / test-account roles when rebuilding the principal for another view."""
    return Identity(
        ident.oid,
        ident.name,
        ident.email,
        frozenset(principal.roles - {"application_owner"}),
        ident.auth_mode,
    )


@router.get("/scope")
def filter_scope(
    principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> dict[str, Any]:
    """Options for every page filter band: Applications in scope (onboarding, To do) and their Owners."""
    apps = scope_applications(session, principal)
    ids = [a.id for a in apps if a.is_onboarded]
    todo = (
        dict(
            session.execute(
                select(Finding.application_id, func.count(Finding.id))
                .where(Finding.application_id.in_(ids), Finding.state == "to_do")
                .group_by(Finding.application_id)
            ).all()
        )
        if ids
        else {}
    )
    owners: dict[str, dict[str, Any]] = {}
    for a in apps:
        for o in a.owners:
            owners.setdefault(o.person_oid, {"oid": o.person_oid, "name": o.person.display_name})
    return {
        "applications": [
            {
                "id": a.id,
                "name": a.name,
                "onboarding_status": a.onboarding_status,
                "onboarded_at": a.onboarded_at,
                "to_do": todo.get(a.id, 0) if a.is_onboarded else None,
                "owners": [o.person_oid for o in a.owners],
            }
            for a in apps
        ],
        "owners": sorted(owners.values(), key=lambda o: o["name"]),
    }


@router.get("/people")
def people(
    q: str = Query(default="", max_length=100),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> list[dict[str, Any]]:
    """People directory for the Owner editor and the Auth Gateway - Dashboard Admin only."""
    require(principal, Cap.MAINTAIN_APPLICATION)
    stmt = select(Person).order_by(Person.display_name).limit(25)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Person.display_name.ilike(like), Person.email.ilike(like)))
    return [{"oid": p.entra_oid, "name": p.display_name, "email": p.email} for p in session.scalars(stmt)]
