"""API contract (request / response models). The React app's ``src/api/types.ts`` mirrors this file."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

T = TypeVar("T")

Priority = Literal["critical", "high", "medium", "low", "info"]
SlaState = Literal["on_track", "due_soon", "overdue", "paused", "met", "missed", "none"]
Freshness = Literal["fresh", "stale", "missing", "dq_failed"]


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(ApiModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


# --------------------------------------------------------------------------- identity


class MeOut(ApiModel):
    oid: str
    name: str
    email: str | None
    global_role: str  # security_admin | auditor | none
    app_roles: dict[str, list[str]]  # application_id -> [app_owner|auditor]
    capabilities: list[str]  # global capabilities, e.g. "replay", "configure_policy"
    auth_mode: str


class PersonOut(ApiModel):
    oid: str
    name: str
    email: str | None


class OwnerOut(ApiModel):
    """An Application Owner (ADR 0014)."""

    oid: str
    name: str
    email: str | None


class DevPersonaOut(ApiModel):
    key: str
    name: str
    description: str


class ClientConfigOut(ApiModel):
    auth_mode: str
    environment: str
    entra_tenant_id: str | None
    entra_client_id: str | None
    entra_api_scope: str | None
    dev_personas: list[DevPersonaOut]


# --------------------------------------------------------------------------- scan runs


class DQMessage(ApiModel):
    code: str
    level: Literal["error", "warning", "info"]
    message: str
    file: str | None = None


class ParseOut(ApiModel):
    id: int
    file_path: str
    parser_name: str
    parser_version: str
    schema_id: str | None
    tool_name: str | None
    tool_version: str | None
    raw_count: int | None
    parsed_count: int | None
    status: str
    messages: list[dict[str, Any]]
    parsed_at: datetime


class ArtifactOut(ApiModel):
    id: int
    github_artifact_id: int
    name: str
    size_bytes: int | None
    sha256: str | None
    download_status: str
    download_error: str | None
    expired: bool
    gh_created_at: datetime | None
    gh_expires_at: datetime | None
    parses: list[ParseOut]


class ScanRunOut(ApiModel):
    id: int
    application_id: str
    application_name: str
    repository: str
    workflow_id: int
    workflow_name: str
    github_run_id: int
    run_number: int | None
    run_attempt: int
    html_url: str | None
    display_title: str | None = None
    event: str | None
    head_branch: str | None
    head_sha: str | None
    is_default_branch: bool
    environment: str | None
    started_at: datetime | None
    completed_at: datetime | None
    status: str | None
    conclusion: str | None
    ingest_status: str
    artifact_status: str
    artifact_count: int
    raw_record_count: int | None
    imported_observation_count: int | None
    dq_status: str
    dq_summary: str | None


class ScanRunDetailOut(ScanRunOut):
    actor: str | None
    pull_requests: list[dict[str, Any]]
    dq_messages: list[DQMessage]
    artifacts: list[ArtifactOut]
    severity_counts: dict[str, int]
    new_finding_count: int
    can_replay: bool


class ReplayRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)


class JobOut(ApiModel):
    id: int
    kind: str
    status: str


# --------------------------------------------------------------------------- findings


class FindingOut(ApiModel):
    id: int
    key: str
    title: str
    finding_type: str
    scanner: str
    rule_id: str | None
    application_id: str
    application_name: str
    environment: str | None
    status: str
    business_priority: str | None
    scanner_severity: str
    effective_priority: str  # business priority if triaged, else scanner severity
    first_seen_at: datetime
    last_seen_at: datetime
    ack_due_at: datetime | None
    fix_due_at: datetime | None
    sla_state: SlaState
    overdue_days: int | None
    location: str | None
    latest_pr_url: str | None
    latest_commit_sha: str | None
    observation_count: int
    row_version: int


class ObservationOut(ApiModel):
    id: int
    scan_run_id: int
    github_run_id: int
    run_url: str | None
    workflow_name: str
    head_branch: str | None
    head_sha: str | None
    observed_at: datetime
    scanner: str
    tool_version: str | None
    parser_name: str
    parser_version: str
    source_record_key: str
    rule_id: str | None
    raw_severity: str | None
    severity_source: str
    normalized_severity: str
    title: str
    message: str | None
    file_path: str | None
    start_line: int | None
    end_line: int | None
    package_name: str | None
    package_version: str | None
    fixed_version: str | None
    endpoint: str | None
    http_method: str | None
    parameter: str | None
    evidence: dict[str, Any]
    is_preliminary: bool
    corrections: list[str]


class StatusHistoryOut(ApiModel):
    id: int
    from_status: str | None
    to_status: str
    actor: str
    reason: str | None
    created_at: datetime


class PriorityChangeOut(ApiModel):
    id: int
    from_priority: str | None
    to_priority: str
    reason: str
    actor: str
    created_at: datetime


class AssignmentOut(ApiModel):
    """Legacy Finding assignment history (ADR 0014): read-only, never written by the API."""

    id: int
    assignee_oid: str
    assignee_name: str
    assigned_by: str
    started_at: datetime
    ended_at: datetime | None


class EvidenceOut(ApiModel):
    id: int
    type: str
    uri: str | None
    sha256: str | None
    description: str | None
    result: str | None
    visibility: str
    submitted_by: str
    created_at: datetime


class ExceptionDecisionOut(ApiModel):
    approver: str
    approver_role: str
    decision: str
    comment: str | None
    created_at: datetime


class ExceptionOut(ApiModel):
    id: int
    finding_id: int
    finding_key: str
    finding_title: str
    application_id: str
    type: str
    status: str
    reason: str
    requested_by: str
    expires_at: datetime | None
    duplicate_of_key: str | None
    security_approved_by: str | None
    owner_approved_by: str | None
    decided_at: datetime | None
    created_at: datetime
    decisions: list[ExceptionDecisionOut]
    can_decide: bool
    row_version: int


class FindingLinkOut(ApiModel):
    kind: str
    other_finding_id: int
    other_finding_key: str
    direction: Literal["outgoing", "incoming"]
    reason: str | None
    actor: str
    created_at: datetime


class FindingPermissions(ApiModel):
    triage: bool
    set_priority: bool
    update_remediation: bool
    submit_evidence: bool
    request_retest: bool
    close: bool
    request_exception: bool
    invalidate: bool
    merge_split: bool


class FindingDetailOut(FindingOut):
    description: str | None
    recommendation: str | None
    cwe: str | None
    category: str | None
    component: str | None
    repository: str | None
    fingerprint: str
    fingerprint_version: str
    triaged_at: datetime | None
    triaged_by: str | None
    confirmed_at: datetime | None
    ready_for_retest_at: datetime | None
    ready_for_retest_by: str | None
    closed_at: datetime | None
    closed_by: str | None
    close_reason: str | None
    reopen_count: int
    duplicate_of_key: str | None
    risk_accepted_until: datetime | None
    owners: list[OwnerOut]
    observations: list[ObservationOut]
    history: list[StatusHistoryOut]
    priority_changes: list[PriorityChangeOut]
    assignments: list[AssignmentOut]
    evidence: list[EvidenceOut]
    exceptions: list[ExceptionOut]
    links: list[FindingLinkOut]
    allowed_transitions: list[str]
    close_blockers: list[str]
    permissions: FindingPermissions


class VersionedRequest(BaseModel):
    """Optimistic concurrency: the client echoes the row_version it rendered."""

    row_version: int


class TransitionRequest(VersionedRequest):
    to_status: str
    reason: str | None = Field(default=None, max_length=4000)
    confirm: bool = False


class PriorityRequest(VersionedRequest):
    priority: Priority
    reason: str = Field(min_length=5, max_length=2000)


_ALLOWED_SCHEMES = ("https://",)


class EvidenceRequest(BaseModel):
    type: Literal["pull_request", "commit", "deployment", "configuration", "manual_verification", "note"]
    uri: str | None = Field(default=None, max_length=1000)
    description: str | None = Field(default=None, max_length=4000)
    result: Literal["passed", "failed"] | None = None
    visibility: Literal["internal", "restricted"] = "internal"

    @field_validator("uri")
    @classmethod
    def _safe_uri(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        if not value.lower().startswith(_ALLOWED_SCHEMES):
            raise ValueError("evidence links must be https:// URLs")
        HttpUrl(value)
        return value


class RetestRequest(VersionedRequest):
    comment: str = Field(min_length=5, max_length=4000)
    confirm: bool = False


class ExceptionCreateRequest(VersionedRequest):
    type: Literal["false_positive", "risk_accepted", "duplicate", "invalidated"]
    reason: str = Field(min_length=10, max_length=4000)
    expires_on: date | None = None  # Risk Accepted - mandatory
    duplicate_of_id: int | None = None  # Duplicate - mandatory
    confirm: bool = False


class ExceptionDecisionRequest(VersionedRequest):
    decision: Literal["approve", "reject"]
    comment: str = Field(min_length=3, max_length=4000)
    confirm: bool = False


class MergeRequest(VersionedRequest):
    primary_finding_id: int
    reason: str = Field(min_length=10, max_length=2000)


class SplitRequest(VersionedRequest):
    observation_ids: list[int] = Field(min_length=1, max_length=500)
    title: str = Field(min_length=3, max_length=500)
    reason: str = Field(min_length=10, max_length=2000)


class BulkRequest(BaseModel):
    """Bulk actions are restricted to set priority and request retest (plan 12.7, ADR 0014)."""

    action: Literal["set_priority", "request_retest"]
    finding_ids: list[int] = Field(min_length=1, max_length=200)
    priority: Priority | None = None
    reason: str = Field(min_length=5, max_length=2000)


class BulkResultItem(ApiModel):
    finding_id: int
    ok: bool
    error: str | None = None


class BulkResult(ApiModel):
    results: list[BulkResultItem]


class SavedViewIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    page: Literal["findings", "scan_runs"] = "findings"
    query: str = Field(max_length=2000)


class SavedViewOut(ApiModel):
    id: int
    name: str
    page: str
    query: str
    created_at: datetime


# --------------------------------------------------------------------------- applications


class WorkflowCoverageOut(ApiModel):
    workflow_id: int
    name: str
    repository: str
    required: bool
    expected_cadence_hours: int | None
    last_run_at: datetime | None
    last_run_conclusion: str | None
    last_import_at: datetime | None
    last_dq_status: str | None
    freshness: Freshness
    environment: str | None


class Progress30d(ApiModel):
    """Findings open 30 days ago plus findings first seen since; completed = currently closed (spec 0002)."""

    completed: int
    total: int
    rate: float | None  # null when total == 0


class SlaSummary(ApiModel):
    met: int
    total: int
    rate: float | None


class ScanSummary(ApiModel):
    healthy_required: int
    required_total: int
    runs_30d: int
    freshness: Freshness


class RemediationCounts(ApiModel):
    to_do: int
    in_progress: int
    done: int


class ApplicationPortfolioItem(ApiModel):
    """One row per Application, shared by Overview, Findings groups and Applications (spec 0002)."""

    id: str
    name: str
    status: str
    tracking_mode: str
    owner_migration_required: bool
    owners: list[OwnerOut]
    progress_30d: Progress30d
    open_critical: int
    open_high: int
    open_medium: int
    backlog: int
    overdue: int
    next_due_at: datetime | None
    remediation: RemediationCounts
    sla: SlaSummary
    closed_30d: int
    scans: ScanSummary
    row_version: int


class RunApplicationGroupOut(ApiModel):
    """One Application row on the workflow/run monitoring page (spec 0004)."""

    application: ApplicationPortfolioItem
    matched: int


class OwnersUpdate(VersionedRequest):
    """Replace the Application Owners (1-2 people, Security Admin only). The count is validated after
    authorisation so a non-admin always gets 403 rather than a validation error."""

    owner_oids: list[str] = Field(max_length=20)


class OwnerWorkloadOut(ApiModel):
    key: str  # owner oids in display order, comma separated; "" = applications without owners
    owners: list[OwnerOut]
    application_ids: list[str]
    applications: int
    progress_30d: Progress30d
    open_critical: int
    open_high: int
    open_medium: int
    overdue: int


class RemediationLaneOut(ApiModel):
    items: list[FindingOut]
    total: int


class ApplicationRemediationBoardOut(ApiModel):
    application: ApplicationPortfolioItem
    to_do: RemediationLaneOut
    in_progress: RemediationLaneOut
    done: RemediationLaneOut


class RepositoryOut(ApiModel):
    id: int
    full_name: str
    default_branch: str
    github_repo_id: int
    active: bool


class EnvironmentOut(ApiModel):
    id: int
    name: str
    type: str
    base_url: str | None
    active: bool


class TrendPoint(ApiModel):
    period_start: date
    new: int
    closed: int
    reopened: int
    open_total: int | None = None


class MatrixCell(ApiModel):
    priority: str
    status: str
    count: int


class AuditEventOut(ApiModel):
    id: int
    created_at: datetime
    actor_name: str
    action: str
    target_type: str
    target_id: str | None
    application_id: str | None
    details: dict[str, Any]
    request_id: str | None


class ApplicationDetailOut(ApplicationPortfolioItem):
    description: str | None
    escalation_contact: str | None
    escalation_contact_email: str | None
    sla_tier: str
    auditor_group_id: str | None
    notify_emails: list[str]
    teams_channel_configured: bool
    onboarded_at: datetime | None
    repositories: list[RepositoryOut]
    environments: list[EnvironmentOut]
    workflows: list[WorkflowCoverageOut]
    trend: list[TrendPoint]
    matrix: list[MatrixCell]
    recent_activity: list[AuditEventOut]
    can_edit: bool
    can_manage_owners: bool


class ApplicationUpdate(VersionedRequest):
    name: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    escalation_contact: str | None = Field(default=None, max_length=200)
    escalation_contact_email: str | None = Field(default=None, max_length=320)
    notify_emails: list[str] | None = Field(default=None, max_length=20)
    # Security Admin only:
    status: Literal["onboarding", "active", "retired"] | None = None
    tracking_mode: Literal["dry_run", "official"] | None = None
    sla_tier: str | None = Field(default=None, max_length=20)
    auditor_group_id: str | None = Field(default=None, max_length=64)


# --------------------------------------------------------------------------- overview & run health

StepState = Literal["done", "warn", "active", "failed", "skipped", "pending"]


class RunProgress(ApiModel):
    """Four pipeline stages mapped from the Run's own status fields; never a fabricated percentage."""

    workflow: StepState
    artifact: StepState
    ingest: StepState
    dq: StepState


