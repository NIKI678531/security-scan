"""Versioned finding fingerprints (plan 7.2 / 7.3).

A fingerprint identifies "the same problem" across scan runs. Inputs deliberately avoid line numbers so
code movement does not create new findings. ``FINGERPRINT_VERSION`` is stored with every finding and
observation; a new algorithm gets a new version and never rewrites historical Finding IDs.
Plain-text secrets never enter a fingerprint - only the keyed HMAC computed by the parser.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass

from sscc.domain import FindingType
from sscc.ingestion.parsers.base import CanonicalObservation

FINGERPRINT_VERSION = "v1"


@dataclass(frozen=True)
class FingerprintScope:
    application_id: str
    github_repo_id: int
    environment: str | None


def _norm(value: str | None) -> str:
    return (value or "").strip().lower()


def semantic_title(title: str) -> str:
    words = re.sub(r"[^a-z0-9]+", " ", title.lower()).split()
    return " ".join(w for w in words if not w.isdigit())


def components(obs: CanonicalObservation, scope: FingerprintScope) -> list[str]:
    repo = str(scope.github_repo_id)
    t = obs.finding_type
    if t == FindingType.SAST:
        return [
            t,
            repo,
            _norm(obs.rule_id or obs.cwe),
            _norm(obs.file_path),
            _norm(obs.symbol),
            obs.semantic_signature or "",
        ]
    if t == FindingType.SECRET:
        return [
            t,
            repo,
            _norm(obs.rule_id),
            _norm(obs.file_path),
            obs.secret_hmac or obs.semantic_signature or "",
        ]
    if t == FindingType.DEPENDENCY:
        return [
            t,
            repo,
            _norm(obs.ecosystem),
            _norm(obs.package_name),
            _norm(obs.rule_id),
            _norm(obs.manifest_path),
        ]
    if t == FindingType.DAST:
        return [
            t,
            scope.application_id,
            _norm(scope.environment),
            _norm(obs.endpoint),
            _norm(obs.http_method),
            _norm(obs.parameter),
            _norm(obs.cwe or obs.rule_id),
        ]
    if t == FindingType.AI_REVIEW:
        signature = obs.semantic_signature or semantic_title(obs.title)
        return [
            t,
            repo,
            _norm(obs.cwe or obs.category),
            _norm(obs.component),
            _norm(obs.file_path),
            signature,
        ]
    raise ValueError(f"unknown finding type {t!r}")


def compute(obs: CanonicalObservation, scope: FingerprintScope) -> str:
    material = json.dumps([FINGERPRINT_VERSION, *components(obs, scope)], separators=(",", ":"))
    return hashlib.sha256(material.encode()).hexdigest()
