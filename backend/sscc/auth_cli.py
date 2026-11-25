"""Account helpers for ``SSCC_AUTH_MODE=password`` (ADR 0029 D10 / D12, Spec 0013 §调度 / CLI).

    sscc-auth set-password <account> [--name NAME] [--grant-admin] [--generate]
        Sets an initial password (must be changed at first sign-in, void after N days). Creates the person
        when needed; --grant-admin also grants Dashboard Admin and re-enables a disabled account (first or
        break-glass administrator). --generate prints a generated password once instead of prompting.
    sscc-auth purge-passwords [--yes]
        After switching to SSCC_AUTH_MODE=entra: deletes every stored password hash.
    sscc-auth migrate-roles --dry-run | --apply
        Spec 0015: IT Head / Security Admin → Admin with their former scope, default role permissions,
        retired personal adjustments removed. Prints the migration report (JSON); the Alembic migration
        runs the same logic.

Passwords are never logged; every change is audited as ``system:cli``.
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.authorization.migration import migrate_roles
from sscc.config import AuthMode, Settings, get_settings
from sscc.db import get_sessionmaker
from sscc.domain import Role
from sscc.identity.accounts import AccountError, name_from_email, parse_account
from sscc.identity.credentials import (
    INITIAL,
    clear_account_lock,
    new_person_oid,
    revoke_sessions,
    set_password,
)
from sscc.identity.dependencies import person_for_email
from sscc.identity.passwords import GENERATED_LENGTH, generate_password, password_rule
from sscc.identity.principal import system_principal
from sscc.models import LocalCredential, Person, UserRole
from sscc.timeutil import utcnow

CLI = system_principal("system:cli", "sscc-auth")


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


def _new_password(settings: Settings, email: str, generate: bool) -> str | None:
    if generate:
        while True:
            candidate = generate_password(max(GENERATED_LENGTH, settings.password_min_length))
            if password_rule(candidate, email, min_length=settings.password_min_length) is None:
                return candidate
    first = getpass.getpass("New password: ")
    if not first or first != getpass.getpass("Repeat: "):
        _fail("passwords are empty or do not match")
        return None
    rule = password_rule(first, email, min_length=settings.password_min_length)
    if rule:
        _fail(f"password refused by the policy: {rule}")
        return None
    return first


def set_password_command(
    session: Session, settings: Settings, account: str, *, name: str | None, grant_admin: bool, generate: bool
) -> int:
    if settings.auth_mode is not AuthMode.PASSWORD:
        return _fail("set-password needs SSCC_AUTH_MODE=password")
    try:
        email = parse_account(account, settings.auth_domain)
    except AccountError as exc:
        return _fail(f"invalid account: {exc.code}")
    password = _new_password(settings, email, generate)
    if password is None:
        return 1
    now = utcnow()
    person = person_for_email(session, email)
    reason = "reset"
    if person is None:
        display = (name or "").strip() or name_from_email(email)
        person = Person(
            entra_oid=new_person_oid(),
            display_name=display,
            email=email,
            source="gateway",
            added_by=CLI.name,
            added_at=now,
            last_seen_at=now,
        )
        session.add(person)
        session.flush()
        audit.record(
            session,
            CLI,
            "access.user_added",
            "person",
            person.entra_oid,
            details={"email": email, "name": display, "via": "cli"},
        )
        reason = "created"
    elif session.get(LocalCredential, person.entra_oid) is None:
        reason = "set"
    cred = set_password(session, settings, person.entra_oid, password, kind=INITIAL, set_by=CLI.name)
    ended = revoke_sessions(session, person.entra_oid, "password_reset")
    clear_account_lock(session, settings, email)
    audit.record(
        session,
        CLI,
        "access.password_set",
        "person",
        person.entra_oid,
        details={
            "email": email,
            "reason": reason,
            "via": "cli",
            "expires_at": cred.expires_at,
            "sessions_ended": ended,
        },
    )
    if grant_admin:
        _grant_admin(session, person)
    session.commit()
    deadline = f"{cred.expires_at:%Y-%m-%d %H:%M} UTC" if cred.expires_at else "—"
    print(f"initial password set for {email}; change it at first sign-in before {deadline}")
    if generate:
        print(f"initial password (shown once): {password}")
    if person.disabled_at is not None:
        print(
            f"warning: {email} is disabled; enable it in the Admin console (or use --grant-admin)",
            file=sys.stderr,
        )
    return 0


def _grant_admin(session: Session, person: Person) -> None:
    held = session.scalars(
        select(UserRole).where(
            UserRole.person_oid == person.entra_oid,
            UserRole.role == Role.DASHBOARD_ADMIN,
            UserRole.revoked_at.is_(None),
        )
    ).first()
    if held is None:
        session.add(
            UserRole(
                person_oid=person.entra_oid,
                role=Role.DASHBOARD_ADMIN,
                granted_by=CLI.name,
                created_at=utcnow(),
            )
        )
        audit.record(
            session,
            CLI,
            "access.changed",
            "person",
            person.entra_oid,
            details={"name": person.display_name, "granted": [Role.DASHBOARD_ADMIN], "via": "cli"},
        )
    if person.disabled_at is not None:
        person.disabled_at, person.disabled_by = None, None
        person.row_version += 1
        audit.record(
            session,
            CLI,
            "access.user_enabled",
            "person",
            person.entra_oid,
            details={"email": person.email, "via": "cli"},
        )


def purge_command(session: Session, settings: Settings, *, yes: bool) -> int:
    if settings.auth_mode is not AuthMode.ENTRA:
        return _fail("purge-passwords runs only after switching to SSCC_AUTH_MODE=entra (ADR 0029 D12)")
    count = session.scalar(select(func.count()).select_from(LocalCredential)) or 0
    if not yes and input(f"Delete all {count} stored password hashes? Type PURGE to confirm: ") != "PURGE":
        return _fail("not confirmed; nothing deleted")
    session.execute(delete(LocalCredential))
    audit.record(session, CLI, "access.passwords_purged", "local_credentials", None, details={"count": count})
    session.commit()
    print(f"deleted {count} password hashes")
    return 0


def migrate_roles_command(session: Session, *, apply: bool) -> int:
    report = migrate_roles(session.connection(), apply=apply, now=utcnow())
    if apply:
        audit.record(session, CLI, "access.roles_migrated", "user_roles", None, details=report)
        session.commit()
    else:
        session.rollback()
    print(json.dumps({"applied": apply, **report}, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sscc-auth")
    sub = parser.add_subparsers(dest="command", required=True)
    setter = sub.add_parser("set-password")
    setter.add_argument("account")
    setter.add_argument("--name")
    setter.add_argument("--grant-admin", action="store_true")
    setter.add_argument("--generate", action="store_true")
    purge = sub.add_parser("purge-passwords")
    purge.add_argument("--yes", action="store_true")
    migrate = sub.add_parser("migrate-roles")
    mode = migrate.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    settings = settings or get_settings()
    with get_sessionmaker()() as session:
        if args.command == "set-password":
            return set_password_command(
                session,
                settings,
                args.account,
                name=args.name,
                grant_admin=args.grant_admin,
                generate=args.generate,
            )
        if args.command == "migrate-roles":
            return migrate_roles_command(session, apply=args.apply)
        return purge_command(session, settings, yes=args.yes)


if __name__ == "__main__":
    sys.exit(main())
