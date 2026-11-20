"""Domain vocabulary shared by the API, engine and UI (v2: Spec 0008 / 0009 / 0010 / 0011 / 0012)."""

from __future__ import annotations

from enum import StrEnum


class FindingType(StrEnum):
    SAST = "sast"
    DEPENDENCY = "dependency"
    SECRET = "secret"  # noqa: S105 - finding type name
    DAST = "dast"
    AI_REVIEW = "ai_review"


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


SEVERITY_RANK: dict[str, int] = {
    Severity.CRITICAL: 5,
    Severity.HIGH: 4,
    Severity.MEDIUM: 3,
    Severity.LOW: 2,
    Severity.INFO: 1,
}

# The four severities that carry an SLA and appear in every KPI band; Info is backlog only.
GRADED_SEVERITIES: tuple[str, ...] = (Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM, Severity.LOW)
LEAD_SEVERITIES: tuple[str, ...] = (Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM)
# Risk weights used to order Applications and groups ("risk first").
SEVERITY_WEIGHT: dict[str, int] = {"critical": 10, "high": 5, "medium": 2, "low": 1, "info": 0}


class FindingState(StrEnum):
    """The only lifecycle (Spec 0008 / 0009): scan presence decides, nobody sets it by hand."""

    TO_DO = "to_do"
    DONE = "done"


class Priority(StrEnum):
    P0 = "P0"
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"


SEVERITY_PRIORITY: dict[str, str] = {
    "critical": "P0",
    "high": "P1",
    "medium": "P2",
    "low": "P3",
    "info": "P3",
}


class StatusEventKind(StrEnum):
    APPEARED = "appeared"
    REAPPEARED = "reappeared"
    DONE = "done"
    PROJECTION_CORRECTED = "projection_corrected"


class IdentityQuality(StrEnum):
    STRONG = "strong"
    FALLBACK_REVIEW = "fallback_review"
    AMBIGUOUS = "identity_ambiguous"


class DQStatus(StrEnum):
    PENDING = "pending"
    PASSED = "passed"
    PASSED_WITH_WARNINGS = "passed_with_warnings"
    MISSING_ARTIFACT = "missing_artifact"
    UNSUPPORTED_SCHEMA = "unsupported_schema"
    PARTIAL_IMPORT = "partial_import"
    FAILED = "failed"  # "Data Quality Failed"
    NOT_APPLICABLE = "not_applicable"  # cancelled / skipped runs


DQ_OK: frozenset[str] = frozenset({DQStatus.PASSED, DQStatus.PASSED_WITH_WARNINGS})
DQ_PROBLEM: frozenset[str] = frozenset(
    {DQStatus.MISSING_ARTIFACT, DQStatus.UNSUPPORTED_SCHEMA, DQStatus.PARTIAL_IMPORT, DQStatus.FAILED}
)


class IngestStatus(StrEnum):
    QUEUED = "queued"
    WAITING_ARTIFACTS = "waiting_artifacts"
    IMPORTED = "imported"
    QUARANTINED = "quarantined"
    SKIPPED = "skipped"
    ERROR = "error"


class ArtifactStatus(StrEnum):
    PENDING = "pending"
    PRESENT = "present"
    MISSING = "missing"
    EXPIRED = "expired"
    NOT_EXPECTED = "not_expected"


class Pipeline(StrEnum):
    """The three required workflows of an Application (Findings → Scan Runs)."""

    CI = "ci"
    UAT = "uat"
    CD = "cd"


PIPELINES: tuple[str, ...] = (Pipeline.CI, Pipeline.UAT, Pipeline.CD)


class OnboardingStatus(StrEnum):
    """ADR 0025: server-owned, two states; never derived from Runs."""

    NOT_ONBOARDED = "not_onboarded"
    ONBOARDED = "onboarded"


class Role(StrEnum):
    DASHBOARD_ADMIN = "dashboard_admin"
    IT_HEAD = "it_head"
    SECURITY_ADMIN = "security_admin"
    APPLICATION_OWNER = "application_owner"


