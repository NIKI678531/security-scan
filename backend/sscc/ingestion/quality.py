"""Mandatory data-quality gate (plan 6.2 / 6.3).

A run is imported into official statistics only when every check passes (warnings allowed). Any other
outcome quarantines the whole run: parse records are kept for diagnosis, no Observation or Finding is
written, and the UI shows the failure state - never "0 findings".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sscc.domain import DQStatus, FindingType
from sscc.ingestion.parsers.base import UNRESOLVED, ParseOutcome


@dataclass
class FileResult:
    artifact_key: int  # Artifact.id
    artifact_name: str
    file_path: str  # path inside the artifact
    sha256: str
    category: str  # data | auxiliary | human | copy
    outcome: ParseOutcome | None = None
    decode_error: str | None = None
    copy_of: str | None = None


@dataclass
class DQResult:
    status: DQStatus
    messages: list[dict[str, Any]] = field(default_factory=list)

    @property
    def importable(self) -> bool:
        return self.status in (DQStatus.PASSED, DQStatus.PASSED_WITH_WARNINGS)


FAILED_CODES = {"summary.mismatch", "tool.execution_failed"}

_PRECEDENCE = [
    DQStatus.MISSING_ARTIFACT,
    DQStatus.UNSUPPORTED_SCHEMA,
    DQStatus.PARTIAL_IMPORT,
    DQStatus.FAILED,
]


def _msg(code: str, level: str, message: str, file: str | None = None) -> dict[str, Any]:
    return {"code": code, "level": level, "message": message, "file": file}


def evaluate(
    *,
    files: list[FileResult],
    artifact_errors: list[dict[str, Any]],
    environment_name: str | None,
    prior_counts: dict[tuple[int, str, str], tuple[int | None, int | None]],
    contract_warnings: list[dict[str, Any]] | None = None,
    nothing_expected: bool = False,
) -> DQResult:
    """``nothing_expected``: the artifact contract requires nothing for this run (e.g. the producing jobs
    were skipped by a workflow gate). Without data files such a run is Not Applicable, not a failure."""
    buckets: dict[DQStatus, list[dict[str, Any]]] = {s: [] for s in _PRECEDENCE}
    warnings: list[dict[str, Any]] = list(contract_warnings or [])

    for err in artifact_errors:
        bucket = DQStatus.MISSING_ARTIFACT if err["code"].startswith("artifact.") else DQStatus.FAILED
        buckets[bucket].append(err)

    data_files = [f for f in files if f.category == "data"]
    no_errors = not buckets[DQStatus.MISSING_ARTIFACT] and not buckets[DQStatus.FAILED]
    if not data_files and no_errors and nothing_expected:
        return DQResult(
            DQStatus.NOT_APPLICABLE,
            [
                _msg(
                    "results.not_expected",
                    "info",
                    "no scan output was expected: the producing jobs did not run (workflow condition)",
                )
            ]
            + warnings,
        )
    if not data_files and no_errors:
        buckets[DQStatus.FAILED].append(
            _msg(
                "results.none",
                "error",
                "no machine-readable results (SARIF/JSON) found; HTML/Markdown reports are not a data source",
            )
        )

    for f in data_files:
        label = f"{f.artifact_name}/{f.file_path}"
        if f.decode_error:
            buckets[DQStatus.FAILED].append(
                _msg("file.corrupt", "error", f"{label}: {f.decode_error}", label)
            )
            continue
        out = f.outcome
        if out is None:
            buckets[DQStatus.UNSUPPORTED_SCHEMA].append(
                _msg("schema.unknown", "error", f"{label}: no parser recognises this file", label)
            )
            continue
        for m in out.messages:
            entry = {**m, "file": label}
            if m["level"] == "warning":
                warnings.append(entry)
        if out.status == "unsupported_schema":
            buckets[DQStatus.UNSUPPORTED_SCHEMA].extend(
                {**m, "file": label} for m in out.messages if m["level"] == "error"
            )
            continue
        errors = [{**m, "file": label} for m in out.messages if m["level"] == "error"]
        # Summary/recount disagreements and failed scanner executions are Data Quality Failed;
        # record-level parse errors are a Partial Import.
        failed = [m for m in errors if m["code"] in FAILED_CODES]
        buckets[DQStatus.FAILED].extend(failed)
        partial = [m for m in errors if m["code"] not in FAILED_CODES]
        if partial or (out.status in ("partial", "failed") and not failed):
            buckets[DQStatus.PARTIAL_IMPORT].extend(partial)

        unresolved = [
            o for o in out.observations if o.severity_source == UNRESOLVED or not o.normalized_severity
        ]
        if unresolved:
            buckets[DQStatus.FAILED].append(
                _msg(
                    "severity.unresolved",
                    "error",
                    f"{label}: severity could not be resolved for {len(unresolved)} of {out.parsed_count} "
                    "records (checked result, rule defaults and tool-specific fields)",
                    label,
                )
            )
        missing_loc = [o for o in out.observations if not _has_location(o.finding_type, o)]
        if missing_loc:
            buckets[DQStatus.FAILED].append(
                _msg(
                    "location.unresolved",
                    "error",
                    f"{label}: {len(missing_loc)} records have no resolvable file/package/endpoint",
                    label,
                )
            )
        if environment_name is None and any(o.finding_type == FindingType.DAST for o in out.observations):
            buckets[DQStatus.FAILED].append(
                _msg(
                    "mapping.environment",
                    "error",
                    f"{label}: DAST results but the workflow has no Environment mapping",
                    label,
                )
            )
        prior = prior_counts.get((f.artifact_key, f.file_path, out.parser_version))
        if prior and prior != (out.raw_count, out.parsed_count):
            buckets[DQStatus.FAILED].append(
                _msg(
                    "replay.count_changed",
                    "error",
                    f"{label}: replay with the same parser version produced "
                    f"{out.raw_count}/{out.parsed_count} "
                    f"records, previously {prior[0]}/{prior[1]}",
                    label,
                )
            )

    for status in _PRECEDENCE:
        if buckets[status]:
            all_errors = [m for s in _PRECEDENCE for m in buckets[s]]
            return DQResult(status, all_errors + warnings)
    if warnings:
        return DQResult(DQStatus.PASSED_WITH_WARNINGS, warnings)
    return DQResult(DQStatus.PASSED, [])


def _has_location(finding_type: str, obs: Any) -> bool:
    if finding_type == FindingType.DEPENDENCY:
        return bool(obs.package_name)
    if finding_type == FindingType.DAST:
        return bool(obs.endpoint)
    if finding_type == FindingType.AI_REVIEW:
        return bool(obs.file_path or obs.component)
    return bool(obs.file_path)
