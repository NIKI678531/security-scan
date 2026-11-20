"""Auth Gateway (Spec 0010 §角色与权限, Spec 0012 §权限门户「添加用户」): Dashboard Admin manages roles, page
bundles and Application Scope. Application Owner comes from application_owners and is shown read-only."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.authorization.policy import Cap, require
from sscc.config import Settings, get_settings
from sscc.db import get_session
from sscc.domain import BUSINESS_PAGES, GRANTABLE_ROLES, ROLE_PAGES, Role
from sscc.identity.accounts import AccountError, load_test_accounts, name_from_email, parse_account
from sscc.identity.dependencies import effective_roles, get_principal
from sscc.identity.principal import Principal
from sscc.models import Application, Person, UserAccess, UserRole
from sscc.timeutil import utcnow

router = APIRouter(prefix="/api/gateway", tags=["gateway"])


class AddUser(BaseModel):
    account: str = Field(max_length=320)
    display_name: str | None = Field(default=None, max_length=200)


class AccessChange(BaseModel):
    row_version: int = 0
    roles: list[str] = Field(max_length=4)
    pages: list[str] | None = None
    scope_all: bool = True
    application_ids: list[str] = Field(default_factory=list, max_length=500)


def _user(session: Session, settings: Settings, person: Person) -> dict[str, Any]:
    accounts = load_test_accounts(settings)
    idp = (
        frozenset(accounts[person.email].roles) if person.email and person.email in accounts else frozenset()
    )
    roles, owned = effective_roles(session, person.entra_oid, idp)
    access = session.get(UserAccess, person.entra_oid)
    grants = sorted(
        r
        for r in session.scalars(
            select(UserRole.role).where(
                UserRole.person_oid == person.entra_oid, UserRole.revoked_at.is_(None)
            )
        ).all()
        if r in GRANTABLE_ROLES
    )
    return {
        "oid": person.entra_oid,
        "name": person.display_name,
        "email": person.email,
        "source": person.source,
        "roles": sorted(roles),
        "granted_roles": grants,
        "bootstrap_roles": sorted(idp),
        "owned_applications": sorted(owned),
        "pages": access.pages if access and access.pages is not None else None,
        "scope_all": access.scope_all if access else True,
        "application_ids": list(access.application_ids or []) if access else [],
        "row_version": access.row_version if access else 0,
        "no_role": not roles,
    }


@router.get("/users")
def list_users(
    q: str = Query("", max_length=100),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    require(principal, Cap.MANAGE_ACCESS)
    stmt = select(Person).order_by(Person.display_name)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Person.display_name.ilike(like), Person.email.ilike(like)))
    people = [p for p in session.scalars(stmt) if not p.entra_oid.startswith(("anonymous", "system"))]
    apps = session.scalars(
        select(Application).where(Application.status != "retired").order_by(Application.name)
    ).all()
    return {
        "users": [_user(session, settings, p) for p in people],
        "applications": [
            {
                "id": a.id,
                "name": a.name,
                "onboarding_status": a.onboarding_status,
                "onboarded_at": a.onboarded_at,
            }
            for a in apps
        ],
        "roles": list(GRANTABLE_ROLES) + [Role.APPLICATION_OWNER],
        "pages": list(BUSINESS_PAGES),
        "role_pages": {k: list(v) for k, v in ROLE_PAGES.items()},
    }


@router.post("/users", status_code=status.HTTP_201_CREATED)
def add_user(
    body: AddUser,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    require(principal, Cap.MANAGE_ACCESS)
    try:
        email = parse_account(body.account, settings.auth_domain)
    except AccountError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, exc.code) from exc
    if session.scalars(select(Person).where(Person.email == email)).first() is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "user_exists")
    name = (body.display_name or "").strip() or name_from_email(email)
    person = Person(
        entra_oid=f"gateway:{email}",
        display_name=name,
        email=email,
        source="gateway",
        added_by=principal.name,
        added_at=utcnow(),
        last_seen_at=utcnow(),
    )
    session.add(person)
    session.flush()
    audit.record(
        session,
        principal,
        "access.user_added",
        "person",
        person.entra_oid,
        details={"email": email, "name": name},
    )
    session.commit()
    return _user(session, settings, person)


@router.put("/users/{oid}/access")
def change_access(
    oid: str,
    body: AccessChange,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    require(principal, Cap.MANAGE_ACCESS)
    person = session.get(Person, oid)
    if person is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    roles = [r for r in dict.fromkeys(body.roles) if r != Role.APPLICATION_OWNER]
    unknown = [r for r in roles if r not in GRANTABLE_ROLES]
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"unknown roles: {unknown}")
    if body.pages is not None and any(p not in BUSINESS_PAGES for p in body.pages):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unknown page")
    if oid == principal.oid and Role.DASHBOARD_ADMIN not in roles and Role.DASHBOARD_ADMIN in principal.roles:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "cannot_remove_own_admin_role")
    known_apps = set(session.scalars(select(Application.id)).all())
    if any(a not in known_apps for a in body.application_ids):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unknown application")
    access = session.get(UserAccess, oid)
    current_version = access.row_version if access else 0
    if body.row_version != current_version:
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    before = _user(session, settings, person)
    now = utcnow()
    active = list(
        session.scalars(select(UserRole).where(UserRole.person_oid == oid, UserRole.revoked_at.is_(None)))
    )
    for grant in active:
        if grant.role not in roles:
            grant.revoked_at, grant.revoked_by = now, principal.name
    held = {g.role for g in active}
    for role in roles:
        if role not in held:
            session.add(UserRole(person_oid=oid, role=role, granted_by=principal.name, created_at=now))
    all_pages = set(BUSINESS_PAGES)
    pages = None if body.pages is None or set(body.pages) == all_pages else sorted(set(body.pages))
    if access is None:
        access = UserAccess(person_oid=oid, updated_by=principal.name)
        session.add(access)
    access.pages = pages
    access.scope_all = body.scope_all
    access.application_ids = [] if body.scope_all else sorted(set(body.application_ids))
    access.updated_by = principal.name
    access.updated_at = now
    session.flush()
    after = _user(session, settings, person)
    audit.record(
        session,
        principal,
        "access.changed",
        "person",
        oid,
        before={k: before[k] for k in ("granted_roles", "pages", "scope_all", "application_ids")},
        after={k: after[k] for k in ("granted_roles", "pages", "scope_all", "application_ids")},
        details={
            "name": person.display_name,
            "before": {k: before[k] for k in ("granted_roles", "pages", "scope_all", "application_ids")},
            "after": {k: after[k] for k in ("granted_roles", "pages", "scope_all", "application_ids")},
        },
    )
    session.commit()
    return after
