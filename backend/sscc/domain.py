"""Domain vocabulary shared by the API, engine and UI (v2: Spec 0008 / 0009 / 0010 / 0011 / 0012)."""

from __future__ import annotations

from enum import StrEnum


class FindingType(StrEnum):
    SAST = "sast"
    DEPENDENCY = "dependency"
    SECRET = "secret"  # noqa: S105 - finding type name
    DAST = "dast"
    AI_REVIEW = "ai_review"
    PENTEST = "pentest"  # manual upload of a penetration test (Spec 0016)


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


PRIORITIES: tuple[str, ...] = tuple(p.value for p in Priority)
# Default Priority per severity (ADR 0034 D3); Info has none. An Application's ``priority_policy`` overrides
# it.
DEFAULT_PRIORITY_POLICY: dict[str, str] = {
    Severity.CRITICAL: Priority.P0,
    Severity.HIGH: Priority.P1,
    Severity.MEDIUM: Priority.P2,
    Severity.LOW: Priority.P3,
}


def priority_of(severity: str, policy: dict[str, str] | None) -> str | None:
    """A Finding's Priority: its Application's setting for its severity (read-only, never changes SLA)."""
    if severity not in DEFAULT_PRIORITY_POLICY:
        return None
    return (policy or {}).get(severity) or DEFAULT_PRIORITY_POLICY[severity]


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
    """Three roles (ADR 0031 / 0034 D1): who runs the system, who decides, who executes."""

    DASHBOARD_ADMIN = "dashboard_admin"
    ADMIN = "admin"
    APPLICATION_OWNER = "application_owner"


ROLE_ORDER: tuple[str, ...] = (Role.DASHBOARD_ADMIN, Role.ADMIN, Role.APPLICATION_OWNER)
# Roles granted in the Admin console; Application Owner comes from application_owners only (ADR 0014).
GRANTABLE_ROLES: tuple[str, ...] = (Role.DASHBOARD_ADMIN, Role.ADMIN)
# Retired role codes (ADR 0031 D12): migrated to ``admin``; a leftover grant of these gives nothing.
LEGACY_ADMIN_ROLES: tuple[str, ...] = ("it_head", "security_admin")
# Roles whose permissions are data (role_permission_sets) and adjustable per person (ADR 0033 D7).
CONFIGURABLE_ROLES: tuple[str, ...] = (Role.ADMIN, Role.APPLICATION_OWNER)


class ScopeRule(StrEnum):
    """Admin data scope (ADR 0034 D5): every Application (incl. later ones) or a fixed list."""

    ALL = "all"
    SELECTED = "selected"


class Permission(StrEnum):
    """Permissions (ADR 0034 D2 minus ADR 0035 D1 / D4). Each applies only inside the holder's data scope."""

    VIEW_OVERVIEW = "view_overview"
    VIEW_FINDINGS = "view_findings"
    VIEW_SCAN_RUNS = "view_scan_runs"
    VIEW_REPORTS = "view_reports"
    DOWNLOAD_PACKAGE = "download_remediation_package"
    SET_PRIORITY = "set_priority"
    SET_APPLICATION_SLA = "set_application_sla"
    UPLOAD_SCAN_RESULTS = "upload_scan_results"
    VOID_MANUAL_UPLOAD = "void_manual_upload"
    REPLAY = "replay"
    DECIDE_GATE = "decide_security_gate"
    MAINTAIN_APPLICATION = "maintain_application"
    MAINTAIN_OWNERS = "maintain_owners"
    MANAGE_ACCESS = "manage_access"


