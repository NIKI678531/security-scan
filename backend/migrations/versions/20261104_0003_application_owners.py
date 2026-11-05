"""application owners (ADR 0014)

Adds ``application_owners`` (1-2 people per Application, the only source of the Owner role) and the
``applications.owner_migration_required`` flag. Legacy owner columns and the Finding assignee snapshot stay
until ``0004``, which runs after ``python -m sscc.worker migrate-ownership --apply``.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-04 12:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import sscc.db

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "application_owners",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.String(length=64), nullable=False),
        sa.Column("person_oid", sa.String(length=64), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sscc.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("added_by", sa.String(length=200), nullable=False),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"]),
        sa.ForeignKeyConstraint(["person_oid"], ["people.entra_oid"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("application_id", "person_oid", name="uq_application_owner"),
    )
    op.create_index("ix_application_owners_person_oid", "application_owners", ["person_oid"])
    op.add_column(
        "applications",
        sa.Column("owner_migration_required", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    if op.get_context().dialect.name == "sqlite":
        op.execute('ALTER TABLE applications DROP COLUMN "owner_migration_required"')
    else:
        op.drop_column("applications", "owner_migration_required", mssql_drop_default=True)
    op.drop_index("ix_application_owners_person_oid", table_name="application_owners")
    op.drop_table("application_owners")
