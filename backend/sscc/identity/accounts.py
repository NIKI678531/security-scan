"""CSOP company accounts and the test-account whitelist (ADR 0026 / Spec 0012).

Accounts are ``first.last`` or ``first.last@csopasset.com`` (case-insensitive). Any other domain is refused
before a password is looked at. Test accounts live only in ``SSCC_TEST_ACCOUNTS`` (``.env`` / Key Vault) with
argon2id hashes; the repository holds neither passwords nor hashes.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from sscc.config import Settings
from sscc.domain import GRANTABLE_ROLES

_LOCAL_PART = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_hasher = PasswordHasher()
# Verified against unknown accounts so both failure paths cost the same.
_DUMMY_HASH = _hasher.hash("sscc-dummy-password-for-timing")


class AccountError(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class TestAccount:
    email: str
    display_name: str
    password_hash: str
    roles: tuple[str, ...]


def parse_account(raw: str, domain: str) -> str:
    """Return the canonical company e-mail or raise ``AccountError`` (empty / domain / format)."""
    value = (raw or "").strip().lower()
    if not value:
        raise AccountError("account_required")
    if "@" in value:
        local, _, host = value.partition("@")
        if host != domain.lower():
            raise AccountError("domain_not_allowed")
        value = local
    if not _LOCAL_PART.match(value):
        raise AccountError("invalid_format")
    return f"{value}@{domain.lower()}"


def name_from_email(email: str) -> str:
    local = email.split("@", 1)[0]
    return " ".join(p[:1].upper() + p[1:] for p in re.split(r"[._-]+", local) if p)


def load_test_accounts(settings: Settings) -> dict[str, TestAccount]:
    raw = settings.test_accounts.get_secret_value().strip()
    if not raw:
        return {}
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("SSCC_TEST_ACCOUNTS must be a JSON array")
    out: dict[str, TestAccount] = {}
    for item in data:
        email = parse_account(str(item["email"]), settings.auth_domain)
        roles = tuple(str(r) for r in item.get("roles", []))
        unknown = [r for r in roles if r not in GRANTABLE_ROLES]
        if unknown:
            raise ValueError(f"test account {email}: unknown roles {unknown}")
        hashed = str(item["password_hash"])
        if not hashed.startswith("$argon2id$"):
            raise ValueError(f"test account {email}: password_hash must be argon2id")
        out[email] = TestAccount(
            email, str(item.get("display_name") or name_from_email(email)), hashed, roles
        )
    return out


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(account: TestAccount | None, password: str) -> bool:
    target = account.password_hash if account else _DUMMY_HASH
    try:
        ok: bool = _hasher.verify(target, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        ok = False
    return ok and account is not None
