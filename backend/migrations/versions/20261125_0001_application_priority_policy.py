"""Priority per Application × severity (Spec 0014, ADR 0034 D3)

* ``applications.priority_policy`` (JSON ``{critical, high, medium, low}`` → ``P0``–``P3``; null = default);
* ``findings.business_priority`` is no longer stored: a Finding's Priority is derived from its Application's
  setting. ``priority_changes`` stays as read-only history. The migration report lists every Finding whose Priority
  was edited by hand (its last value and the derived value), so the discarded edits can be checked.

Revision ID: v2_0005
Revises: v2_0004
Create Date: 2026-11-25 09:00:00
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from sscc.domain import priority_of

revision: str = "v2_0005"
down_revision: str | None = "v2_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

log = logging.getLogger("alembic.runtime.migration")


def upgrade() -> None:
    with op.batch_alter_table("applications", schema=None) as batch_op:
        batch_op.add_column(sa.Column("priority_policy", sa.JSON(), nullable=True))

    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT f.id, f.application_id, f.severity, f.business_priority "
            "FROM findings f WHERE EXISTS (SELECT 1 FROM priority_changes p WHERE p.finding_id = f.id) "
            "ORDER BY f.application_id, f.id"
        )
    ).all()
    report = [
        {
            "finding": f"F-{fid:06d}",
            "application": app_id,
            "last_value": value,
            "derived": priority_of(severity, None),
        }
        for fid, app_id, severity, value in rows
    ]
    log.info("priority migration report: %s", json.dumps({"edited_findings": report}, ensure_ascii=False))

    with op.batch_alter_table("findings", schema=None) as batch_op:
        batch_op.drop_column("business_priority")


def downgrade() -> None:
    with op.batch_alter_table("findings", schema=None) as batch_op:
        batch_op.add_column(sa.Column("business_priority", sa.String(length=4), nullable=True))
    with op.batch_alter_table("applications", schema=None) as batch_op:
        batch_op.drop_column("priority_policy")
