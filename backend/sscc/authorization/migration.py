"""Role migration (Spec 0015 §数据, ADR 0031 D12 / ADR 0034 / ADR 0035), shared by the Alembic migration and
``sscc-auth migrate-roles``. Core SQL only, so it runs against the schema of the moment.

* ``it_head`` / ``security_admin`` → one ``admin`` row per person; the scope comes from ``user_access``
  (``scope_all`` → ``all``, else ``selected`` with its Application list); the legacy rows are revoked.
* ``user_access.pages`` is no longer used: people whose pages were narrowed are listed in the report.
* ``role_permission_sets`` gets the default rows where missing.
* Personal adjustments that can no longer exist are deleted and reported: ``manage_access``, the Owner role ×
  ``maintain_application`` / ``maintain_owners``, and the retired ``update_work_fields`` / ``view_audit``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from sscc.db import UTCDateTime
from sscc.domain import (
    DEFAULT_ROLE_PERMISSIONS,
    LEGACY_ADMIN_ROLES,
    LOCKED_PERMISSIONS,
    OWNER_LOCKED_PERMISSIONS,
    RETIRED_PERMISSIONS,
    Role,
    ScopeRule,
)

ACTOR = "migration:roles"

user_roles = sa.table(
    "user_roles",
    sa.column("id", sa.Integer),
    sa.column("person_oid", sa.String),
    sa.column("role", sa.String),
    sa.column("scope_rule", sa.String),
    sa.column("application_ids", sa.JSON),
    sa.column("granted_by", sa.String),
    sa.column("created_at", UTCDateTime()),
    sa.column("revoked_at", UTCDateTime()),
    sa.column("revoked_by", sa.String),
    sa.column("row_version", sa.Integer),
)
user_access = sa.table(
    "user_access",
    sa.column("person_oid", sa.String),
    sa.column("pages", sa.JSON),
    sa.column("scope_all", sa.Boolean),
    sa.column("application_ids", sa.JSON),
)
role_sets = sa.table(
    "role_permission_sets",
    sa.column("role", sa.String),
    sa.column("permissions", sa.JSON),
    sa.column("updated_by", sa.String),
    sa.column("updated_at", UTCDateTime()),
    sa.column("row_version", sa.Integer),
)
overrides = sa.table(
    "person_permission_overrides",
    sa.column("person_oid", sa.String),
    sa.column("role", sa.String),
    sa.column("permission", sa.String),
)


def migrate_roles(conn: Connection, *, apply: bool, now: datetime) -> dict[str, Any]:
    tables = set(sa.inspect(conn).get_table_names())
    access: dict[str, Any] = {}
    if "user_access" in tables:
        access = {row.person_oid: row for row in conn.execute(sa.select(user_access))}
    active = conn.execute(
        sa.select(user_roles.c.id, user_roles.c.person_oid, user_roles.c.role)
        .where(user_roles.c.revoked_at.is_(None))
        .order_by(user_roles.c.id)
    ).all()
    by_person: dict[str, list[Any]] = {}
    for row in active:
        by_person.setdefault(row.person_oid, []).append(row)

    report: dict[str, Any] = {"admins": [], "narrowed_pages": [], "removed_adjustments": [], "role_sets": []}
    for oid, rows in sorted(by_person.items()):
        legacy = [r for r in rows if r.role in LEGACY_ADMIN_ROLES]
        if not legacy:
            continue
        acc = access.get(oid)
        selected = acc is not None and not acc.scope_all
        ids = sorted(set(acc.application_ids or [])) if selected and acc is not None else []
        rule = ScopeRule.SELECTED if selected and ids else ScopeRule.ALL
        report["admins"].append(
            {
                "person_oid": oid,
                "from": sorted({r.role for r in legacy}),
                "scope_rule": rule,
                "application_ids": ids,
            }
        )
        if not apply:
            continue
        existing = [r for r in rows if r.role == Role.ADMIN]
        if existing:
            conn.execute(
                user_roles.update()
                .where(user_roles.c.id == existing[0].id)
                .values(scope_rule=rule, application_ids=ids if rule == ScopeRule.SELECTED else [])
            )
        else:
            conn.execute(
                user_roles.insert().values(
                    person_oid=oid,
                    role=Role.ADMIN,
                    scope_rule=rule,
                    application_ids=ids if rule == ScopeRule.SELECTED else [],
                    granted_by=ACTOR,
                    created_at=now,
                    row_version=1,
                )
            )
        conn.execute(
            user_roles.update()
            .where(user_roles.c.id.in_([r.id for r in legacy]))
            .values(revoked_at=now, revoked_by=ACTOR)
        )

    for oid, acc in sorted(access.items()):
        if acc.pages is not None:
            report["narrowed_pages"].append({"person_oid": oid, "pages": list(acc.pages)})

    if "role_permission_sets" in tables:
        stored = set(conn.scalars(sa.select(role_sets.c.role)).all())
        for role, perms in DEFAULT_ROLE_PERMISSIONS.items():
            if role in stored:
                continue
            report["role_sets"].append({"role": role, "permissions": list(perms)})
            if apply:
                conn.execute(
                    role_sets.insert().values(
                        role=role, permissions=list(perms), updated_by=ACTOR, updated_at=now, row_version=1
                    )
                )

    if "person_permission_overrides" in tables:
        bad = sa.or_(
            overrides.c.permission.in_(sorted(LOCKED_PERMISSIONS | RETIRED_PERMISSIONS)),
            sa.and_(
                overrides.c.role == Role.APPLICATION_OWNER,
                overrides.c.permission.in_(sorted(OWNER_LOCKED_PERMISSIONS)),
            ),
        )
        for row in conn.execute(sa.select(overrides).where(bad)):
            report["removed_adjustments"].append(
                {"person_oid": row.person_oid, "role": row.role, "permission": row.permission}
            )
        if apply:
            conn.execute(overrides.delete().where(bad))
    return report
