"""Identity endpoints: client config, current user (Spec 0015 shape), filter scope and the people directory.

There is no active-role switch: ``POST /api/me/active-role`` is retired (ADR 0031 D6)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from sscc.analytics.dataset import scope_applications
from sscc.authorization.policy import Cap, admin_console, home, pages, require_any
from sscc.config import AuthMode, Settings, get_settings
from sscc.db import get_session
from sscc.domain import ROLE_ORDER, Permission
from sscc.identity.dependencies import get_principal
from sscc.identity.dev import DEV_PERSONAS
from sscc.identity.principal import Principal
from sscc.models import Finding, Person

router = APIRouter(prefix="/api", tags=["identity"])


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


def permissions_payload(principal: Principal) -> dict[str, dict[str, Any]]:
    """Each permission held somewhere: on every live Application (``all``) or on the listed ones."""
    out: dict[str, dict[str, Any]] = {}
    for permission in Permission:
        if not principal.can(permission):
            continue
        scope = principal.applications_for(permission)
        out[permission.value] = {"all": scope is None, "application_ids": sorted(scope or [])}
    return out


def me_payload(session: Session, principal: Principal) -> dict[str, Any]:
    apps = scope_applications(session, principal)
    return {
        "oid": principal.oid,
        "name": principal.name,
        "email": principal.email,
        "roles": [
            {
                "role": g.role,
                "scope_rule": g.scope_rule,
                "application_ids": sorted(g.application_ids),
                "derived": g.derived,
            }
            for g in sorted(principal.grants, key=lambda g: ROLE_ORDER.index(g.role))
        ],
        "permissions": permissions_payload(principal),
        "pages": pages(principal),
        "home": home(principal),
        "admin_console": admin_console(principal),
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


PAGE_PERMISSION = {
    "overview": Permission.VIEW_OVERVIEW,
    "findings": Permission.VIEW_FINDINGS,
    "runs": Permission.VIEW_SCAN_RUNS,
    "reports": Permission.VIEW_REPORTS,
}


@router.get("/scope")
def filter_scope(
    page: str | None = Query(None, pattern=r"^(overview|findings|runs|reports)$"),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Options for a page filter band: Applications in that page's scope (onboarding, To do) and their
    Owners."""
    apps = scope_applications(session, principal, PAGE_PERMISSION[page] if page else None)
    ids = [a.id for a in apps if a.is_onboarded]
    todo = (
        dict(
            session.execute(
                select(Finding.application_id, func.count(Finding.id))
                .where(
                    Finding.application_id.in_(ids), Finding.state == "to_do", Finding.withdrawn_at.is_(None)
                )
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
    """People directory for the Owner editors and the Admin console (holders of maintain_owners /
    manage_access)."""
    require_any(principal, Cap.MAINTAIN_OWNERS, Cap.MANAGE_ACCESS)
    stmt = select(Person).order_by(Person.display_name).limit(25)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Person.display_name.ilike(like), Person.email.ilike(like)))
    return [{"oid": p.entra_oid, "name": p.display_name, "email": p.email} for p in session.scalars(stmt)]
