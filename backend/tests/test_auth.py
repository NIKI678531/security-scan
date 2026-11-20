"""Spec 0012 / ADR 0026: local_test sign-in, lockout, sign-out, expiry, access not granted, config guards."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import SecretStr, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.config import AuthMode, Environment, Settings, get_settings
from sscc.identity.accounts import AccountError, hash_password, parse_account
from sscc.models import AuditEvent, AuthSession
from sscc.timeutil import frozen_time, utcnow

PASSWORD = "correct horse battery"  # noqa: S105 - test-only credential
CSRF = {"X-SSCC-Request": "1"}


def local_settings(accounts: list[dict[str, object]]) -> Settings:
    base = get_settings()
    return Settings(
        environment=Environment.TEST,
        database_url=base.database_url,
        blob_local_dir=base.blob_local_dir,
        auth_mode=AuthMode.LOCAL_TEST,
        test_accounts=SecretStr(json.dumps(accounts)),
        cookie_secure=False,
        rate_limit_per_minute=100000,
    )


@pytest.fixture
def local(world: Session) -> Iterator[TestClient]:
    from sscc.main import create_app

    settings = local_settings(
        [
            {
                "email": "niki.li@csopasset.com",
                "display_name": "Niki Li",
                "password_hash": hash_password(PASSWORD),
                "roles": ["dashboard_admin"],
            },
            {
                "email": "nobody@csopasset.com",
                "display_name": "No Body",
                "password_hash": hash_password(PASSWORD),
                "roles": [],
            },
        ]
    )
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as c:
        yield c


def login(c: TestClient, account: str, password: str = PASSWORD) -> Response:
    return c.post("/api/auth/login", json={"account": account, "password": password}, headers=CSRF)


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
    r = login(local, "niki.li")
    assert r.status_code == 204, r.text
    me = local.get("/api/me").json()
    assert me["email"] == "niki.li@csopasset.com" and me["active_role"] == "dashboard_admin"
    assert me["pages"] == ["overview", "findings", "applications", "reports"] and me["gateway"] is True
    assert me["scope"]["all"] is True
    assert local.post("/api/auth/logout", headers=CSRF).status_code == 204
    assert local.get("/api/me").status_code == 401
    assert actions(world)[-2:] == ["auth.signed_in", "auth.signed_out"]


def test_unknown_account_and_wrong_password_look_the_same(local: TestClient) -> None:
    a = login(local, "ghost.user")
    b = login(local, "niki.li", "wrong-password")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json() == {"detail": "invalid_credentials"}


def test_domain_is_refused_before_counting(local: TestClient, world: Session) -> None:
    r = login(local, "x@gmail.com")
    assert r.status_code == 422 and r.json()["detail"] == "domain_not_allowed"
    assert "auth.sign_in_failed" not in actions(world)


def test_five_failures_lock_for_fifteen_minutes(local: TestClient, world: Session) -> None:
    for i in range(4):
        r = login(local, "niki.li", f"bad-{i}")
        assert r.status_code == 401
    assert r.json()["attempts_left"] == 1
    r = login(local, "niki.li", "bad-5")
    assert r.status_code == 429 and r.json()["retry_after"] > 800
    assert login(local, "niki.li").status_code == 429  # locked even with the right password
    with frozen_time(utcnow() + timedelta(minutes=16)):
        assert login(local, "niki.li").status_code == 204
    recorded = actions(world)
    assert recorded.count("auth.sign_in_failed") == 5 and "auth.locked" in recorded
    details = " ".join(json.dumps(e.details) for e in world.scalars(select(AuditEvent)))
    assert "bad-" not in details and PASSWORD not in details


def test_identity_without_access_gets_no_session(local: TestClient, world: Session) -> None:
    r = login(local, "nobody")
    assert r.status_code == 403 and r.json()["detail"] == "access_not_granted"
    assert world.scalars(select(AuthSession)).all() == []
    assert "auth.access_denied" in actions(world)


def test_session_expires_after_eight_hours(local: TestClient, world: Session) -> None:
    assert login(local, "niki.li").status_code == 204
    with frozen_time(utcnow() + timedelta(hours=8, minutes=1)):
        r = local.get("/api/me")
    assert r.status_code == 401 and r.json()["detail"] == "session_expired"
    assert "auth.session_expired" in actions(world)


def test_state_changing_calls_need_the_request_header(local: TestClient) -> None:
    assert login(local, "niki.li").status_code == 204
    r = local.post("/api/me/active-role", json={"role": "dashboard_admin"})
    assert r.status_code == 403


def test_auth_config_is_public_and_microsoft_disabled(local: TestClient) -> None:
    cfg = local.get("/api/auth/config").json()
    assert (
        cfg["mode"] == "local_test" and cfg["domain"] == "csopasset.com" and cfg["microsoft_enabled"] is False
    )


@pytest.mark.parametrize("mode", [AuthMode.LOCAL_TEST, AuthMode.NONE, AuthMode.DEV])
@pytest.mark.parametrize("env", [Environment.UAT, Environment.PRODUCTION])
def test_test_modes_refused_in_shared_environments(mode: AuthMode, env: Environment) -> None:
    with pytest.raises(ValidationError):
        Settings(
            environment=env,
            auth_mode=mode,
            test_accounts=SecretStr("[]"),
            secret_fingerprint_key=SecretStr("k" * 32),
        )


def test_local_test_requires_accounts() -> None:
    with pytest.raises(ValidationError):
        Settings(environment=Environment.DEV, auth_mode=AuthMode.LOCAL_TEST, test_accounts=SecretStr(""))
