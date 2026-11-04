"""AI Review parser for Codex Security canonical scan artifacts.

The ``security-scan`` skill (see ``security-scan/SKILL.md``) seals three canonical JSON files per scan:
``scan-manifest.json``, ``findings.json`` and ``coverage.json``; ``report.md`` / ``threatmodel.md`` are
generated for humans and are *never* parsed (plan 2: human-readable reports are not a data source).

The exact field names must be confirmed against real artifacts in Phase 0, so this adapter accepts the
documented semantic fields under their common spellings and fails closed (Unsupported Schema /
unresolved severity) rather than guessing.
"""

from __future__ import annotations

import posixpath
from typing import Any

from sscc.domain import FindingType
from sscc.ingestion.parsers.base import (
    NAMED_SEVERITY,
    UNRESOLVED,
    CanonicalObservation,
    ParseContext,
    ParseOutcome,
    collapse_ws,
    component_of,
    first_cwe,
    normalize_path,
    truncate,
)

AUXILIARY_FILES = {"scan-manifest.json", "coverage.json"}


def _get(obj: dict[str, Any], *names: str) -> Any:
    for name in names:
        if name in obj and obj[name] not in (None, ""):
            return obj[name]
    return None


def _text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return (
            _text(_get(value, "summary", "text", "description", "narrative"))
            or collapse_ws(str(value))[:4000]
        )
    if isinstance(value, list):
        return "\n".join(t for t in (_text(v) for v in value) if t)
    return str(value)


def _primary_location(item: dict[str, Any]) -> dict[str, Any]:
    root = _get(item, "rootControl", "root_control")
    if isinstance(root, dict):
        return root
    locations = _get(item, "locations", "affectedLocations", "sourceEvidence", "evidence")
    if isinstance(locations, list):
        dicts = [loc for loc in locations if isinstance(loc, dict)]
        for loc in dicts:
            if str(loc.get("role", "")).lower() in ("root_control", "rootcontrol", "primary"):
                return loc
        if dicts:
            return dicts[0]
    location = _get(item, "location")
    return location if isinstance(location, dict) else {}


def _sibling(ctx: ParseContext, name: str) -> Any:
    directory = posixpath.dirname(ctx.file_path)
    return ctx.siblings.get(posixpath.join(directory, name) if directory else name)


