"""ORM model (v2: Spec 0008 / 0009 / 0010 / 0011 / 0012 / 0013).

Rules enforced here and in the services:
* nothing in the business tables is hard-deleted (retired / revoked flags instead);
* Observation facts are immutable - only the ``finding_id`` association can move, and every move is
  recorded in ``observation_corrections``;
* ``audit_events``, ``status_history``, ``priority_changes``, ``security_gate_decisions`` and
  ``observation_corrections`` are append-only (DB triggers, see migrations);
* Finding State (``to_do`` / ``done``) is a projection of Scan Series snapshots (Spec 0009) and is only
  written by the projection engine.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sscc.db import Base, BigIntPK, UTCDateTime
from sscc.timeutil import utcnow


def _now_col(**kw: Any) -> Mapped[datetime]:
    return mapped_column(UTCDateTime(), default=utcnow, nullable=False, **kw)


# --------------------------------------------------------------------------- registry


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # stable ID, e.g. "datafabric2"
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    importance: Mapped[str] = mapped_column(String(20), default="medium")  # critical|high|medium
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|retired
    # ADR 0025: the only scan-onboarding truth; written by the onboarding complete / reopen operations.
    onboarding_status: Mapped[str] = mapped_column(String(20), default="not_onboarded")
    onboarded_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    tracking_mode: Mapped[str] = mapped_column(String(20), default="dry_run")  # dry_run|official
    notify_emails: Mapped[list[str]] = mapped_column(JSON, default=list)
    teams_webhook_secret_name: Mapped[str | None] = mapped_column(String(127))  # Key Vault secret name
    # Application SLA setting (ADR 0024 D13): null = company default (PRD §10.3).
    sla_days: Mapped[dict[str, int] | None] = mapped_column(JSON)
    sla_clock_start: Mapped[date | None] = mapped_column(Date)
    sla_reason: Mapped[str | None] = mapped_column(Text)
    sla_changed_by: Mapped[str | None] = mapped_column(String(200))
    sla_changed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    retired_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = _now_col()
    updated_at: Mapped[datetime] = _now_col(onupdate=utcnow)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    repositories: Mapped[list[Repository]] = relationship(back_populates="application")
    environments: Mapped[list[Environment]] = relationship(back_populates="application")
    owners: Mapped[list[ApplicationOwner]] = relationship(
        back_populates="application",
        order_by="ApplicationOwner.display_order",
        cascade="all, delete-orphan",
    )

    __mapper_args__ = {"version_id_col": row_version}

    @property
    def is_onboarded(self) -> bool:
        return self.onboarding_status == "onboarded"


class ApplicationOwner(Base):
    """The 1-2 people accountable for an Application; the only source of the Owner role (ADR 0014)."""

    __tablename__ = "application_owners"
    __table_args__ = (UniqueConstraint("application_id", "person_oid", name="uq_application_owner"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"))
    person_oid: Mapped[str] = mapped_column(ForeignKey("people.entra_oid"), index=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = _now_col()
    added_by: Mapped[str] = mapped_column(String(200))

    application: Mapped[Application] = relationship(back_populates="owners")
    person: Mapped[Person] = relationship(lazy="joined")


class Repository(Base):
    __tablename__ = "repositories"
    __table_args__ = (UniqueConstraint("installation_id", "github_repo_id", name="uq_repo_installation"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    installation_id: Mapped[int] = mapped_column(BigInteger)
    github_repo_id: Mapped[int] = mapped_column(BigInteger)
    org: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(200))
    default_branch: Mapped[str] = mapped_column(String(255), default="main")
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = _now_col()

    application: Mapped[Application] = relationship(back_populates="repositories")
    workflows: Mapped[list[Workflow]] = relationship(back_populates="repository")

    @property
    def full_name(self) -> str:
        return f"{self.org}/{self.name}"


class Environment(Base):
    __tablename__ = "environments"
    __table_args__ = (UniqueConstraint("application_id", "name", name="uq_env_app_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"))
    name: Mapped[str] = mapped_column(String(50))
    type: Mapped[str] = mapped_column(String(20), default="uat")  # dev|uat|production|other
    base_url: Mapped[str | None] = mapped_column(String(500))
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    application: Mapped[Application] = relationship(back_populates="environments")


class Workflow(Base):
    __tablename__ = "workflows"
    __table_args__ = (UniqueConstraint("repository_id", "github_workflow_id", name="uq_workflow_repo"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"))
    github_workflow_id: Mapped[int] = mapped_column(BigInteger)
    name: Mapped[str] = mapped_column(String(200))
    path: Mapped[str | None] = mapped_column(String(300))
    pipeline: Mapped[str] = mapped_column(String(10), default="ci")  # ci|uat|cd
    expected_cadence_hours: Mapped[int | None] = mapped_column(Integer)
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    environment_id: Mapped[int | None] = mapped_column(ForeignKey("environments.id"))
    # Artifact contract (ADR 0008): globs, {pattern, required_when_jobs} or {pattern, role: "copy", source}.
    expected_artifacts: Mapped[list[Any]] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    repository: Mapped[Repository] = relationship(back_populates="workflows")
    environment: Mapped[Environment | None] = relationship()


# --------------------------------------------------------------------------- ingestion


class ScanRun(Base):
    __tablename__ = "scan_runs"
    __table_args__ = (
        UniqueConstraint("repository_id", "github_run_id", name="uq_run_repo"),
        Index("ix_run_repo_wf_completed", "repository_id", "workflow_id", "gh_completed_at"),
        Index("ix_run_dq_completed", "dq_status", "gh_completed_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"))
    workflow_id: Mapped[int] = mapped_column(ForeignKey("workflows.id"))
    github_run_id: Mapped[int] = mapped_column(BigInteger)
    run_number: Mapped[int | None] = mapped_column(Integer)
    run_attempt: Mapped[int] = mapped_column(Integer, default=1)
    event: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str | None] = mapped_column(String(30))
    conclusion: Mapped[str | None] = mapped_column(String(30))
    head_branch: Mapped[str | None] = mapped_column(String(255))
    head_sha: Mapped[str | None] = mapped_column(String(40))
    pull_requests: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    actor: Mapped[str | None] = mapped_column(String(100))
    environment_id: Mapped[int | None] = mapped_column(ForeignKey("environments.id"))
    is_default_branch: Mapped[bool] = mapped_column(Boolean, default=False)
    html_url: Mapped[str | None] = mapped_column(String(500))
    display_title: Mapped[str | None] = mapped_column(String(500))
    jobs: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    gh_created_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    gh_started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    gh_updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    gh_completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    ingest_status: Mapped[str] = mapped_column(String(30), default="queued")
    artifact_status: Mapped[str] = mapped_column(String(30), default="pending")
    dq_status: Mapped[str] = mapped_column(String(30), default="pending")
    dq_messages: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    raw_record_count: Mapped[int | None] = mapped_column(Integer)
    imported_observation_count: Mapped[int | None] = mapped_column(Integer)
    ingest_attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_ingested_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = _now_col()
    updated_at: Mapped[datetime] = _now_col(onupdate=utcnow)

    repository: Mapped[Repository] = relationship()
    workflow: Mapped[Workflow] = relationship()
    environment: Mapped[Environment | None] = relationship()
    artifacts: Mapped[list[Artifact]] = relationship(back_populates="scan_run", order_by="Artifact.id")


class Artifact(Base):
    __tablename__ = "artifacts"
    __table_args__ = (UniqueConstraint("scan_run_id", "github_artifact_id", name="uq_artifact_run"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    scan_run_id: Mapped[int] = mapped_column(ForeignKey("scan_runs.id"))
    github_artifact_id: Mapped[int] = mapped_column(BigInteger)
    name: Mapped[str] = mapped_column(String(255))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    gh_created_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    gh_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    expired: Mapped[bool] = mapped_column(Boolean, default=False)
    sha256: Mapped[str | None] = mapped_column(String(64))
    blob_uri: Mapped[str | None] = mapped_column(String(1000))
    download_status: Mapped[str] = mapped_column(String(20), default="pending")
    download_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now_col()

    scan_run: Mapped[ScanRun] = relationship(back_populates="artifacts")
    parses: Mapped[list[ArtifactParse]] = relationship(back_populates="artifact", order_by="ArtifactParse.id")


class ArtifactParse(Base):
    """One parser execution over one file inside an artifact."""

    __tablename__ = "artifact_parses"
    __table_args__ = (
        UniqueConstraint("artifact_id", "file_path", "parser_version", name="uq_parse_file_version"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    artifact_id: Mapped[int] = mapped_column(ForeignKey("artifacts.id"))
    file_path: Mapped[str] = mapped_column(String(500))
    file_sha256: Mapped[str | None] = mapped_column(String(64))
    parser_name: Mapped[str] = mapped_column(String(50))
    parser_version: Mapped[str] = mapped_column(String(20))
    schema_id: Mapped[str | None] = mapped_column(String(100))
    tool_name: Mapped[str | None] = mapped_column(String(100))
    tool_version: Mapped[str | None] = mapped_column(String(100))
    raw_count: Mapped[int | None] = mapped_column(Integer)
    parsed_count: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30))  # parsed|ignored|unsupported_schema|partial|failed
    messages: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    parsed_at: Mapped[datetime] = _now_col()

    artifact: Mapped[Artifact] = relationship(back_populates="parses")


# --------------------------------------------------------------------------- scan series (Spec 0009 §4)


class ScanSeries(Base):
    """A group of scans that keeps producing comparable presence snapshots for one asset scope."""

    __tablename__ = "scan_series"
    __table_args__ = (UniqueConstraint("series_key", name="uq_scan_series_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    series_key: Mapped[str] = mapped_column(String(400))
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"), index=True)
    asset_scope_key: Mapped[str] = mapped_column(String(200))
    workflow_id: Mapped[int] = mapped_column(ForeignKey("workflows.id"))
    scanner: Mapped[str] = mapped_column(String(50))
    environment_id: Mapped[int | None] = mapped_column(ForeignKey("environments.id"))
    retired_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    replaced_by_id: Mapped[int | None] = mapped_column(ForeignKey("scan_series.id"))
    created_at: Mapped[datetime] = _now_col()


class ScanSnapshot(Base):
    """A valid presence snapshot of one Series produced by one Run (idempotent per Series × Run)."""

    __tablename__ = "scan_snapshots"
    __table_args__ = (
        UniqueConstraint("series_id", "scan_run_id", name="uq_snapshot_series_run"),
        Index("ix_snapshot_series_order", "series_id", "completed_at", "github_run_id"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    series_id: Mapped[int] = mapped_column(ForeignKey("scan_series.id"))
    scan_run_id: Mapped[int] = mapped_column(ForeignKey("scan_runs.id"), index=True)
    completed_at: Mapped[datetime] = mapped_column(UTCDateTime())
    github_run_id: Mapped[int] = mapped_column(BigInteger)
    run_attempt: Mapped[int] = mapped_column(Integer, default=1)
    artifact_lineage: Mapped[list[str]] = mapped_column(JSON, default=list)  # source artifact sha256s
    present_count: Mapped[int] = mapped_column(Integer, default=0)
    accepted_at: Mapped[datetime] = _now_col()


# --------------------------------------------------------------------------- findings


class Finding(Base):
    __tablename__ = "findings"
    __table_args__ = (
        UniqueConstraint("asset_scope_key", "fingerprint", name="uq_finding_scope_fingerprint"),
        Index("ix_finding_app_state", "application_id", "state", "severity"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"))
    repository_id: Mapped[int | None] = mapped_column(ForeignKey("repositories.id"))
    environment_id: Mapped[int | None] = mapped_column(ForeignKey("environments.id"))
    asset_scope_key: Mapped[str] = mapped_column(String(200))
    fingerprint: Mapped[str] = mapped_column(String(64))
    canonical_rule: Mapped[str] = mapped_column(String(500))
    canonical_finding: Mapped[str] = mapped_column(String(500))
    canonical_location: Mapped[str] = mapped_column(String(1200))
    identity_quality: Mapped[str] = mapped_column(String(30), default="strong")
    finding_type: Mapped[str] = mapped_column(String(20))
    scanner: Mapped[str] = mapped_column(String(50))
    rule_id: Mapped[str | None] = mapped_column(String(255))
    cwe: Mapped[str | None] = mapped_column(String(50))
    cve: Mapped[str | None] = mapped_column(String(50))
    category: Mapped[str | None] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    recommendation: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(1000))
    file_path: Mapped[str | None] = mapped_column(String(1000))
    component: Mapped[str | None] = mapped_column(String(500))
    package_name: Mapped[str | None] = mapped_column(String(300))
    package_version: Mapped[str | None] = mapped_column(String(100))
    fixed_version: Mapped[str | None] = mapped_column(String(200))
    ecosystem: Mapped[str | None] = mapped_column(String(50))
    endpoint: Mapped[str | None] = mapped_column(String(1000))
    pipeline: Mapped[str | None] = mapped_column(String(10))  # pipeline of the first observing workflow
    severity: Mapped[str] = mapped_column(String(10))  # latest normalized scanner severity
    # --- scan-driven projection (Spec 0009 §5); written by the projection engine only
    state: Mapped[str] = mapped_column(String(10), default="to_do")
    cycle_no: Mapped[int] = mapped_column(Integer, default=1)
    response_started_at: Mapped[datetime] = mapped_column(UTCDateTime())
    done_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    projection_revision: Mapped[int] = mapped_column(Integer, default=1)
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime())
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime())
    last_observed_run_id: Mapped[int | None] = mapped_column(ForeignKey("scan_runs.id"))
    status_basis_run_id: Mapped[int | None] = mapped_column(ForeignKey("scan_runs.id"))
    observation_count: Mapped[int] = mapped_column(Integer, default=0)
    # --- SLA (PRD §10.3 + ADR 0024 D13): HKT calendar date of the current cycle's deadline
    due_date: Mapped[date | None] = mapped_column(Date)
    # --- manual work fields (never lifecycle)
    business_priority: Mapped[str | None] = mapped_column(String(4))  # P0..P3
    expected_completion: Mapped[date | None] = mapped_column(Date)
    work_note: Mapped[str | None] = mapped_column(Text)
    processing: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _now_col()
    updated_at: Mapped[datetime] = _now_col(onupdate=utcnow)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    application: Mapped[Application] = relationship()
    repository: Mapped[Repository | None] = relationship()
    environment: Mapped[Environment | None] = relationship()

    __mapper_args__ = {"version_id_col": row_version}

    @property
    def key(self) -> str:
        return f"F-{self.id:06d}"


class Observation(Base):
    __tablename__ = "observations"
    __table_args__ = (
        UniqueConstraint("artifact_id", "parser_version", "source_record_key", name="uq_obs_source"),
        Index("ix_obs_finding_observed", "finding_id", "observed_at"),
        Index("ix_obs_run", "scan_run_id"),
        Index("ix_obs_series_run", "series_id", "scan_run_id"),
        Index("ix_obs_fingerprint", "asset_scope_key", "fingerprint"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    finding_id: Mapped[int | None] = mapped_column(ForeignKey("findings.id"))
    scan_run_id: Mapped[int] = mapped_column(ForeignKey("scan_runs.id"))
    series_id: Mapped[int | None] = mapped_column(ForeignKey("scan_series.id"))
    artifact_id: Mapped[int] = mapped_column(ForeignKey("artifacts.id"))
    artifact_parse_id: Mapped[int] = mapped_column(ForeignKey("artifact_parses.id"))
    source_record_key: Mapped[str] = mapped_column(String(500))
    parser_name: Mapped[str] = mapped_column(String(50))
    parser_version: Mapped[str] = mapped_column(String(20))
    asset_scope_key: Mapped[str] = mapped_column(String(200))
    fingerprint: Mapped[str] = mapped_column(String(64))
    canonical_rule: Mapped[str] = mapped_column(String(500))
    canonical_finding: Mapped[str] = mapped_column(String(500))
    canonical_location: Mapped[str] = mapped_column(String(1200))
    identity_quality: Mapped[str] = mapped_column(String(30))
    normalization_trace: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    finding_type: Mapped[str] = mapped_column(String(20))
    scanner: Mapped[str] = mapped_column(String(50))
    tool_version: Mapped[str | None] = mapped_column(String(100))
    rule_id: Mapped[str | None] = mapped_column(String(255))
    cwe: Mapped[str | None] = mapped_column(String(50))
    raw_severity: Mapped[str | None] = mapped_column(String(30))
    severity_source: Mapped[str] = mapped_column(String(60))
    normalized_severity: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(500))
    message: Mapped[str | None] = mapped_column(Text)
    file_path: Mapped[str | None] = mapped_column(String(1000))
    start_line: Mapped[int | None] = mapped_column(Integer)
    end_line: Mapped[int | None] = mapped_column(Integer)
    symbol: Mapped[str | None] = mapped_column(String(500))
    package_name: Mapped[str | None] = mapped_column(String(300))
    package_version: Mapped[str | None] = mapped_column(String(100))
    fixed_version: Mapped[str | None] = mapped_column(String(200))
    ecosystem: Mapped[str | None] = mapped_column(String(50))
    manifest_path: Mapped[str | None] = mapped_column(String(1000))
    endpoint: Mapped[str | None] = mapped_column(String(1000))
    http_method: Mapped[str | None] = mapped_column(String(10))
    parameter: Mapped[str | None] = mapped_column(String(255))
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # masked, never plaintext secrets
    raw_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # sanitised original fields
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime())
    is_preliminary: Mapped[bool] = mapped_column(Boolean, default=False)
    environment_id: Mapped[int | None] = mapped_column(ForeignKey("environments.id"))
    created_at: Mapped[datetime] = _now_col()

    scan_run: Mapped[ScanRun] = relationship()


class ObservationCorrection(Base):
    """Append-only corrections: superseded by a newer parser, re-linked, invalidated."""

    __tablename__ = "observation_corrections"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    observation_id: Mapped[int] = mapped_column(ForeignKey("observations.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # superseded|relinked|invalidated
    from_finding_id: Mapped[int | None] = mapped_column(ForeignKey("findings.id"))
    to_finding_id: Mapped[int | None] = mapped_column(ForeignKey("findings.id"))
    reason: Mapped[str] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = _now_col()


class FindingLink(Base):
    """``duplicate_suggestion`` between near-identical identity triples (Spec 0009 §3); display only."""

    __tablename__ = "finding_links"
    __table_args__ = (UniqueConstraint("kind", "source_finding_id", "target_finding_id", name="uq_link"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    kind: Mapped[str] = mapped_column(String(30))
    source_finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"), index=True)
    target_finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"), index=True)
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now_col()


class FindingScanBinding(Base):
    """Finding × Series latest presence (Spec 0009 §4). Created on the first presence in that Series."""

    __tablename__ = "finding_scan_bindings"
    __table_args__ = (UniqueConstraint("finding_id", "series_id", name="uq_binding"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"), index=True)
    series_id: Mapped[int] = mapped_column(ForeignKey("scan_series.id"), index=True)
    presence: Mapped[str] = mapped_column(String(10))  # present|absent
    first_present_at: Mapped[datetime] = mapped_column(UTCDateTime())
    last_present_at: Mapped[datetime] = mapped_column(UTCDateTime())
    last_present_run_id: Mapped[int | None] = mapped_column(ForeignKey("scan_runs.id"))
    # First valid absent snapshot after the last presence ("cleared"); null while present.
    cleared_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    cleared_run_id: Mapped[int | None] = mapped_column(ForeignKey("scan_runs.id"))
    last_absent_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    watermark_at: Mapped[datetime] = mapped_column(UTCDateTime())
    watermark_github_run_id: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = _now_col()
    updated_at: Mapped[datetime] = _now_col(onupdate=utcnow)


class FindingResponseCycle(Base):
    """One To do → Done round. Rows of superseded projection revisions are kept (Spec 0009 §6)."""

    __tablename__ = "finding_response_cycles"
    __table_args__ = (
        UniqueConstraint("finding_id", "projection_revision", "cycle_no", name="uq_cycle_revision"),
        Index("ix_cycle_done", "done_at"),
        Index("ix_cycle_started", "started_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"), index=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"))
    cycle_no: Mapped[int] = mapped_column(Integer)
    projection_revision: Mapped[int] = mapped_column(Integer, default=1)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime())
    start_run_id: Mapped[int | None] = mapped_column(ForeignKey("scan_runs.id"))
    done_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    done_run_id: Mapped[int | None] = mapped_column(ForeignKey("scan_runs.id"))
    response_seconds: Mapped[int | None] = mapped_column(BigInteger)
    due_date: Mapped[date | None] = mapped_column(Date)  # deadline in force when the cycle ended
    owner_oids: Mapped[list[str]] = mapped_column(JSON, default=list)  # Owners when Done (人均整改耗时)
    superseded: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _now_col()


class StatusHistory(Base):
    """Append-only projection events: appeared / reappeared / done / projection_corrected."""

    __tablename__ = "status_history"
    __table_args__ = (
        UniqueConstraint("finding_id", "projection_revision", "cycle_no", "kind", name="uq_status_event"),
        Index("ix_status_history_finding_ts", "finding_id", "event_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"))
    kind: Mapped[str] = mapped_column(String(30))
    from_state: Mapped[str | None] = mapped_column(String(10))
    to_state: Mapped[str] = mapped_column(String(10))
    cycle_no: Mapped[int] = mapped_column(Integer)
    projection_revision: Mapped[int] = mapped_column(Integer, default=1)
    scan_run_id: Mapped[int | None] = mapped_column(ForeignKey("scan_runs.id"))
    event_at: Mapped[datetime] = mapped_column(UTCDateTime())
    automation_version: Mapped[str] = mapped_column(String(20))
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    request_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _now_col()


class PriorityChange(Base):
    __tablename__ = "priority_changes"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"), index=True)
    from_priority: Mapped[str | None] = mapped_column(String(4))
    to_priority: Mapped[str | None] = mapped_column(String(4))
    reason: Mapped[str | None] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = _now_col()


class SecurityGateDecision(Base):
    """Dashboard Admin decision on a Run's security gate; never changes Finding State."""

    __tablename__ = "security_gate_decisions"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    scan_run_id: Mapped[int] = mapped_column(ForeignKey("scan_runs.id"), index=True)
    decision: Mapped[str] = mapped_column(String(20))  # approve|reject
    reason: Mapped[str] = mapped_column(Text)
    actor_oid: Mapped[str] = mapped_column(String(64))
    actor_name: Mapped[str] = mapped_column(String(200))
    request_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _now_col()


