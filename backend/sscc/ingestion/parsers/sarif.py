"""SARIF 2.1.0 parser with tool adapters (Semgrep, Trivy, Gitleaks, generic).

Severity resolution order (plan 6.2 - the Semgrep "13 results / HTML shows 0" defect):

1. tool-specific severity when the adapter declares it authoritative (Trivy severity tags);
2. ``result.properties["security-severity"]`` (CVSS-like score);
3. ``rule.properties["security-severity"]``;
4. ``result.level``;
5. ``rule.defaultConfiguration.level`` - Semgrep puts severity only here;
6. tool fallback default (Gitleaks: every leaked secret is High);
7. otherwise **unresolved** -> the run is Data Quality Failed. SARIF's implicit "warning" default is
   deliberately NOT applied: an unknown severity must never be presented as a known one.
"""

from __future__ import annotations

import collections
import re
from dataclasses import dataclass
from typing import Any

from sscc.domain import FindingType, Severity
from sscc.ingestion.parsers.base import (
    LEVEL_TO_SEVERITY,
    NAMED_SEVERITY,
    UNRESOLVED,
    CanonicalObservation,
    ParseContext,
    ParseOutcome,
    collapse_ws,
    component_of,
    cvss_to_severity,
    dependency_title,
    first_cwe,
    first_sentence,
    mask_secret,
    normalize_path,
    secret_hmac,
    text_hash,
    truncate,
)

# Line-based partial fingerprints change whenever code moves; never use them for identity.
_UNSTABLE_PARTIAL_FINGERPRINTS = {"primaryLocationLineHash", "primaryLocationStartColumnFingerprint"}
# Real fingerprints are digests. Semgrep OSS without a login emits the constant "requires login" for every
# result (seen in datafabric2), which would merge unrelated findings - such values are ignored.
_DIGEST = re.compile(r"^[0-9a-fA-F]{16,}(?:_\d+)?$")


def usable_fingerprint(value: object) -> bool:
    return isinstance(value, str) and bool(_DIGEST.match(value.strip()))


@dataclass(frozen=True)
class SeverityResolution:
    raw: str | None
    source: str
    normalized: str | None


class ToolAdapter:
    scanner = "sarif"
    authoritative_tool_severity = False

    def finding_type(self, rule: dict[str, Any], result: dict[str, Any]) -> str:
        return FindingType.SAST

    def tool_severity(self, rule: dict[str, Any], result: dict[str, Any]) -> tuple[str, str] | None:
        return None

    def fallback_severity(self, rule: dict[str, Any], result: dict[str, Any]) -> tuple[str, str] | None:
        return None


class SemgrepAdapter(ToolAdapter):
    scanner = "semgrep"


class TrivyAdapter(ToolAdapter):
    scanner = "trivy"
    authoritative_tool_severity = True

    def finding_type(self, rule: dict[str, Any], result: dict[str, Any]) -> str:
        tags = {str(t).lower() for t in _props(rule).get("tags", [])}
        if "vulnerability" in tags:
            return FindingType.DEPENDENCY
        if "secret" in tags:
            return FindingType.SECRET
        return FindingType.SAST  # misconfiguration / IaC

    def tool_severity(self, rule: dict[str, Any], result: dict[str, Any]) -> tuple[str, str] | None:
        for tag in _props(rule).get("tags", []):
            named = NAMED_SEVERITY.get(str(tag).lower())
            if named and str(tag).isupper():
                return str(tag), named
        match = re.search(r"Severity:\s*([A-Z]+)", _message(result))
        if match and match.group(1).lower() in NAMED_SEVERITY:
            return match.group(1), NAMED_SEVERITY[match.group(1).lower()]
        return None


class GitleaksAdapter(ToolAdapter):
    scanner = "gitleaks"

    def finding_type(self, rule: dict[str, Any], result: dict[str, Any]) -> str:
        return FindingType.SECRET

    def fallback_severity(self, rule: dict[str, Any], result: dict[str, Any]) -> tuple[str, str] | None:
        return "secret-detected", Severity.HIGH


class GenericAdapter(ToolAdapter):
    def __init__(self, tool_name: str):
        self.scanner = re.sub(r"[^a-z0-9_.-]+", "-", tool_name.lower()).strip("-")[:50] or "sarif"


def adapter_for(tool_name: str) -> ToolAdapter:
    name = tool_name.lower()
    if "semgrep" in name:
        return SemgrepAdapter()
    if "trivy" in name:
        return TrivyAdapter()
    if "gitleaks" in name:
        return GitleaksAdapter()
    return GenericAdapter(tool_name)


