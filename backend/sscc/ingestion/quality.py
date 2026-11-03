"""Mandatory data-quality gate (plan 6.2 / 6.3).

A run is imported into official statistics only when every check passes (warnings allowed). Any other
outcome quarantines the whole run: parse records are kept for diagnosis, no Observation or Finding is
written, and the UI shows the failure state - never "0 findings".
"""

from __future__ import annotations

import fnmatch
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
    category: str  # data | auxiliary | human
    outcome: ParseOutcome | None = None
    decode_error: str | None = None


@dataclass
class DQResult:
    status: DQStatus
    messages: list[dict[str, Any]] = field(default_factory=list)

    @property
    def importable(self) -> bool:
        return self.status in (DQStatus.PASSED, DQStatus.PASSED_WITH_WARNINGS)


_PRECEDENCE = [
    DQStatus.MISSING_ARTIFACT,
    DQStatus.UNSUPPORTED_SCHEMA,
    DQStatus.PARTIAL_IMPORT,
    DQStatus.FAILED,
]


def _msg(code: str, level: str, message: str, file: str | None = None) -> dict[str, Any]:
    return {"code": code, "level": level, "message": message, "file": file}


def check_expected_artifacts(expected: list[str], present: list[str]) -> list[dict[str, Any]]:
    messages = []
    for pattern in expected:
        if not any(fnmatch.fnmatch(name, pattern) for name in present):
            messages.append(
                _msg("artifact.missing", "error", f"expected artifact matching {pattern!r} not found")
            )
    return messages


def evaluate(
    *,
    files: list[FileResult],
    artifact_errors: list[dict[str, Any]],
    environment_name: str | None,
    prior_counts: dict[tuple[int, str, str], tuple[int | None, int | None]],
) -> DQResult:
    buckets: dict[DQStatus, list[dict[str, Any]]] = {s: [] for s in _PRECEDENCE}
    warnings: list[dict[str, Any]] = []

    for err in artifact_errors:
        bucket = DQStatus.MISSING_ARTIFACT if err["code"].startswith("artifact.") else DQStatus.FAILED
        buckets[bucket].append(err)

    data_files = [f for f in files if f.category == "data"]
    if not data_files and not buckets[DQStatus.MISSING_ARTIFACT] and not buckets[DQStatus.FAILED]:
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
        if out.status in ("partial", "failed") or any(m["level"] == "error" for m in out.messages):
            buckets[DQStatus.PARTIAL_IMPORT].extend(
                {**m, "file": label} for m in out.messages if m["level"] == "error"
            )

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