class RemediationPackage(Base):
    """A generated remediation ZIP (Spec 0010 §整改包下载); the archive itself lives in the blob store."""

    __tablename__ = "remediation_packages"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"), index=True)
    finding_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    language: Mapped[str] = mapped_column(String(10))
    filters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    blob_uri: Mapped[str] = mapped_column(String(1000))
    file_name: Mapped[str] = mapped_column(String(200))
    manifest: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    generated_by_oid: Mapped[str] = mapped_column(String(64))
    generated_by_name: Mapped[str] = mapped_column(String(200))
    generated_at: Mapped[datetime] = _now_col()


# --------------------------------------------------------------------------- notifications & identity


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_notification_dedupe"),
        Index("ix_notification_dedupe_status", "dedupe_key", "status"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    event_type: Mapped[str] = mapped_column(String(40))
    finding_id: Mapped[int | None] = mapped_column(ForeignKey("findings.id"))
    scan_run_id: Mapped[int | None] = mapped_column(ForeignKey("scan_runs.id"))
    application_id: Mapped[str | None] = mapped_column(ForeignKey("applications.id"))
    recipient: Mapped[str] = mapped_column(String(320))
    channel: Mapped[str] = mapped_column(String(10))  # teams|email
    immediate: Mapped[bool] = mapped_column(Boolean, default=False)
    dedupe_key: Mapped[str] = mapped_column(String(64))
    subject: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|sent|failed|abandoned
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    next_attempt_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = _now_col()


class Person(Base):
    """Directory of people (SSO / password sign-ins, Auth Gateway additions, Registry owners).

    ``entra_oid`` is the stable, opaque principal ID: the Entra object ID, ``local:<email>`` for early test
    accounts, or ``gateway:<id>`` for a user added in the Auth Gateway / ``sscc-auth`` before any SSO sign-in.
    After an e-mail change (Spec 0013) it no longer matches the e-mail; look people up by ``email``.
    """

    __tablename__ = "people"

    entra_oid: Mapped[str] = mapped_column(String(80), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(320), index=True)
    source: Mapped[str] = mapped_column(String(20), default="registry")  # entra|gateway|registry|local
    added_by: Mapped[str | None] = mapped_column(String(200))
    added_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_seen_at: Mapped[datetime] = _now_col()
    # ADR 0029 D7: a disabled person cannot sign in; grants, pages, Scope and ownership are kept.
    disabled_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    disabled_by: Mapped[str | None] = mapped_column(String(200))
    # Optimistic lock for Auth Gateway account edits only; ``last_seen_at`` refreshes do not bump it.
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")


class LocalCredential(Base):
    """Password of a person for ``SSCC_AUTH_MODE=password`` (ADR 0029). Only the argon2id hash is stored."""

    __tablename__ = "local_credentials"

    person_oid: Mapped[str] = mapped_column(ForeignKey("people.entra_oid"), primary_key=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(10))  # initial|user_set
    set_at: Mapped[datetime] = _now_col()
    set_by: Mapped[str] = mapped_column(String(200))
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime())  # initial passwords only
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": row_version}


