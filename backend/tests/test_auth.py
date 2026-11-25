"""Spec 0012 / 0013, ADR 0026 / 0029: password sign-in, first-sign-in change, lockout, own password change,
sign-out, expiry, disabled accounts, config guards and keeping passwords out of every response and record."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.config import AuthMode, Environment, Settings, get_settings
from sscc.identity.accounts import AccountError, parse_account
from sscc.models import AuditEvent, AuthSession, LocalCredential, Person
from sscc.timeutil import frozen_time, utcnow
from tests.conftest import CSRF, PASSWORD, password_settings, sign_in, with_password

NEW_PASSWORD = "maple-river-lantern"


@pytest.fixture
def local(pw_app: FastAPI) -> Iterator[TestClient]:
    with TestClient(pw_app) as c:
        yield c


def actions(world: Session) -> list[str]:
    world.expire_all()
    return [e.action for e in world.scalars(select(AuditEvent).order_by(AuditEvent.id))]


@pytest.mark.parametrize("account", ["niki.li", "Niki.Li@csopasset.com", " NIKI.LI "])
def test_account_forms_are_normalised(account: str) -> None:
    assert parse_account(account, "csopasset.com") == "niki.li@csopasset.com"


@pytest.mark.parametrize(
    ("raw", "code"),
    [("x@gmail.com", "domain_not_allowed"), ("", "account_required"), ("a b", "invalid_format")],
)
def test_bad_accounts_are_refused(raw: str, code: str) -> None:
    with pytest.raises(AccountError) as exc:
        parse_account(raw, "csopasset.com")
    assert exc.value.code == code


def test_sign_in_me_and_sign_out(local: TestClient, world: Session) -> None:
    assert local.get("/api/me").status_code == 401
    r = sign_in(local, "niki.li")
    assert r.status_code == 204, r.text
    me = local.get("/api/me").json()
    assert me["email"] == "niki.li@csopasset.com" and [r["role"] for r in me["roles"]] == ["dashboard_admin"]
    assert me["pages"] == ["overview", "findings", "reports"] and me["admin_console"] == [
        "people",
        "roles",
        "applications",
    ]
    assert me["permissions"]["view_overview"]["all"] is True and me["auth_mode"] == "password"
    assert local.post("/api/auth/logout", headers=CSRF).status_code == 204
    assert local.get("/api/me").status_code == 401
    assert actions(world)[-2:] == ["auth.signed_in", "auth.signed_out"]


def test_unknown_account_no_password_and_wrong_password_look_the_same(
    local: TestClient, world: Session, pw_settings: Settings
) -> None:
    with_password(world, pw_settings, "no.password@csopasset.com", roles=("admin",), password=None)
    responses = [
        sign_in(local, "ghost.user"),
        sign_in(local, "no.password"),
        sign_in(local, "niki.li", "wrong-password"),
    ]
    assert {r.status_code for r in responses} == {401}
    assert all(r.json() == {"detail": "invalid_credentials"} for r in responses)


def test_domain_is_refused_before_counting(local: TestClient, world: Session) -> None:
    r = sign_in(local, "x@gmail.com")
    assert r.status_code == 422 and r.json()["detail"] == "domain_not_allowed"
    assert "auth.sign_in_failed" not in actions(world)


def test_five_failures_lock_for_fifteen_minutes(local: TestClient, world: Session) -> None:
    for i in range(4):
        r = sign_in(local, "niki.li", f"bad-{i}")
        assert r.status_code == 401
    assert r.json()["attempts_left"] == 1
    r = sign_in(local, "niki.li", "bad-5")
    assert r.status_code == 429 and r.json()["retry_after"] > 800
    assert sign_in(local, "niki.li").status_code == 429  # locked even with the right password
    with frozen_time(utcnow() + timedelta(minutes=16)):
        assert sign_in(local, "niki.li").status_code == 204
    recorded = actions(world)
    assert recorded.count("auth.sign_in_failed") == 5 and "auth.locked" in recorded
    details = " ".join(json.dumps(e.details) for e in world.scalars(select(AuditEvent)))
    assert "bad-" not in details and PASSWORD not in details


def test_identity_without_access_gets_no_session(
    local: TestClient, world: Session, pw_settings: Settings
) -> None:
    with_password(world, pw_settings, "nobody@csopasset.com")
    r = sign_in(local, "nobody")
    assert r.status_code == 403 and r.json()["detail"] == "access_not_granted"
    assert world.scalars(select(AuthSession)).all() == []
    assert "auth.access_denied" in actions(world)


def test_session_expires_after_eight_hours(local: TestClient, world: Session) -> None:
    assert sign_in(local, "niki.li").status_code == 204
    with frozen_time(utcnow() + timedelta(hours=8, minutes=1)):
        r = local.get("/api/me")
    assert r.status_code == 401 and r.json()["detail"] == "session_expired"
    assert "auth.session_expired" in actions(world)


def test_state_changing_calls_need_the_request_header(local: TestClient) -> None:
    assert sign_in(local, "niki.li").status_code == 204
    r = local.post("/api/gateway/users", json={"account": "new.person"})
    assert r.status_code == 403 and r.json()["detail"] == "missing request header"


def test_auth_config_is_public_and_microsoft_disabled(local: TestClient) -> None:
    cfg = local.get("/api/auth/config").json()
    assert cfg["mode"] == "password" and cfg["domain"] == "csopasset.com"
    assert cfg["microsoft_enabled"] is False and cfg["password_min_length"] == 12


# --------------------------------------------------------------------------- first sign-in and expiry


def test_initial_password_must_be_replaced_at_first_sign_in(
    local: TestClient, world: Session, pw_settings: Settings
) -> None:
    kelvin = with_password(world, pw_settings, "kelvin.ng@csopasset.com", roles=("admin",), kind="initial")
    r = sign_in(local, "kelvin.ng")
    assert r.status_code == 403 and r.json()["detail"] == "password_change_required"
    assert pw_settings.session_cookie_name not in local.cookies
    assert world.scalars(select(AuthSession)).all() == []
    weak = sign_in(local, "kelvin.ng", new_password="Password2026!")
    assert weak.status_code == 422 and weak.json() == {"detail": "password_policy", "rule": "common"}
    same = sign_in(local, "kelvin.ng", new_password=PASSWORD)
    assert same.json()["rule"] == "same_as_current"
    done = sign_in(local, "kelvin.ng", new_password=NEW_PASSWORD)
    assert done.status_code == 204, done.text
    assert local.get("/api/me").json()["email"] == "kelvin.ng@csopasset.com"
    world.expire_all()
    cred = world.get(LocalCredential, kelvin.entra_oid)
    assert cred is not None and cred.kind == "user_set" and cred.expires_at is None
    assert sign_in(local, "kelvin.ng").status_code == 401  # the initial password no longer works
    assert sign_in(local, "kelvin.ng", NEW_PASSWORD).status_code == 204
    changed = world.scalars(select(AuditEvent).where(AuditEvent.action == "auth.password_changed")).one()
    assert changed.details["forced"] is True


def test_new_password_is_refused_when_no_change_is_due(local: TestClient) -> None:
    r = sign_in(local, "niki.li", new_password=NEW_PASSWORD)
    assert r.status_code == 422 and r.json()["detail"] == "password_change_not_required"


def test_initial_password_lapses_after_seven_days(
    local: TestClient, world: Session, pw_settings: Settings
) -> None:
    with_password(world, pw_settings, "kelvin.ng@csopasset.com", roles=("admin",), kind="initial")
    with frozen_time(utcnow() + timedelta(days=7, seconds=1)):
        r = sign_in(local, "kelvin.ng", new_password=NEW_PASSWORD)
    assert r.status_code == 403 and r.json()["detail"] == "password_expired"
    assert sign_in(local, "kelvin.ng", new_password=NEW_PASSWORD).status_code == 204  # still inside 7 days


# --------------------------------------------------------------------------- own password change


def test_changing_own_password_ends_other_sessions(pw_app: FastAPI, world: Session) -> None:
    with TestClient(pw_app) as laptop, TestClient(pw_app) as phone:
        assert sign_in(laptop, "niki.li").status_code == 204
        assert sign_in(phone, "niki.li").status_code == 204
        body = {"current_password": PASSWORD, "new_password": PASSWORD}
        same = laptop.post("/api/auth/password", json=body, headers=CSRF)
        assert same.status_code == 422 and same.json()["rule"] == "same_as_current"
        body["new_password"] = NEW_PASSWORD
        ok = laptop.post("/api/auth/password", json=body, headers=CSRF)
        assert ok.status_code == 204, ok.text
        assert laptop.get("/api/me").status_code == 200
        assert phone.get("/api/me").status_code == 401
    assert sign_in(TestClient(pw_app), "niki.li", NEW_PASSWORD).status_code == 204
    event = world.scalars(select(AuditEvent).where(AuditEvent.action == "auth.password_changed")).one()
    assert event.details["forced"] is False and event.details["other_sessions_ended"] == 1


def test_wrong_current_password_counts_towards_the_lock(local: TestClient) -> None:
    assert sign_in(local, "niki.li").status_code == 204
    body = {"current_password": "not-my-password", "new_password": NEW_PASSWORD}
    codes = [local.post("/api/auth/password", json=body, headers=CSRF).status_code for _ in range(5)]
    assert codes == [401, 401, 401, 401, 429]
    assert local.get("/api/me").status_code == 200  # the lock stops guessing, not the current session


# --------------------------------------------------------------------------- disabled accounts


def test_disabled_person_cannot_sign_in_and_loses_the_session(
    local: TestClient, world: Session, pw_settings: Settings
) -> None:
    kelvin = with_password(world, pw_settings, "kelvin.ng@csopasset.com", roles=("admin",))
    with TestClient(local.app) as other:
        assert sign_in(other, "kelvin.ng").status_code == 204
        kelvin.disabled_at = utcnow()
        world.commit()
        r = other.get("/api/me")
        assert r.status_code == 401 and r.json()["detail"] == "account_disabled"
    r = sign_in(local, "kelvin.ng")
    assert r.status_code == 403 and r.json()["detail"] == "account_disabled"
    assert sign_in(local, "kelvin.ng", "wrong-password").json()["detail"] == "invalid_credentials"


# --------------------------------------------------------------------------- other modes and config


def test_password_endpoints_do_not_exist_in_other_modes(client: TestClient) -> None:
    assert sign_in(client, "niki.li").status_code == 404
    body = {"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    r = client.post("/api/auth/password", json=body, headers={**CSRF, "X-SSCC-Dev-User": "dashboard-admin"})
    assert r.status_code == 404


def test_password_mode_is_allowed_in_production() -> None:
    settings = Settings(
        environment=Environment.PRODUCTION,
        auth_mode=AuthMode.PASSWORD,
        secret_fingerprint_key=SecretStr("k" * 32),
        cookie_secure=True,
    )
    assert settings.auth_mode is AuthMode.PASSWORD


def test_password_mode_needs_secure_cookies_when_deployed() -> None:
    with pytest.raises(ValidationError):
        Settings(
            environment=Environment.UAT,
            auth_mode=AuthMode.PASSWORD,
            secret_fingerprint_key=SecretStr("k" * 32),
            cookie_secure=False,
        )


def test_retired_local_test_mode_explains_the_replacement() -> None:
    with pytest.raises(ValidationError, match="SSCC_AUTH_MODE=password"):
        Settings(environment=Environment.DEV, auth_mode="local_test")


@pytest.mark.parametrize("mode", [AuthMode.NONE, AuthMode.DEV])
@pytest.mark.parametrize("env", [Environment.UAT, Environment.PRODUCTION])
def test_test_modes_refused_in_shared_environments(mode: AuthMode, env: Environment) -> None:
    with pytest.raises(ValidationError):
        Settings(environment=env, auth_mode=mode, secret_fingerprint_key=SecretStr("k" * 32))


# --------------------------------------------------------------------------- no password anywhere


def test_validation_errors_do_not_echo_the_password(local: TestClient) -> None:
    secret = "s3cret-" + "x" * 300
    r = local.post("/api/auth/login", json={"account": "niki.li", "password": secret}, headers=CSRF)
    assert r.status_code == 422 and secret not in r.text and "s3cret" not in r.text


def test_passwords_never_reach_audit_records_or_logs(
    pw_app: FastAPI, world: Session, pw_settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    with_password(world, pw_settings, "kelvin.ng@csopasset.com", roles=("admin",), kind="initial")
    with TestClient(pw_app) as c:
        sign_in(c, "kelvin.ng", "wrong-guess-123")
        sign_in(c, "kelvin.ng", new_password=NEW_PASSWORD)
        c.post(
            "/api/auth/password",
            json={"current_password": NEW_PASSWORD, "new_password": "willow-harbour-87"},
            headers=CSRF,
        )
    world.expire_all()
    stored = " ".join(
        json.dumps(e.details) + (e.before_digest or "") + (e.after_digest or "")
        for e in world.scalars(select(AuditEvent))
    )
    hashes = [c.password_hash for c in world.scalars(select(LocalCredential))]
    for secret in (PASSWORD, NEW_PASSWORD, "willow-harbour-87", "wrong-guess-123", *hashes):
        assert secret not in stored
        assert secret not in caplog.text


def test_people_rows_have_no_password_columns(world: Session) -> None:
    columns = {c.name for c in Person.__table__.columns}
    assert not {c for c in columns if "pass" in c}


def test_settings_have_no_test_account_whitelist() -> None:
    assert "test_accounts" not in Settings.model_fields
    assert get_settings().auth_mode is AuthMode.DEV
    assert password_settings().auth_mode is AuthMode.PASSWORD
