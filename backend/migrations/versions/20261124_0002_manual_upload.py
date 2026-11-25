"""Manual upload of scan results and adding / removing Applications (Spec 0016, ADR 0032 / 0034)

* ``applications``: ``onboarding_source``, ``requested_repository``, ``removed_at`` / ``removed_by``;
* ``scan_runs``: ``source`` (``github`` · ``manual_upload``), ``application_id`` (back-filled from the repository),
  ``manual_number``; repository / workflow / GitHub run ID nullable; the one-run-per-repository rule now only
  constrains GitHub runs (filtered unique index, so SQL Server accepts many manual runs);
* ``scan_series``: manual series have no workflow (``source``, ``test_type``); ``scan_snapshots.voided_at``;
* ``observations``: ``manual_upload_id`` and ``evidence_page``; ``findings.withdrawn_at`` (「来源已作废」);
* new ``manual_uploads``, ``manual_upload_files``, ``manual_draft_items`` and the append-only ``manual_upload_voids``.

Revision ID: v2_0004
Revises: v2_0003
Create Date: 2026-11-24 10:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import sscc.db

revision: str = "v2_0004"
down_revision: str | None = "v2_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
GITHUB_ONLY = sa.text("source = 'github'")
NUMBERED = sa.text("manual_number IS NOT NULL")


def _append_only(table: str) -> None:
    dialect = op.get_context().dialect.name
    if dialect == "mssql":
        op.execute(
            f"CREATE TRIGGER trg_{table}_append_only ON dbo.{table} INSTEAD OF UPDATE, DELETE AS "
            f"BEGIN SET NOCOUNT ON; THROW 51000, '{table} is append-only', 1; END"
        )
    elif dialect == "sqlite":
        for verb in ("UPDATE", "DELETE"):
            op.execute(
                f"CREATE TRIGGER trg_{table}_no_{verb.lower()} BEFORE {verb} ON {table} "
                f"BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END"
            )


def _drop_append_only(table: str) -> None:
    dialect = op.get_context().dialect.name
    if dialect == "mssql":
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_append_only")
    elif dialect == "sqlite":
        for verb in ("update", "delete"):
            op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_no_{verb}")


# Same columns as the v2 baseline (ADR 0003): only finding_id may change on an Observation.
OBSERVATION_FACTS = [
    "scan_run_id",
    "artifact_id",
    "artifact_parse_id",
    "source_record_key",
    "parser_name",
    "parser_version",
    "asset_scope_key",
    "fingerprint",
    "canonical_rule",
    "canonical_finding",
    "canonical_location",
    "raw_severity",
    "severity_source",
    "normalized_severity",
    "title",
    "message",
    "file_path",
    "start_line",
    "package_name",
    "endpoint",
    "evidence",
    "raw_snapshot",
    "observed_at",
]


def _observation_triggers() -> None:
    """SQLite drops a table's triggers when batch mode rebuilds it; SQL Server alters in place."""
    if op.get_context().dialect.name != "sqlite":
        return
    op.execute("DROP TRIGGER IF EXISTS trg_observations_no_delete")
    op.execute("DROP TRIGGER IF EXISTS trg_observations_immutable")
    op.execute(
        "CREATE TRIGGER trg_observations_no_delete BEFORE DELETE ON observations "
        "BEGIN SELECT RAISE(ABORT, 'observations cannot be deleted'); END"
    )
    op.execute(
        f"CREATE TRIGGER trg_observations_immutable BEFORE UPDATE OF {', '.join(OBSERVATION_FACTS)} "
        "ON observations BEGIN SELECT RAISE(ABORT, 'observation facts are immutable'); END"
    )