class UserRole(Base):
    """Global role grants made in the Auth Gateway (Dashboard Admin / IT Head / Security Admin)."""

    __tablename__ = "user_roles"
    __table_args__ = (Index("ix_user_role_active", "person_oid", "role", "revoked_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    person_oid: Mapped[str] = mapped_column(ForeignKey("people.entra_oid"), index=True)
    role: Mapped[str] = mapped_column(String(30))
    granted_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = _now_col()
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    revoked_by: Mapped[str | None] = mapped_column(String(200))


class UserAccess(Base):
    """Page bundle and Application Scope of a user (Spec 0010 Auth Gateway). Absent row = role defaults."""

    __tablename__ = "user_access"

    person_oid: Mapped[str] = mapped_column(ForeignKey("people.entra_oid"), primary_key=True)
    pages: Mapped[list[str] | None] = mapped_column(JSON)  # null = every page of the user's roles
    scope_all: Mapped[bool] = mapped_column(Boolean, default=True)
    application_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    updated_by: Mapped[str] = mapped_column(String(200))
    updated_at: Mapped[datetime] = _now_col(onupdate=utcnow)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": row_version}


class AuthSession(Base):
    """Server-side session behind the ``HttpOnly`` cookie (ADR 0026 D8). Only the token hash is stored."""

    __tablename__ = "auth_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # sha256(token)
    person_oid: Mapped[str] = mapped_column(ForeignKey("people.entra_oid"), index=True)
    email: Mapped[str] = mapped_column(String(320))
    auth_mode: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = _now_col()
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
    last_seen_at: Mapped[datetime] = _now_col()
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    revoke_reason: Mapped[str | None] = mapped_column(
        String(30)
    )  # signed_out|expired|access_removed|password_changed|password_reset|email_changed|disabled


class AuthAttempt(Base):
    """Failed sign-in counter per keyed identifier / source hash (ADR 0026 D7)."""

    __tablename__ = "auth_attempts"
    __table_args__ = (UniqueConstraint("kind", "key_hash", name="uq_auth_attempt"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))  # account|source
    key_hash: Mapped[str] = mapped_column(String(64))
    failures: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime())
    updated_at: Mapped[datetime] = _now_col(onupdate=utcnow)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_app_ts", "application_id", "created_at"),
        Index("ix_audit_actor_ts", "actor_oid", "created_at"),
        Index("ix_audit_category_ts", "category", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    created_at: Mapped[datetime] = _now_col()
    actor_oid: Mapped[str] = mapped_column(String(80))
    actor_name: Mapped[str] = mapped_column(String(200))
    actor_role: Mapped[str | None] = mapped_column(String(30))  # active role when the event happened
    action: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(20))
    target_type: Mapped[str] = mapped_column(String(50))
    target_id: Mapped[str | None] = mapped_column(String(100))
    application_id: Mapped[str | None] = mapped_column(String(64))
    before_digest: Mapped[str | None] = mapped_column(String(64))
    after_digest: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    request_id: Mapped[str | None] = mapped_column(String(64))
    client_ip: Mapped[str | None] = mapped_column(String(64))
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))

    @property
    def key(self) -> str:
        return f"AUD-{self.id}"


