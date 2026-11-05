"""persist remediation SLA cycle start (spec 0003)

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-04 23:15:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Existing open rows are recovered and filled by the audited recompute-sla-policy CLI. Keeping the
    # migration schema-only preserves the rule that business-table writes go through Worker/API/CLI.
    op.add_column("findings", sa.Column("fix_clock_started_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("findings", "fix_clock_started_at")

