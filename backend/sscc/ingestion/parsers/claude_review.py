"""AI Review parser for Claude Code penetration reviews (``claude-pentest-review.json``).

Produced by datafabric2's ``.github/scripts/run_claude_pentest_review.py`` (Claude Code CLI with a JSON
schema): ``status``, ``counts`` and up to 25 ``findings`` with severity, confidence, category,
affected_components, evidence, impact, recommendation, validation_status and related scanner findings.

Rules:
* ``status`` other than ``completed`` (``skipped`` / ``error``) means the review did not run - a warning
  is raised so the run is never read as "zero AI findings";
* ``counts`` must equal the severities of ``findings`` (summary cross-check);
* finding ``id`` values (``CC-001``...) are renumbered every run, so identity uses the normalised title,
  category and affected component instead (see ``sscc.ingestion.fingerprint``).
"""

from __future__ import annotations

import collections
import re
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

SEVERITIES = ("critical", "high", "medium", "low", "info")
_LOCATION = re.compile(r"^(?P<path>[^\s:]+\.[A-Za-z0-9]{1,8})(?::(?P<start>\d+)(?:-(?P<end>\d+))?)?")


def split_location(component: str | None) -> tuple[str | None, int | None, int | None]:
    """``backend/app/api/x.py:45-60`` -> (path, 45, 60); plain component names have no path."""
    if not component:
        return None, None, None
    match = _LOCATION.match(component.strip().strip("`"))
    if not match or "/" not in match.group("path") and "." not in match.group("path"):
        return None, None, None
    start = int(match.group("start")) if match.group("start") else None
    end = int(match.group("end")) if match.group("end") else start
    return normalize_path(match.group("path")), start, end


class ClaudePentestReviewParser:
    name = "claude-pentest-review"
    version = "1.0.0"

    def detect(self, file_path: str, doc: Any) -> bool:
        return (
            isinstance(doc, dict)
            and isinstance(doc.get("findings"), list)
            and (doc.get("provider") == "Claude Code" or "claude_code_version" in doc)
        )

    def parse(self, doc: Any, ctx: ParseContext) -> ParseOutcome:
        outcome = ParseOutcome(
            self.name,
            self.version,
            "parsed",
            schema_id="claude-pentest-review-v1",
            tool_name="Claude Code",
            tool_version=str(doc.get("claude_code_version") or "") or None,
        )
        outcome.scanners_covered.add("ai-review")
        findings = doc["findings"]
        outcome.raw_count = len(findings)
        status = str(doc.get("status") or "unknown")
        if status != "completed":
            reason = collapse_ws(str(doc.get("summary") or ""))[:200]
            outcome.warn(
                "ai.not_completed",
                f"Claude Code review status is {status!r} ({reason}). "
                "AI review coverage is missing for this run - this is not 'zero AI findings'.",
            )

        for i, item in enumerate(findings):
            key = f"{ctx.file_path}#findings[{i}]"
            try:
                if not isinstance(item, dict):
                    raise ValueError("finding is not an object")
                outcome.observations.append(self._obs(key, item, doc, outcome))
            except (ValueError, TypeError, KeyError, AttributeError) as exc:
                outcome.error("ai.record", f"{key}: {exc}")

        counts = doc.get("counts")
        if isinstance(counts, dict):
            actual = collections.Counter(
                str(f.get("severity", "")).lower() for f in findings if isinstance(f, dict)
            )
            declared = {s: int(counts.get(s) or 0) for s in SEVERITIES}
            if any(declared[s] != actual.get(s, 0) for s in SEVERITIES):
                outcome.error(
                    "summary.mismatch",
                    f"{ctx.file_path}: counts {declared} do not match the {len(findings)} findings listed",
                )
        if outcome.parsed_count != outcome.raw_count:
            outcome.status = "partial"
            outcome.error(
                "count.mismatch",
                f"{ctx.file_path}: {outcome.raw_count} raw vs {outcome.parsed_count} parsed",
            )
        return outcome

    def _obs(
        self, key: str, item: dict[str, Any], doc: dict[str, Any], outcome: ParseOutcome
    ) -> CanonicalObservation:
        title = collapse_ws(str(item.get("title") or ""))
        if not title:
            raise ValueError("finding has no title")
        raw_sev = str(item.get("severity") or "").strip().lower()
        normalized = NAMED_SEVERITY.get(raw_sev) if raw_sev in SEVERITIES else None
        components = [str(c) for c in item.get("affected_components") or [] if c]
        file_path, start, end = None, None, None
        for component in components:
            file_path, start, end = split_location(component)
            if file_path:
                break
        category = collapse_ws(str(item.get("category") or "")) or None
        evidence: list[Any] = item["evidence"] if isinstance(item.get("evidence"), list) else []
        return CanonicalObservation(
            source_record_key=key,
            finding_type=FindingType.AI_REVIEW,
            scanner="ai-review",
            tool_version=outcome.tool_version,
            rule_id=str(item.get("id") or "") or None,
            cwe=first_cwe([category, title, *evidence]),
            category=(category or "")[:100] or None,
            title=title[:500],
            message=collapse_ws(str(item.get("impact") or "")) or None,
            description=collapse_ws(str(item.get("impact") or "")) or None,
            recommendation=collapse_ws(str(item.get("recommendation") or "")) or None,
            raw_severity=raw_sev or None,
            severity_source="claude.severity" if normalized else UNRESOLVED,
            normalized_severity=normalized,
            file_path=file_path,
            start_line=start,
            end_line=end,
            component=component_of(file_path) or (components[0][:500] if components else None),
            evidence=truncate(
                {
                    "confidence": item.get("confidence"),
                    "validation_status": item.get("validation_status"),
                    "affected_components": components,
                    "evidence": evidence,
                    "related_scanner_findings": item.get("related_scanner_findings") or [],
                    "advisory_only": bool(doc.get("advisory_only", True)),
                    "model": doc.get("model"),
                },
                2000,
            ),
            raw_snapshot=truncate({k: v for k, v in item.items() if k != "evidence"}),
        )
