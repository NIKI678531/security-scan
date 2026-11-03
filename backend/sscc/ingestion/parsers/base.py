"""Parser framework: the Canonical Observation DTO and the parser registry (plan 6.1)."""

from __future__ import annotations

import hashlib
import hmac
import html
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from sscc.domain import Severity

UNRESOLVED = "unresolved"

LEVEL_TO_SEVERITY: dict[str, str] = {
    "error": Severity.HIGH,
    "warning": Severity.MEDIUM,
    "note": Severity.LOW,
    "none": Severity.INFO,
}

NAMED_SEVERITY: dict[str, str] = {
    "critical": Severity.CRITICAL,
    "high": Severity.HIGH,
    "medium": Severity.MEDIUM,
    "moderate": Severity.MEDIUM,
    "low": Severity.LOW,
    "info": Severity.INFO,
    "informational": Severity.INFO,
    "negligible": Severity.INFO,
    "p0": Severity.CRITICAL,
    "p1": Severity.HIGH,
    "p2": Severity.MEDIUM,
    "p3": Severity.LOW,
    "p4": Severity.INFO,
}


def cvss_to_severity(score: float) -> str:
    if score >= 9.0:
        return Severity.CRITICAL
    if score >= 7.0:
        return Severity.HIGH
    if score >= 4.0:
        return Severity.MEDIUM
    if score > 0.0:
        return Severity.LOW
    return Severity.INFO


@dataclass
class CanonicalObservation:
    source_record_key: str
    finding_type: str
    scanner: str
    title: str
    raw_severity: str | None
    severity_source: str
    normalized_severity: str | None  # None => unresolved => Data Quality Failed
    tool_version: str | None = None
    rule_id: str | None = None
    cwe: str | None = None
    category: str | None = None
    message: str | None = None
    description: str | None = None
    recommendation: str | None = None
    file_path: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    symbol: str | None = None
    component: str | None = None
    package_name: str | None = None
    package_version: str | None = None
    fixed_version: str | None = None
    ecosystem: str | None = None
    manifest_path: str | None = None
    endpoint: str | None = None
    http_method: str | None = None
    parameter: str | None = None
    semantic_signature: str | None = None
    secret_hmac: str | None = None
    evidence: dict[str, Any] = field(default_factory=dict)
    raw_snapshot: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParseOutcome:
    parser_name: str
    parser_version: str
    status: str  # parsed | partial | unsupported_schema | failed | ignored
    schema_id: str | None = None
    tool_name: str | None = None
    tool_version: str | None = None
    raw_count: int | None = None
    observations: list[CanonicalObservation] = field(default_factory=list)
    messages: list[dict[str, Any]] = field(default_factory=list)
    scanners_covered: set[str] = field(default_factory=set)

    def error(self, code: str, message: str) -> None:
        self.messages.append({"code": code, "level": "error", "message": message})

    def warn(self, code: str, message: str) -> None:
        self.messages.append({"code": code, "level": "warning", "message": message})

    @property
    def parsed_count(self) -> int:
        return len(self.observations)


@dataclass(frozen=True)
class ParseContext:
    file_path: str
    secret_key: bytes
    siblings: Mapping[str, Any]  # other decoded JSON documents in the same artifact, by path


class Parser(Protocol):
    name: str
    version: str

    def detect(self, file_path: str, doc: Any) -> bool: ...

    def parse(self, doc: Any, ctx: ParseContext) -> ParseOutcome: ...


# --------------------------------------------------------------------------- helpers

_WORKSPACE_PREFIXES = (
    re.compile(r"^file://"),
    re.compile(r"^/github/workspace/"),
    re.compile(r"^/home/runner/work/[^/]+/[^/]+/"),
    re.compile(r"^[A-Za-z]:/a/[^/]+/[^/]+/"),  # Windows hosted runners
    re.compile(r"^/src/"),
    re.compile(r"^/zap/wrk/"),
)


def normalize_path(uri: str | None) -> str | None:
    if not uri:
        return None
    path = uri.replace("\\", "/").strip()
    for pattern in _WORKSPACE_PREFIXES:
        path = pattern.sub("", path)
    while path.startswith("./"):
        path = path[2:]
    path = path.lstrip("/")
    path = re.sub(r"/{2,}", "/", path)
    return path or None


def collapse_ws(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def first_sentence(text: str | None) -> str | None:
    sentence = collapse_ws(text).split(". ")[0].rstrip(".")
    return sentence[:200] or None


def dependency_title(advisory: str | None, package: str | None, summary: str | None) -> str:
    """``CVE-x: pillow: buffer overflow`` - avoid repeating the package when the summary already names it."""
    summary = collapse_ws(summary)
    pkg = package or ""
    if pkg and pkg.lower() not in summary.lower():
        summary = f"{pkg}: {summary}" if summary else pkg
    return collapse_ws(f"{advisory or 'Advisory'}: {summary}")[:500]


def text_hash(text: str | None) -> str | None:
    normalized = collapse_ws(text)
    if not normalized:
        return None
    return hashlib.sha256(normalized.encode()).hexdigest()[:32]


def secret_hmac(secret: str, key: bytes) -> str:
    return hmac.new(key, secret.encode(), hashlib.sha256).hexdigest()


def mask_secret(secret: str) -> str:
    secret = secret.strip()
    if len(secret) >= 16:
        return f"{secret[:4]}{'*' * 8}{secret[-2:]}"
    if len(secret) >= 8:
        return f"{secret[:2]}{'*' * 8}"
    return "*" * 8


_TAG_RE = re.compile(r"<[^>]+>")


def strip_html(text: str | None) -> str | None:
    """ZAP descriptions contain HTML; SSCC stores and renders plain text only."""
    if not text:
        return None
    return collapse_ws(html.unescape(_TAG_RE.sub(" ", text))) or None


def truncate(value: Any, limit: int = 2000) -> Any:
    """Bound raw snapshots so a hostile artifact cannot bloat the database."""
    if isinstance(value, str):
        return value if len(value) <= limit else value[:limit] + "...[truncated]"
    if isinstance(value, list):
        return [truncate(v, limit) for v in value[:50]]
    if isinstance(value, dict):
        return {str(k)[:200]: truncate(v, limit) for k, v in list(value.items())[:100]}
    return value


def first_cwe(values: Any) -> str | None:
    if not values:
        return None
    items = values if isinstance(values, list) else [values]
    for item in items:
        match = re.search(r"CWE-?(\d+)", str(item), re.IGNORECASE)
        if match:
            return f"CWE-{match.group(1)}"
        if str(item).isdigit() and str(item) not in ("0", "-1"):
            return f"CWE-{item}"
    return None


def component_of(path: str | None) -> str | None:
    if not path:
        return None
    parts = path.split("/")
    return "/".join(parts[:-1]) or parts[0]
