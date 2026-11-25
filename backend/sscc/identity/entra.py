"""Microsoft Entra ID access-token validation (v2.0 tokens)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import jwt
from jwt import PyJWKClient

from sscc.config import Settings

log = logging.getLogger(__name__)

# App roles that may be used instead of (or alongside) group claims; avoids the groups overage problem.
# Entra app roles → SSCC roles. The former IT Head / Security Admin app roles map to Admin (ADR 0031 D12).
APP_ROLES: dict[str, str] = {
    "SSCC.DashboardAdmin": "dashboard_admin",
    "SSCC.Admin": "admin",
    "SSCC.ITHead": "admin",
    "SSCC.SecurityAdmin": "admin",
}


class TokenError(Exception):
    pass


@dataclass(frozen=True)
class TokenIdentity:
    oid: str
    name: str
    email: str | None
    groups: frozenset[str]
    app_roles: frozenset[str]


@lru_cache(maxsize=4)
def _jwks_client(jwks_uri: str) -> PyJWKClient:
    return PyJWKClient(jwks_uri, cache_keys=True, lifespan=3600)


def validate_bearer_token(token: str, settings: Settings) -> TokenIdentity:
    tenant = settings.entra_tenant_id
    authority = settings.entra_authority_host.rstrip("/")
    issuer = f"{authority}/{tenant}/v2.0"
    jwks_uri = f"{authority}/{tenant}/discovery/v2.0/keys"
    try:
        signing_key = _jwks_client(jwks_uri).get_signing_key_from_jwt(token)
        claims: dict[str, Any] = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=settings.entra_api_audience,
            issuer=issuer,
            options={"require": ["exp", "iat", "aud", "iss", "oid", "tid"]},
            leeway=60,
        )
    except jwt.PyJWTError as exc:
        raise TokenError(f"invalid token: {exc.__class__.__name__}") from exc

    if claims.get("tid") != tenant:
        raise TokenError("token issued for another tenant")
    if "_claim_names" in claims and "groups" in claims.get("_claim_names", {}):
        # Group overage: configure the API app registration with groupMembershipClaims=ApplicationGroup
        # or use app roles. We fail closed on group-derived roles but keep app roles.
        log.warning("Entra groups overage claim received for oid=%s; group roles ignored", claims.get("oid"))

    return TokenIdentity(
        oid=str(claims["oid"]),
        name=str(claims.get("name") or claims.get("preferred_username") or claims["oid"]),
        email=claims.get("preferred_username") or claims.get("email"),
        groups=frozenset(str(g) for g in claims.get("groups", []) or []),
        app_roles=frozenset(str(r) for r in claims.get("roles", []) or []),
    )
