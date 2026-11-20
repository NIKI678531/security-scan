"""Sign-in, sign-out and the public auth configuration (ADR 0026 / Spec 0012)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.config import AuthMode, Settings, get_settings
from sscc.context import client_ip_var
from sscc.db import get_session
from sscc.identity.accounts import AccountError, load_test_accounts, parse_account, verify_password
from sscc.identity.dependencies import (
    CSRF_HEADER,
    AccessNotGranted,
    Identity,
    build_principal,
    person_for_email,
)
from sscc.identity.principal import Principal
from sscc.identity.sessions import (
    clear_failures,
    create_session,
    find_session,
    keyed_hash,
    lock_state,
    record_failure,
)
from sscc.models import Person
from sscc.timeutil import utcnow

router = APIRouter(prefix="/api/auth", tags=["auth"])

WARN_FROM_FAILURE = 3


class LoginRequest(BaseModel):
    account: str = Field(max_length=320)
    password: str = Field(max_length=256)


@router.get("/config")
def auth_config(settings: Settings = Depends(get_settings)) -> dict[str, object]:
    mode = settings.auth_mode.value if settings.auth_mode in (AuthMode.ENTRA, AuthMode.LOCAL_TEST) else "none"
    return {
        "mode": mode,
        "raw_mode": settings.auth_mode.value,
        "domain": settings.auth_domain,
        "microsoft_enabled": settings.auth_mode is AuthMode.ENTRA and bool(settings.entra_spa_client_id),
        "environment": settings.environment.value,
        "session_hours": settings.session_hours,
    }


def _error(code: str, status_code: int, **extra: object) -> JSONResponse:
    return JSONResponse({"detail": code, **extra}, status_code=status_code)


def _anon(account_hash: str) -> Principal:
    """Failed / refused sign-ins are attributed to the keyed account hash, never the typed text."""
    label = f"account:{account_hash[:16]}"
    return Principal(oid=label, name=label, active_role="none")


@router.post("/login", response_model=None)
def login(
    body: LoginRequest,
    request: Request,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    if settings.auth_mode is not AuthMode.LOCAL_TEST:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    if request.headers.get(CSRF_HEADER) != "1":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "missing request header")
    try:
        email = parse_account(body.account, settings.auth_domain)
    except AccountError as exc:
        return _error(exc.code, status.HTTP_422_UNPROCESSABLE_ENTITY)
    source = client_ip_var.get() or "unknown"
    keys = {"account": keyed_hash(settings, email), "source": keyed_hash(settings, source)}
    hashes = {
        "account_hash": keys["account"][:16],
        "source_hash": keys["source"][:16],
        "auth_mode": "local_test",
    }
    lock = lock_state(session, keys)
    if lock.locked:
        session.commit()
        return _error("locked", status.HTTP_429_TOO_MANY_REQUESTS, retry_after=lock.retry_after_seconds)
    account = load_test_accounts(settings).get(email)
    if not body.password or not verify_password(account, body.password):
        result = record_failure(session, settings, keys)
        audit.record(session, _anon(keys["account"]), "auth.sign_in_failed", "account", None, details=hashes)
        if result.locked:
            audit.record(
                session,
                _anon(keys["account"]),
                "auth.locked",
                "account",
                None,
                details={**hashes, "minutes": settings.login_lock_minutes},
            )
            session.commit()
            return _error("locked", status.HTTP_429_TOO_MANY_REQUESTS, retry_after=result.retry_after_seconds)
        session.commit()
        left = settings.login_lock_after - result.failures
        extra = {"attempts_left": left} if result.failures >= WARN_FROM_FAILURE else {}
        return _error("invalid_credentials", status.HTTP_401_UNAUTHORIZED, **extra)
    assert account is not None
    clear_failures(session, keys)
    person = person_for_email(session, email)
    if person is None:
        person = Person(
            entra_oid=f"local:{email}",
            display_name=account.display_name,
            email=email,
            source="local",
            last_seen_at=utcnow(),
        )
        session.add(person)
        session.flush()
    ident = Identity(person.entra_oid, person.display_name, email, frozenset(account.roles), "local_test")
    try:
        principal = build_principal(session, ident, None, settings)
    except AccessNotGranted:
        audit.record(session, _anon(keys["account"]), "auth.access_denied", "account", None, details=hashes)
        session.commit()
        return _error("access_not_granted", status.HTTP_403_FORBIDDEN)
    token, row = create_session(
        session, settings, person_oid=person.entra_oid, email=email, auth_mode="local_test"
    )
    audit.record(
        session,
        principal,
        "auth.signed_in",
        "session",
        None,
        details={**hashes, "roles": sorted(principal.roles)},
    )
    session.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return response


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def logout(
    request: Request,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    if request.headers.get(CSRF_HEADER) != "1":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "missing request header")
    row = find_session(session, request.cookies.get(settings.session_cookie_name))
    if row is not None and row.revoked_at is None:
        row.revoked_at, row.revoke_reason = utcnow(), "signed_out"
        person = session.get(Person, row.person_oid)
        actor = Principal(
            oid=row.person_oid, name=person.display_name if person else row.email, email=row.email
        )
        audit.record(session, actor, "auth.signed_out", "session", None, details={"auth_mode": row.auth_mode})
        session.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(settings.session_cookie_name, path="/")
    return response
