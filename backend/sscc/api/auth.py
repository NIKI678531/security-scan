"""Sign-in, password change, sign-out and the public auth config (ADR 0026 / 0029, Spec 0012 / 0013)."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.config import AuthMode, Settings, get_settings
from sscc.context import client_ip_var
from sscc.db import get_session
from sscc.identity.accounts import AccountError, parse_account
from sscc.identity.credentials import INITIAL, USER_SET, password_status, revoke_sessions, set_password
from sscc.identity.dependencies import (
    CSRF_HEADER,
    AccessNotGranted,
    Identity,
    build_principal,
    get_principal,
    person_for_email,
)
from sscc.identity.passwords import check_password, verify_hash
from sscc.identity.principal import Principal
from sscc.identity.sessions import (
    LockState,
    clear_failures,
    create_session,
    find_session,
    keyed_hash,
    lock_state,
    record_failure,
)
from sscc.models import LocalCredential, Person
from sscc.timeutil import utcnow

router = APIRouter(prefix="/api/auth", tags=["auth"])

WARN_FROM_FAILURE = 3
AUTH_MODE = "password"


class LoginRequest(BaseModel):
    account: str = Field(max_length=320)
    password: str = Field(max_length=256)
    new_password: str | None = Field(default=None, max_length=256)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


def require_password_mode(settings: Settings = Depends(get_settings)) -> None:
    """Password endpoints do not exist outside ``SSCC_AUTH_MODE=password`` (ADR 0029 D12)."""
    if settings.auth_mode is not AuthMode.PASSWORD:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")


@router.get("/config")
def auth_config(settings: Settings = Depends(get_settings)) -> dict[str, object]:
    mode = settings.auth_mode.value if settings.auth_mode in (AuthMode.ENTRA, AuthMode.PASSWORD) else "none"
    return {
        "mode": mode,
        "raw_mode": settings.auth_mode.value,
        "domain": settings.auth_domain,
        "microsoft_enabled": settings.auth_mode is AuthMode.ENTRA and bool(settings.entra_spa_client_id),
        "environment": settings.environment.value,
        "session_hours": settings.session_hours,
        "password_min_length": settings.password_min_length,
    }


def _error(code: str, status_code: int, **extra: object) -> JSONResponse:
    return JSONResponse({"detail": code, **extra}, status_code=status_code)


def _anon(account_hash: str) -> Principal:
    """Failed / refused sign-ins are attributed to the keyed account hash, never the typed text."""
    label = f"account:{account_hash[:16]}"
    return Principal(oid=label, name=label, active_role="none")


def _failed(
    session: Session, settings: Settings, keys: dict[str, str], hashes: dict[str, str]
) -> JSONResponse:
    """Count a wrong password: 401 with the attempts left from the third failure, 429 once locked."""
    result: LockState = record_failure(session, settings, keys)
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


def _keys(settings: Settings, email: str) -> tuple[dict[str, str], dict[str, str]]:
    source = client_ip_var.get() or "unknown"
    keys = {"account": keyed_hash(settings, email), "source": keyed_hash(settings, source)}
    hashes = {
        "account_hash": keys["account"][:16],
        "source_hash": keys["source"][:16],
        "auth_mode": AUTH_MODE,
    }
    return keys, hashes


def _reset_after_lock(cred: LocalCredential | None, lock: LockState, settings: Settings) -> bool:
    """ADR 0029 D6: an admin reset lifts the lock. The account counter is cleared by the reset; a source
    (client address) locked by the same failures still lets through an account whose initial password was set
    after that lock began, so the person can use it at once. Every other account stays blocked there."""
    if cred is None or cred.kind != INITIAL:
        return False
    lock_end = utcnow() + timedelta(seconds=lock.retry_after_seconds)
    started = lock_end - timedelta(minutes=settings.login_lock_minutes, seconds=2)
    return cred.set_at >= started


@router.post("/login", response_model=None, dependencies=[Depends(require_password_mode)])
def login(
    body: LoginRequest,
    request: Request,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    if request.headers.get(CSRF_HEADER) != "1":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "missing request header")
    try:
        email = parse_account(body.account, settings.auth_domain)
    except AccountError as exc:
        return _error(exc.code, status.HTTP_422_UNPROCESSABLE_ENTITY)
    keys, hashes = _keys(settings, email)
    account_lock = lock_state(session, {"account": keys["account"]})
    source_lock = lock_state(session, {"source": keys["source"]})
    person = person_for_email(session, email)
    cred = session.get(LocalCredential, person.entra_oid) if person else None
    if account_lock.locked or (source_lock.locked and not _reset_after_lock(cred, source_lock, settings)):
        session.commit()
        retry = max(account_lock.retry_after_seconds, source_lock.retry_after_seconds)
        return _error("locked", status.HTTP_429_TOO_MANY_REQUESTS, retry_after=retry)
    # Unknown account, no password set and wrong password all take the same path (and the same time).
    # Past a source lock (fresh reset) only the account counter moves: a typo does not extend the source lock,
    # and a good sign-in does not lift it for the other accounts behind that address.
    passed_lock = {"account": keys["account"]} if source_lock.locked else keys
    if not verify_hash(cred.password_hash if cred else None, body.password) or person is None or cred is None:
        return _failed(session, settings, passed_lock, hashes)
    clear_failures(session, passed_lock)

    def refuse(code: str, reason: str) -> JSONResponse:
        audit.record(
            session,
            _anon(keys["account"]),
            "auth.access_denied",
            "account",
            None,
            details={**hashes, "reason": reason},
        )
        session.commit()
        return _error(code, status.HTTP_403_FORBIDDEN)

    if person.disabled_at is not None:
        return refuse("account_disabled", "disabled")
    ident = Identity(person.entra_oid, person.display_name, email, frozenset(), AUTH_MODE)
    try:
        principal = build_principal(session, ident, None, settings)
    except AccessNotGranted:
        return refuse("access_not_granted", "no_access")
    status_now = password_status(cred)
    if status_now == "initial_expired":
        return refuse("password_expired", "initial_password_expired")
    if status_now == INITIAL:
        if body.new_password is None:
            session.commit()
            return _error("password_change_required", status.HTTP_403_FORBIDDEN)
        check_password(
            body.new_password,
            email,
            min_length=settings.password_min_length,
            current_hash=cred.password_hash,
        )
        set_password(
            session, settings, person.entra_oid, body.new_password, kind=USER_SET, set_by=person.display_name
        )
        audit.record(
            session,
            principal,
            "auth.password_changed",
            "person",
            person.entra_oid,
            details={"forced": True, "auth_mode": AUTH_MODE},
        )
    elif body.new_password is not None:
        session.commit()
        return _error("password_change_not_required", status.HTTP_422_UNPROCESSABLE_ENTITY)
    token, _row = create_session(
        session, settings, person_oid=person.entra_oid, email=email, auth_mode=AUTH_MODE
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


@router.post(
    "/password",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[Depends(require_password_mode)],
)
def change_password(
    body: PasswordChange,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Change one's own password (ADR 0029 D5 / D9): current password required; other sessions end."""
    email = principal.email or ""
    keys, hashes = _keys(settings, email)
    lock = lock_state(session, keys)
    if lock.locked:
        session.commit()
        return _error("locked", status.HTTP_429_TOO_MANY_REQUESTS, retry_after=lock.retry_after_seconds)
    cred = session.get(LocalCredential, principal.oid)
    if not verify_hash(cred.password_hash if cred else None, body.current_password) or cred is None:
        return _failed(session, settings, keys, {**hashes, "context": "password_change"})
    check_password(
        body.new_password, email, min_length=settings.password_min_length, current_hash=cred.password_hash
    )
    clear_failures(session, keys)
    set_password(session, settings, principal.oid, body.new_password, kind=USER_SET, set_by=principal.name)
    ended = revoke_sessions(session, principal.oid, "password_changed", keep=principal.session_id)
    audit.record(
        session,
        principal,
        "auth.password_changed",
        "person",
        principal.oid,
        details={"forced": False, "auth_mode": AUTH_MODE, "other_sessions_ended": ended},
    )
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
