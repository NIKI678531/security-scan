"""Passwords for ``SSCC_AUTH_MODE=password`` (ADR 0029 / Spec 0013): policy, generator and argon2id hashing.

Only argon2id hashes are ever stored. The policy follows NIST SP 800-63B (ADR 0029 D8): a length range, no
account name, not the current password and not a common password; no composition rules, no periodic expiry.
"""

from __future__ import annotations

import re
import secrets
from functools import lru_cache
from importlib.resources import files

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

MAX_LENGTH = 128
GENERATED_LENGTH = 16
# Letters and digits without the look-alikes 0 O o 1 l I, so a password read aloud or retyped survives.
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
MIN_DISTINCT = 5
ACCOUNT_PART_MIN = 4

_hasher = PasswordHasher()
# Verified when there is no hash (unknown account, no password set) so every failure path costs the same.
_DUMMY_HASH = _hasher.hash("sscc-dummy-password-for-timing")
_EDGE = re.compile(r"^[^a-z]+|[^a-z]+$")


class PasswordPolicyError(ValueError):
    """A new password breaks a policy rule; ``rule`` is the stable code shown to the client."""

    def __init__(self, rule: str):
        super().__init__(rule)
        self.rule = rule


@lru_cache
def common_passwords() -> frozenset[str]:
    text = files("sscc.identity").joinpath("common_passwords.txt").read_text(encoding="utf-8")
    return frozenset(line for line in text.splitlines() if line and not line.startswith("#"))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_hash(hashed: str | None, password: str) -> bool:
    try:
        ok: bool = _hasher.verify(hashed or _DUMMY_HASH, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        ok = False
    return ok and hashed is not None


def _account_parts(email: str) -> list[str]:
    local = email.split("@", 1)[0].lower()
    return [local, *(p for p in re.split(r"[._-]+", local) if len(p) >= ACCOUNT_PART_MIN)]


def _is_common(password: str) -> bool:
    lowered = password.lower()
    if len(set(lowered)) < MIN_DISTINCT:
        return True
    common = common_passwords()
    return lowered in common or _EDGE.sub("", lowered) in common


def password_rule(
    password: str, email: str, *, min_length: int, current_hash: str | None = None
) -> str | None:
    """The first broken rule (``too_short`` · ``too_long`` · ``contains_account`` · ``same_as_current`` ·
    ``common``) or ``None`` when the password is acceptable."""
    if len(password) < min_length:
        return "too_short"
    if len(password) > MAX_LENGTH:
        return "too_long"
    lowered = password.lower()
    if any(part and part in lowered for part in _account_parts(email)):
        return "contains_account"
    if current_hash and verify_hash(current_hash, password):
        return "same_as_current"
    if _is_common(password):
        return "common"
    return None


def check_password(password: str, email: str, *, min_length: int, current_hash: str | None = None) -> None:
    rule = password_rule(password, email, min_length=min_length, current_hash=current_hash)
    if rule:
        raise PasswordPolicyError(rule)


def generate_password(length: int = GENERATED_LENGTH) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(length))
