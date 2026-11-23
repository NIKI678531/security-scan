"""CSOP company accounts (ADR 0026 D2 / ADR 0029).

Accounts are ``first.last`` or ``first.last@csopasset.com`` (case-insensitive). Any other domain is refused
before a password is looked at. Passwords live in ``local_credentials`` (``sscc.identity.credentials``).
"""

from __future__ import annotations

import re

_LOCAL_PART = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


class AccountError(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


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
