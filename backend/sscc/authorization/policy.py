"""Server-side authorization (plan section 11, ADR 0014). The UI only mirrors these answers.

Rules of thumb:
* Records outside a principal's Application scope are reported as 404, never 403, so IDs cannot be probed.
* Security Admin sees and manages everything; Management/Auditor is read-only; Application Owners (the 1-2
  people in ``application_owners``) are confined to their Applications and act on every finding there.
"""

from __future__ import annotations

from enum import StrEnum

from fastapi import HTTPException, status

from sscc.domain import AppRole
from sscc.identity.principal import Principal


class Cap(StrEnum):
    VIEW = "view"
    TRIAGE = "triage"  # move to/from Triage, confirm AI findings
    SET_PRIORITY = "set_priority"
    UPDATE_REMEDIATION = "update_remediation"  # start remediation, retest failed
    SUBMIT_EVIDENCE = "submit_evidence"
    REQUEST_RETEST = "request_retest"
    CLOSE = "close"
    REQUEST_EXCEPTION = "request_exception"
    APPROVE_FALSE_POSITIVE = "approve_false_positive"
    APPROVE_RISK_SECURITY = "approve_risk_security"
    APPROVE_RISK_OWNER = "approve_risk_owner"
    INVALIDATE = "invalidate"
    MERGE_SPLIT = "merge_split"
    MAINTAIN_APP = "maintain_app"
    CONFIGURE_POLICY = "configure_policy"  # includes Application Owners and the people directory
    EXPORT = "export"
    VIEW_AUDIT = "view_audit"
    REPLAY = "replay"


ADMIN_ONLY = {
    Cap.TRIAGE,
    Cap.SET_PRIORITY,
    Cap.CLOSE,
    Cap.APPROVE_FALSE_POSITIVE,
    Cap.APPROVE_RISK_SECURITY,
    Cap.INVALIDATE,
    Cap.MERGE_SPLIT,
    Cap.CONFIGURE_POLICY,
    Cap.REPLAY,
}

OWNER_CAPS = {
    Cap.VIEW,
    Cap.UPDATE_REMEDIATION,
    Cap.SUBMIT_EVIDENCE,
    Cap.REQUEST_RETEST,
    Cap.REQUEST_EXCEPTION,
    Cap.APPROVE_RISK_OWNER,
    Cap.MAINTAIN_APP,
    Cap.EXPORT,
    Cap.VIEW_AUDIT,
}

AUDITOR_CAPS = {Cap.VIEW, Cap.EXPORT, Cap.VIEW_AUDIT}


def visible_application_ids(principal: Principal) -> set[str] | None:
    """``None`` means every Application (Security Admin, global Management/Auditor)."""
    if principal.is_security_admin or principal.is_global_auditor:
        return None
    return {app_id for app_id, roles in principal.app_roles.items() if roles}


def can_view_application(principal: Principal, application_id: str) -> bool:
    visible = visible_application_ids(principal)
    return visible is None or application_id in visible


def can(principal: Principal, cap: Cap, application_id: str | None) -> bool:
    if principal.is_security_admin:
        return True
    if cap in ADMIN_ONLY:
        return False
    if principal.is_global_auditor and cap in AUDITOR_CAPS:
        return True
    if application_id is None:
        return False
    roles = principal.app_roles.get(application_id, frozenset())
    if AppRole.OWNER in roles and cap in OWNER_CAPS:
        return True
    return AppRole.AUDITOR in roles and cap in AUDITOR_CAPS


def global_capabilities(principal: Principal) -> list[str]:
    caps: list[str] = []
    if principal.is_security_admin:
        caps = [c.value for c in Cap]
    elif principal.is_global_auditor:
        caps = sorted(c.value for c in AUDITOR_CAPS)
    return caps


def not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "not found")


def forbidden(message: str = "not permitted") -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, message)


def require_view(principal: Principal, application_id: str) -> None:
    if not can_view_application(principal, application_id):
        raise not_found()


def require(principal: Principal, cap: Cap, application_id: str | None) -> None:
    if application_id is not None and not can_view_application(principal, application_id):
        raise not_found()
    if not can(principal, cap, application_id):
        raise forbidden(f"missing capability: {cap.value}")
