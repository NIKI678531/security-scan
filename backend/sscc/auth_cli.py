"""Test-account helpers (Spec 0012 §调度 / CLI).

    sscc-auth hash-password          # prompts twice, prints an argon2id hash for SSCC_TEST_ACCOUNTS
    sscc-auth test-accounts check    # validates SSCC_TEST_ACCOUNTS (structure, domain, roles, hash type)

Passwords are never echoed or logged.
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys

from sscc.config import get_settings
from sscc.identity.accounts import hash_password, load_test_accounts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sscc-auth")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("hash-password")
    accounts = sub.add_parser("test-accounts")
    accounts.add_argument("action", choices=["check"])
    args = parser.parse_args(argv)
    if args.command == "hash-password":
        first = getpass.getpass("Password: ")
        if not first or first != getpass.getpass("Repeat: "):
            print("passwords are empty or do not match", file=sys.stderr)
            return 1
        print(hash_password(first))
        return 0
    try:
        found = load_test_accounts(get_settings())
    except (ValueError, KeyError) as exc:
        print(f"SSCC_TEST_ACCOUNTS invalid: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"accounts": [{"email": a.email, "roles": list(a.roles)} for a in found.values()]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
