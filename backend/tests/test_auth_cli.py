"""Spec 0013 §调度 / CLI, ADR 0029 D10 / D12: ``sscc-auth set-password`` and ``sscc-auth purge-passwords``,
plus the migration round trip on SQLite."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc import auth_cli
from sscc.config import AuthMode, Settings
from sscc.models import AuditEvent, LocalCredential, Person, UserRole
from sscc.timeutil import utcnow
from tests.conftest import password_settings, sign_in, with_password

BACKEND = Path(__file__).resolve().parents[1]


def entra_settings() -> Settings:
    return password_settings(
        auth_mode=AuthMode.ENTRA, entra_tenant_id="tenant", entra_api_audience="api://sscc"
    )


def run(argv: list[str], settings: Settings) -> int:
    return auth_cli.main(argv, settings)


def test_bootstrap_admin_with_a_generated_password(
    world: Session, pw_settings: Settings, pw_app: FastAPI, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(["set-password", "first.admin", "--grant-admin", "--generate"], pw_settings) == 0
    out = capsys.readouterr().out
    password = out.rsplit("(shown once): ", 1)[1].strip()
    assert len(password) == 16 and out.count(password) == 1
    world.expire_all()
    person = world.scalars(select(Person).where(Person.email == "first.admin@csopasset.com")).one()
    assert person.display_name == "First Admin" and person.source == "gateway"
    roles = world.scalars(select(UserRole.role).where(UserRole.person_oid == person.entra_oid)).all()
    assert roles == ["dashboard_admin"]
    cred = world.get(LocalCredential, person.entra_oid)
    assert cred is not None and cred.kind == "initial" and cred.set_by == "sscc-auth"
    with TestClient(pw_app) as c:
        assert sign_in(c, "first.admin", password).json()["detail"] == "password_change_required"
        assert sign_in(c, "first.admin", password, "maple-river-lantern").status_code == 204
        assert [r["role"] for r in c.get("/api/me").json()["roles"]] == ["dashboard_admin"]
    events = world.scalars(select(AuditEvent).where(AuditEvent.actor_oid == "system:cli")).all()
    assert [e.action for e in events] == ["access.user_added", "access.password_set", "access.changed"]
    assert all(password not in str(e.details) for e in events)


def test_prompted_password_and_break_glass_re_enable(
    world: Session, pw_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    niki = with_password(world, pw_settings, "niki.li@csopasset.com", roles=("dashboard_admin",))
    niki.disabled_at = utcnow()
    world.commit()
    answers = iter(["Harbour-Lamp-2947", "Harbour-Lamp-2947"])
    monkeypatch.setattr(auth_cli.getpass, "getpass", lambda _prompt: next(answers))
    assert run(["set-password", "Niki.Li@csopasset.com", "--grant-admin"], pw_settings) == 0
    world.expire_all()
    refreshed = world.get(Person, niki.entra_oid)
    assert refreshed is not None and refreshed.disabled_at is None
    held = world.scalars(select(UserRole).where(UserRole.person_oid == niki.entra_oid)).all()
    assert len(held) == 1  # the existing grant is kept, not duplicated
    cred = world.get(LocalCredential, niki.entra_oid)
    assert cred is not None and cred.kind == "initial"


def test_set_password_refusals(
    world: Session, pw_settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answers = iter(["Harbour-Lamp-2947", "Harbour-Lamp-2948", "short", "short"])
    monkeypatch.setattr(auth_cli.getpass, "getpass", lambda _prompt: next(answers))
    assert run(["set-password", "kelvin.ng"], pw_settings) == 1  # mismatch
    assert run(["set-password", "kelvin.ng"], pw_settings) == 1  # policy
    assert run(["set-password", "x@gmail.com", "--generate"], pw_settings) == 1
    dev = password_settings(auth_mode=AuthMode.DEV)
    assert run(["set-password", "kelvin.ng", "--generate"], dev) == 1
    err = capsys.readouterr().err
    assert "too_short" in err and "domain_not_allowed" in err and "SSCC_AUTH_MODE=password" in err
    assert world.scalars(select(LocalCredential)).all() == []


def test_purge_only_after_the_switch_to_entra(
    world: Session, pw_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    with_password(world, pw_settings, "niki.li@csopasset.com", roles=("dashboard_admin",))
    with_password(world, pw_settings, "kelvin.ng@csopasset.com")
    assert run(["purge-passwords", "--yes"], pw_settings) == 1
    monkeypatch.setattr("builtins.input", lambda _prompt: "no")
    assert run(["purge-passwords"], entra_settings()) == 1
    assert len(world.scalars(select(LocalCredential)).all()) == 2
    assert run(["purge-passwords", "--yes"], entra_settings()) == 0
    world.expire_all()
    assert world.scalars(select(LocalCredential)).all() == []
    event = world.scalars(select(AuditEvent).where(AuditEvent.action == "access.passwords_purged")).one()
    assert event.details == {"count": 2} and event.actor_oid == "system:cli"


def test_migration_upgrades_and_downgrades_on_sqlite(tmp_path: Path) -> None:
    env = {
        **os.environ,
        "SSCC_DATABASE_URL": f"sqlite:///{(tmp_path / 'm.db').as_posix()}",
        "SSCC_AUTH_MODE": "none",
        "SSCC_ENVIRONMENT": "dev",
    }
    for step in (["upgrade", "head"], ["check"], ["downgrade", "v2_0001"], ["upgrade", "head"]):
        done = subprocess.run(  # noqa: S603 - fixed argv, test-only
            [sys.executable, "-m", "alembic", *step], cwd=BACKEND, env=env, capture_output=True, text=True
        )
        assert done.returncode == 0, done.stderr


def test_generated_password_follows_a_longer_minimum(
    world: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    long_min = password_settings(password_min_length=20)
    assert run(["set-password", "first.admin", "--generate"], long_min) == 0
    password = capsys.readouterr().out.rsplit("(shown once): ", 1)[1].strip()
    assert len(password) == 20


def test_password_minimum_is_bounded() -> None:
    with pytest.raises(ValueError, match="SSCC_PASSWORD_MIN_LENGTH"):
        password_settings(password_min_length=200)


def test_cli_warns_when_the_account_is_disabled(
    world: Session, pw_settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    kelvin = with_password(world, pw_settings, "kelvin.ng@csopasset.com")
    kelvin.disabled_at = utcnow()
    world.commit()
    assert run(["set-password", "kelvin.ng", "--generate"], pw_settings) == 0
    assert "kelvin.ng@csopasset.com is disabled" in capsys.readouterr().err
