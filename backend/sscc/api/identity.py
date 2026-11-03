"""Identity endpoints: client config, current user and the people directory."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from sscc.authorization.policy import global_capabilities, require_view
from sscc.config import AuthMode, Settings, get_settings
from sscc.db import get_session
from sscc.identity.dependencies import get_principal
from sscc.identity.dev import DEV_PERSONAS
from sscc.identity.principal import Principal
from sscc.models import Assignment, Finding, Person
from sscc.schemas import ClientConfigOut, DevPersonaOut, MeOut, PersonOut

router = APIRouter(prefix="/api", tags=["identity"])


@router.get("/config", response_model=ClientConfigOut)
def client_config(settings: Settings = Depends(get_settings)) -> ClientConfigOut:
    dev = settings.auth_mode is AuthMode.DEV
    return ClientConfigOut(
        auth_mode=settings.auth_mode.value,
        environment=settings.environment.value,
        entra_tenant_id=settings.entra_tenant_id or None,
        entra_client_id=settings.entra_spa_client_id or None,
        entra_api_scope=f"{settings.entra_api_audience}/access_as_user"
        if settings.entra_api_audience
        else None,
        dev_personas=[
            DevPersonaOut(key=p.key, name=p.name, description=p.description) for p in DEV_PERSONAS.values()
        ]
        if dev
        else [],
    )


@router.get("/me", response_model=MeOut)
def me(principal: Principal = Depends(get_principal)) -> MeOut:
    return MeOut(
        oid=principal.oid,
        name=principal.name,
        email=principal.email,
        global_role=principal.global_role.value,
        app_roles={k: sorted(v) for k, v in principal.app_roles.items()},
        capabilities=global_capabilities(principal),
        auth_mode=principal.auth_mode,
    )


@router.get("/people", response_model=list[PersonOut])
def people(
    q: str = Query(default="", max_length=100),
    application_id: str | None = Query(default=None, max_length=64),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> list[PersonOut]:
    stmt = select(Person).order_by(Person.display_name).limit(25)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Person.display_name.ilike(like), Person.email.ilike(like)))
    if application_id:
        require_view(principal, application_id)
        # Suggest people already working on this application first.
        known = (
            select(Assignment.assignee_oid)
            .join(Finding, Finding.id == Assignment.finding_id)
            .where(Finding.application_id == application_id)
        )
        prioritised = list(session.scalars(stmt.where(Person.entra_oid.in_(known))))
        rest = [p for p in session.scalars(stmt) if p not in prioritised]
        return [
            PersonOut(oid=p.entra_oid, name=p.display_name, email=p.email) for p in (prioritised + rest)[:25]
        ]
    return [PersonOut(oid=p.entra_oid, name=p.display_name, email=p.email) for p in session.scalars(stmt)]
