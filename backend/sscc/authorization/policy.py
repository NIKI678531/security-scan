"""Server-side authorization (Spec 0015, ADR 0031 / 0034 / 0035, docs/rbac-matrix.md). The UI only mirrors it.

Every check is per (permission × Application). An object whose Application is outside every view scope of the
caller does not exist for them (404, so IDs cannot be probed); visible but missing the permission is 403.
Pages derive from the view permissions; nobody can write Finding To do / Done.
"""

from __future__ import annotations

from fastapi import HTTPException, status

from sscc.domain import ConsoleTab, Page, Permission
from sscc.identity.principal import Principal

Cap = Permission


def can(principal: Principal, cap: Cap, application_id: str | None = None) -> bool:
    return principal.can(cap, application_id)


def visible_application_ids(principal: Principal, cap: Cap | None = None) -> frozenset[str] | None:
    """``None`` means every live Application. Without ``cap``: the union of the view scopes."""
    return principal.applications_for(cap) if cap is not None else principal.visible_applications()


def pages(principal: Principal) -> list[str]:
    out: list[str] = []
    if can(principal, Cap.VIEW_OVERVIEW):
        out.append(Page.OVERVIEW)
    if can(principal, Cap.VIEW_FINDINGS) or can(principal, Cap.VIEW_SCAN_RUNS):
        out.append(Page.FINDINGS)
    if can(principal, Cap.VIEW_REPORTS):
        out.append(Page.REPORTS)
    return out


def home(principal: Principal) -> str | None:
    available = pages(principal)
    return available[0] if available else None


def admin_console(principal: Principal) -> list[str]:
    """Visible Admin console tabs. Owner-only people get none: the two maintain permissions never reach
    them."""
    tabs: list[str] = []
    if can(principal, Cap.MANAGE_ACCESS):
        tabs += [ConsoleTab.PEOPLE, ConsoleTab.ROLES]
    if can(principal, Cap.MAINTAIN_APPLICATION) or can(principal, Cap.MAINTAIN_OWNERS):
        tabs.append(ConsoleTab.APPLICATIONS)
    return tabs


def not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "not found")


def forbidden(message: str = "not permitted") -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, message)


def require_view(principal: Principal, application_id: str) -> None:
    """Object access: the Application must be inside some view scope (detail pages, ADR 0031 D6)."""
    if not principal.sees(application_id):
        raise not_found()


def require(principal: Principal, cap: Cap, application_id: str | None = None) -> None:
    """Out-of-scope object → 404; in scope but missing the permission → 403."""
    if application_id is not None and not principal.sees(application_id):
        raise not_found()
    if not can(principal, cap, application_id):
        raise forbidden(f"missing permission: {cap.value}")


def require_page(principal: Principal, *caps: Cap) -> None:
    """Page-level APIs: a page none of whose view permissions are held does not exist for the caller (404)."""
    if not any(can(principal, cap) for cap in caps):
        raise not_found()


def require_any(principal: Principal, *caps: Cap) -> None:
    """Non-page APIs (Admin console data): holding none of the permissions anywhere is 403."""
    if not any(can(principal, cap) for cap in caps):
        raise forbidden(f"missing permission: {'|'.join(c.value for c in caps)}")