# --------------------------------------------------------------------------- platform


class Holiday(Base):
    __tablename__ = "holidays"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(20), default="hk_public")  # hk_public|company
    created_by: Mapped[str] = mapped_column(String(200), default="system")
    created_at: Mapped[datetime] = _now_col()


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"

    delivery_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event: Mapped[str] = mapped_column(String(50))
    action: Mapped[str | None] = mapped_column(String(50))
    payload_sha256: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(30))  # enqueued|ignored
    received_at: Mapped[datetime] = _now_col()


class Job(Base):
    """Durable work queue (transactional outbox). Azure Storage Queue only carries wake-up signals."""

    __tablename__ = "jobs"
    __table_args__ = (Index("ix_job_status_available", "status", "available_at"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    dedupe_key: Mapped[str | None] = mapped_column(String(200), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|running|done|dead
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[datetime] = _now_col()
    locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now_col()
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class SavedView(Base):
    __tablename__ = "saved_views"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_oid: Mapped[str] = mapped_column(String(80), index=True)
    page: Mapped[str] = mapped_column(String(30), default="findings")
    name: Mapped[str] = mapped_column(String(100))
    query: Mapped[str] = mapped_column(String(2000))
    created_at: Mapped[datetime] = _now_col()


class SyncState(Base):
    __tablename__ = "sync_state"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(String(1000))
    updated_at: Mapped[datetime] = _now_col(onupdate=utcnow)
