"""Server-side authorization (Spec 0010, ADR 0022 / 0023 / 0027, docs/rbac-matrix.md). The UI only mirrors it.

* The active role decides the capabilities and the page bundle; the Application Scope decides which records
  exist for the caller. Records outside the scope are reported as 404, never 403, so IDs cannot be probed.
* No role can write Finding To do / Done.
"""

from __future__ import annotations

from enum import StrEnum

from fastapi import HTTPException, status

from sscc.domain import Page, Role
from sscc.identity.principal import Principal


class Cap(StrEnum):
    VIEW_OVERVIEW = "view_overview"
    VIEW_FINDINGS = "view_findings"
    VIEW_APPLICATIONS = "view_applications"
    VIEW_REPORTS = "view_reports"
    VIEW_AUDIT = "view_audit"
    SET_PRIORITY = "set_priority"
    UPDATE_WORK_FIELDS = "update_work_fields"
    DOWNLOAD_PACKAGE = "download_remediation_package"
    REPLAY = "replay"
    DECIDE_GATE = "decide_security_gate"
    MAINTAIN_APPLICATION = "maintain_application"
    SET_APPLICATION_SLA = "set_application_sla"
    MANAGE_ACCESS = "manage_access"
    EXPORT = "export"


_MANAGEMENT = {
    Cap.VIEW_OVERVIEW,
    Cap.VIEW_FINDINGS,
    Cap.VIEW_REPORTS,
    Cap.VIEW_AUDIT,
    Cap.SET_PRIORITY,
    Cap.UPDATE_WORK_FIELDS,
    Cap.SET_APPLICATION_SLA,
    Cap.EXPORT,
}

ROLE_CAPS: dict[str, frozenset[Cap]] = {
    Role.DASHBOARD_ADMIN: frozenset(Cap),
    Role.IT_HEAD: frozenset(_MANAGEMENT),
    Role.SECURITY_ADMIN: frozenset(_MANAGEMENT),
    Role.APPLICATION_OWNER: frozenset(
        {
            Cap.VIEW_APPLICATIONS,
            Cap.VIEW_REPORTS,
            Cap.VIEW_AUDIT,
            Cap.UPDATE_WORK_FIELDS,
            Cap.DOWNLOAD_PACKAGE,
            Cap.EXPORT,
        }
    ),
}

# A capability that belongs to a page also needs that page in the user's page bundle.
CAP_PAGE: dict[Cap, str] = {
    Cap.VIEW_OVERVIEW: Page.OVERVIEW,
    Cap.VIEW_FINDINGS: Page.FINDINGS,
    Cap.VIEW_APPLICATIONS: Page.APPLICATIONS,
    Cap.DOWNLOAD_PACKAGE: Page.APPLICATIONS,
    Cap.VIEW_REPORTS: Page.REPORTS,
    Cap.VIEW_AUDIT: Page.REPORTS,
}


def capabilities(principal: Principal) -> list[str]:
    caps = ROLE_CAPS.get(principal.active_role or "", frozenset())
    return sorted(c.value for c in caps if CAP_PAGE.get(c) is None or CAP_PAGE[c] in principal.pages)


def visible_application_ids(principal: Principal) -> set[str] | None:
    """``None`` means every Application."""
    return None if principal.scope_all else set(principal.scope)


def can_view_application(principal: Principal, application_id: str) -> bool:
    return principal.sees(application_id)


def can(principal: Principal, cap: Cap, application_id: str | None = None) -> bool:
    caps = ROLE_CAPS.get(principal.active_role or "", frozenset())
    if cap not in caps:
        return False
    page = CAP_PAGE.get(cap)
    if page is not None and page not in principal.pages:
        return False
    return application_id is None or principal.sees(application_id)


def not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "not found")


def forbidden(message: str = "not permitted") -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, message)


def require_view(principal: Principal, application_id: str) -> None:
    if not principal.sees(application_id):
        raise not_found()


def require(principal: Principal, cap: Cap, application_id: str | None = None) -> None:
    """Out-of-scope object → 404; in scope but missing the capability → 403."""
    if application_id is not None and not principal.sees(application_id):
        raise not_found()
    if not can(principal, cap, application_id):
        raise forbidden(f"missing capability: {cap.value}")


def require_page(principal: Principal, cap: Cap) -> None:
    """Page-level APIs: a page the active role cannot open does not exist for the caller (404)."""
    if not can(principal, cap):
        raise not_found()


def can_open_finding(principal: Principal, application_id: str) -> bool:
    """Finding / Run detail: Findings page, or an Owner coming from Applications (Spec 0010)."""
    if not principal.sees(application_id):
        return False
    return can(principal, Cap.VIEW_FINDINGS) or can(principal, Cap.VIEW_APPLICATIONS)


def require_finding_view(principal: Principal, application_id: str) -> None:
    if not can_open_finding(principal, application_id):
        raise not_found()