ALL_PERMISSIONS: tuple[str, ...] = tuple(p.value for p in Permission)
VIEW_PERMISSIONS: tuple[str, ...] = (
    Permission.VIEW_OVERVIEW,
    Permission.VIEW_FINDINGS,
    Permission.VIEW_SCAN_RUNS,
    Permission.VIEW_REPORTS,
)
# Never granted to Admin or Application Owner, by role or per person.
LOCKED_PERMISSIONS: frozenset[str] = frozenset({Permission.MANAGE_ACCESS})
# Never granted to the Application Owner role (ADR 0035 D2): Owners have no Admin console.
OWNER_LOCKED_PERMISSIONS: frozenset[str] = frozenset(
    {Permission.MAINTAIN_APPLICATION, Permission.MAINTAIN_OWNERS}
)
# Permission codes retired by ADR 0035; asking for one is ``unknown_permission``.
RETIRED_PERMISSIONS: frozenset[str] = frozenset({"update_work_fields", "view_audit"})

DEFAULT_ROLE_PERMISSIONS: dict[str, tuple[str, ...]] = {
    Role.ADMIN: (
        *VIEW_PERMISSIONS,
        Permission.DOWNLOAD_PACKAGE,
        Permission.SET_PRIORITY,
        Permission.SET_APPLICATION_SLA,
        Permission.UPLOAD_SCAN_RESULTS,
        Permission.VOID_MANUAL_UPLOAD,
        Permission.MAINTAIN_APPLICATION,
        Permission.MAINTAIN_OWNERS,
    ),
    Role.APPLICATION_OWNER: (
        *VIEW_PERMISSIONS,
        Permission.DOWNLOAD_PACKAGE,
        Permission.UPLOAD_SCAN_RESULTS,
        Permission.VOID_MANUAL_UPLOAD,
    ),
}


def locked_for(role: str) -> frozenset[str]:
    """Permissions a configurable role can never hold."""
    return LOCKED_PERMISSIONS | (OWNER_LOCKED_PERMISSIONS if role == Role.APPLICATION_OWNER else frozenset())


class Page(StrEnum):
    OVERVIEW = "overview"
    FINDINGS = "findings"
    REPORTS = "reports"


BUSINESS_PAGES: tuple[str, ...] = (Page.OVERVIEW, Page.FINDINGS, Page.REPORTS)


class ConsoleTab(StrEnum):
    """Admin console tabs (Spec 0015): 人员 / 角色与权限 (manage_access) and 应用 (maintain_*)."""

    PEOPLE = "people"
    ROLES = "roles"
    APPLICATIONS = "applications"


class Importance(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"


IMPORTANCE_RANK: dict[str, int] = {Importance.CRITICAL: 0, Importance.HIGH: 1, Importance.MEDIUM: 2}


class AuditCategory(StrEnum):
    """Server-side classification of audit events (no audit page since ADR 0035 D4)."""

    ACCESS = "access"
    WORK = "work"
    PACKAGE = "package"
    EXPORT = "export"
    NOTIFY = "notify"
    REPLAY = "replay"
    UPLOAD = "upload"  # 扫描上传 (Spec 0016): manual uploads and adding / removing Applications
    SYSTEM = "system"  # imports, projections, chain bookkeeping


def audit_category(action: str) -> str:
    """Classify an audit action (kept for server-side retrieval, ADR 0035 Consequences)."""
    if action.startswith("scan.manual_") or action in (
        "application.created",
        "application.removed",
        "application.restored",
        "application.onboarded_manual",
    ):
        return AuditCategory.UPLOAD
    if action.startswith(("auth.", "access.", "gateway.")) or action in (
        "application.owners_changed",
        "application.updated",
        "application.importance_changed",
        "application.onboarding_completed",
        "application.onboarding_reopened",
        "application.registered",
        "application.registry_updated",
        "me.role_switched",
    ):
        return AuditCategory.ACCESS
    if action.startswith("finding.") and action not in ("finding.created", "finding.state_changed"):
        return AuditCategory.WORK
    if action in ("application.sla_policy_changed", "application.priority_policy_changed"):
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
    SLA_ESCALATED = "sla_escalated"  # still overdue after N HK business days → Admins
    FINDING_DONE = "finding_done"
    WORKFLOW_STALE = "workflow_stale"
    MISSING_ARTIFACT = "missing_artifact"
    DATA_QUALITY_FAILED = "data_quality_failed"
    GITHUB_SYNC_FAILING = "github_sync_failing"
