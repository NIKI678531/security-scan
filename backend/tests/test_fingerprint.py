"""Spec 0009 §1–3: one location fingerprint from Rule + Finding + Location; golden normalisation cases."""

from __future__ import annotations

from dataclasses import replace

import pytest

from sscc.domain import FindingType, IdentityQuality
from sscc.ingestion.fingerprint import (
    canonical_endpoint,
    canonical_path,
    canonical_rule_id,
    fingerprint_of,
    identify,
    review_run,
)
from sscc.ingestion.parsers.base import CanonicalObservation

SCOPE = "repo:1"


BASE = CanonicalObservation(
    source_record_key="f#1",
    finding_type=FindingType.SAST,
    scanner="semgrep",
    title="Possible formatted SQL query",
    raw_severity="error",
    severity_source="rule",
    normalized_severity="high",
    rule_id="python.formatted-sql-query",
    cwe="CWE-89",
    file_path="src/app/api.py",
    start_line=10,
    semantic_signature="matchBasedId/v1=abc123def4567890",
)


def obs(**kw: object) -> CanonicalObservation:
    return replace(BASE, **kw)


def test_material_is_exactly_v1_rule_finding_location() -> None:
    ident = identify(obs(), SCOPE)
    assert ident.quality == IdentityQuality.STRONG
    assert ident.material == ("CWE-89", "digest:matchBasedId/v1=abc123def4567890", "src/app/api.py")
    assert ident.fingerprint == fingerprint_of(
        "CWE-89", "digest:matchBasedId/v1=abc123def4567890", "src/app/api.py"
    )


def test_source_scanner_and_lines_do_not_change_identity() -> None:
    a = identify(obs(), SCOPE)
    b = identify(
        obs(scanner="other-sast", start_line=99, source_record_key="other#3", normalized_severity="low"),
        SCOPE,
    )
    assert a.fingerprint == b.fingerprint


def test_file_or_symbol_change_makes_a_new_finding() -> None:
    a = identify(obs(), SCOPE)
    assert identify(obs(file_path="src/app/other.py"), SCOPE).fingerprint != a.fingerprint
    assert identify(obs(symbol="Reports.render"), SCOPE).fingerprint != a.fingerprint


@pytest.mark.parametrize(
    ("raw", "canonical"),
    [
        ("cwe89", "CWE-89"),
        ("CWE-089", "CWE-89"),
        ("cve-2026-102266", "CVE-2026-102266"),
        ("GHSA-ABCD-1234-wxyz", "GHSA-abcd-1234-wxyz"),
    ],
)
def test_rule_ids_are_canonical(raw: str, canonical: str) -> None:
    assert canonical_rule_id(raw) == canonical


def test_requires_login_placeholder_is_not_an_identity() -> None:
    ident = identify(obs(semantic_signature="requires login"), SCOPE)
    assert ident.quality == IdentityQuality.AMBIGUOUS


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("https://app.example/datafabric", "https://app.example/datafabric/"),
        ("https://APP.example:443/users/123?token=a&page=1", "https://app.example/users/456?page=9&token=b"),
        (
            "https://app.example/datafabric/assets/index-DbILvVuC.js",
            "https://app.example/datafabric/assets/index-Zx81klmn.js",
        ),
        ("https://app.example//a//b", "https://app.example/a/b"),
    ],
)
def test_endpoint_equivalences(a: str, b: str) -> None:
    assert canonical_endpoint(a) == canonical_endpoint(b)


def test_endpoint_templates() -> None:
    assert (
        canonical_endpoint("https://app.example/users/123?token=a&page=1")[0]
        == "https://app.example/users/{id}?page=&token="
    )
    assert canonical_endpoint("https://app.example/")[0] == "https://app.example/"


def test_dast_method_and_parameter_are_part_of_location() -> None:
    base = {
        "finding_type": FindingType.DAST,
        "scanner": "zap",
        "cwe": "CWE-693",
        "title": "CSP Header Not Set",
        "endpoint": "https://a.example/x",
    }
    get = identify(obs(**base, http_method="GET"), "app:a|env:1")
    post = identify(obs(**base, http_method="POST"), "app:a|env:1")
    param = identify(obs(**base, http_method="GET", parameter="q"), "app:a|env:1")
    assert len({get.fingerprint, post.fingerprint, param.fingerprint}) == 3


def test_dependency_identity_ignores_versions() -> None:
    base = {
        "finding_type": FindingType.DEPENDENCY,
        "scanner": "trivy",
        "rule_id": "CVE-2024-28219",
        "package_name": "Pillow",
        "ecosystem": "pip",
        "manifest_path": "requirements.txt",
    }
    a = identify(obs(**base, package_version="10.2.0", fixed_version="10.3.0"), SCOPE)
    b = identify(obs(**base, package_version="10.2.1", fixed_version=None), SCOPE)
    other_manifest = identify(obs(**{**base, "manifest_path": "svc/requirements.txt"}), SCOPE)
    assert a.fingerprint == b.fingerprint
    assert a.material[1] == "pypi:pillow"
    assert other_manifest.fingerprint != a.fingerprint


def test_secret_uses_hmac_never_plaintext() -> None:
    ident = identify(
        obs(
            finding_type=FindingType.SECRET,
            rule_id="generic-api-key",
            secret_hmac="deadbeef" * 8,
            semantic_signature=None,
        ),
        SCOPE,
    )
    assert ident.material[1] == "hmac:" + "deadbeef" * 8
    missing = identify(
        obs(finding_type=FindingType.SECRET, rule_id="generic-api-key", secret_hmac=None), SCOPE
    )
    assert missing.quality == IdentityQuality.AMBIGUOUS


def test_snippet_fallback_is_reviewed() -> None:
    assert (
        identify(obs(semantic_signature="0123456789abcdef0123456789abcdef"), SCOPE).quality
        == IdentityQuality.FALLBACK_REVIEW
    )


def test_path_escaping_repository_is_ambiguous() -> None:
    assert canonical_path("../etc/passwd")[0] is None
    assert identify(obs(file_path="../secrets.py"), SCOPE).quality == IdentityQuality.AMBIGUOUS


def test_same_run_two_positions_with_same_identity_is_ambiguous() -> None:
    a, b = obs(start_line=10), obs(start_line=20, source_record_key="f#2")
    review = review_run([(a, identify(a, SCOPE)), (b, identify(b, SCOPE))])
    assert review.ambiguous


def test_duplicate_records_at_same_position_are_not_ambiguous() -> None:
    a, b = obs(), obs(source_record_key="g#1", scanner="other")
    assert not review_run([(a, identify(a, SCOPE)), (b, identify(b, SCOPE))]).ambiguous