def _props(obj: dict[str, Any] | None) -> dict[str, Any]:
    props = (obj or {}).get("properties")
    return props if isinstance(props, dict) else {}


def _message(result: dict[str, Any]) -> str:
    msg = result.get("message") or {}
    if isinstance(msg, dict):
        return str(msg.get("text") or msg.get("markdown") or "")
    return str(msg)


def _security_severity(obj: dict[str, Any]) -> tuple[str, str] | None:
    raw = _props(obj).get("security-severity")
    if raw is None:
        return None
    try:
        return str(raw), cvss_to_severity(float(raw))
    except (TypeError, ValueError):
        return None


def resolve_severity(
    adapter: ToolAdapter, rule: dict[str, Any], result: dict[str, Any]
) -> SeverityResolution:
    if adapter.authoritative_tool_severity and (tool := adapter.tool_severity(rule, result)):
        return SeverityResolution(tool[0], f"tool:{adapter.scanner}", tool[1])
    if sec := _security_severity(result):
        return SeverityResolution(sec[0], "result.properties.security-severity", sec[1])
    if sec := _security_severity(rule):
        return SeverityResolution(sec[0], "rule.properties.security-severity", sec[1])
    level = result.get("level")
    if isinstance(level, str) and level in LEVEL_TO_SEVERITY:
        return SeverityResolution(level, "result.level", LEVEL_TO_SEVERITY[level])
    default_level = (rule.get("defaultConfiguration") or {}).get("level")
    if isinstance(default_level, str) and default_level in LEVEL_TO_SEVERITY:
        return SeverityResolution(
            default_level, "rule.defaultConfiguration.level", LEVEL_TO_SEVERITY[default_level]
        )
    if fallback := adapter.fallback_severity(rule, result):
        return SeverityResolution(fallback[0], f"tool_default:{adapter.scanner}", fallback[1])
    return SeverityResolution(None, UNRESOLVED, None)


