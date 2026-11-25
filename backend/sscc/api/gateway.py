"""Admin console › 人员 / 角色与权限 (Spec 0015, Spec 0012 「添加用户」, Spec 0013 账号与密码): a Dashboard
Admin manages accounts (initial password, e-mail / name, disabled), role assignments with their data scope,
the Applications a person owns (the same application_owners data as the per-Application editor), personal
permission adjustments and the role defaults. Saved at once, no reason, audited with before / after values. No
endpoint returns a password or its hash."""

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
from sscc.authorization.roles import (
    Adjustments,
    active_grants,
    adjustments_of,
    normalise_role,
    owned_application_ids,
    role_defaults,
)
from sscc.config import AuthMode, Settings, get_settings
from sscc.db import get_session
from sscc.domain import (
    ALL_PERMISSIONS,
    CONFIGURABLE_ROLES,
    GRANTABLE_ROLES,
    LEGACY_ADMIN_ROLES,
    Role,
    ScopeRule,
    locked_for,
)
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
from sscc.identity.dependencies import get_principal
from sscc.identity.passwords import check_password
from sscc.identity.principal import Principal
from sscc.models import (
    Application,
    ApplicationOwner,
    AuthSession,
    LocalCredential,
    Person,
    PersonPermissionOverride,
    RolePermissionSet,
    UserRole,
)
from sscc.ownership.service import OwnershipConflict, set_person_ownership
from sscc.timeutil import utcnow

router = APIRouter(prefix="/api/gateway", tags=["gateway"])


class AddUser(BaseModel):
    account: str = Field(max_length=320)
    display_name: str | None = Field(default=None, max_length=200)
    password: str | None = Field(default=None, max_length=256)


class RoleAssignment(BaseModel):
    role: str = Field(max_length=30)
    scope_rule: str = Field(default=ScopeRule.ALL, max_length=20)
    application_ids: list[str] = Field(default_factory=list, max_length=500)


class AccessChange(BaseModel):
    """Roles granted in the Admin console and the Applications this person owns (Spec 0015 · 人员)."""

    row_version: int
    roles: list[RoleAssignment] = Field(max_length=4)
    owned_application_ids: list[str] | None = Field(default=None, max_length=500)


class Adjustment(BaseModel):
    role: str = Field(max_length=30)
    permission: str = Field(max_length=50)
    granted: bool


class PermissionsChange(BaseModel):
    row_version: int
    adjustments: list[Adjustment] = Field(max_length=100)


class RolePermissions(BaseModel):
    row_version: int
    permissions: list[str] = Field(max_length=50)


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


def _assignments(session: Session, oid: str) -> list[dict[str, Any]]:
    """Granted roles (Dashboard Admin / Admin) with their data scope, in role order."""
    out: dict[str, dict[str, Any]] = {}
    for row in active_grants(session, oid):
        role = normalise_role(row.role)
        if role is None or role in out:
            continue
        selected = role == Role.ADMIN and row.scope_rule == ScopeRule.SELECTED
        out[role] = {
            "role": role,
            "scope_rule": ScopeRule.SELECTED if selected else ScopeRule.ALL,
            "application_ids": sorted(row.application_ids or []) if selected else [],
        }
    return [out[r] for r in GRANTABLE_ROLES if r in out]


def _held_roles(session: Session, oid: str, owned: set[str], adjustments: Adjustments) -> list[str]:
    """Configurable roles this person holds or once held - the only ones that take personal adjustments."""
    once = {
        normalise_role(r) for r in session.scalars(select(UserRole.role).where(UserRole.person_oid == oid))
    }
    held: list[str] = [Role.ADMIN] if Role.ADMIN in once else []
    if owned or Role.APPLICATION_OWNER in adjustments:
        held.append(Role.APPLICATION_OWNER)
    return held