class CodexSecurityParser:
    name = "codex-security"
    version = "1.0.0"

    def detect(self, file_path: str, doc: Any) -> bool:
        base = posixpath.basename(file_path).lower()
        findings = doc.get("findings") if isinstance(doc, dict) else doc if base == "findings.json" else None
        if not isinstance(findings, list):
            return False
        if base == "findings.json":
            return True
        return bool(findings) and all(
            isinstance(f, dict) and ("title" in f or "name" in f) for f in findings[:5]
        )

    def parse(self, doc: Any, ctx: ParseContext) -> ParseOutcome:
        findings = doc.get("findings") if isinstance(doc, dict) else doc
        schema = (doc.get("schemaVersion") or doc.get("schema_version")) if isinstance(doc, dict) else None
        manifest = _sibling(ctx, "scan-manifest.json")
        coverage = _sibling(ctx, "coverage.json")
        outcome = ParseOutcome(
            self.name,
            self.version,
            "parsed",
            schema_id=f"codex-security-findings{'-v' + str(schema) if schema else ''}",
            tool_name="Codex Security",
        )
        outcome.scanners_covered.add("ai-review")
        if not isinstance(findings, list):
            outcome.status = "unsupported_schema"
            outcome.error("ai.schema", "findings.json does not contain a findings array")
            return outcome
        self._check_companions(outcome, manifest, coverage)
        outcome.raw_count = len(findings)
        for i, item in enumerate(findings):
            key = f"{ctx.file_path}#findings[{i}]"
            try:
                if not isinstance(item, dict):
                    raise ValueError("finding is not an object")
                outcome.observations.append(self._obs(key, item, outcome))
            except (ValueError, TypeError, KeyError, AttributeError) as exc:
                outcome.error("ai.record", f"{key}: {exc}")
        if outcome.parsed_count != outcome.raw_count:
            outcome.status = "partial"
            outcome.error(
                "count.mismatch", f"{ctx.file_path}: {outcome.raw_count} raw vs {outcome.parsed_count} parsed"
            )
        return outcome

    def _check_companions(self, outcome: ParseOutcome, manifest: Any, coverage: Any) -> None:
        if not isinstance(manifest, dict):
            outcome.warn("ai.manifest_missing", "scan-manifest.json not found next to findings.json")
        else:
            nested = manifest.get("scan")
            scan: dict[str, Any] = nested if isinstance(nested, dict) else manifest
            outcome.tool_version = str(_get(scan, "toolVersion", "version", "pluginVersion") or "") or None
            if not _get(scan, "sealedAt", "sealed_at", "completedAt"):
                outcome.warn(
                    "ai.not_sealed", "Codex Security scan manifest is not sealed (scan may be incomplete)"
                )
        if not isinstance(coverage, dict):
            outcome.warn(
                "ai.coverage_missing", "coverage.json not found; AI review coverage cannot be confirmed"
            )
            return
        deferred = coverage.get("deferred") or []
        resolved = {d.get("id") for d in coverage.get("resolvedDeferred") or [] if isinstance(d, dict)}
        open_items = [d for d in deferred if not (isinstance(d, dict) and d.get("id") in resolved)]
        if open_items or coverage.get("complete") is False:
            outcome.warn(
                "ai.coverage_partial",
                f"AI review coverage is partial: {len(open_items)} deferred item(s) - absence of findings "
                "in uncovered areas is not evidence of absence",
            )

    def _obs(self, key: str, item: dict[str, Any], outcome: ParseOutcome) -> CanonicalObservation:
        title = collapse_ws(_text(_get(item, "title", "name")))
        if not title:
            raise ValueError("finding has no title")
        raw_sev = _get(item, "severity", "calibratedSeverity", "calibrated_severity", "priority")
        normalized = NAMED_SEVERITY.get(str(raw_sev).strip().lower()) if raw_sev is not None else None
        loc = _primary_location(item)
        file_path = normalize_path(_get(loc, "path", "file", "uri", "filePath"))
        start = _get(loc, "startLine", "start_line", "start", "line")
        end = _get(loc, "endLine", "end_line", "end") or start
        category = _text(_get(item, "category", "vulnerabilityClass", "vulnerability_class", "type"))
        cwe = first_cwe(_get(item, "cwe", "cwes", "cweIds"))
        provided_fp = _get(item, "fingerprint", "identity", "stableId")
        confidence = _get(item, "confidence")
        return CanonicalObservation(
            source_record_key=key,
            finding_type=FindingType.AI_REVIEW,
            scanner="ai-review",
            tool_version=outcome.tool_version,
            rule_id=str(_get(item, "id", "findingId", "finding_id") or "") or None,
            cwe=cwe,
            category=(category or "")[:100] or None,
            title=title[:500],
            message=_text(_get(item, "summary", "explanation")),
            description=_text(_get(item, "description", "details", "rootCause", "root_cause")),
            recommendation=_text(_get(item, "recommendation", "remediation", "fix")),
            raw_severity=str(raw_sev) if raw_sev is not None else None,
            severity_source="codex.severity" if normalized else UNRESOLVED,
            normalized_severity=normalized,
            file_path=file_path,
            start_line=int(start) if isinstance(start, int | str) and str(start).isdigit() else None,
            end_line=int(end) if isinstance(end, int | str) and str(end).isdigit() else None,
            component=_text(_get(item, "component", "affectedComponent")) or component_of(file_path),
            semantic_signature=str(provided_fp) if provided_fp else None,
            evidence=truncate(
                {
                    "confidence": confidence,
                    "root_cause": _text(_get(item, "rootCause", "root_cause")),
                    "attack_path": _text(_get(item, "attackPath", "attack_path")),
                    "validation": _text(_get(item, "validation")),
                },
                4000,
            ),
            raw_snapshot=truncate({k: v for k, v in item.items() if k not in ("sourceEvidence", "evidence")}),
        )
