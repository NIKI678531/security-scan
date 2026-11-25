"""Spec 0015 §通知 and §调度 / CLI: overdue reminders go to the Owners on the overdue day and, after
``SSCC_ESCALATION_STEP_BUSINESS_DAYS`` HK working days still To do, to the Admins whose scope covers the
Application; each level once. ``sscc-auth migrate-roles`` merges IT Head / Security Admin into Admin."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.auth_cli import main as auth_main
from sscc.config import get_settings
from sscc.findings.sla import BusinessCalendar
from sscc.findings.sweeps import run_sweep
from sscc.models import Application, AuditEvent, Finding, Notification, Person, UserRole
from sscc.timeutil import HKT
from tests.conftest import RULE_SQL, Importer, semgrep

KELVIN = "kelvin.ng@example.invalid"  # Admin, all Applications
GRACE = "grace.ho@example.invalid"  # Admin, selected: gold-bar
DANIEL = "daniel.chan@example.invalid"  # Owner of datafabric2


@pytest.fixture
def overdue(importer: Importer, world: Session) -> Finding:
    """A High Finding on Datafabric2 first seen Mon 2 Nov 2026 (due 5 HK working days later, Mon 9 Nov)."""
    importer.run(
        "datafabric2",
        "ci",
        {"semgrep.sarif": semgrep((RULE_SQL, "src/a.py", 3, "q1"))},
        datetime(2026, 11, 2, 2, tzinfo=UTC),
    )
    world.add(UserRole(person_oid="00000000-0000-4000-8000-00000000a002", role="admin", granted_by="t"))
    app = world.get(Application, "datafabric2")
    assert app is not None
    app.tracking_mode = "official"
    world.commit()
    finding = world.scalars(select(Finding)).one()
    assert finding.due_date == date(2026, 11, 9)
    return finding


def sweep_on(world: Session, day: date) -> None:
    run_sweep(world, datetime.combine(day, datetime.min.time(), tzinfo=HKT).replace(hour=9).astimezone(UTC))


def recipients(world: Session, event: str) -> set[str]:
    world.expire_all()
    return {n.recipient for n in world.scalars(select(Notification).where(Notification.event_type == event))}


def test_overdue_goes_to_owners_then_covering_admins_once(overdue: Finding, world: Session) -> None:
    sweep_on(world, date(2026, 11, 10))  # first overdue day
    assert recipients(world, "sla_overdue") == {DANIEL}
    assert recipients(world, "sla_escalated") == set()
    sweep_on(world, date(2026, 11, 12))  # 3rd working day overdue (Tue, Wed, Thu)
    escalated = recipients(world, "sla_escalated")
    assert KELVIN in escalated and GRACE not in escalated  # Grace's selected scope does not cover it
    sweep_on(world, date(2026, 11, 13))
    world.expire_all()
    rows = world.scalars(select(Notification).where(Notification.event_type == "sla_escalated")).all()
    assert len([n for n in rows if n.recipient == KELVIN]) == 1  # never twice
    assert len(world.scalars(select(Notification).where(Notification.event_type == "sla_overdue")).all()) == 1


def test_escalation_step_is_configurable(
    overdue: Finding, world: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SSCC_ESCALATION_STEP_BUSINESS_DAYS", "5")
    get_settings.cache_clear()
    try:
        sweep_on(world, date(2026, 11, 12))
        assert recipients(world, "sla_escalated") == set()
        sweep_on(world, date(2026, 11, 16))  # 5th working day overdue
        assert KELVIN in recipients(world, "sla_escalated")
    finally:
        get_settings.cache_clear()


def test_done_before_the_step_reaches_no_admin(overdue: Finding, importer: Importer, world: Session) -> None:
    sweep_on(world, date(2026, 11, 10))
    importer.run("datafabric2", "ci", {"semgrep.sarif": semgrep()}, datetime(2026, 11, 11, 2, tzinfo=UTC))
    sweep_on(world, date(2026, 11, 12))
    assert recipients(world, "sla_escalated") == set()


def test_admin_without_view_overview_is_not_escalated_to(overdue: Finding, world: Session) -> None:
    from sscc.models import PersonPermissionOverride

    world.add(
        PersonPermissionOverride(
            person_oid="00000000-0000-4000-8000-00000000a002",
            role="admin",
            permission="view_overview",
            granted=False,
            updated_by="t",
        )
    )
    world.commit()
    sweep_on(world, date(2026, 11, 12))
    assert KELVIN not in recipients(world, "sla_escalated")


def test_removed_application_sends_nothing(overdue: Finding, world: Session) -> None:
    app = world.get(Application, "datafabric2")
    assert app is not None
    app.removed_at = datetime(2026, 11, 9, tzinfo=UTC)
    world.commit()
    sweep_on(world, date(2026, 11, 12))
    assert recipients(world, "sla_overdue") == set() and recipients(world, "sla_escalated") == set()


def test_calendar_counts_working_days() -> None:
    cal = BusinessCalendar([])
    assert cal.working_days_between(date(2026, 11, 9), date(2026, 11, 12)) == 3


def test_migrate_roles_cli(world: Session, capsys: pytest.CaptureFixture[str]) -> None:
    world.add(Person(entra_oid="p-old", display_name="Old Head", email="old@csopasset.com", source="test"))
    world.flush()
    world.add(UserRole(person_oid="p-old", role="it_head", granted_by="t"))
    world.add(UserRole(person_oid="p-old", role="security_admin", granted_by="t"))
    world.commit()
    assert auth_main(["migrate-roles", "--dry-run"]) == 0
    report: dict[str, Any] = json.loads(capsys.readouterr().out)
    assert report["applied"] is False and report["admins"][0]["from"] == ["it_head", "security_admin"]
    world.expire_all()
    assert {r.role for r in world.scalars(select(UserRole).where(UserRole.person_oid == "p-old"))} == {
        "it_head",
        "security_admin",
    }
    assert auth_main(["migrate-roles", "--apply"]) == 0
    capsys.readouterr()
    world.expire_all()
    active = world.scalars(
        select(UserRole).where(UserRole.person_oid == "p-old", UserRole.revoked_at.is_(None))
    ).all()
    assert [(r.role, r.scope_rule) for r in active] == [("admin", "all")]
    assert world.scalars(select(AuditEvent).where(AuditEvent.action == "access.roles_migrated")).one()
    assert {r.role for r in world.scalars(select(UserRole).where(UserRole.revoked_at.is_(None)))} >= {"admin"}
