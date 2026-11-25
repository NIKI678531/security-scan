"""Authenticated user context (Spec 0015): role assignments, each with effective permissions and a data scope.

Several roles combine per (permission × Application): a person may do P on Application A iff some assignment's
effective permissions contain P and A is inside that assignment's scope (ADR 0031 D6). There is no active
role."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from sscc.domain import ALL_PERMISSIONS, ROLE_ORDER, VIEW_PERMISSIONS, Role


@dataclass(frozen=True)
class Grant:
    """One role assignment: ``scope_all`` (every live Application) or exactly ``application_ids``."""

    role: str
    permissions: frozenset[str]
    scope_all: bool = False
    application_ids: frozenset[str] = frozenset()
    scope_rule: str = "all"
    derived: bool = False  # Application Owner: from application_owners, never granted

    def covers(self, application_id: str) -> bool:
        return self.scope_all or application_id in self.application_ids

    def reaches_any(self) -> bool:
        return self.scope_all or bool(self.application_ids)


@dataclass(frozen=True)
class Principal:
    oid: str
    name: str
    email: str | None = None
    grants: tuple[Grant, ...] = ()
    # Removed (or retired) Applications: outside every scope, including ``all`` (Spec 0016).
    excluded: frozenset[str] = frozenset()
    owned: frozenset[str] = frozenset()  # Applications this person owns (application_owners)
    auth_mode: str = "entra"
    session_id: str | None = None
    session_expires_at: datetime | None = None
    system: bool = False  # automation: every permission everywhere
    extra: dict[str, str] = field(default_factory=dict)

    # ------------------------------------------------------------------ roles

    @property
    def roles(self) -> tuple[str, ...]:
        held = {g.role for g in self.grants}
        return tuple(r for r in ROLE_ORDER if r in held)

    @property
    def primary_role(self) -> str:
        """Recorded on audit events (``actor_role``): the highest role held."""
        if self.system:
            return "system"
        return self.roles[0] if self.roles else "none"

    @property
    def is_dashboard_admin(self) -> bool:
        return Role.DASHBOARD_ADMIN in self.roles

    def grant(self, role: str) -> Grant | None:
        return next((g for g in self.grants if g.role == role), None)

    # ------------------------------------------------------------------ permission × Application

    def can(self, permission: str, application_id: str | None = None) -> bool:
        """``application_id=None``: holds the permission on at least one Application (or a global one)."""
        if self.system:
            return True
        if application_id is not None and application_id in self.excluded:
            return False
        for g in self.grants:
            if permission not in g.permissions:
                continue
            if application_id is None:
                if g.reaches_any() or g.role == Role.DASHBOARD_ADMIN:
                    return True
            elif g.covers(application_id):
                return True
        return False

    def applications_for(self, permission: str) -> frozenset[str] | None:
        """Application IDs where ``permission`` is held; ``None`` means every live Application."""
        if self.system:
            return None
        ids: set[str] = set()
        for g in self.grants:
            if permission not in g.permissions:
                continue
            if g.scope_all:
                return None
            ids |= g.application_ids
        return frozenset(ids - self.excluded)

    def visible_applications(self) -> frozenset[str] | None:
        """Union of the four view scopes (object access, ADR 0031 D6); ``None`` = all live Applications."""
        if self.system:
            return None
        ids: set[str] = set()
        for permission in VIEW_PERMISSIONS:
            scope = self.applications_for(permission)
            if scope is None:
                return None
            ids |= scope
        return frozenset(ids)

    def sees(self, application_id: str) -> bool:
        if application_id in self.excluded:
            return False
        return any(self.can(p, application_id) for p in VIEW_PERMISSIONS)

    def label(self) -> str:
        return f"{self.name} <{self.email}>" if self.email else self.name


def system_principal(oid: str, name: str) -> Principal:
    """Automation (ingestion, reminders, CLI): every permission everywhere, audited as ``system``."""
    everything = Grant(Role.DASHBOARD_ADMIN, frozenset(ALL_PERMISSIONS), scope_all=True)
    return Principal(oid=oid, name=name, grants=(everything,), auth_mode="system", system=True)


def actor(oid: str, name: str, *, email: str | None = None, role: str | None = None) -> Principal:
    """An audit actor without permissions (sign-in events, seed history); ``role`` is recorded as
    actor_role."""
    grants = (Grant(role, frozenset()),) if role else ()
    return Principal(oid=oid, name=name, email=email, grants=grants)


SYSTEM = system_principal("system", "SSCC System")
REMINDER_SERVICE = system_principal("system:reminders", "Reminder service")
