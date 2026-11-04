"""JSON parsers: Trivy JSON, Gitleaks JSON and OWASP ZAP (traditional JSON report)."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from sscc.domain import FindingType, Severity
from sscc.ingestion.parsers.base import (
    NAMED_SEVERITY,
    UNRESOLVED,
    CanonicalObservation,
    ParseContext,
    ParseOutcome,
    collapse_ws,
    component_of,
    dependency_title,
    first_cwe,
    mask_secret,
    normalize_path,
    secret_hmac,
    strip_html,
    truncate,
)
from sscc.ingestion.parsers.sarif import ecosystem_for


def _named(raw: Any, source: str) -> tuple[str | None, str, str | None]:
    if raw is None or str(raw).strip() == "":
        return None, UNRESOLVED, None
    normalized = NAMED_SEVERITY.get(str(raw).strip().lower())
    return str(raw), (source if normalized else UNRESOLVED), normalized


class TrivyJsonParser:
    name = "trivy-json"
    version = "1.0.0"

    def detect(self, file_path: str, doc: Any) -> bool:
        return isinstance(doc, dict) and "SchemaVersion" in doc and isinstance(doc.get("Results"), list)

    def parse(self, doc: Any, ctx: ParseContext) -> ParseOutcome:
        outcome = ParseOutcome(
            self.name, self.version, "parsed", schema_id=f"trivy-json-v{doc.get('SchemaVersion')}"
        )
        if doc.get("SchemaVersion") != 2:
            outcome.status = "unsupported_schema"
            outcome.error(
                "trivy.schema", f"Trivy SchemaVersion {doc.get('SchemaVersion')!r} is not supported"
            )
            return outcome
        outcome.tool_name = "Trivy"
        outcome.tool_version = (
            (doc.get("Trivy") or {}).get("Version") if isinstance(doc.get("Trivy"), dict) else None
        )
        outcome.scanners_covered.add("trivy")
        results = [r for r in doc["Results"] if isinstance(r, dict)]
        outcome.raw_count = sum(
            len(r.get("Vulnerabilities") or [])
            + len(r.get("Misconfigurations") or [])
            + len(r.get("Secrets") or [])
            for r in results
        )
        for r_idx, res in enumerate(results):
            target = normalize_path(res.get("Target")) or res.get("Target")
            for kind in ("Vulnerabilities", "Misconfigurations", "Secrets"):
                for i, item in enumerate(res.get(kind) or []):
                    key = f"{ctx.file_path}#Results[{r_idx}].{kind}[{i}]"
                    try:
                        outcome.observations.append(self._obs(kind, key, item, res, target, outcome, ctx))
                    except (ValueError, TypeError, KeyError, AttributeError) as exc:
                        outcome.error("trivy.record", f"{key}: {exc}")
        if outcome.parsed_count != outcome.raw_count:
            outcome.status = "partial"
            outcome.error(
                "count.mismatch", f"{ctx.file_path}: {outcome.raw_count} raw vs {outcome.parsed_count} parsed"
            )
        return outcome

    def _obs(
        self,
        kind: str,
        key: str,
        item: dict[str, Any],
        res: dict[str, Any],
        target: str | None,
        outcome: ParseOutcome,
        ctx: ParseContext,
    ) -> CanonicalObservation:
        raw, source, normalized = _named(item.get("Severity"), "trivy.Severity")
        common: dict[str, Any] = {
            "source_record_key": key,
            "scanner": "trivy",
            "tool_version": outcome.tool_version,
            "raw_severity": raw,
            "severity_source": source,
            "normalized_severity": normalized,
        }
        if kind == "Vulnerabilities":
            return CanonicalObservation(
                finding_type=FindingType.DEPENDENCY,
                rule_id=item["VulnerabilityID"],
                cwe=first_cwe(item.get("CweIDs")),
                title=dependency_title(item["VulnerabilityID"], item.get("PkgName"), item.get("Title")),
                message=item.get("Title"),
                description=item.get("Description"),
                recommendation=f"Upgrade {item.get('PkgName')} to {item['FixedVersion']}"
                if item.get("FixedVersion")
                else None,
                package_name=item.get("PkgName"),
                package_version=item.get("InstalledVersion"),
                fixed_version=item.get("FixedVersion"),
                ecosystem=res.get("Type") or ecosystem_for(target),
                manifest_path=target,
                file_path=target,
                component=item.get("PkgName"),
                evidence={"primary_url": item.get("PrimaryURL")} if item.get("PrimaryURL") else {},
                raw_snapshot=truncate({k: v for k, v in item.items() if k not in ("Description",)}),
                **common,
            )
        if kind == "Misconfigurations":
            cause = item.get("CauseMetadata") or {}
            return CanonicalObservation(
                finding_type=FindingType.SAST,
                category="misconfiguration",
                rule_id=item.get("AVDID") or item.get("ID"),
                title=collapse_ws(item.get("Title") or item.get("ID"))[:500],
                message=item.get("Message"),
                description=item.get("Description"),
                recommendation=item.get("Resolution"),
                file_path=target,
                start_line=cause.get("StartLine"),
                end_line=cause.get("EndLine"),
                component=component_of(target),
                semantic_signature=collapse_ws(f"{cause.get('Resource') or ''}|{item.get('Message') or ''}"),
                raw_snapshot=truncate({k: v for k, v in item.items() if k != "CauseMetadata"}),
                **common,
            )
        # Secrets: Trivy masks Match, but never trust it - keep only HMAC + our own mask of the code line.
        match = str(item.get("Match") or "")
        return CanonicalObservation(
            finding_type=FindingType.SECRET,
            rule_id=item.get("RuleID"),
            category=item.get("Category"),
            title=collapse_ws(item.get("Title") or item.get("RuleID"))[:500],
            message=f"Secret detected by rule {item.get('RuleID')}",
            file_path=target,
            start_line=item.get("StartLine"),
            end_line=item.get("EndLine"),
            secret_hmac=secret_hmac(match, ctx.secret_key) if match else None,
            evidence={"masked_secret": mask_secret(match)} if match else {},
            raw_snapshot={
                "RuleID": item.get("RuleID"),
                "Category": item.get("Category"),
                "Severity": item.get("Severity"),
            },
            **common,
        )


class GitleaksJsonParser:
    name = "gitleaks-json"
    version = "1.0.0"

    def detect(self, file_path: str, doc: Any) -> bool:
        if not isinstance(doc, list):
            return False
        if not doc:
            return "gitleaks" in file_path.lower()
        return (
            isinstance(doc[0], dict)
            and "RuleID" in doc[0]
            and ("Fingerprint" in doc[0] or "Secret" in doc[0])
        )

    def parse(self, doc: Any, ctx: ParseContext) -> ParseOutcome:
        outcome = ParseOutcome(
            self.name, self.version, "parsed", schema_id="gitleaks-json-v8", tool_name="Gitleaks"
        )
        outcome.scanners_covered.add("gitleaks")
        outcome.raw_count = len(doc)
        for i, item in enumerate(doc):
            key = f"{ctx.file_path}#[{i}]"
            try:
                secret = str(item.get("Secret") or item.get("Match") or "")
                file_path = normalize_path(item.get("File"))
                outcome.observations.append(
                    CanonicalObservation(
                        source_record_key=key,
                        finding_type=FindingType.SECRET,
                        scanner="gitleaks",
                        rule_id=item["RuleID"],
                        title=collapse_ws(item.get("Description") or item["RuleID"])[:500],
                        message=f"Secret detected by rule {item['RuleID']}",
                        raw_severity="secret-detected",
                        severity_source="tool_default:gitleaks",
                        normalized_severity=Severity.HIGH,
                        file_path=file_path,
                        start_line=item.get("StartLine"),
                        end_line=item.get("EndLine"),
                        component=component_of(file_path),
                        secret_hmac=secret_hmac(secret, ctx.secret_key) if secret else None,
                        evidence={
                            "masked_secret": mask_secret(secret) if secret else None,
                            "commit": item.get("Commit"),
                            "entropy": item.get("Entropy"),
                        },
                        # Secret, Match, Author, Email and commit message are deliberately dropped.
                        raw_snapshot={
                            "RuleID": item.get("RuleID"),
                            "File": item.get("File"),
                            "StartLine": item.get("StartLine"),
                            "Commit": item.get("Commit"),
                            "Tags": item.get("Tags"),
                        },
                    )
                )
            except (ValueError, TypeError, KeyError, AttributeError) as exc:
                outcome.error("gitleaks.record", f"{key}: {exc}")
        if outcome.parsed_count != outcome.raw_count:
            outcome.status = "partial"
            outcome.error(
                "count.mismatch", f"{ctx.file_path}: {outcome.raw_count} raw vs {outcome.parsed_count} parsed"
            )
        return outcome


_ZAP_RISK = {"3": Severity.HIGH, "2": Severity.MEDIUM, "1": Severity.LOW, "0": Severity.INFO}
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
_HEX = re.compile(r"^[0-9a-f]{16,}$", re.IGNORECASE)


def normalize_endpoint(uri: str) -> str:
    """Scheme+host+templated path; query keeps parameter names only (values are request noise)."""
    parts = urlsplit(uri)
    segments = []
    for seg in parts.path.split("/"):
        if seg.isdigit():
            segments.append("{id}")
        elif _UUID.match(seg):
            segments.append("{uuid}")
        elif _HEX.match(seg):
            segments.append("{hash}")
        else:
            segments.append(seg)
    path = "/".join(segments) or "/"
    names = sorted({k for k, _ in parse_qsl(parts.query, keep_blank_values=True)})
    query = ("?" + "&".join(f"{n}=" for n in names)) if names else ""
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}{path}{query}"


class ZapJsonParser:
    name = "zap-json"
    version = "1.0.0"

    def detect(self, file_path: str, doc: Any) -> bool:
        return (
            isinstance(doc, dict)
            and isinstance(doc.get("site"), list)
            and ("@programName" in doc or "@version" in doc or "@generated" in doc)
        )

    def parse(self, doc: Any, ctx: ParseContext) -> ParseOutcome:
        outcome = ParseOutcome(
            self.name,
            self.version,
            "parsed",
            schema_id="zap-traditional-json",
            tool_name=str(doc.get("@programName") or "ZAP"),
            tool_version=doc.get("@version"),
        )
        outcome.scanners_covered.add("zap")
        sites = [s for s in doc["site"] if isinstance(s, dict)]
        outcome.raw_count = sum(
            max(1, len(a.get("instances") or []))
            for s in sites
            for a in (s.get("alerts") or [])
            if isinstance(a, dict)
        )
        for s_idx, site in enumerate(sites):
            for a_idx, alert in enumerate(site.get("alerts") or []):
                instances = alert.get("instances") or [{"uri": site.get("@name"), "method": "", "param": ""}]
                declared = int(alert.get("count") or len(instances))
                if declared > len(alert.get("instances") or []) and alert.get("instances"):
                    outcome.warn(
                        "zap.truncated",
                        f"alert {alert.get('pluginid')} reports {declared} instances, "
                        f"report lists {len(instances)}",
                    )
                for i_idx, inst in enumerate(instances):
                    key = f"{ctx.file_path}#site[{s_idx}].alerts[{a_idx}].instances[{i_idx}]"
                    try:
                        outcome.observations.append(self._obs(key, alert, inst, outcome))
                    except (ValueError, TypeError, KeyError, AttributeError) as exc:
                        outcome.error("zap.record", f"{key}: {exc}")
        self._check_marker(ctx, outcome)
        if outcome.parsed_count != outcome.raw_count:
            outcome.status = "partial"
            outcome.error(
                "count.mismatch", f"{ctx.file_path}: {outcome.raw_count} raw vs {outcome.parsed_count} parsed"
            )
        return outcome

    @staticmethod
    def _check_marker(ctx: ParseContext, outcome: ParseOutcome) -> None:
        """datafabric2's DAST gate writes ``<report>.marker.json`` with per-severity instance counts.
        Recomputing them from the raw alerts must give the same numbers (plan 6.2 summary check)."""
        if not ctx.file_path.lower().endswith(".json"):
            return
        marker = ctx.siblings.get(ctx.file_path[:-5] + ".marker.json")
        if not isinstance(marker, dict):
            return
        actual = {s: 0 for s in ("high", "medium", "low", "info")}
        for obs in outcome.observations:
            actual[str(obs.normalized_severity)] = actual.get(str(obs.normalized_severity), 0) + 1
        declared = {s: marker.get(s) for s in actual if isinstance(marker.get(s), int)}
        diff = {s: (declared[s], actual[s]) for s in declared if declared[s] != actual[s]}
        if diff:
            outcome.error(
                "summary.mismatch",
                f"{ctx.file_path}: gate marker counts differ from raw alerts (marker, recomputed): {diff}",
            )

    def _obs(
        self, key: str, alert: dict[str, Any], inst: dict[str, Any], outcome: ParseOutcome
    ) -> CanonicalObservation:
        risk = str(alert.get("riskcode", "")).strip()
        normalized = _ZAP_RISK.get(risk)
        uri = str(inst.get("uri") or "")
        if not uri:
            raise ValueError("instance has no uri")
        endpoint = normalize_endpoint(uri)
        title = collapse_ws(alert.get("alert") or alert.get("name"))
        return CanonicalObservation(
            source_record_key=key,
            finding_type=FindingType.DAST,
            scanner="zap",
            tool_version=outcome.tool_version,
            rule_id=str(alert.get("alertRef") or alert.get("pluginid")),
            cwe=first_cwe(alert.get("cweid")),
            title=title[:500],
            message=strip_html(inst.get("otherinfo")) or None,
            description=strip_html(alert.get("desc")),
            recommendation=strip_html(alert.get("solution")),
            raw_severity=risk or None,
            severity_source="zap.riskcode" if normalized else UNRESOLVED,
            normalized_severity=normalized,
            endpoint=endpoint,
            http_method=str(inst.get("method") or "").upper() or None,
            parameter=str(inst.get("param") or "") or None,
            component=urlsplit(endpoint).path,
            evidence=truncate(
                {"evidence": inst.get("evidence"), "attack": inst.get("attack"), "uri": uri}, 1000
            ),
            raw_snapshot=truncate(
                {
                    "pluginid": alert.get("pluginid"),
                    "alertRef": alert.get("alertRef"),
                    "riskcode": risk,
                    "confidence": alert.get("confidence"),
                    "cweid": alert.get("cweid"),
                    "wascid": alert.get("wascid"),
                    "instance": {"uri": uri, "method": inst.get("method"), "param": inst.get("param")},
                }
            ),
        )
