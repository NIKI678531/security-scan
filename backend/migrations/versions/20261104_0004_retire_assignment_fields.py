"""retire assignment fields (ADR 0014)

Drops the Finding assignee snapshot (and its index) and the legacy Application owner contact / Entra
owner-member group columns. ``assignments`` stays as read-only history; ``escalation_contact*`` and
``auditor_group_id`` stay.

Guarded: refuses to run until ``python -m sscc.worker migrate-ownership --apply`` has run and every active or
official Application has confirmed Owners - otherwise legacy owner data would be dropped unmapped.
The downgrade restores the columns empty (data is not restored).

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-04 12:30:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FINDING_COLUMNS = (("assignee_oid", 64), ("assignee_name", 200))
APPLICATION_COLUMNS = (
    ("business_owner", 200),
    ("business_owner_email", 320),
    ("technical_owner", 200),
    ("technical_owner_email", 320),
    ("owner_group_id", 64),
    ("member_group_id", 64),
)
ASSIGNEE_INDEX = "ix_finding_assignee_status_due"


def _guard() -> None:
    bind = op.get_bind()
    problems: list[str] = []
    assigned = bind.execute(sa.text("SELECT COUNT(*) FROM findings WHERE status = 'assigned'")).scalar() or 0
    if assigned:
        problems.append(f"{assigned} finding(s) still in the retired 'assigned' status")
    unprocessed = (
        bind.execute(
            sa.text(
                "SELECT a.id FROM applications a WHERE a.owner_migration_required = :no AND NOT EXISTS "
                "(SELECT 1 FROM application_owners o WHERE o.application_id = a.id)"
            ),
            {"no": False},
        )
        .scalars()
        .all()
    )
    if unprocessed:
        problems.append(f"applications never processed by the ownership migration: {', '.join(unprocessed)}")
    blocking = (
        bind.execute(
            sa.text(
                "SELECT id FROM applications WHERE owner_migration_required = :yes AND status <> 'retired' "
                "AND (status = 'active' OR tracking_mode = 'official')"
            ),
            {"yes": True},
        )
        .scalars()
        .all()
    )
    if blocking:
        problems.append(f"active/official applications still need Owners: {', '.join(blocking)}")
    if problems:
        raise RuntimeError(
            "migration 0004 refused: "
            + "; ".join(problems)
            + ". Run `python -m sscc.worker migrate-ownership --apply`, set Owners for flagged applications "
            "on the Applications page, then retry `alembic upgrade head`."
        )


def _drop(table: str, column: str) -> None:
    if op.get_context().dialect.name == "sqlite":
        # Native DROP COLUMN (SQLite >= 3.35); a batch table rebuild would trip the enforced foreign keys.
        op.execute(f'ALTER TABLE {table} DROP COLUMN "{column}"')
    else:
        op.drop_column(table, column)


def upgrade() -> None:
    _guard()
    op.drop_index(ASSIGNEE_INDEX, table_name="findings")
    for column, _ in FINDING_COLUMNS:
        _drop("findings", column)
    for column, _ in APPLICATION_COLUMNS:
        _drop("applications", column)


def downgrade() -> None:
    for column, length in APPLICATION_COLUMNS:
        op.add_column("applications", sa.Column(column, sa.String(length=length), nullable=True))
    for column, length in FINDING_COLUMNS:
        op.add_column("findings", sa.Column(column, sa.String(length=length), nullable=True))
    op.create_index(ASSIGNEE_INDEX, "findings", ["assignee_oid", "status", "fix_due_at"])
