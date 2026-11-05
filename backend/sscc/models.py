"""ORM model - plan section 8.

Rules enforced here and in the services:
* nothing in the business tables is hard-deleted (Invalidated / retired flags instead);
* Observation facts are immutable - only the ``finding_id`` association can move, and every move is
  recorded in ``observation_corrections``;
* audit, status history and decisions are append-only (DB triggers on Azure SQL, see migrations).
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
    status: Mapped[str] = mapped_column(String(20), default="onboarding")  # onboarding|active|retired
    tracking_mode: Mapped[str] = mapped_column(String(20), default="dry_run")  # dry_run|official
    escalation_contact: Mapped[str | None] = mapped_column(String(200))
    escalation_contact_email: Mapped[str | None] = mapped_column(String(320))
    sla_tier: Mapped[str] = mapped_column(String(20), default="standard")
    auditor_group_id: Mapped[str | None] = mapped_column(String(64))  # Entra group -> scoped read-only
    # True until a Security Admin confirms the Owners of an Application whose legacy owner contacts could
    # not be mapped to people (ADR 0014).
    owner_migration_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notify_emails: Mapped[list[str]] = mapped_column(JSON, default=list)
    teams_webhook_secret_name: Mapped[str | None] = mapped_column(String(127))  # Key Vault secret name
    onboarded_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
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


class ApplicationOwner(Base):
    """The 1-2 people accountable for an Application; the only source of the Owner role (ADR 0014).

    Configuration, replaced as a whole by ``sscc.ownership.service.set_owners``; every change is audited
    with the full before/after lists, which is where the history lives."""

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
    expected_cadence_hours: Mapped[int | None] = mapped_column(Integer)
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    environment_id: Mapped[int | None] = mapped_column(ForeignKey("environments.id"))
    # Glob patterns of artifact names this workflow must publish (input contract, plan 5.5).
    expected_artifacts: Mapped[list[str]] = mapped_column(JSON, default=list)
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
    display_title: Mapped[str | None] = mapped_column(String(500))  # e.g. "... | target=PRD | ..."
    # [{name, conclusion}] from the Jobs API - decides which artifacts the contract requires.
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


# --------------------------------------------------------------------------- findings


class Finding(Base):
    __tablename__ = "findings"
    __table_args__ = (
        UniqueConstraint("fingerprint_version", "fingerprint", name="uq_finding_fingerprint"),
        Index("ix_finding_app_status_priority", "application_id", "status", "business_priority"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id"))
    repository_id: Mapped[int | None] = mapped_column(ForeignKey("repositories.id"))
    environment_id: Mapped[int | None] = mapped_column(ForeignKey("environments.id"))
    finding_type: Mapped[str] = mapped_column(String(20))
    scanner: Mapped[str] = mapped_column(String(50))
    rule_id: Mapped[str | None] = mapped_column(String(255))
    cwe: Mapped[str | None] = mapped_column(String(50))
    category: Mapped[str | None] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    recommendation: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(1000))
    component: Mapped[str | None] = mapped_column(String(500))
    fingerprint: Mapped[str] = mapped_column(String(64))
    fingerprint_version: Mapped[str] = mapped_column(String(10))
    scanner_severity: Mapped[str] = mapped_column(String(10))
    business_priority: Mapped[str | None] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20), default="new")
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime())
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime())
    last_observed_run_id: Mapped[int | None] = mapped_column(ForeignKey("scan_runs.id"))
    observation_count: Mapped[int] = mapped_column(Integer, default=0)
    triaged_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    triaged_by: Mapped[str | None] = mapped_column(String(200))
    confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    fix_clock_started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    ack_due_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    fix_due_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    ready_for_retest_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    ready_for_retest_by: Mapped[str | None] = mapped_column(String(200))
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    closed_by: Mapped[str | None] = mapped_column(String(200))
    close_reason: Mapped[str | None] = mapped_column(Text)
    reopen_count: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_of_id: Mapped[int | None] = mapped_column(ForeignKey("findings.id"))
    risk_accepted_until: Mapped[datetime | None] = mapped_column(UTCDateTime())
    latest_pr_url: Mapped[str | None] = mapped_column(String(500))
    latest_commit_sha: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = _now_col()
    updated_at: Mapped[datetime] = _now_col(onupdate=utcnow)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    application: Mapped[Application] = relationship()
    repository: Mapped[Repository | None] = relationship()
    environment: Mapped[Environment | None] = relationship()
    duplicate_of: Mapped[Finding | None] = relationship(remote_side="Finding.id")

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
        Index("ix_obs_fingerprint", "fingerprint_version", "fingerprint"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    finding_id: Mapped[int | None] = mapped_column(ForeignKey("findings.id"))
    scan_run_id: Mapped[int] = mapped_column(ForeignKey("scan_runs.id"))
    artifact_id: Mapped[int] = mapped_column(ForeignKey("artifacts.id"))
    artifact_parse_id: Mapped[int] = mapped_column(ForeignKey("artifact_parses.id"))
    source_record_key: Mapped[str] = mapped_column(String(500))
    parser_name: Mapped[str] = mapped_column(String(50))
    parser_version: Mapped[str] = mapped_column(String(20))
    fingerprint: Mapped[str] = mapped_column(String(64))
    fingerprint_version: Mapped[str] = mapped_column(String(10))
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
    """Append-only corrections: superseded by a newer parser, re-linked by merge/split, invalidated."""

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
    """Merge / split / related-root-cause records between findings."""

    __tablename__ = "finding_links"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))  # merge|split|related|duplicate_suggestion
    source_finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"), index=True)
    target_finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"), index=True)
    reason: Mapped[str | None] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = _now_col()


class Assignment(Base):
    """Legacy Finding assignment history (ADR 0014). Read-only: kept for the Timeline and audit; the
    ownership migration closed every open row and nothing writes this table any more."""

    __tablename__ = "assignments"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"), index=True)
    assignee_oid: Mapped[str] = mapped_column(String(64))
    assignee_name: Mapped[str] = mapped_column(String(200))
    assigned_by: Mapped[str] = mapped_column(String(200))
    started_at: Mapped[datetime] = _now_col()
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"), index=True)
    type: Mapped[str] = mapped_column(String(30))
    uri: Mapped[str | None] = mapped_column(String(1000))
    sha256: Mapped[str | None] = mapped_column(String(64))
    description: Mapped[str | None] = mapped_column(Text)
    result: Mapped[str | None] = mapped_column(String(20))  # retest evidence: passed|failed
    visibility: Mapped[str] = mapped_column(String(20), default="internal")  # internal|restricted
    submitted_by: Mapped[str] = mapped_column(String(200))
    submitted_by_oid: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _now_col()


class StatusHistory(Base):
    __tablename__ = "status_history"
    __table_args__ = (Index("ix_status_history_finding_ts", "finding_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"))
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20))
    actor: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str | None] = mapped_column(Text)
    request_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _now_col()


class PriorityChange(Base):
    __tablename__ = "priority_changes"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"), index=True)
    from_priority: Mapped[str | None] = mapped_column(String(10))
    to_priority: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str] = mapped_column(Text)
    actor: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = _now_col()


class ExceptionRequest(Base):
    __tablename__ = "exception_requests"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("findings.id"), index=True)
    type: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    reason: Mapped[str] = mapped_column(Text)
    requested_by: Mapped[str] = mapped_column(String(200))
    requested_by_oid: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime())  # Risk Accepted only
    duplicate_of_id: Mapped[int | None] = mapped_column(ForeignKey("findings.id"))
    security_approved_by: Mapped[str | None] = mapped_column(String(200))
    owner_approved_by: Mapped[str | None] = mapped_column(String(200))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = _now_col()
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    decisions: Mapped[list[ExceptionDecision]] = relationship(order_by="ExceptionDecision.id")

    __mapper_args__ = {"version_id_col": row_version}


class ExceptionDecision(Base):
    __tablename__ = "exception_decisions"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    exception_id: Mapped[int] = mapped_column(ForeignKey("exception_requests.id"), index=True)
    approver: Mapped[str] = mapped_column(String(200))
    approver_oid: Mapped[str] = mapped_column(String(64))
    approver_role: Mapped[str] = mapped_column(String(30))
    decision: Mapped[str] = mapped_column(String(20))  # approve|reject
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now_col()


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


class UserRole(Base):
    """Explicit role grants in addition to Entra group mappings."""

    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("entra_oid", "role", "application_id", name="uq_user_role"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entra_oid: Mapped[str] = mapped_column(String(64), index=True)
    display_name: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(320))
    role: Mapped[str] = mapped_column(String(30))
    application_id: Mapped[str | None] = mapped_column(ForeignKey("applications.id"))  # null = global
    granted_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = _now_col()
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class Person(Base):
    """Directory cache of people (SSO sign-ins, Registry owners), used for owner pickers and notifications."""

    __tablename__ = "people"

    entra_oid: Mapped[str] = mapped_column(String(64), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(320))
    last_seen_at: Mapped[datetime] = _now_col()


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_app_ts", "application_id", "created_at"),
        Index("ix_audit_actor_ts", "actor_oid", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    created_at: Mapped[datetime] = _now_col()
    actor_oid: Mapped[str] = mapped_column(String(64))
    actor_name: Mapped[str] = mapped_column(String(200))
    action: Mapped[str] = mapped_column(String(80))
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
    owner_oid: Mapped[str] = mapped_column(String(64), index=True)
    page: Mapped[str] = mapped_column(String(30), default="findings")
    name: Mapped[str] = mapped_column(String(100))
    query: Mapped[str] = mapped_column(String(2000))
    created_at: Mapped[datetime] = _now_col()


class SyncState(Base):
    __tablename__ = "sync_state"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(String(1000))
    updated_at: Mapped[datetime] = _now_col(onupdate=utcnow)
