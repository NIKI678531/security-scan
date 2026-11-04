"""Phase 0 contract tests: datafabric2 artifact shapes (nested package, contract rules, Claude review)."""

from __future__ import annotations

import json
from typing import Any

from sscc import samples
from sscc.domain import DQStatus
from sscc.ingestion import archive
from sscc.ingestion.contract import evaluate, parse_rules
from sscc.ingestion.parsers import classify, select_parser
from sscc.ingestion.parsers.base import ParseContext
from sscc.ingestion.parsers.claude_review import split_location
from sscc.ingestion.quality import FileResult
from sscc.ingestion.quality import evaluate as dq_evaluate

LIMITS = archive.ArchiveLimits(max_members=50, max_total_bytes=50_000_000, max_ratio=500)


def test_nested_ci_package_expands_one_level() -> None:
    package = samples.ci_security_package(
        samples.semgrep_sarif(), samples.trivy_sarif(), samples.gitleaks_sarif([])
    )
    paths = sorted(m.path for m in archive.extract(package, LIMITS))
    assert paths == [
        "ci-security-reports.zip/ci-security-reports/gitleaks-results.sarif",
        "ci-security-reports.zip/ci-security-reports/manifest.txt",
        "ci-security-reports.zip/ci-security-reports/semgrep-results.sarif",
        "ci-security-reports.zip/ci-security-reports/static-security-summary.html",
        "ci-security-reports.zip/ci-security-reports/trivy-results.sarif",
    ]


def test_nesting_beyond_one_level_is_not_expanded() -> None:
    innermost = samples.zip_files({"deep.sarif": samples.semgrep_sarif()})
    middle = samples.zip_files({"middle.zip": innermost})
    outer = samples.zip_files({"outer.zip": middle})
    assert [m.path for m in archive.extract(outer, LIMITS)] == ["outer.zip/middle.zip"]


def test_member_limit_applies_across_nested_levels() -> None:
    inner = samples.zip_files({f"f{i}.json": "{}" for i in range(40)})
    outer = samples.zip_files({"a.zip": inner, "b.zip": inner})
    try:
        archive.extract(outer, LIMITS)
    except archive.ArchiveError as exc:
        assert "members" in str(exc)
    else:
        raise AssertionError("member limit not enforced across nested archives")


def _names(jobs: list[dict[str, Any]], artifacts: list[str], rules: list[Any]) -> Any:
    return evaluate(parse_rules(rules), artifacts, jobs)


def test_contract_cd_uat_run_requires_dast_but_not_review() -> None:
    result = _names(
        samples.CD_JOBS_UAT, ["ci-static-security-reports", "dynamic-security-report"], samples.CONTRACT_CD
    )
    assert not result.errors
    assert result.copies == {"ci-static-security-reports": "CI Security Build Pipeline"}
    assert result.required_count == 1


def test_contract_cd_prd_run_missing_review_is_an_error() -> None:
    result = _names(
        samples.CD_JOBS_PRD, ["ci-static-security-reports", "dynamic-security-report"], samples.CONTRACT_CD
    )
    assert [e["code"] for e in result.errors] == ["artifact.missing"]
    assert "penetration-test-report" in result.errors[0]["message"]


def test_contract_gated_daily_run_expects_nothing() -> None:
    result = _names(samples.DAILY_JOBS_SKIPPED, [], samples.CONTRACT_DAILY)
    assert result.nothing_expected and not result.errors


def test_contract_unknown_jobs_are_undetermined() -> None:
    result = _names(None, [], samples.CONTRACT_DAILY)  # type: ignore[arg-type]
    assert not result.nothing_expected
    assert result.warnings[0]["code"] == "contract.jobs_unknown"


def test_contract_flags_unregistered_artifacts() -> None:
    result = _names([], ["ci-security-reports-package", "new-scanner-output"], samples.CONTRACT_CI)
    assert [w["code"] for w in result.warnings] == ["artifact.unregistered"]


def test_empty_contract_never_means_nothing_expected() -> None:
    assert not evaluate([], [], []).nothing_expected


def test_derived_files_are_not_parsed_as_findings() -> None:
    assert classify("datafabric2-uat-dast-report-1.marker.json") == "auxiliary"
    assert classify("pentest-artifacts/post-uat-pentest-report.json") == "auxiliary"
    assert classify("claude-pentest-review.json") == "data"
    assert classify("claude-pentest-review.md") == "human"


def _parse(path: str, doc: Any, siblings: dict[str, Any] | None = None):  # type: ignore[no-untyped-def]
    parser = select_parser(path, doc)
    assert parser is not None
    return parser.parse(doc, ParseContext(path, b"k", siblings or {path: doc}))


def test_claude_review_parses_against_the_real_schema() -> None:
    out = _parse("claude-pentest-review.json", samples.claude_review())
    assert out.parser_name == "claude-pentest-review"
    assert (out.raw_count, out.parsed_count, out.status) == (3, 3, "parsed")
    ssrf = next(o for o in out.observations if o.title.startswith("Connector URL"))
    assert (ssrf.normalized_severity, ssrf.file_path, ssrf.start_line, ssrf.end_line) == (
        "critical",
        "src/datafabric/connectors/base.py",
        64,
        80,
    )
    assert ssrf.evidence["validation_status"] == "needs-manual-validation"
    assert ssrf.cwe is None or ssrf.cwe.startswith("CWE-")


def test_claude_counts_disagreeing_with_findings_fail_data_quality() -> None:
    out = _parse("claude-pentest-review.json", samples.claude_review(bad_counts=True))
    result = dq_evaluate(
        files=[FileResult(1, "penetration-test-report", "claude-pentest-review.json", "x", "data", out)],
        artifact_errors=[],
        environment_name="UAT",
        prior_counts={},
    )
    assert result.status == DQStatus.FAILED


def test_claude_location_parsing() -> None:
    assert split_location("backend/app/api/x.py:45-60") == ("backend/app/api/x.py", 45, 60)
    assert split_location("backend/app/main.py:12") == ("backend/app/main.py", 12, 12)
    assert split_location("Authentication service") == (None, None, None)


def test_semgrep_execution_notifications_are_a_coverage_warning() -> None:
    out = _parse("semgrep.sarif", samples.semgrep_sarif(samples.SEMGREP_RESULTS[:1], notifications=52))
    codes = [m["code"] for m in out.messages]
    assert "tool.execution_notifications" in codes
    assert "52 'Syntax error'" in next(
        m["message"] for m in out.messages if m["code"] == "tool.execution_notifications"
    )


def test_marker_cross_check_passes_when_counts_agree() -> None:
    files = samples.dynamic_security_report()
    docs = {k: v for k, v in files.items() if k.endswith(".json")}
    out = _parse("datafabric2-uat-dast-report-1.json", docs["datafabric2-uat-dast-report-1.json"], docs)
    assert not [m for m in out.messages if m["level"] == "error"]
    assert json.dumps(samples.zap_marker(docs["datafabric2-uat-dast-report-1.json"]))
