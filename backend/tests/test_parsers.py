"""Parser contract tests (plan 6, 19.1) including the Semgrep '13 results, HTML shows 0' regression."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from sscc import samples
from sscc.domain import DQStatus, FindingType
from sscc.ingestion.parsers import classify, select_parser
from sscc.ingestion.parsers.base import UNRESOLVED, ParseContext, ParseOutcome
from sscc.ingestion.quality import FileResult, evaluate

FIXTURES = Path(__file__).parent / "fixtures"
KEY = b"test-key"


def load(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def parse(path: str, doc: Any, siblings: dict[str, Any] | None = None) -> ParseOutcome:
    parser = select_parser(path, doc)
    assert parser is not None, f"no parser for {path}"
    return parser.parse(doc, ParseContext(path, KEY, siblings or {path: doc}))


def dq_for(outcome: ParseOutcome, path: str = "f.sarif", env: str | None = "UAT") -> DQStatus:
    return evaluate(
        files=[FileResult(1, "a", path, "x", "data", outcome)],
        artifact_errors=[],
        environment_name=env,
        prior_counts={},
    ).status


# --------------------------------------------------------------------------- Semgrep regression


def test_semgrep_13_results_with_rule_default_severity_are_all_counted() -> None:
    doc = load("semgrep-13-results-rule-default-severity.sarif")
    assert all("level" not in r for r in doc["runs"][0]["results"]), "fixture must lack result.level"
    out = parse("semgrep.sarif", doc)
    assert out.raw_count == 13
    assert out.parsed_count == 13
    assert out.status == "parsed"
    assert {o.severity_source for o in out.observations} == {"rule.defaultConfiguration.level"}
    severities = [o.normalized_severity for o in out.observations]
    assert severities.count("high") == 8 and severities.count("medium") == 5
    assert dq_for(out) == DQStatus.PASSED


def test_semgrep_without_any_severity_is_data_quality_failed_never_zero() -> None:
    doc = samples.semgrep_sarif(strip_rule_defaults=True)
    out = parse("semgrep.sarif", doc)
    assert out.parsed_count == 13
    assert all(o.severity_source == UNRESOLVED and o.normalized_severity is None for o in out.observations)
    result = evaluate(
        files=[FileResult(1, "semgrep-sarif", "semgrep.sarif", "x", "data", out)],
        artifact_errors=[],
        environment_name=None,
        prior_counts={},
    )
    assert result.status == DQStatus.FAILED
    assert not result.importable
    assert "severity could not be resolved for 13 of 13" in result.messages[0]["message"]


def test_result_level_overrides_rule_default_and_security_severity_wins() -> None:
    doc = samples.semgrep_sarif(samples.SEMGREP_RESULTS[:2])
    doc["runs"][0]["results"][0]["level"] = "note"
    doc["runs"][0]["results"][1]["properties"] = {"security-severity": "9.1"}
    out = parse("semgrep.sarif", doc)
    assert (out.observations[0].normalized_severity, out.observations[0].severity_source) == (
        "low",
        "result.level",
    )
    assert out.observations[1].normalized_severity == "critical"
    assert out.observations[1].severity_source == "result.properties.security-severity"


def test_unsupported_sarif_version() -> None:
    out = parse("x.sarif", {"version": "2.0.0", "$schema": "sarif", "runs": []})
    assert out.status == "unsupported_schema"
    assert dq_for(out) == DQStatus.UNSUPPORTED_SCHEMA


def test_record_level_parse_error_is_partial_import() -> None:
    doc = samples.semgrep_sarif(samples.SEMGREP_RESULTS[:3])
    doc["runs"][0]["results"][1] = "garbage"
    out = parse("semgrep.sarif", doc)
    assert (out.raw_count, out.parsed_count, out.status) == (3, 2, "partial")
    assert dq_for(out) == DQStatus.PARTIAL_IMPORT


# --------------------------------------------------------------------------- other tools


def test_trivy_sarif_dependency_fields_and_authoritative_severity() -> None:
    out = parse("trivy.sarif", load("trivy-fs.sarif"))
    assert out.parsed_count == len(samples.TRIVY_VULNS)
    pillow = next(o for o in out.observations if o.rule_id == "CVE-2024-28219")
    assert pillow.finding_type == FindingType.DEPENDENCY
    assert (pillow.package_name, pillow.package_version, pillow.fixed_version) == (
        "pillow",
        "10.2.0",
        "10.3.0",
    )
    assert pillow.ecosystem == "pip" and pillow.manifest_path == "requirements.txt"
    assert (pillow.normalized_severity, pillow.severity_source) == ("critical", "tool:trivy")


def test_trivy_json_vulnerabilities_misconfigurations_and_secrets() -> None:
    out = parse("trivy.json", load("trivy.json"))
    assert (out.raw_count, out.parsed_count) == (3, 3)
    types = sorted(o.finding_type for o in out.observations)
    assert types == ["dependency", "sast", "secret"]
    secret = next(o for o in out.observations if o.finding_type == "secret")
    assert "FAKE-SSCC-PLACEHOLDER-0003" not in json.dumps(secret.__dict__, default=str)


@pytest.mark.parametrize("name", ["gitleaks.sarif", "gitleaks.json"])
def test_secrets_are_never_stored_in_plaintext(name: str) -> None:
    doc = load(name)
    out = parse(name, doc)
    assert out.parsed_count == len(doc if isinstance(doc, list) else doc["runs"][0]["results"])
    for obs in out.observations:
        serialized = json.dumps(obs.__dict__, default=str)
        assert "PLACEHOLDER-000" not in serialized, "plaintext secret leaked into the observation"
        assert obs.secret_hmac and len(obs.secret_hmac) == 64
        assert obs.normalized_severity == "high"
        assert obs.evidence["masked_secret"].startswith("FAKE") and "*" in obs.evidence["masked_secret"]


def test_secret_hmac_is_keyed() -> None:
    doc = load("gitleaks.sarif")
    a = select_parser("g.sarif", doc).parse(doc, ParseContext("g.sarif", b"k1", {}))  # type: ignore[union-attr]
    b = select_parser("g.sarif", doc).parse(doc, ParseContext("g.sarif", b"k2", {}))  # type: ignore[union-attr]
    assert a.observations[0].secret_hmac != b.observations[0].secret_hmac


def test_zap_one_observation_per_instance_with_normalised_endpoint() -> None:
    out = parse("zap.json", load("zap-traditional.json"))
    assert out.raw_count == out.parsed_count == 6
    csp = [o for o in out.observations if o.rule_id == "10038-1"]
    assert {o.endpoint for o in csp} == {
        "https://datafabric2-uat.example.internal/",
        "https://datafabric2-uat.example.internal/datasets",
        "https://datafabric2-uat.example.internal/datasets/{id}",
    }
    sqli = next(o for o in out.observations if o.rule_id == "40018")
    assert sqli.endpoint.endswith("/api/v1/datasets/{id}/rows?filter=&page=")
    assert sqli.normalized_severity == "high" and sqli.cwe == "CWE-89"
    assert "<p>" not in (sqli.description or "")


def test_zap_requires_environment_mapping() -> None:
    out = parse("zap.json", load("zap-traditional.json"))
    assert dq_for(out, "zap.json", env=None) == DQStatus.FAILED


def test_codex_security_findings_with_partial_coverage_warning() -> None:
    folder = FIXTURES / "codex-security"
    siblings = {f"codex-security/{p.name}": json.loads(p.read_text()) for p in folder.glob("*.json")}
    out = parse("codex-security/findings.json", siblings["codex-security/findings.json"], siblings)
    assert out.raw_count == out.parsed_count == 3
    assert {o.finding_type for o in out.observations} == {FindingType.AI_REVIEW}
    ssrf = next(o for o in out.observations if o.rule_id == "csf-002")
    assert (ssrf.normalized_severity, ssrf.cwe, ssrf.file_path) == (
        "critical",
        "CWE-918",
        "src/datafabric/connectors/base.py",
    )
    codes = {m["code"] for m in out.messages}
    assert {"ai.coverage_partial", "ai.not_sealed"} <= codes
    assert dq_for(out, "codex-security/findings.json") == DQStatus.PASSED_WITH_WARNINGS


def test_codex_finding_without_severity_fails_closed() -> None:
    bundle = {
        k: json.loads(v)
        for k, v in samples.codex_bundle(
            [{"id": "x", "title": "No severity", "rootControl": {"path": "a.py"}}]
        ).items()
        if k.endswith(".json")
    }
    out = parse("codex-security/findings.json", bundle["codex-security/findings.json"], bundle)
    assert out.observations[0].severity_source == UNRESOLVED
    assert dq_for(out, "codex-security/findings.json") == DQStatus.FAILED


def test_file_classification_html_is_never_a_data_source() -> None:
    assert classify("security-summary/report.html") == "human"
    assert classify("codex-security/report.md") == "human"
    assert classify("codex-security/scan-manifest.json") == "auxiliary"
    assert classify("semgrep.sarif") == "data"


def test_only_human_readable_reports_is_data_quality_failed() -> None:
    result = evaluate(
        files=[FileResult(1, "a", "report.html", "x", "human")],
        artifact_errors=[],
        environment_name=None,
        prior_counts={},
    )
    assert result.status == DQStatus.FAILED
    assert "not a data source" in result.messages[0]["message"]


def test_replay_with_same_parser_version_must_reproduce_counts() -> None:
    out = parse("semgrep.sarif", load("semgrep-13-results-rule-default-severity.sarif"))
    result = evaluate(
        files=[FileResult(7, "a", "semgrep.sarif", "x", "data", out)],
        artifact_errors=[],
        environment_name=None,
        prior_counts={(7, "semgrep.sarif", out.parser_version): (13, 12)},
    )
    assert result.status == DQStatus.FAILED
    assert result.messages[0]["code"] == "replay.count_changed"
