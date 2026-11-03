"""Authenticated user context."""

from __future__ import annotations

from dataclasses import dataclass, field

from sscc.domain import AppRole, GlobalRole


@dataclass(frozen=True)
class Principal:
    oid: str
    name: str
    email: str | None = None
    groups: frozenset[str] = frozenset()
    global_role: GlobalRole = GlobalRole.NONE
    app_roles: dict[str, frozenset[str]] = field(default_factory=dict)
    auth_mode: str = "entra"

    @property
    def is_security_admin(self) -> bool:
        return self.global_role is GlobalRole.SECURITY_ADMIN

    @property
    def is_global_auditor(self) -> bool:
        return self.global_role is GlobalRole.AUDITOR

    def has_app_role(self, application_id: str, role: AppRole) -> bool:
        return role in self.app_roles.get(application_id, frozenset())

    def label(self) -> str:
        return f"{self.name} <{self.email}>" if self.email else self.name


SYSTEM = Principal(oid="system", name="SSCC System", global_role=GlobalRole.NONE, auth_mode="system")
