"""Admin-managed password sign-in (Spec 0013 / ADR 0029): local_credentials, people.disabled_* and row_version

Revision ID: v2_0002
Revises: v2_0001
Create Date: 2026-11-23 12:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import sscc.db

revision: str = "v2_0002"
down_revision: str | None = "v2_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("people", schema=None) as batch_op:
        batch_op.add_column(sa.Column("disabled_at", sscc.db.UTCDateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("disabled_by", sa.String(length=200), nullable=True))
        batch_op.add_column(sa.Column("row_version", sa.Integer(), nullable=False, server_default="1"))

    op.create_table(
        "local_credentials",
        sa.Column("person_oid", sa.String(length=80), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("set_at", sscc.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("set_by", sa.String(length=200), nullable=False),
        sa.Column("expires_at", sscc.db.UTCDateTime(timezone=True), nullable=True),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["person_oid"], ["people.entra_oid"]),
        sa.PrimaryKeyConstraint("person_oid"),
    )


def downgrade() -> None:
    op.drop_table("local_credentials")
    with op.batch_alter_table("people", schema=None) as batch_op:
        batch_op.drop_column("row_version", mssql_drop_default=True)
        batch_op.drop_column("disabled_by")
        batch_op.drop_column("disabled_at")
