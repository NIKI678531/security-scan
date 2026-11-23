"""ADR 0029 D8 / Spec 0013: password policy, generator and argon2id hashing (no database)."""

from __future__ import annotations

import pytest

from sscc.identity.passwords import (
    ALPHABET,
    GENERATED_LENGTH,
    generate_password,
    hash_password,
    password_rule,
    verify_hash,
)

EMAIL = "niki.li@csopasset.com"


@pytest.mark.parametrize(
    ("password", "rule"),
    [
        ("short-pass1", "too_short"),
        ("x" * 129, "too_long"),
        ("my-niki.li-secret", "contains_account"),
        ("NIKI-likes-tea-a-lot", "contains_account"),
        ("password", "too_short"),
        ("Password2026!", "common"),
        ("123sunshine456", "common"),
        ("aaaaaaaaaaaaaaaa", "common"),
        ("abababababababab", "common"),
    ],
)
def test_policy_rules(password: str, rule: str) -> None:
    assert password_rule(password, EMAIL, min_length=12) == rule


@pytest.mark.parametrize("password", ["correct horse battery", "Tea-at-3-in-Sha-Tin", "li-likes-long-walks"])
def test_policy_accepts_reasonable_passwords(password: str) -> None:
    # "li" is shorter than four characters, so it does not count as part of the account name
    assert password_rule(password, EMAIL, min_length=12) is None


def test_same_as_current_is_refused() -> None:
    current = hash_password("correct horse battery")
    assert (
        password_rule("correct horse battery", EMAIL, min_length=12, current_hash=current)
        == "same_as_current"
    )
    assert password_rule("another long phrase", EMAIL, min_length=12, current_hash=current) is None


def test_minimum_length_follows_configuration() -> None:
    assert password_rule("river-kite-01", EMAIL, min_length=14) == "too_short"
    assert password_rule("river-kite-01", EMAIL, min_length=12) is None


def test_generated_passwords_use_the_unambiguous_alphabet_and_pass_the_policy() -> None:
    seen = {generate_password() for _ in range(50)}
    assert len(seen) == 50
    for pw in seen:
        assert len(pw) == GENERATED_LENGTH and set(pw) <= set(ALPHABET)
        assert not set(pw) & set("0Oo1lI")
        assert password_rule(pw, EMAIL, min_length=12) is None


def test_hash_round_trip_and_missing_hash() -> None:
    hashed = hash_password("correct horse battery")
    assert hashed.startswith("$argon2id$")
    assert verify_hash(hashed, "correct horse battery") is True
    assert verify_hash(hashed, "wrong horse battery") is False
    assert verify_hash(None, "correct horse battery") is False
    assert verify_hash("not-a-hash", "correct horse battery") is False