def _user(
    session: Session,
    person: Person,
    credentials: dict[str, LocalCredential] | None = None,
    last_sign_ins: dict[str, datetime | None] | None = None,
) -> dict[str, Any]:
    """One Admin console row. List callers pass preloaded credentials / last sign-ins (no per-row queries)."""
    oid = person.entra_oid
    roles = _assignments(session, oid)
    owned = owned_application_ids(session, oid)
    adjustments = adjustments_of(session, oid)
    current = {r["role"] for r in roles} | ({Role.APPLICATION_OWNER} if owned else set())
    cred = credentials.get(oid) if credentials is not None else session.get(LocalCredential, oid)
    last = last_sign_ins.get(oid) if last_sign_ins is not None else last_sign_in(session, oid)
    return {
        "oid": oid,
        "name": person.display_name,
        "email": person.email,
        "source": person.source,
        "roles": roles,
        "owned_application_ids": sorted(owned),
        "adjustments": adjustments,
        "has_adjustments": any(adjustments.get(r) for r in current),
        "adjustable_roles": _held_roles(session, oid, owned, adjustments),
        "no_role": not current,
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


def _unprocessable(code: str, **extra: Any) -> HTTPException:
    """422 with a code; Owner conflicts also name the Application and its current Owners."""
    return HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {"code": code, **extra} if extra else code)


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
    """Optimistic lock for person edits (iron rule 6) as one conditional UPDATE: of two concurrent edits on
    the same version only one matches. ``people.row_version`` is not a ``version_id_col`` because sign-ins
    refresh ``last_seen_at`` and must not invalidate an open Admin console form."""
    result = session.execute(
        update(Person)
        .where(Person.entra_oid == person.entra_oid, Person.row_version == expected)
        .values(row_version=expected + 1)
    )
    if not isinstance(result, CursorResult) or result.rowcount != 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")