def _rule_index(run: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    tool = run.get("tool") or {}
    driver_rules = list((tool.get("driver") or {}).get("rules") or [])
    by_id: dict[str, dict[str, Any]] = {}
    for rule in driver_rules:
        if isinstance(rule, dict) and rule.get("id"):
            by_id[str(rule["id"])] = rule
    for ext in tool.get("extensions") or []:
        for rule in (ext or {}).get("rules") or []:
            if isinstance(rule, dict) and rule.get("id"):
                by_id.setdefault(str(rule["id"]), rule)
    return driver_rules, by_id


def _lookup_rule(
    result: dict[str, Any], driver_rules: list[dict[str, Any]], by_id: dict[str, dict[str, Any]]
) -> tuple[str | None, dict[str, Any]]:
    raw_ref = result.get("rule")
    rule_ref: dict[str, Any] = raw_ref if isinstance(raw_ref, dict) else {}
    index = result.get("ruleIndex", rule_ref.get("index"))
    if isinstance(index, int) and 0 <= index < len(driver_rules):
        rule = driver_rules[index]
        return str(result.get("ruleId") or rule.get("id") or ""), rule
    rule_id = result.get("ruleId") or rule_ref.get("id")
    if rule_id:
        return str(rule_id), by_id.get(str(rule_id), {})
    return None, {}


_TRIVY_FIELD = re.compile(r"^(Package|Installed Version|Fixed Version|Vulnerability):\s*(.+)$", re.MULTILINE)

_ECOSYSTEMS = {
    "requirements.txt": "pip",
    "poetry.lock": "pip",
    "pipfile.lock": "pip",
    "uv.lock": "pip",
    "package-lock.json": "npm",
    "yarn.lock": "npm",
    "pnpm-lock.yaml": "npm",
    "package.json": "npm",
    "go.sum": "gomod",
    "go.mod": "gomod",
    "pom.xml": "maven",
    "build.gradle": "gradle",
    "gradle.lockfile": "gradle",
    "cargo.lock": "cargo",
    "gemfile.lock": "bundler",
    "composer.lock": "composer",
    "packages.lock.json": "nuget",
}


def ecosystem_for(manifest: str | None) -> str | None:
    if not manifest:
        return None
    base = manifest.rsplit("/", 1)[-1].lower()
    if base in _ECOSYSTEMS:
        return _ECOSYSTEMS[base]
    if base.endswith((".csproj", ".sln")):
        return "nuget"
    return "container" if ":" in manifest or base.endswith(".tar") else None


class SarifParser:
    name = "sarif"
    version = "1.2.0"

    def detect(self, file_path: str, doc: Any) -> bool:
        if not isinstance(doc, dict) or not isinstance(doc.get("runs"), list):
            return False
        return str(doc.get("version")) == "2.1.0" or "sarif" in str(doc.get("$schema", "")).lower()

    def parse(self, doc: Any, ctx: ParseContext) -> ParseOutcome:
        outcome = ParseOutcome(self.name, self.version, status="parsed", schema_id="sarif-2.1.0")
        if str(doc.get("version")) != "2.1.0":
            outcome.status = "unsupported_schema"
            outcome.error("sarif.version", f"SARIF version {doc.get('version')!r} is not supported")
            return outcome

        runs = [r for r in doc["runs"] if isinstance(r, dict)]
        # Independent raw count straight from the document - compared with the parsed count below.
        outcome.raw_count = sum(len(r.get("results") or []) for r in runs)
        tools: list[str] = []
        for run_idx, run in enumerate(runs):
            driver = ((run.get("tool") or {}).get("driver")) or {}
            tool_name = str(driver.get("name") or "unknown")
            tool_version = driver.get("semanticVersion") or driver.get("version")
            tools.append(f"{tool_name} {tool_version or ''}".strip())
            adapter = adapter_for(tool_name)
            outcome.scanners_covered.add(adapter.scanner)
            outcome.tool_name = outcome.tool_name or tool_name
            outcome.tool_version = outcome.tool_version or (str(tool_version) if tool_version else None)
            driver_rules, by_id = _rule_index(run)
            self._check_invocations(run, tool_name, outcome)
            for res_idx, result in enumerate(run.get("results") or []):
                key = f"{ctx.file_path}#runs[{run_idx}].results[{res_idx}]"
                try:
                    if not isinstance(result, dict):
                        raise ValueError("result is not an object")
                    outcome.observations.append(
                        self._observation(key, result, adapter, driver_rules, by_id, tool_version, ctx)
                    )
                except (ValueError, TypeError, KeyError, AttributeError) as exc:
                    outcome.error("sarif.result", f"{key}: {exc}")

        if len(tools) > 1:
            outcome.tool_name = ", ".join(sorted(set(tools)))
        suppressed = sum(1 for o in outcome.observations if o.evidence.get("suppressed_in_source"))
        if suppressed:
            outcome.warn(
                "results.suppressed_in_source",
                f"{suppressed} of {outcome.raw_count} results are suppressed in source (e.g. nosemgrep). "
                "SSCC tracks them as findings; closing one as False Positive needs Security/IT approval.",
            )
        if outcome.parsed_count != outcome.raw_count:
            outcome.status = "partial"
            outcome.error(
                "count.mismatch",
                f"{ctx.file_path}: {outcome.raw_count} raw results but {outcome.parsed_count} parsed",
            )
        return outcome

    @staticmethod
    def _check_invocations(run: dict[str, Any], tool_name: str, outcome: ParseOutcome) -> None:
        """Surface scanner execution problems: files that failed to analyse are a coverage gap."""
        for invocation in run.get("invocations") or []:
            if not isinstance(invocation, dict):
                continue
            if invocation.get("executionSuccessful") is False:
                outcome.error("tool.execution_failed", f"{tool_name} reported executionSuccessful=false")
            notes = [
                n
                for n in invocation.get("toolExecutionNotifications") or []
                if isinstance(n, dict) and n.get("level") in ("error", "warning")
            ]
            if notes:
                kinds = collections.Counter(
                    str((n.get("descriptor") or {}).get("id") or n.get("level")) for n in notes
                )
                summary = ", ".join(f"{count} {kind!r}" for kind, count in kinds.most_common(5))
                outcome.warn(
                    "tool.execution_notifications",
                    f"{tool_name} reported {len(notes)} execution problem(s) ({summary}); "
                    "affected files may not have been analysed",
                )

    def _observation(
        self,
        key: str,
        result: dict[str, Any],
        adapter: ToolAdapter,
        driver_rules: list[dict[str, Any]],
        by_id: dict[str, dict[str, Any]],
        tool_version: Any,
        ctx: ParseContext,
    ) -> CanonicalObservation:
        rule_id, rule = _lookup_rule(result, driver_rules, by_id)
        sev = resolve_severity(adapter, rule, result)
        finding_type = adapter.finding_type(rule, result)
        message = _message(result)

        locations = result.get("locations") or []
        phys = ((locations[0] or {}).get("physicalLocation") or {}) if locations else {}
        region = phys.get("region") or {}
        file_path = normalize_path((phys.get("artifactLocation") or {}).get("uri"))
        logical = ((locations[0] or {}).get("logicalLocations") or [{}])[0] if locations else {}
        symbol = (logical or {}).get("fullyQualifiedName") or (logical or {}).get("name")
        snippet = (region.get("snippet") or {}).get("text")

        fingerprints = {**(result.get("partialFingerprints") or {}), **(result.get("fingerprints") or {})}
        stable = [
            f"{k}={v}"
            for k, v in sorted(fingerprints.items())
            if k not in _UNSTABLE_PARTIAL_FINGERPRINTS and usable_fingerprint(v)
        ]

        rule_props = _props(rule)
        cwe = first_cwe(rule_props.get("cwe") or rule_props.get("tags") or rule_props.get("security-tags"))
        short = ((rule.get("shortDescription") or {}).get("text")) or rule.get("name")
        full = (rule.get("fullDescription") or {}).get("text")
        help_text = (rule.get("help") or {}).get("text")
        if short and short.startswith("Semgrep Finding:"):
            # Semgrep's shortDescription is just "Semgrep Finding: <rule id>"; the rule message reads better.
            short = first_sentence(full or message) or short

        suppressions = [
            s
            for s in result.get("suppressions") or []
            if isinstance(s, dict) and str(s.get("status", "accepted")).lower() != "rejected"
        ]
        snapshot = truncate(
            {
                "suppressions": suppressions or None,
                "ruleId": rule_id,
                "level": result.get("level"),
                "message": message,
                "properties": result.get("properties"),
                "rule": {
                    "id": rule.get("id"),
                    "defaultConfiguration": rule.get("defaultConfiguration"),
                    "properties": rule_props,
                },
                "location": {
                    "uri": (phys.get("artifactLocation") or {}).get("uri"),
                    "region": {k: v for k, v in region.items() if k != "snippet"},
                },
                "fingerprints": fingerprints if finding_type != FindingType.SECRET else None,
            }
        )
        obs = CanonicalObservation(
            source_record_key=key,
            finding_type=finding_type,
            scanner=adapter.scanner,
            tool_version=str(tool_version) if tool_version else None,
            rule_id=rule_id,
            cwe=cwe,
            title=collapse_ws(short or rule_id or message)[:500] or "Untitled result",
            message=message or None,
            description=full,
            recommendation=help_text,
            raw_severity=sev.raw,
            severity_source=sev.source,
            normalized_severity=sev.normalized,
            file_path=file_path,
            start_line=region.get("startLine"),
            end_line=region.get("endLine") or region.get("startLine"),
            symbol=str(symbol) if symbol else None,
            component=component_of(file_path),
            raw_snapshot=snapshot,
        )

        if finding_type == FindingType.SECRET:
            # The snippet / match is the secret itself: keep only an irreversible keyed hash + a mask.
            secret_value = snippet or message
            if secret_value:
                obs.secret_hmac = secret_hmac(collapse_ws(secret_value), ctx.secret_key)
                obs.evidence = {"masked_secret": mask_secret(collapse_ws(secret_value))}
            obs.message = f"Secret detected by rule {rule_id}" if rule_id else "Secret detected"
            obs.raw_snapshot["message"] = obs.message
        elif finding_type == FindingType.DEPENDENCY:
            fields = dict(_TRIVY_FIELD.findall(message))
            obs.package_name = fields.get("Package")
            obs.package_version = fields.get("Installed Version")
            obs.fixed_version = fields.get("Fixed Version")
            obs.manifest_path = file_path
            obs.ecosystem = ecosystem_for(file_path)
            obs.component = obs.package_name
            obs.title = dependency_title(rule_id, obs.package_name, short)
        else:
            obs.semantic_signature = "|".join(stable) if stable else text_hash(snippet)
            if snippet:
                obs.evidence = {"code_snippet": truncate(snippet, 4000), "kind": "code"}
        if suppressions:
            obs.evidence["suppressed_in_source"] = True
            obs.evidence["suppression"] = truncate(
                {
                    k: suppressions[0].get(k)
                    for k in ("kind", "status", "justification")
                    if suppressions[0].get(k)
                }
            )
        return obs
