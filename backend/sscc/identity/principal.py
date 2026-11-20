"""Authenticated user context (Spec 0010: four roles, active view, page bundle and Application Scope)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from sscc.domain import Role


@dataclass(frozen=True)
class Principal:
    oid: str
    name: str
    email: str | None = None
    roles: frozenset[str] = frozenset()
    active_role: str | None = None
    # Application Scope of the active role: every Application, or exactly ``scope``.
    scope_all: bool = False
    scope: frozenset[str] = frozenset()
    owned: frozenset[str] = frozenset()  # Applications this person owns (application_owners)
    pages: tuple[str, ...] = ()
    auth_mode: str = "entra"
    session_id: str | None = None
    session_expires_at: datetime | None = None
    extra: dict[str, str] = field(default_factory=dict)

    @property
    def is_dashboard_admin(self) -> bool:
        return self.active_role == Role.DASHBOARD_ADMIN

    @property
    def is_owner_view(self) -> bool:
        return self.active_role == Role.APPLICATION_OWNER

    def sees(self, application_id: str) -> bool:
        return self.scope_all or application_id in self.scope

    def label(self) -> str:
        return f"{self.name} <{self.email}>" if self.email else self.name


SYSTEM = Principal(oid="system", name="SSCC System", active_role="system", scope_all=True, auth_mode="system")
REMINDER_SERVICE = Principal(
    oid="system:reminders", name="Reminder service", active_role="system", scope_all=True, auth_mode="system"
)