class RunResult(ApiModel):
    critical: int
    high: int
    medium: int
    low: int
    info: int


class RunHealthRun(ApiModel):
    id: int
    github_run_id: int
    run_number: int | None
    run_attempt: int
    html_url: str | None
    event: str | None
    head_branch: str | None
    started_at: datetime | None
    completed_at: datetime | None
    status: str | None
    conclusion: str | None
    ingest_status: str
    dq_status: str
    progress: RunProgress
    result: RunResult | None  # Scanner Severity counts; null unless imported with DQ passed
    result_status: Literal["counted", "not_counted", "pending", "not_applicable"]


class RunHealthItem(ApiModel):
    application_id: str
    application_name: str
    tracking_mode: str
    workflow_id: int
    workflow_name: str
    repository: str
    environment: str | None
    freshness: Freshness
    latest: RunHealthRun | None
    recent_problems: list[RunHealthRun]


class Kpis(ApiModel):
    open_critical: int
    open_high: int
    overdue: int
    due_soon: int


class OverviewOut(ApiModel):
    generated_at: datetime
    scope_application_ids: list[str]
    kpis: Kpis | None  # null when no official Application is in the selected scope
    applications: list[ApplicationPortfolioItem]
    run_health: list[RunHealthItem]


class FindingGroupOut(ApiModel):
    application: ApplicationPortfolioItem
    matched: int


# --------------------------------------------------------------------------- reports


class ReportDescriptor(ApiModel):
    key: str
    title: str
    description: str
    formats: list[str]


# --------------------------------------------------------------------------- system health (ADR 0013)

SyncHealth = Literal["healthy", "delayed", "failing", "never"]


class SyncHealthOut(ApiModel):
    last_sync_at: datetime | None
    health: SyncHealth
