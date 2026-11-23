"""Auth Gateway (Spec 0010 §角色与权限, Spec 0012 「添加用户」, Spec 0013 账号与密码): Dashboard Admin manages
roles, page bundles, Application Scope and accounts (initial password, e-mail / name, disabled). Application
Owner comes from application_owners and is shown read-only. No endpoint returns a password or its hash."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.authorization.policy import Cap, require
from sscc.config import AuthMode, Settings, get_settings
from sscc.db import get_session
from sscc.domain import BUSINESS_PAGES, GRANTABLE_ROLES, ROLE_PAGES, Role
from sscc.identity.accounts import AccountError, name_from_email, parse_account
from sscc.identity.credentials import (
    INITIAL,
    active_admin_oids,
    clear_account_lock,
    last_sign_in,
    new_person_oid,
    password_status,
    revoke_sessions,
    set_password,
)
from sscc.identity.dependencies import effective_roles, get_principal
from sscc.identity.passwords import check_password
from sscc.identity.principal import Principal
from sscc.models import Application, AuthSession, LocalCredential, Person, UserAccess, UserRole
from sscc.timeutil import utcnow

router = APIRouter(prefix="/api/gateway", tags=["gateway"])


class AddUser(BaseModel):
    account: str = Field(max_length=320)
    display_name: str | None = Field(default=None, max_length=200)
    password: str | None = Field(default=None, max_length=256)


class AccessChange(BaseModel):
    row_version: int = 0
    roles: list[str] = Field(max_length=4)
    pages: list[str] | None = None
    scope_all: bool = True
    application_ids: list[str] = Field(default_factory=list, max_length=500)


class PasswordSet(BaseModel):
    row_version: int = 0  # credential row_version; 0 when no password is set yet
    password: str = Field(max_length=256)


class AccountChange(BaseModel):
    row_version: int
    email: str | None = Field(default=None, max_length=320)
    display_name: str | None = Field(default=None, max_length=200)


class StatusChange(BaseModel):
    row_version: int
    enabled: bool


def _user(
    session: Session,
    person: Person,
    credentials: dict[str, LocalCredential] | None = None,
    last_sign_ins: dict[str, datetime | None] | None = None,
) -> dict[str, Any]:
    """One Auth Gateway row. List callers pass preloaded credentials / last sign-ins (no per-row queries)."""
    roles, owned = effective_roles(session, person.entra_oid)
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
    oid = person.entra_oid
    cred = credentials.get(oid) if credentials is not None else session.get(LocalCredential, oid)
    last = last_sign_ins.get(oid) if last_sign_ins is not None else last_sign_in(session, oid)
    return {
        "oid": person.entra_oid,
        "name": person.display_name,
        "email": person.email,
        "source": person.source,
        "roles": sorted(roles),
        "granted_roles": grants,
        "owned_applications": sorted(owned),
        "pages": access.pages if access and access.pages is not None else None,
        "scope_all": access.scope_all if access else True,
        "application_ids": list(access.application_ids or []) if access else [],
        "access_row_version": access.row_version if access else 0,
        "no_role": not roles,
        "status": "disabled" if person.disabled_at else "active",
        "disabled_at": person.disabled_at,
        "disabled_by": person.disabled_by,
        "password_status": password_status(cred),
        "password_set_at": cred.set_at if cred else None,
        "password_set_by": cred.set_by if cred else None,
        "password_expires_at": cred.expires_at if cred and cred.kind == INITIAL else None,
        "credential_row_version": cred.row_version if cred else 0,
        "last_sign_in_at": last,
        "row_version": person.row_version,
    }


def _person(session: Session, oid: str) -> Person:
    person = session.get(Person, oid)
    if person is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    return person


def _account(raw: str, settings: Settings) -> str:
    try:
        return parse_account(raw, settings.auth_domain)
    except AccountError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, exc.code) from exc


def _email_taken(session: Session, email: str, other_than: str | None = None) -> bool:
    stmt = select(Person.entra_oid).where(func.lower(Person.email) == email.lower())
    if other_than:
        stmt = stmt.where(Person.entra_oid != other_than)
    return session.scalars(stmt).first() is not None


def _guard_last_admin(session: Session, settings: Settings, oid: str) -> None:
    """ADR 0029 D14: keep one enabled Dashboard Admin. Only enforced in ``password`` mode, where grants are
    the sole source of the role (Entra app roles / dev personas can hold it elsewhere)."""
    if settings.auth_mode is not AuthMode.PASSWORD:
        return
    admins = active_admin_oids(session)
    if oid in admins and not admins - {oid}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "last_admin")


def _ensure_admin_left(session: Session, settings: Settings) -> None:
    """Re-check D14 after the change is flushed, so two admins disabling each other at once cannot both pass
    the guard; the failing request rolls back."""
    if settings.auth_mode is AuthMode.PASSWORD:
        session.flush()
        if not active_admin_oids(session):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "last_admin")


def _claim_version(session: Session, person: Person, expected: int) -> None:
    """Optimistic lock for account edits (iron rule 6) as one conditional UPDATE: of two concurrent edits on
    the same version only one matches. ``people.row_version`` is not a ``version_id_col`` because sign-ins
    refresh ``last_seen_at`` and must not invalidate an open Auth Gateway form."""
    result = session.execute(
        update(Person)
        .where(Person.entra_oid == person.entra_oid, Person.row_version == expected)
        .values(row_version=expected + 1)
    )
    if not isinstance(result, CursorResult) or result.rowcount != 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")


@router.get("/users")
def list_users(
    q: str = Query("", max_length=100),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    require(principal, Cap.MANAGE_ACCESS)
    stmt = select(Person).order_by(Person.display_name)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Person.display_name.ilike(like), Person.email.ilike(like)))
    people = [p for p in session.scalars(stmt) if not p.entra_oid.startswith(("anonymous", "system"))]
    credentials = {c.person_oid: c for c in session.scalars(select(LocalCredential))}
    last_sign_ins: dict[str, datetime | None] = dict(
        session.execute(
            select(AuthSession.person_oid, func.max(AuthSession.created_at)).group_by(AuthSession.person_oid)
        )
        .tuples()
        .all()
    )
    apps = session.scalars(
        select(Application).where(Application.status != "retired").order_by(Application.name)
    ).all()
    return {
        "users": [_user(session, p, credentials, last_sign_ins) for p in people],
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
    email = _account(body.account, settings)
    if body.password is None and settings.auth_mode is AuthMode.PASSWORD:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "password_required")
    if body.password is not None and settings.auth_mode is AuthMode.ENTRA:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "password_not_supported")
    if _email_taken(session, email):
        raise HTTPException(status.HTTP_409_CONFLICT, "user_exists")
    if body.password is not None:
        check_password(body.password, email, min_length=settings.password_min_length)
    name = (body.display_name or "").strip() or name_from_email(email)
    now = utcnow()
    person = Person(
        entra_oid=new_person_oid(),
        display_name=name,
        email=email,
        source="gateway",
        added_by=principal.name,
        added_at=now,
        last_seen_at=now,
    )
    session.add(person)
    session.flush()
    audit.record(
        session,
        principal,
        "access.user_added",
        "person",
        person.entra_oid,
        details={"email": email, "name": name, "initial_password_set": body.password is not None},
    )
    if body.password is not None:
        cred = set_password(
            session, settings, person.entra_oid, body.password, kind=INITIAL, set_by=principal.name
        )
        audit.record(
            session,
            principal,
            "access.password_set",
            "person",
            person.entra_oid,
            details={"email": email, "reason": "created", "expires_at": cred.expires_at},
        )
    session.commit()
    return _user(session, person)


@router.put("/users/{oid}/password")
def set_user_password(
    oid: str,
    body: PasswordSet,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Set or reset an initial password (ADR 0029 D3 / D6): the person's sessions end, a sign-in lock is
    lifted and the next sign-in must choose a new password. The plaintext is never returned."""
    require(principal, Cap.MANAGE_ACCESS)
    if settings.auth_mode is AuthMode.ENTRA:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    person = _person(session, oid)
    if oid == principal.oid:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "use_change_password")
    if not person.email:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "email_required")
    cred = session.get(LocalCredential, oid)
    if body.row_version != (cred.row_version if cred else 0):
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    check_password(body.password, person.email, min_length=settings.password_min_length)
    reason = "reset" if cred else "set"
    cred = set_password(session, settings, oid, body.password, kind=INITIAL, set_by=principal.name)
    ended = revoke_sessions(session, oid, "password_reset")
    clear_account_lock(session, settings, person.email)
    audit.record(
        session,
        principal,
        "access.password_set",
        "person",
        oid,
        details={
            "email": person.email,
            "reason": reason,
            "expires_at": cred.expires_at,
            "sessions_ended": ended,
        },
    )
    session.commit()
    return _user(session, person)


