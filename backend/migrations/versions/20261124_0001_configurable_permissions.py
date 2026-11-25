"""Three roles, configurable permissions and data scope (Spec 0015, ADR 0031 / 0033 / 0034 / 0035)

* ``user_roles`` gains ``scope_rule`` (``all`` · ``selected``), ``application_ids`` and ``row_version``;
* new ``role_permission_sets`` (role defaults) and ``person_permission_overrides`` (personal adjustments);
* data: IT Head / Security Admin → Admin with their former ``user_access`` scope; default role permissions;
  impossible adjustments removed (``sscc.authorization.migration``, also ``sscc-auth migrate-roles``);
* ``user_access`` (page bundles and scope) is dropped; pages now derive from the view permissions.

The migration report (JSON) is written to the Alembic log.

Revision ID: v2_0003
Revises: v2_0002
Create Date: 2026-11-24 09:00:00
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import sscc.db
from sscc.authorization.migration import migrate_roles
from sscc.timeutil import utcnow

revision: str = "v2_0003"
down_revision: str | None = "v2_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

log = logging.getLogger("alembic.runtime.migration")


def upgrade() -> None:
    with op.batch_alter_table("user_roles", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("scope_rule", sa.String(length=10), nullable=False, server_default="all")
        )
        batch_op.add_column(sa.Column("application_ids", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("row_version", sa.Integer(), nullable=False, server_default="1"))

    op.create_table(
        "role_permission_sets",
        sa.Column("role", sa.String(length=30), nullable=False),
        sa.Column("permissions", sa.JSON(), nullable=False),
        sa.Column("updated_by", sa.String(length=200), nullable=False),
        sa.Column("updated_at", sscc.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("role"),
    )
    op.create_table(
        "person_permission_overrides",
        sa.Column("person_oid", sa.String(length=80), nullable=False),
        sa.Column("role", sa.String(length=30), nullable=False),
        sa.Column("permission", sa.String(length=50), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.String(length=200), nullable=False),
        sa.Column("updated_at", sscc.db.UTCDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["person_oid"], ["people.entra_oid"]),
        sa.PrimaryKeyConstraint("person_oid", "role", "permission"),
    )

    report = migrate_roles(op.get_bind(), apply=True, now=utcnow())
    log.info("role migration report: %s", json.dumps(report, ensure_ascii=False, default=str))

    op.drop_table("user_access")


def downgrade() -> None:
    op.create_table(
        "user_access",
        sa.Column("person_oid", sa.String(length=80), nullable=False),
        sa.Column("pages", sa.JSON(), nullable=True),
        sa.Column("scope_all", sa.Boolean(), nullable=False),
        sa.Column("application_ids", sa.JSON(), nullable=False),
        sa.Column("updated_by", sa.String(length=200), nullable=False),
        sa.Column("updated_at", sscc.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["person_oid"], ["people.entra_oid"]),
        sa.PrimaryKeyConstraint("person_oid"),
    )
    bind = op.get_bind()
    roles = sa.table(
        "user_roles",
        sa.column("id", sa.Integer),
        sa.column("person_oid", sa.String),
        sa.column("role", sa.String),
        sa.column("scope_rule", sa.String),
        sa.column("application_ids", sa.JSON),
        sa.column("revoked_at", sscc.db.UTCDateTime()),
    )
    access = sa.table(
        "user_access",
        sa.column("person_oid", sa.String),
        sa.column("pages", sa.JSON),
        sa.column("scope_all", sa.Boolean),
        sa.column("application_ids", sa.JSON),
        sa.column("updated_by", sa.String),
        sa.column("updated_at", sscc.db.UTCDateTime()),
        sa.column("row_version", sa.Integer),
    )
    now = utcnow()
    for row in bind.execute(sa.select(roles).where(roles.c.role == "admin", roles.c.revoked_at.is_(None))):
        selected = row.scope_rule == "selected"
        bind.execute(
            access.insert().values(
                person_oid=row.person_oid,
                pages=None,
                scope_all=not selected,
                application_ids=list(row.application_ids or []) if selected else [],
                updated_by="migration:downgrade",
                updated_at=now,
                row_version=1,
            )
        )
    # The four-role code knew Security Admin, not Admin.
    bind.execute(roles.update().where(roles.c.role == "admin").values(role="security_admin"))
    op.drop_table("person_permission_overrides")
    op.drop_table("role_permission_sets")
    with op.batch_alter_table("user_roles", schema=None) as batch_op:
        batch_op.drop_column("row_version", mssql_drop_default=True)
        batch_op.drop_column("application_ids")
        batch_op.drop_column("scope_rule", mssql_drop_default=True)