def upgrade() -> None:
    with op.batch_alter_table("applications", schema=None) as batch_op:
        batch_op.add_column(sa.Column("onboarding_source", sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column("requested_repository", sa.String(length=200), nullable=True))
        batch_op.add_column(sa.Column("removed_at", sscc.db.UTCDateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("removed_by", sa.String(length=200), nullable=True))

    with op.batch_alter_table("scan_runs", schema=None) as batch_op:
        batch_op.drop_index("ix_run_repo_wf_completed")
        batch_op.drop_constraint("uq_run_repo", type_="unique")
        batch_op.add_column(
            sa.Column("source", sa.String(length=20), nullable=False, server_default="github")
        )
        batch_op.add_column(sa.Column("application_id", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("manual_number", sa.Integer(), nullable=True))
        batch_op.alter_column("repository_id", existing_type=sa.Integer(), nullable=True)
        batch_op.alter_column("workflow_id", existing_type=sa.Integer(), nullable=True)
        batch_op.alter_column("github_run_id", existing_type=sa.BigInteger(), nullable=True)
        batch_op.create_foreign_key("fk_scan_runs_application_id", "applications", ["application_id"], ["id"])
    op.execute(
        "UPDATE scan_runs SET application_id = "
        "(SELECT repositories.application_id FROM repositories WHERE repositories.id = scan_runs.repository_id)"
    )
    op.create_index(
        "ix_run_repo_wf_completed",
        "scan_runs",
        ["repository_id", "workflow_id", "gh_completed_at"],
        unique=False,
    )
    op.create_index(
        "uq_run_repo",
        "scan_runs",
        ["repository_id", "github_run_id"],
        unique=True,
        sqlite_where=GITHUB_ONLY,
        mssql_where=GITHUB_ONLY,
    )
    op.create_index(
        "uq_run_manual_number",
        "scan_runs",
        ["manual_number"],
        unique=True,
        sqlite_where=NUMBERED,
        mssql_where=NUMBERED,
    )
    op.create_index("ix_run_app_completed", "scan_runs", ["application_id", "gh_completed_at"], unique=False)

    with op.batch_alter_table("scan_series", schema=None) as batch_op:
        batch_op.alter_column("workflow_id", existing_type=sa.Integer(), nullable=True)
        batch_op.add_column(
            sa.Column("source", sa.String(length=10), nullable=False, server_default="github")
        )
        batch_op.add_column(sa.Column("test_type", sa.String(length=20), nullable=True))
    with op.batch_alter_table("scan_snapshots", schema=None) as batch_op:
        batch_op.add_column(sa.Column("voided_at", sscc.db.UTCDateTime(timezone=True), nullable=True))
    with op.batch_alter_table("findings", schema=None) as batch_op:
        batch_op.add_column(sa.Column("withdrawn_at", sscc.db.UTCDateTime(timezone=True), nullable=True))

    op.create_table(
        "manual_uploads",
        sa.Column("id", BigID, nullable=False),
        sa.Column("scan_run_id", BigID, nullable=True),
        sa.Column("application_id", sa.String(length=64), nullable=False),
        sa.Column("method", sa.String(length=20), nullable=False),
        sa.Column("test_type", sa.String(length=20), nullable=False),
        sa.Column("tool_vendor", sa.String(length=200), nullable=True),
        sa.Column("test_completed_on", sa.Date(), nullable=False),
        sa.Column("version_ref", sa.String(length=200), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("parse_status", sa.String(length=30), nullable=False),
        sa.Column("parse_messages", sa.JSON(), nullable=False),
        sa.Column("raw_record_count", sa.Integer(), nullable=True),
        sa.Column("closing_finding_ids", sa.JSON(), nullable=False),
        sa.Column("created_finding_ids", sa.JSON(), nullable=False),
        sa.Column("uploaded_by_oid", sa.String(length=80), nullable=False),
        sa.Column("uploaded_by", sa.String(length=200), nullable=False),
        sa.Column("uploaded_at", sscc.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("confirmed_by", sa.String(length=200), nullable=True),
        sa.Column("confirmed_at", sscc.db.UTCDateTime(timezone=True), nullable=True),
        sa.Column("voided_by", sa.String(length=200), nullable=True),
        sa.Column("voided_at", sscc.db.UTCDateTime(timezone=True), nullable=True),
        sa.Column("void_reason", sa.Text(), nullable=True),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"]),
        sa.ForeignKeyConstraint(["scan_run_id"], ["scan_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_manual_upload_app_status", "manual_uploads", ["application_id", "status"], unique=False
    )
    op.create_table(
        "manual_upload_files",
        sa.Column("id", BigID, nullable=False),
        sa.Column("upload_id", BigID, nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("blob_uri", sa.String(length=1000), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("content_type", sa.String(length=20), nullable=False),
        sa.Column("purpose", sa.String(length=10), nullable=False),
        sa.Column("created_at", sscc.db.UTCDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["upload_id"], ["manual_uploads.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_manual_upload_files_upload_id", "manual_upload_files", ["upload_id"], unique=False)
    op.create_table(
        "manual_draft_items",
        sa.Column("id", BigID, nullable=False),
        sa.Column("upload_id", BigID, nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("severity", sa.String(length=10), nullable=False),
        sa.Column("finding_type", sa.String(length=20), nullable=True),
        sa.Column("scanner", sa.String(length=50), nullable=True),
        sa.Column("cve", sa.String(length=50), nullable=True),
        sa.Column("cwe", sa.String(length=50), nullable=True),
        sa.Column("vendor_issue_id", sa.String(length=100), nullable=True),
        sa.Column("rule_id", sa.String(length=255), nullable=True),
        sa.Column("endpoint", sa.String(length=1000), nullable=True),
        sa.Column("http_method", sa.String(length=10), nullable=True),
        sa.Column("parameter", sa.String(length=255), nullable=True),
        sa.Column("file_path", sa.String(length=1000), nullable=True),
        sa.Column("symbol", sa.String(length=500), nullable=True),
        sa.Column("line", sa.Integer(), nullable=True),
        sa.Column("package_name", sa.String(length=300), nullable=True),
        sa.Column("package_version", sa.String(length=100), nullable=True),
        sa.Column("fixed_version", sa.String(length=200), nullable=True),
        sa.Column("ecosystem", sa.String(length=50), nullable=True),
        sa.Column("secret_hmac", sa.String(length=64), nullable=True),
        sa.Column("semantic_signature", sa.String(length=200), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("recommendation", sa.Text(), nullable=True),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("evidence_page", sa.Integer(), nullable=True),
        sa.Column("extracted_by", sa.String(length=60), nullable=False),
        sa.Column("edited", sa.Boolean(), nullable=False),
        sa.Column("included", sa.Boolean(), nullable=False),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["upload_id"], ["manual_uploads.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("upload_id", "seq", name="uq_draft_item_seq"),
    )
    op.create_table(
        "manual_upload_voids",
        sa.Column("id", BigID, nullable=False),
        sa.Column("upload_id", BigID, nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("voided_by", sa.String(length=200), nullable=False),
        sa.Column("voided_at", sscc.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("affected_findings", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["upload_id"], ["manual_uploads.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_manual_upload_voids_upload_id", "manual_upload_voids", ["upload_id"], unique=False)
    _append_only("manual_upload_voids")

    # SQLite rebuilds the table to add the foreign key, which drops its triggers: recreate them.
    with op.batch_alter_table("observations", schema=None) as batch_op:
        batch_op.add_column(sa.Column("manual_upload_id", BigID, nullable=True))
        batch_op.add_column(sa.Column("evidence_page", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_observations_manual_upload_id", "manual_uploads", ["manual_upload_id"], ["id"]
        )
    _observation_triggers()


def downgrade() -> None:
    bind = op.get_bind()
    manual = bind.scalar(sa.text("SELECT COUNT(*) FROM scan_runs WHERE source <> 'github'"))
    if manual:
        raise RuntimeError(
            f"{manual} manual upload run(s) exist; observations are immutable, so they cannot be removed by a "
            "downgrade. Restore a backup taken before v2_0004 instead."
        )
    with op.batch_alter_table("observations", schema=None) as batch_op:
        batch_op.drop_constraint("fk_observations_manual_upload_id", type_="foreignkey")
        batch_op.drop_column("evidence_page")
        batch_op.drop_column("manual_upload_id")
    _observation_triggers()
    _drop_append_only("manual_upload_voids")
    op.drop_index("ix_manual_upload_voids_upload_id", table_name="manual_upload_voids")
    op.drop_table("manual_upload_voids")
    op.drop_table("manual_draft_items")
    op.drop_index("ix_manual_upload_files_upload_id", table_name="manual_upload_files")
    op.drop_table("manual_upload_files")
    op.drop_index("ix_manual_upload_app_status", table_name="manual_uploads")
    op.drop_table("manual_uploads")
    with op.batch_alter_table("findings", schema=None) as batch_op:
        batch_op.drop_column("withdrawn_at")
    with op.batch_alter_table("scan_snapshots", schema=None) as batch_op:
        batch_op.drop_column("voided_at")
    with op.batch_alter_table("scan_series", schema=None) as batch_op:
        batch_op.drop_column("test_type")
        batch_op.drop_column("source", mssql_drop_default=True)
        batch_op.alter_column("workflow_id", existing_type=sa.Integer(), nullable=False)
    op.drop_index("ix_run_app_completed", table_name="scan_runs")
    op.drop_index("uq_run_manual_number", table_name="scan_runs")
    op.drop_index("uq_run_repo", table_name="scan_runs")
    op.drop_index("ix_run_repo_wf_completed", table_name="scan_runs")
    with op.batch_alter_table("scan_runs", schema=None) as batch_op:
        batch_op.drop_constraint("fk_scan_runs_application_id", type_="foreignkey")
        batch_op.alter_column("github_run_id", existing_type=sa.BigInteger(), nullable=False)
        batch_op.alter_column("workflow_id", existing_type=sa.Integer(), nullable=False)
        batch_op.alter_column("repository_id", existing_type=sa.Integer(), nullable=False)
        batch_op.drop_column("manual_number")
        batch_op.drop_column("application_id")
        batch_op.drop_column("source", mssql_drop_default=True)
        batch_op.create_unique_constraint("uq_run_repo", ["repository_id", "github_run_id"])
        batch_op.create_index(
            "ix_run_repo_wf_completed", ["repository_id", "workflow_id", "gh_completed_at"], unique=False
        )
    with op.batch_alter_table("applications", schema=None) as batch_op:
        batch_op.drop_column("removed_by")
        batch_op.drop_column("removed_at")
        batch_op.drop_column("requested_repository")
        batch_op.drop_column("onboarding_source")
