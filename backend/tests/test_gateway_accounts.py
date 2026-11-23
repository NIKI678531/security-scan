"""Spec 0013 / ADR 0029: Auth Gateway accounts — add with an initial password, set / reset (shown once, never
returned), e-mail and name changes, disable / enable, guards, optimistic locking and the session rules."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.domain import Role
from sscc.identity.dependencies import Identity, build_principal, get_principal, touch_person
from sscc.identity.principal import Principal
from sscc.models import AuditEvent, AuthAttempt, LocalCredential, Person, UserAccess, UserRole
from sscc.timeutil import utcnow
from tests.conftest import CSRF, PASSWORD, as_user, sign_in, with_password

INITIAL = "Harbour-Lamp-2947"
NEW = "maple-river-lantern"


@pytest.fixture
def admin(pw_app: FastAPI) -> Iterator[TestClient]:
    with TestClient(pw_app) as c:
        assert sign_in(c, "niki.li").status_code == 204
        yield c


def user_of(c: TestClient, email: str) -> dict[str, Any]:
    users = c.get("/api/gateway/users").json()["users"]
    return next(u for u in users if u["email"] == email)


def add(c: TestClient, account: str, password: str | None = INITIAL) -> Any:
    body: dict[str, str] = {"account": account}
    if password is not None:
        body["password"] = password
    return c.post("/api/gateway/users", json=body, headers=CSRF)


def grant(c: TestClient, oid: str, roles: list[str], access_version: int = 0) -> None:
    body = {
        "row_version": access_version,
        "roles": roles,
        "pages": None,
        "scope_all": True,
        "application_ids": [],
    }
    r = c.put(f"/api/gateway/users/{oid}/access", json=body, headers=CSRF)
    assert r.status_code == 200, r.text


def actions(world: Session, action: str) -> list[AuditEvent]:
    world.expire_all()
    return list(world.scalars(select(AuditEvent).where(AuditEvent.action == action).order_by(AuditEvent.id)))


def test_add_user_with_initial_password(admin: TestClient, world: Session) -> None:
    r = add(admin, "kelvin.wong")
    assert r.status_code == 201, r.text
    user = r.json()
    assert user["password_status"] == "initial" and user["password_set_by"] == "Niki Li"
    assert user["status"] == "active" and user["no_role"] is True and user["last_sign_in_at"] is None
    assert user["oid"].startswith("gateway:") and "kelvin" not in user["oid"]
    assert INITIAL not in r.text and "argon2" not in r.text
    listed = admin.get("/api/gateway/users").text
    assert INITIAL not in listed and "argon2" not in listed
    assert actions(world, "access.user_added")[0].details["initial_password_set"] is True
    assert actions(world, "access.password_set")[0].details["reason"] == "created"
    assert add(admin, "kelvin.wong", None).json()["detail"] == "password_required"
    assert add(admin, "grace.ho", "short").json() == {"detail": "password_policy", "rule": "too_short"}
    assert add(admin, "Kelvin.Wong@csopasset.com").status_code == 409
    assert add(admin, "x@gmail.com").status_code == 422


def test_new_user_signs_in_changes_password_and_admin_sees_the_status(
    pw_app: FastAPI, admin: TestClient
) -> None:
    oid = add(admin, "kelvin.wong").json()["oid"]
    grant(admin, oid, ["it_head"])
    with TestClient(pw_app) as kelvin:
        assert sign_in(kelvin, "kelvin.wong", INITIAL).json()["detail"] == "password_change_required"
        assert sign_in(kelvin, "kelvin.wong", INITIAL, NEW).status_code == 204
    seen = user_of(admin, "kelvin.wong@csopasset.com")
    assert seen["password_status"] == "user_set" and seen["password_set_by"] == "Kelvin Wong"
    assert seen["password_expires_at"] is None and seen["last_sign_in_at"] is not None


def test_reset_ends_sessions_lifts_the_lock_and_forces_a_new_password(
    pw_app: FastAPI, admin: TestClient, world: Session
) -> None:
    oid = add(admin, "kelvin.wong").json()["oid"]
    grant(admin, oid, ["it_head"])
    with TestClient(pw_app) as kelvin:
        assert sign_in(kelvin, "kelvin.wong", INITIAL, NEW).status_code == 204
        for _ in range(5):
            sign_in(TestClient(pw_app), "kelvin.wong", "not-the-password")
        assert sign_in(TestClient(pw_app), "kelvin.wong", NEW).status_code == 429
        version = user_of(admin, "kelvin.wong@csopasset.com")["credential_row_version"]
        stale = admin.put(
            f"/api/gateway/users/{oid}/password",
            json={"row_version": version - 1, "password": "x"},
            headers=CSRF,
        )
        assert stale.status_code == 409
        r = admin.put(
            f"/api/gateway/users/{oid}/password",
            json={"row_version": version, "password": "Fresh-Start-8821"},
            headers=CSRF,
        )
        assert r.status_code == 200 and r.json()["password_status"] == "initial"
        assert "Fresh-Start-8821" not in r.text
        assert kelvin.get("/api/me").status_code == 401
    assert world.scalars(select(AuthAttempt).where(AuthAttempt.kind == "account")).all() == []
    # The client address is still locked for every account whose password was not just reset.
    assert sign_in(TestClient(pw_app), "niki.li").status_code == 429
    with TestClient(pw_app) as kelvin:
        assert sign_in(kelvin, "kelvin.wong", NEW).status_code == 401
        assert (
            sign_in(kelvin, "kelvin.wong", "Fresh-Start-8821").json()["detail"] == "password_change_required"
        )
    assert sign_in(TestClient(pw_app), "niki.li").status_code == 429  # still locked for everyone else
    event = actions(world, "access.password_set")[-1]
    assert event.details["reason"] == "reset" and event.details["sessions_ended"] == 1


def test_admin_cannot_reset_own_password(admin: TestClient, world: Session) -> None:
    me = user_of(admin, "niki.li@csopasset.com")
    r = admin.put(
        f"/api/gateway/users/{me['oid']}/password",
        json={"row_version": me["credential_row_version"], "password": "Fresh-Start-8821"},
        headers=CSRF,
    )
    assert r.status_code == 422 and r.json()["detail"] == "use_change_password"


def test_email_change_moves_the_sign_in_and_ends_sessions(
    pw_app: FastAPI, admin: TestClient, world: Session
) -> None:
    oid = add(admin, "kelvin.wong").json()["oid"]
    grant(admin, oid, ["it_head"])
    with TestClient(pw_app) as kelvin:
        assert sign_in(kelvin, "kelvin.wong", INITIAL, NEW).status_code == 204
        user = user_of(admin, "kelvin.wong@csopasset.com")
        body = {"row_version": user["row_version"], "email": "kelvin.wong2", "display_name": "Kelvin W."}
        r = admin.patch(f"/api/gateway/users/{oid}", json=body, headers=CSRF)
        assert r.status_code == 200, r.text
        assert r.json()["email"] == "kelvin.wong2@csopasset.com" and r.json()["name"] == "Kelvin W."
        assert kelvin.get("/api/me").json() == {"detail": "not_signed_in"}
        stale = admin.patch(f"/api/gateway/users/{oid}", json=body, headers=CSRF)
        assert stale.status_code == 409
    with TestClient(pw_app) as kelvin:
        assert sign_in(kelvin, "kelvin.wong", NEW).status_code == 401
        assert sign_in(kelvin, "kelvin.wong2", NEW).status_code == 204
    version = r.json()["row_version"]
    taken = admin.patch(
        f"/api/gateway/users/{oid}", json={"row_version": version, "email": "niki.li"}, headers=CSRF
    )
    assert taken.status_code == 409
    gmail = admin.patch(
        f"/api/gateway/users/{oid}", json={"row_version": version, "email": "x@gmail.com"}, headers=CSRF
    )
    assert gmail.status_code == 422
    event = actions(world, "access.user_updated")[0]
    assert event.details["before"]["email"] == "kelvin.wong@csopasset.com"
    assert event.details["after"] == {"email": "kelvin.wong2@csopasset.com", "name": "Kelvin W."}


def test_sso_managed_email_cannot_be_changed(admin: TestClient, world: Session) -> None:
    world.add(
        Person(entra_oid="entra-oid-amy", display_name="Amy Li", email="amy.li@csopasset.com", source="entra")
    )
    world.commit()
    r = admin.patch(
        "/api/gateway/users/entra-oid-amy", json={"row_version": 1, "email": "amy.lee"}, headers=CSRF
    )
    assert r.status_code == 422 and r.json()["detail"] == "email_managed_by_entra"


def test_disable_keeps_access_and_enable_restores_it(
    pw_app: FastAPI, admin: TestClient, world: Session
) -> None:
    oid = add(admin, "kelvin.wong").json()["oid"]
    grant(admin, oid, ["security_admin"])
    with TestClient(pw_app) as kelvin:
        assert sign_in(kelvin, "kelvin.wong", INITIAL, NEW).status_code == 204
        version = user_of(admin, "kelvin.wong@csopasset.com")["row_version"]
        r = admin.put(
            f"/api/gateway/users/{oid}/status", json={"row_version": version, "enabled": False}, headers=CSRF
        )
        assert r.status_code == 200 and r.json()["status"] == "disabled"
        assert r.json()["disabled_by"] == "Niki Li" and r.json()["granted_roles"] == ["security_admin"]
        assert kelvin.get("/api/me").json() == {"detail": "account_disabled"}
        refused = sign_in(kelvin, "kelvin.wong", NEW)
        assert refused.status_code == 403 and refused.json()["detail"] == "account_disabled"
    version = r.json()["row_version"]
    back = admin.put(
        f"/api/gateway/users/{oid}/status", json={"row_version": version, "enabled": True}, headers=CSRF
    )
    assert back.status_code == 200 and back.json()["status"] == "active"
    with TestClient(pw_app) as kelvin:
        assert sign_in(kelvin, "kelvin.wong", NEW).status_code == 204
        assert kelvin.get("/api/me").json()["active_role"] == "security_admin"
    assert [e.action for e in actions(world, "access.user_disabled")] == ["access.user_disabled"]
    assert [e.action for e in actions(world, "access.user_enabled")] == ["access.user_enabled"]


def test_admin_guards(pw_app: FastAPI, admin: TestClient, world: Session) -> None:
    me = user_of(admin, "niki.li@csopasset.com")
    r = admin.put(
        f"/api/gateway/users/{me['oid']}/status",
        json={"row_version": me["row_version"], "enabled": False},
        headers=CSRF,
    )
    assert r.status_code == 422 and r.json()["detail"] == "cannot_disable_self"
    # A caller whose admin role does not come from a grant (e.g. a token role) meets the last-admin guard.
    outsider = Principal(
        oid="gateway:ops",
        name="Ops",
        roles=frozenset({Role.DASHBOARD_ADMIN}),
        active_role=Role.DASHBOARD_ADMIN,
        scope_all=True,
        pages=("overview",),
        auth_mode="password",
    )
    pw_app.dependency_overrides[get_principal] = lambda: outsider
    try:
        with TestClient(pw_app) as ops:
            r = ops.put(
                f"/api/gateway/users/{me['oid']}/status",
                json={"row_version": me["row_version"], "enabled": False},
                headers=CSRF,
            )
            assert r.status_code == 422 and r.json()["detail"] == "last_admin"
            body = {
                "row_version": 0,
                "roles": ["it_head"],
                "pages": None,
                "scope_all": True,
                "application_ids": [],
            }
            r = ops.put(f"/api/gateway/users/{me['oid']}/access", json=body, headers=CSRF)
            assert r.status_code == 422 and r.json()["detail"] == "last_admin"
    finally:
        del pw_app.dependency_overrides[get_principal]


def test_second_admin_can_disable_the_first(
    pw_app: FastAPI, admin: TestClient, world: Session, pw_settings: Any
) -> None:
    with_password(world, pw_settings, "ops.admin@csopasset.com", roles=("dashboard_admin",))
    with TestClient(pw_app) as ops:
        assert sign_in(ops, "ops.admin").status_code == 204
        niki = user_of(ops, "niki.li@csopasset.com")
        r = ops.put(
            f"/api/gateway/users/{niki['oid']}/status",
            json={"row_version": niki["row_version"], "enabled": False},
            headers=CSRF,
        )
        assert r.status_code == 200
    assert admin.get("/api/me").status_code == 401


def test_account_endpoints_are_dashboard_admin_only(client: TestClient) -> None:
    h = as_user("it-head")
    assert client.get("/api/gateway/users", headers=h).status_code == 403
    assert client.post("/api/gateway/users", json={"account": "a.b"}, headers=h).status_code == 403
    oid = "00000000-0000-4000-8000-00000000a001"
    assert (
        client.put(f"/api/gateway/users/{oid}/password", json={"password": "x"}, headers=h).status_code == 403
    )
    assert client.patch(f"/api/gateway/users/{oid}", json={"row_version": 1}, headers=h).status_code == 403
    r = client.put(f"/api/gateway/users/{oid}/status", json={"row_version": 1, "enabled": False}, headers=h)
    assert r.status_code == 403


def test_registry_owner_without_password_can_be_given_one(admin: TestClient, world: Session) -> None:
    world.add(Person(entra_oid="reg-owner", display_name="Daniel Chan", email="daniel.chan@csopasset.com"))
    world.commit()
    owner = user_of(admin, "daniel.chan@csopasset.com")
    assert owner["password_status"] == "none" and owner["credential_row_version"] == 0
    r = admin.put(
        "/api/gateway/users/reg-owner/password", json={"row_version": 0, "password": INITIAL}, headers=CSRF
    )
    assert r.status_code == 200 and r.json()["password_status"] == "initial"
    assert actions(world, "access.password_set")[-1].details["reason"] == "set"


def test_initial_password_lapses_in_the_gateway_view(admin: TestClient, world: Session) -> None:
    oid = add(admin, "kelvin.wong").json()["oid"]
    cred = world.get(LocalCredential, oid)
    assert cred is not None and cred.expires_at is not None
    cred.expires_at = utcnow() - timedelta(seconds=1)
    world.commit()
    assert user_of(admin, "kelvin.wong@csopasset.com")["password_status"] == "initial_expired"


def test_sso_sign_in_after_an_email_change_binds_by_email(client: TestClient, world: Session) -> None:
    h = as_user("dashboard-admin")
    oid = client.post("/api/gateway/users", json={"account": "alice.chan"}, headers=h).json()["oid"]
    body = {
        "row_version": 0,
        "roles": ["security_admin"],
        "pages": None,
        "scope_all": True,
        "application_ids": [],
    }
    assert client.put(f"/api/gateway/users/{oid}/access", json=body, headers=h).status_code == 200
    patch = client.patch(
        f"/api/gateway/users/{oid}", json={"row_version": 1, "email": "alice.wong"}, headers=h
    )
    assert patch.status_code == 200
    ident = Identity("entra-oid-alice", "Alice Wong", "Alice.Wong@csopasset.com", frozenset(), "entra")
    touch_person(world, ident)
    assert build_principal(world, ident, None).active_role == "security_admin"
    assert world.get(Person, oid) is None
    assert (
        world.scalars(select(UserRole).where(UserRole.person_oid == "entra-oid-alice")).one().role
        == "security_admin"
    )
    assert world.get(UserAccess, "entra-oid-alice") is not None


def test_gateway_responses_and_audit_never_carry_passwords(admin: TestClient, world: Session) -> None:
    oid = add(admin, "kelvin.wong").json()["oid"]
    version = user_of(admin, "kelvin.wong@csopasset.com")["credential_row_version"]
    admin.put(
        f"/api/gateway/users/{oid}/password",
        json={"row_version": version, "password": "Fresh-Start-8821"},
        headers=CSRF,
    )
    world.expire_all()
    stored = " ".join(json.dumps(e.details) for e in world.scalars(select(AuditEvent)))
    hashes = [c.password_hash for c in world.scalars(select(LocalCredential))]
    for secret in (INITIAL, "Fresh-Start-8821", PASSWORD, *hashes):
        assert secret not in stored
    assert "argon2" not in admin.get("/api/gateway/users").text


def test_mixed_case_registry_email_can_sign_in(pw_app: FastAPI, admin: TestClient, world: Session) -> None:
    world.add(Person(entra_oid="reg-daniel", display_name="Daniel Chan", email="Daniel.Chan@csopasset.com"))
    world.commit()
    r = admin.put(
        "/api/gateway/users/reg-daniel/password", json={"row_version": 0, "password": INITIAL}, headers=CSRF
    )
    assert r.status_code == 200
    grant(admin, "reg-daniel", ["security_admin"])
    with TestClient(pw_app) as daniel:
        assert sign_in(daniel, "daniel.chan", INITIAL).json()["detail"] == "password_change_required"


def test_admin_keeps_own_session_after_changing_own_email(admin: TestClient) -> None:
    me = user_of(admin, "niki.li@csopasset.com")
    r = admin.patch(
        f"/api/gateway/users/{me['oid']}",
        json={"row_version": me["row_version"], "email": "niki.lee"},
        headers=CSRF,
    )
    assert r.status_code == 200
    assert admin.get("/api/me").json()["email"] == "niki.lee@csopasset.com"


def test_account_version_is_claimed_atomically(world: Session, pw_settings: Any) -> None:
    from fastapi import HTTPException

    from sscc.api.gateway import _claim_version, _ensure_admin_left

    niki = with_password(world, pw_settings, "niki.li@csopasset.com", roles=("dashboard_admin",))
    _claim_version(world, niki, niki.row_version)
    with pytest.raises(HTTPException) as stale:
        _claim_version(world, niki, niki.row_version - 1)  # another request already moved the version on
    assert stale.value.status_code == 409
    niki.disabled_at = utcnow()
    with pytest.raises(HTTPException) as none_left:
        _ensure_admin_left(world, pw_settings)
    assert none_left.value.detail == "last_admin"
    world.rollback()