@router.patch("/users/{oid}")
def change_account(
    oid: str,
    body: AccountChange,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Change a person's e-mail (= sign-in account) or name (ADR 0029 D4). An e-mail change ends sessions."""
    require(principal, Cap.MANAGE_ACCESS)
    person = _person(session, oid)
    if body.row_version != person.row_version:
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    before = {"email": person.email, "name": person.display_name}
    email = person.email
    if body.email is not None:
        email = _account(body.email, settings)
        if email != person.email:
            if person.source == "entra":
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "email_managed_by_entra")
            if _email_taken(session, email, other_than=oid):
                raise HTTPException(status.HTTP_409_CONFLICT, "user_exists")
    name = person.display_name
    if body.display_name is not None:
        name = body.display_name.strip()
        if not name:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "name_required")
    after = {"email": email, "name": name}
    if after == before:
        return _user(session, person)
    _claim_version(session, person, body.row_version)
    ended = 0
    if email != person.email:
        # An admin editing their own e-mail keeps the current session, now under the new address.
        keep = principal.session_id if oid == principal.oid else None
        ended = revoke_sessions(session, oid, "email_changed", keep=keep)
        own = session.get(AuthSession, keep) if keep else None
        if own is not None and email:
            own.email = email
    person.email, person.display_name = email, name
    audit.record(
        session,
        principal,
        "access.user_updated",
        "person",
        oid,
        before=before,
        after=after,
        details={"before": before, "after": after, "sessions_ended": ended},
    )
    session.commit()
    return _user(session, person)


