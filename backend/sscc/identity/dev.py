"""Development personas. Only usable when ``SSCC_AUTH_MODE=dev`` (refused in UAT/Production)."""

from __future__ import annotations

from dataclasses import dataclass

DEV_GROUP_SECURITY_ADMIN = "dev-grp-security-admin"
DEV_GROUP_AUDITOR = "dev-grp-auditors"


@dataclass(frozen=True)
class DevPersona:
    key: str
    oid: str
    name: str
    email: str
    groups: tuple[str, ...]
    description: str


DEV_PERSONAS: dict[str, DevPersona] = {
    p.key: p
    for p in (
        DevPersona(
            "sec-admin",
            "00000000-0000-4000-8000-00000000a001",
            "Grace Ho",
            "grace.ho@example.invalid",
            (DEV_GROUP_SECURITY_ADMIN,),
            "Security Admin - all applications",
        ),
        DevPersona(
            "df2-owner",
            "00000000-0000-4000-8000-00000000b001",
            "Daniel Chan",
            "daniel.chan@example.invalid",
            ("dev-grp-df2-owners",),
            "Application Owner - datafabric2",
        ),
        DevPersona(
            "df2-dev",
            "00000000-0000-4000-8000-00000000c001",
            "Priya Nair",
            "priya.nair@example.invalid",
            ("dev-grp-df2-engineers",),
            "Assignee - datafabric2 engineer",
        ),
        DevPersona(
            "df2-dev2",
            "00000000-0000-4000-8000-00000000c002",
            "Ken Wong",
            "ken.wong@example.invalid",
            ("dev-grp-df2-engineers",),
            "Assignee - datafabric2 engineer",
        ),
        DevPersona(
            "auditor",
            "00000000-0000-4000-8000-00000000d001",
            "Mei Lin",
            "mei.lin@example.invalid",
            (DEV_GROUP_AUDITOR,),
            "Management / Auditor - read only",
        ),
        DevPersona(
            "pay-owner",
            "00000000-0000-4000-8000-00000000e001",
            "Sam Lee",
            "sam.lee@example.invalid",
            ("dev-grp-pay-owners",),
            "Application Owner - payments-portal (cross-application isolation checks)",
        ),
    )
}
