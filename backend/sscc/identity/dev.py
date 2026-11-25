"""Development personas. Only usable when ``SSCC_AUTH_MODE=dev`` (refused in UAT/Production)."""

from __future__ import annotations

from dataclasses import dataclass

from sscc.domain import Role


@dataclass(frozen=True)
class DevPersona:
    key: str
    oid: str
    name: str
    email: str
    roles: tuple[str, ...]
    description: str


DEV_PERSONAS: dict[str, DevPersona] = {
    p.key: p
    for p in (
        DevPersona(
            "dashboard-admin",
            "local:niki.li@csopasset.com",
            "Niki Li",
            "niki.li@csopasset.com",
            (Role.DASHBOARD_ADMIN,),
            "Dashboard Admin - every page and permission, Admin console, all applications",
        ),
        DevPersona(
            "admin",
            "00000000-0000-4000-8000-00000000a002",
            "Kelvin Ng",
            "kelvin.ng@example.invalid",
            (Role.ADMIN,),
            "Admin - all applications (default scope)",
        ),
        DevPersona(
            "admin-selected",
            "00000000-0000-4000-8000-00000000a001",
            "Grace Ho",
            "grace.ho@example.invalid",
            (),
            "Admin - selected applications (grant and scope from the Admin console)",
        ),
        DevPersona(
            "df2-owner",
            "00000000-0000-4000-8000-00000000b001",
            "Daniel Chan",
            "daniel.chan@example.invalid",
            (),
            "Application Owner - Datafabric2 (role from application_owners)",
        ),
        DevPersona(
            "gold-owner",
            "00000000-0000-4000-8000-00000000b003",
            "Priya Nair",
            "priya.nair@example.invalid",
            (),
            "Application Owner - Gold Bar management system",
        ),
        DevPersona(
            "no-role",
            "00000000-0000-4000-8000-00000000c002",
            "Ken Wong",
            "ken.wong@example.invalid",
            (),
            "No SSCC role",
        ),
    )
}