def _catalogue(session: Session) -> dict[str, Any]:
    defaults = role_defaults(session)
    return {
        "permissions": list(ALL_PERMISSIONS),
        "role_defaults": {r: sorted(defaults[r]) for r in CONFIGURABLE_ROLES},
        "locked": {r: sorted(locked_for(r)) for r in CONFIGURABLE_ROLES},
    }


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
        select(Application)
        .where(Application.status != "retired", Application.removed_at.is_(None))
        .order_by(Application.name)
    ).all()
    return {
        "users": [_user(session, p, credentials, last_sign_ins) for p in people],
        "applications": [
            {
                "id": a.id,
                "name": a.name,
                "onboarding_status": a.onboarding_status,
                "onboarded_at": a.onboarded_at,
                "owners": [{"oid": o.person_oid, "name": o.person.display_name} for o in a.owners],
            }
            for a in apps
        ],
        "roles": [*GRANTABLE_ROLES, Role.APPLICATION_OWNER],
        **_catalogue(session),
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
    """Disable / enable an account (ADR 0029 D7, D14). Grants, scope, adjustments and ownership are kept."""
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


# --------------------------------------------------------------------------- roles, scope and ownership


def _validated_roles(session: Session, body: AccessChange) -> dict[str, tuple[str, list[str]]]:
    live = set(
        session.scalars(
            select(Application.id).where(Application.status != "retired", Application.removed_at.is_(None))
        ).all()
    )
    out: dict[str, tuple[str, list[str]]] = {}
    for item in body.roles:
        if item.role == Role.APPLICATION_OWNER:
            continue  # derived from owned_application_ids (ADR 0014)
        if item.role not in GRANTABLE_ROLES:
            raise _unprocessable("unknown_role")
        if item.role == Role.DASHBOARD_ADMIN:
            if item.scope_rule != ScopeRule.ALL:
                raise _unprocessable("scope_rule_invalid")
            out[item.role] = (ScopeRule.ALL, [])
            continue
        if item.scope_rule not in (ScopeRule.ALL, ScopeRule.SELECTED):
            raise _unprocessable("scope_rule_invalid")
        ids = sorted(set(item.application_ids)) if item.scope_rule == ScopeRule.SELECTED else []
        if item.scope_rule == ScopeRule.SELECTED and not ids:
            raise _unprocessable("selected_requires_applications")
        if any(a not in live for a in ids):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown application")
        out[item.role] = (item.scope_rule, ids)
    return out


def _access_state(session: Session, oid: str) -> dict[str, Any]:
    return {
        "roles": _assignments(session, oid),
        "owned_application_ids": sorted(owned_application_ids(session, oid)),
    }


def _apply_roles(
    session: Session, principal: Principal, oid: str, wanted: dict[str, tuple[str, list[str]]]
) -> None:
    now = utcnow()
    kept: set[str] = set()
    for row in active_grants(session, oid):
        role = normalise_role(row.role)
        if role is not None and role == row.role and role in wanted and role not in kept:
            kept.add(role)
            rule, ids = wanted[role]
            if (row.scope_rule, sorted(row.application_ids or [])) != (rule, ids):
                row.scope_rule, row.application_ids = rule, ids
                row.row_version += 1
            continue
        row.revoked_at, row.revoked_by = now, principal.name  # dropped, duplicate or legacy code
    for role, (rule, ids) in wanted.items():
        if role not in kept:
            session.add(
                UserRole(
                    person_oid=oid,
                    role=role,
                    scope_rule=rule,
                    application_ids=ids,
                    granted_by=principal.name,
                    created_at=now,
                )
            )


@router.put("/users/{oid}/access")
def change_access(
    oid: str,
    body: AccessChange,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Roles with their scope plus the Applications this person owns; saved at once, all-or-nothing."""
    require(principal, Cap.MANAGE_ACCESS)
    person = _person(session, oid)
    if body.row_version != person.row_version:
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    wanted = _validated_roles(session, body)
    if oid == principal.oid and Role.DASHBOARD_ADMIN not in wanted and principal.is_dashboard_admin:
        raise _unprocessable("cannot_remove_own_admin_role")
    if Role.DASHBOARD_ADMIN not in wanted:
        _guard_last_admin(session, settings, oid)
    before = _access_state(session, oid)
    _claim_version(session, person, body.row_version)
    _apply_roles(session, principal, oid, wanted)
    changed_apps: list[str] = []
    if body.owned_application_ids is not None:
        try:
            changed_apps = set_person_ownership(
                session, principal, person, body.owned_application_ids, source="admin_console"
            )
        except KeyError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown application") from exc
        except OwnershipConflict as exc:
            raise _unprocessable(
                exc.code,
                application_id=exc.application_id,
                application_name=exc.application_name,
                owners=exc.owners,
            ) from exc
    session.flush()
    _ensure_admin_left(session, settings)
    after = _access_state(session, oid)
    if after != before:
        audit.record(
            session,
            principal,
            "access.changed",
            "person",
            oid,
            before=before,
            after=after,
            details={
                "name": person.display_name,
                "before": before,
                "after": after,
                "owners_changed": changed_apps,
            },
        )
    session.commit()
    return _user(session, person)


# --------------------------------------------------------------------- personal adjustments and role defaults


def _check_adjustable(role: str, permission: str) -> None:
    if role == Role.DASHBOARD_ADMIN:
        raise _unprocessable("role_locked")
    if role not in CONFIGURABLE_ROLES:
        raise _unprocessable("unknown_role")
    if permission not in ALL_PERMISSIONS:
        raise _unprocessable("unknown_permission")
    if permission in locked_for(role):
        raise _unprocessable("permission_locked")


@router.put("/users/{oid}/permissions")
def change_permissions(
    oid: str,
    body: PermissionsChange,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Personal adjustments (ADR 0033 D7): the whole set for this person; items equal to the default are
    dropped."""
    require(principal, Cap.MANAGE_ACCESS)
    person = _person(session, oid)
    if body.row_version != person.row_version:
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    before = adjustments_of(session, oid)
    held = _held_roles(session, oid, owned_application_ids(session, oid), before)
    defaults = role_defaults(session)
    wanted: Adjustments = {}
    for item in body.adjustments:
        _check_adjustable(item.role, item.permission)
        if item.role not in held:
            raise _unprocessable("role_not_held")
        if (item.permission in defaults[item.role]) != item.granted:
            wanted.setdefault(item.role, {})[item.permission] = item.granted
    _claim_version(session, person, body.row_version)
    for row in list(
        session.scalars(select(PersonPermissionOverride).where(PersonPermissionOverride.person_oid == oid))
    ):
        session.delete(row)
    session.flush()
    now = utcnow()
    for role, perms in wanted.items():
        for permission, granted in perms.items():
            session.add(
                PersonPermissionOverride(
                    person_oid=oid,
                    role=role,
                    permission=permission,
                    granted=granted,
                    updated_by=principal.name,
                    updated_at=now,
                )
            )
    session.flush()
    if before != wanted:
        audit.record(
            session,
            principal,
            "access.person_permissions_changed",
            "person",
            oid,
            before=before,
            after=wanted,
            details={"name": person.display_name, "before": before, "after": wanted},
        )
    session.commit()
    return _user(session, person)


def _role_holders(session: Session, role: str) -> set[str]:
    if role == Role.ADMIN:
        return set(
            session.scalars(
                select(UserRole.person_oid).where(
                    UserRole.revoked_at.is_(None), UserRole.role.in_((Role.ADMIN, *LEGACY_ADMIN_ROLES))
                )
            ).all()
        )
    return set(
        session.scalars(
            select(ApplicationOwner.person_oid)
            .join(Application, Application.id == ApplicationOwner.application_id)
            .where(Application.status != "retired", Application.removed_at.is_(None))
        ).all()
    )


def _role_row(session: Session, role: str) -> dict[str, Any]:
    if role == Role.DASHBOARD_ADMIN:
        return {
            "role": role,
            "permissions": list(ALL_PERMISSIONS),
            "locked": list(ALL_PERMISSIONS),
            "editable": False,
            "holders": len(active_admin_oids(session)),
            "adjusted": 0,
            "row_version": 0,
        }
    stored = session.get(RolePermissionSet, role)
    holders = _role_holders(session, role)
    adjusted = set(
        session.scalars(
            select(PersonPermissionOverride.person_oid).where(PersonPermissionOverride.role == role)
        ).all()
    )
    return {
        "role": role,
        "permissions": sorted(role_defaults(session)[role]),
        "locked": sorted(locked_for(role)),
        "editable": True,
        "holders": len(holders),
        "adjusted": len(adjusted & holders),
        "row_version": stored.row_version if stored else 0,
    }


@router.get("/roles")
def list_roles(
    principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> dict[str, Any]:
    require(principal, Cap.MANAGE_ACCESS)
    roles = [_role_row(session, r) for r in (*GRANTABLE_ROLES, Role.APPLICATION_OWNER)]
    return {"roles": roles, **_catalogue(session)}


@router.put("/roles/{role}/permissions")
def change_role_permissions(
    role: str,
    body: RolePermissions,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Role defaults (ADR 0034 D2): saved at once, no reason; personally adjusted items keep their value."""
    require(principal, Cap.MANAGE_ACCESS)
    if role == Role.DASHBOARD_ADMIN:
        raise _unprocessable("role_locked")
    if role not in CONFIGURABLE_ROLES:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    wanted = sorted(set(body.permissions))
    for permission in wanted:
        _check_adjustable(role, permission)
    stored = session.get(RolePermissionSet, role)
    if body.row_version != (stored.row_version if stored else 0):
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    before = sorted(role_defaults(session)[role])
    if stored is None:
        session.add(
            RolePermissionSet(role=role, permissions=wanted, updated_by=principal.name, row_version=1)
        )
    elif before != wanted:
        stored.permissions = wanted
        stored.updated_by = principal.name
        stored.row_version += 1
    session.flush()
    if before != wanted:
        audit.record(
            session,
            principal,
            "access.role_permissions_changed",
            "role",
            role,
            before=before,
            after=wanted,
            details={"role": role, "before": before, "after": wanted},
        )
    session.commit()
    return _role_row(session, role)
