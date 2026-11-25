"""Role assignments → effective permissions and data scope (Spec 0015 §授权).

* Dashboard Admin: every permission on every live Application (not adjustable).
* Admin: ``role_permission_sets['admin']`` ± this person's adjustments; scope ``all`` or ``selected``.
* Application Owner: ``role_permission_sets['application_owner']`` ± adjustments, never ``manage_access`` /
  ``maintain_application`` / ``maintain_owners``; scope = the live Applications this person owns.

Everything is read per request, so a change of role defaults, adjustments, ownership or scope applies on the
next request. Removed or retired Applications are outside every scope, including ``all``.
"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from sscc.domain import (
    ALL_PERMISSIONS,
    CONFIGURABLE_ROLES,
    DEFAULT_ROLE_PERMISSIONS,
    GRANTABLE_ROLES,
    LEGACY_ADMIN_ROLES,
    Role,
    ScopeRule,
    locked_for,
)
from sscc.identity.principal import Grant
from sscc.models import (
    Application,
    ApplicationOwner,
    PersonPermissionOverride,
    RolePermissionSet,
    UserRole,
)

Adjustments = dict[str, dict[str, bool]]  # role → permission → granted


def normalise_role(role: str) -> str | None:
    """Current role code for a stored / IdP role; legacy IT Head and Security Admin are Admin (ADR 0031
    D12)."""
    if role in LEGACY_ADMIN_ROLES:
        return Role.ADMIN
    return role if role in GRANTABLE_ROLES else None


def role_defaults(session: Session) -> dict[str, frozenset[str]]:
    """Stored permissions of each configurable role; the code default where no row exists yet."""
    stored = {r.role: r.permissions for r in session.scalars(select(RolePermissionSet))}
    out: dict[str, frozenset[str]] = {}
    for role in CONFIGURABLE_ROLES:
        perms = stored.get(role, list(DEFAULT_ROLE_PERMISSIONS[role]))
        out[role] = frozenset(p for p in perms if p in ALL_PERMISSIONS) - locked_for(role)
    return out


def adjustments_of(session: Session, oid: str) -> Adjustments:
    out: Adjustments = defaultdict(dict)
    for row in session.scalars(
        select(PersonPermissionOverride).where(PersonPermissionOverride.person_oid == oid)
    ):
        out[row.role][row.permission] = row.granted
    return dict(out)


def effective(role: str, defaults: dict[str, frozenset[str]], adjustments: Adjustments) -> frozenset[str]:
    if role == Role.DASHBOARD_ADMIN:
        return frozenset(ALL_PERMISSIONS)
    perms = set(defaults.get(role, frozenset()))
    for permission, granted in adjustments.get(role, {}).items():
        if granted:
            perms.add(permission)
        else:
            perms.discard(permission)
    return frozenset(p for p in perms if p in ALL_PERMISSIONS) - locked_for(role)


def excluded_application_ids(session: Session) -> frozenset[str]:
    """Removed or retired Applications: no scope reaches them."""
    return frozenset(
        session.scalars(
            select(Application.id).where(
                or_(Application.status == "retired", Application.removed_at.is_not(None))
            )
        ).all()
    )


def owned_application_ids(session: Session, oid: str) -> set[str]:
    return set(
        session.scalars(
            select(ApplicationOwner.application_id)
            .join(Application, Application.id == ApplicationOwner.application_id)
            .where(
                ApplicationOwner.person_oid == oid,
                Application.status != "retired",
                Application.removed_at.is_(None),
            )
        ).all()
    )


def active_grants(session: Session, oid: str) -> list[UserRole]:
    """Active Dashboard Admin / Admin rows (legacy codes included until migrated)."""
    return list(
        session.scalars(
            select(UserRole)
            .where(UserRole.person_oid == oid, UserRole.revoked_at.is_(None))
            .order_by(UserRole.id)
        )
    )


def build_grants(
    session: Session, oid: str, idp_roles: frozenset[str] = frozenset()
) -> tuple[tuple[Grant, ...], frozenset[str], frozenset[str]]:
    """(grants, owned Application IDs, excluded Application IDs) for one person."""
    defaults = role_defaults(session)
    adjustments = adjustments_of(session, oid)
    excluded = excluded_application_ids(session)
    rows: dict[str, tuple[str, frozenset[str]]] = {}
    for row in active_grants(session, oid):
        role = normalise_role(row.role)
        if role is None or role in rows:
            continue
        if role == Role.ADMIN and row.scope_rule == ScopeRule.SELECTED:
            rows[role] = (ScopeRule.SELECTED, frozenset(row.application_ids or []) - excluded)
        else:
            rows[role] = (ScopeRule.ALL, frozenset())
    for raw in idp_roles:
        role = normalise_role(raw)
        if role is not None and role not in rows:
            rows[role] = (ScopeRule.ALL, frozenset())
    grants: list[Grant] = []
    for role in GRANTABLE_ROLES:
        if role not in rows:
            continue
        rule, ids = rows[role]
        grants.append(
            Grant(
                role=role,
                permissions=effective(role, defaults, adjustments),
                scope_all=rule == ScopeRule.ALL,
                application_ids=ids,
                scope_rule=rule,
            )
        )
    owned = frozenset(owned_application_ids(session, oid))
    if owned:
        grants.append(
            Grant(
                role=Role.APPLICATION_OWNER,
                permissions=effective(Role.APPLICATION_OWNER, defaults, adjustments),
                application_ids=owned,
                scope_rule="owned",
                derived=True,
            )
        )
    return tuple(grants), owned, excluded
