"""Drop the manual work fields (Spec 0014, ADR 0035 D1)

``findings.expected_completion`` / ``work_note`` / ``processing`` are removed: remediation progress comes only from
scans. The migration report counts, per Application, the Findings that had any of them filled in. Historic
``finding.work_updated`` audit events stay as they are. Downgrade restores empty columns.

Revision ID: v2_0006
Revises: v2_0005
Create Date: 2026-11-25 10:00:00
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "v2_0006"
down_revision: str | None = "v2_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

log = logging.getLogger("alembic.runtime.migration")


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT application_id, COUNT(*) FROM findings "
            "WHERE expected_completion IS NOT NULL OR work_note IS NOT NULL OR processing = :yes "
            "GROUP BY application_id ORDER BY application_id"
        ),
        {"yes": True},
    ).all()
    report = {app_id: count for app_id, count in rows}
    log.info("work field migration report: %s", json.dumps({"findings_with_work_fields": report}))

    with op.batch_alter_table("findings", schema=None) as batch_op:
        batch_op.drop_column("processing")
        batch_op.drop_column("work_note")
        batch_op.drop_column("expected_completion")


def downgrade() -> None:
    with op.batch_alter_table("findings", schema=None) as batch_op:
        batch_op.add_column(sa.Column("expected_completion", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("work_note", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("processing", sa.Boolean(), nullable=False, server_default=sa.false()))
