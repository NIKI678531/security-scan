"""Domain vocabulary shared by the API, engine and UI."""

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


class FindingStatus(StrEnum):
    NEW = "new"
    TRIAGE = "triage"
    ASSIGNED = "assigned"
    IN_REMEDIATION = "in_remediation"
    READY_FOR_RETEST = "ready_for_retest"
    CLOSED = "closed"
    REOPENED = "reopened"
    FALSE_POSITIVE = "false_positive"
    RISK_ACCEPTED = "risk_accepted"
    DUPLICATE = "duplicate"
    INVALIDATED = "invalidated"


OPEN_STATUSES: frozenset[str] = frozenset(
    {
        FindingStatus.NEW,
        FindingStatus.TRIAGE,
        FindingStatus.ASSIGNED,
        FindingStatus.IN_REMEDIATION,
        FindingStatus.READY_FOR_RETEST,
        FindingStatus.REOPENED,
    }
)

# Statuses where the SLA clock is running (Risk Accepted / False Positive pause it by definition).
SLA_ACTIVE_STATUSES = OPEN_STATUSES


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


class GlobalRole(StrEnum):
    SECURITY_ADMIN = "security_admin"
    AUDITOR = "auditor"  # Management / Auditor
    NONE = "none"


class AppRole(StrEnum):
    OWNER = "app_owner"
    ASSIGNEE = "assignee"
    AUDITOR = "auditor"


class ExceptionType(StrEnum):
    FALSE_POSITIVE = "false_positive"
    RISK_ACCEPTED = "risk_accepted"
    DUPLICATE = "duplicate"
    INVALIDATED = "invalidated"


class ExceptionStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    WITHDRAWN = "withdrawn"


class EvidenceType(StrEnum):
    PULL_REQUEST = "pull_request"
    COMMIT = "commit"
    DEPLOYMENT = "deployment"
    CONFIGURATION = "configuration"
    SCANNER_RETEST = "scanner_retest"
    MANUAL_VERIFICATION = "manual_verification"
    NOTE = "note"


FIX_EVIDENCE_TYPES: frozenset[str] = frozenset(
    {EvidenceType.PULL_REQUEST, EvidenceType.COMMIT, EvidenceType.DEPLOYMENT, EvidenceType.CONFIGURATION}
)
RETEST_EVIDENCE_TYPES: frozenset[str] = frozenset(
    {EvidenceType.SCANNER_RETEST, EvidenceType.MANUAL_VERIFICATION}
)


class NotificationEvent(StrEnum):
    NEW_CRITICAL_HIGH = "new_critical_high"
    PRIORITY_RAISED = "priority_raised"
    SLA_DUE_SOON = "sla_due_soon"
    SLA_OVERDUE = "sla_overdue"
    READY_FOR_RETEST = "ready_for_retest"
    FINDING_REOPENED = "finding_reopened"
    RISK_ACCEPTANCE_EXPIRING = "risk_acceptance_expiring"
    RISK_ACCEPTANCE_EXPIRED = "risk_acceptance_expired"
    WORKFLOW_STALE = "workflow_stale"
    MISSING_ARTIFACT = "missing_artifact"
    DATA_QUALITY_FAILED = "data_quality_failed"
    GITHUB_SYNC_FAILING = "github_sync_failing"
    EXCEPTION_DECISION_NEEDED = "exception_decision_needed"