@router.put("/users/{oid}/status")
def change_status(
    oid: str,
    body: StatusChange,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Disable / enable an account (ADR 0029 D7, D14). Grants, pages, Scope and ownership are kept."""
    require(principal, Cap.MANAGE_ACCESS)
    person = _person(session, oid)
    if body.row_version != person.row_version:
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    if body.enabled == (person.disabled_at is None):
        return _user(session, person)
    if not body.enabled:
        if oid == principal.oid:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "cannot_disable_self")
        _guard_last_admin(session, settings, oid)
        _claim_version(session, person, body.row_version)
        person.disabled_at, person.disabled_by = utcnow(), principal.name
        _ensure_admin_left(session, settings)
        ended = revoke_sessions(session, oid, "disabled")
        action, details = "access.user_disabled", {"email": person.email, "sessions_ended": ended}
    else:
        _claim_version(session, person, body.row_version)
        person.disabled_at, person.disabled_by = None, None
        action, details = "access.user_enabled", {"email": person.email}
    audit.record(session, principal, action, "person", oid, details=details)
    session.commit()
    return _user(session, person)


@router.put("/users/{oid}/access")
def change_access(
    oid: str,
    body: AccessChange,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    require(principal, Cap.MANAGE_ACCESS)
    person = _person(session, oid)
    roles = [r for r in dict.fromkeys(body.roles) if r != Role.APPLICATION_OWNER]
    unknown = [r for r in roles if r not in GRANTABLE_ROLES]
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"unknown roles: {unknown}")
    if body.pages is not None and any(p not in BUSINESS_PAGES for p in body.pages):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unknown page")
    if oid == principal.oid and Role.DASHBOARD_ADMIN not in roles and Role.DASHBOARD_ADMIN in principal.roles:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "cannot_remove_own_admin_role")
    if Role.DASHBOARD_ADMIN not in roles:
        _guard_last_admin(session, settings, oid)
    known_apps = set(session.scalars(select(Application.id)).all())
    if any(a not in known_apps for a in body.application_ids):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unknown application")
    access = session.get(UserAccess, oid)
    current_version = access.row_version if access else 0
    if body.row_version != current_version:
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    keys = ("granted_roles", "pages", "scope_all", "application_ids")
    before = _user(session, person)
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
    _ensure_admin_left(session, settings)
    after = _user(session, person)
    audit.record(
        session,
        principal,
        "access.changed",
        "person",
        oid,
        before={k: before[k] for k in keys},
        after={k: after[k] for k in keys},
        details={
            "name": person.display_name,
            "before": {k: before[k] for k in keys},
            "after": {k: after[k] for k in keys},
        },
    )
    session.commit()
    return after