# Order used when a user holds several roles and has not chosen a view yet.
ROLE_ORDER: tuple[str, ...] = (
    Role.DASHBOARD_ADMIN,
    Role.SECURITY_ADMIN,
    Role.IT_HEAD,
    Role.APPLICATION_OWNER,
)
# Roles granted in the Auth Gateway; Application Owner comes from application_owners only (ADR 0014).
GRANTABLE_ROLES: tuple[str, ...] = (Role.DASHBOARD_ADMIN, Role.IT_HEAD, Role.SECURITY_ADMIN)


class Page(StrEnum):
    OVERVIEW = "overview"
    FINDINGS = "findings"
    APPLICATIONS = "applications"
    REPORTS = "reports"


BUSINESS_PAGES: tuple[str, ...] = (Page.OVERVIEW, Page.FINDINGS, Page.APPLICATIONS, Page.REPORTS)

# Page bundle per role (Spec 0010 + ADR 0027).
ROLE_PAGES: dict[str, tuple[str, ...]] = {
    Role.DASHBOARD_ADMIN: (Page.OVERVIEW, Page.FINDINGS, Page.APPLICATIONS, Page.REPORTS),
    Role.IT_HEAD: (Page.OVERVIEW, Page.FINDINGS, Page.REPORTS),
    Role.SECURITY_ADMIN: (Page.OVERVIEW, Page.FINDINGS, Page.REPORTS),
    Role.APPLICATION_OWNER: (Page.APPLICATIONS, Page.REPORTS),
}


class AuditCategory(StrEnum):
    """The six event types of the Audit view (page design spec §10.4). Ingestion outcomes are Run records."""

    ACCESS = "access"
    WORK = "work"
    PACKAGE = "package"
    EXPORT = "export"
    NOTIFY = "notify"
    REPLAY = "replay"
    SYSTEM = "system"  # not shown in the Audit view (imports, projections, chain bookkeeping)


AUDIT_VIEW_CATEGORIES: tuple[str, ...] = (
    AuditCategory.ACCESS,
    AuditCategory.WORK,
    AuditCategory.PACKAGE,
    AuditCategory.EXPORT,
    AuditCategory.NOTIFY,
    AuditCategory.REPLAY,
)


def audit_category(action: str) -> str:
    """Classify an audit action into one of the Audit view's six types (or ``system``)."""
    if action.startswith(("auth.", "access.", "gateway.")) or action in (
        "application.owners_changed",
        "application.updated",
        "application.onboarding_completed",
        "application.onboarding_reopened",
        "application.registered",
        "application.registry_updated",
        "me.role_switched",
    ):
        return AuditCategory.ACCESS
    if action.startswith("finding.") and action not in ("finding.created", "finding.state_changed"):
        return AuditCategory.WORK
    if action == "application.sla_policy_changed":
        return AuditCategory.WORK
    if action.startswith("package."):
        return AuditCategory.PACKAGE
    if action.startswith("export."):
        return AuditCategory.EXPORT
    if action.startswith("notification."):
        return AuditCategory.NOTIFY
    if action in ("scan_run.replay_requested", "scan_run.replayed", "security_gate.decided"):
        return AuditCategory.REPLAY
    return AuditCategory.SYSTEM


MIN_OWNERS = 1
MAX_OWNERS = 2


class NotificationEvent(StrEnum):
    NEW_CRITICAL_HIGH = "new_critical_high"
    FINDING_REAPPEARED = "finding_reappeared"
    SLA_DUE_SOON = "sla_due_soon"
    SLA_OVERDUE = "sla_overdue"
    FINDING_DONE = "finding_done"
    WORKFLOW_STALE = "workflow_stale"
    MISSING_ARTIFACT = "missing_artifact"
    DATA_QUALITY_FAILED = "data_quality_failed"
    GITHUB_SYNC_FAILING = "github_sync_failing"
