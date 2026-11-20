"""Source-independent location fingerprint (Spec 0009 §1–3, docs/fingerprint-generation-rules.md).

    identity    = ["v1", canonical_rule, canonical_finding, canonical_location]
    fingerprint = sha256(utf8(compact_json(identity))).hexdigest()
    unique key  = (asset_scope_key, fingerprint)

Source, scanner, Pipeline, Workflow, Run, commit, time, Severity and fix data never enter the material; they
stay on the Observation as provenance. Line numbers never enter the Location. Secret plaintext never enters
anything here - only the keyed HMAC computed by the parser.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, unquote, urlsplit

from sscc.domain import FindingType, IdentityQuality
from sscc.ingestion.parsers.base import CanonicalObservation

IDENTITY_VERSION = "v1"

# Public placeholders that look like content but identify nothing (e.g. Semgrep OSS without a login).
PLACEHOLDERS = {"", "requires login", "unknown", "n/a", "na", "none", "null", "-", "todo"}

_CWE = re.compile(r"^\s*cwe[-_ ]?(\d+)\s*$", re.IGNORECASE)
_CVE = re.compile(r"^\s*cve[-_ ](\d{4})[-_ ](\d{4,})\s*$", re.IGNORECASE)
_GHSA = re.compile(r"^\s*ghsa-([0-9a-z]{4})-([0-9a-z]{4})-([0-9a-z]{4})\s*$", re.IGNORECASE)
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
_LONG_TOKEN = re.compile(r"^(?=.*\d)[A-Za-z0-9_\-]{20,}$")
_HASHED_ASSET = re.compile(r"^(?P<stem>.+?)[-.](?P<hash>[A-Za-z0-9_]{8,})\.(?P<ext>[A-Za-z0-9]{1,6})$")
_UNRESERVED = re.compile(r"%([0-9A-Fa-f]{2})")
_DEFAULT_PORTS = {"http": 80, "https": 443}
_AUTO_NUMBERING = re.compile(r"^\s*[A-Z]{1,6}-\d{1,4}\s*[:.\-]\s*")


def compact_json(value: list[str]) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def fingerprint_of(rule: str, finding: str, location: str) -> str:
    material = compact_json([IDENTITY_VERSION, rule, finding, location])
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def norm_text(value: str | None) -> str:
    """NFKC, newline → space, collapsed whitespace, lower case (semantic comparison only)."""
    text = unicodedata.normalize("NFKC", value or "")
    return re.sub(r"\s+", " ", text).strip().lower()


def is_placeholder(value: str | None) -> bool:
    return norm_text(value) in PLACEHOLDERS


def canonical_rule_id(value: str | None) -> str | None:
    """``cwe89 → CWE-89``, ``cve-2026-102266 → CVE-2026-102266``; other stable IDs lower-cased."""
    if value is None or is_placeholder(value):
        return None
    raw = unicodedata.normalize("NFKC", value).strip()
    if m := _CWE.match(raw):
        return f"CWE-{int(m.group(1))}"
    if m := _CVE.match(raw):
        return f"CVE-{m.group(1)}-{m.group(2)}"
    if m := _GHSA.match(raw):
        return f"GHSA-{m.group(1).lower()}-{m.group(2).lower()}-{m.group(3).lower()}"
    return re.sub(r"\s+", " ", raw).lower()


def canonical_path(value: str | None) -> tuple[str | None, str | None]:
    """Repository-relative POSIX path (Git case kept). Returns (path, problem)."""
    if value is None:
        return None, "location.missing_path"
    path = unicodedata.normalize("NFKC", value).replace("\\", "/").strip()
    while path.startswith("./"):
        path = path[2:]
    path = re.sub(r"/{2,}", "/", path).lstrip("/")
    if not path:
        return None, "location.missing_path"
    if any(part == ".." for part in path.split("/")):
        return None, "location.path_escapes_repository"
    return path, None


def _decode_unreserved(segment: str) -> str:
    def repl(match: re.Match[str]) -> str:
        char = chr(int(match.group(1), 16))
        return char if (char.isalnum() or char in "-._~") else match.group(0).upper()

    return _UNRESERVED.sub(repl, segment)


def _template_segment(segment: str) -> str:
    if segment.isdigit():
        return "{id}"
    if _UUID.match(segment):
        return "{uuid}"
    if m := _HASHED_ASSET.match(segment):
        return f"{m.group('stem')}-{{hash}}.{m.group('ext')}"
    if _LONG_TOKEN.match(segment):
        return "{token}"
    return segment


def canonical_endpoint(url: str | None) -> tuple[str | None, str | None]:
    if url is None or not url.strip():
        return None, "location.missing_endpoint"
    parts = urlsplit(unicodedata.normalize("NFKC", url.strip()))
    scheme = (parts.scheme or "https").lower()
    host = (parts.hostname or "").lower()
    if not host:
        return None, "location.missing_endpoint"
    port = parts.port
    netloc = host if port is None or _DEFAULT_PORTS.get(scheme) == port else f"{host}:{port}"
    raw_path = re.sub(r"/{2,}", "/", parts.path or "/")
    segments = [_template_segment(_decode_unreserved(s)) for s in raw_path.split("/") if s]
    path = "/" + "/".join(segments)
    names = sorted({unquote(k) for k, _ in parse_qsl(parts.query, keep_blank_values=True) if k})
    query = ("?" + "&".join(f"{n}=" for n in names)) if names else ""
    return f"{scheme}://{netloc}{path}{query}", None


def semantic_title(title: str | None) -> str:
    """Title signature for DAST / AI fallback: auto-numbering, digits and punctuation removed."""
    text = _AUTO_NUMBERING.sub("", unicodedata.normalize("NFKC", title or ""))
    words = re.sub(r"[^\w]+", " ", text.lower()).split()
    return " ".join(w for w in words if not w.isdigit())


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_package(ecosystem: str | None, package: str | None) -> str | None:
    if not package or is_placeholder(package):
        return None
    name = norm_text(package)
    eco = norm_text(ecosystem) or "unknown"
    if eco in ("pip", "pypi", "python"):
        name = re.sub(r"[-_.]+", "-", name)  # PEP 503
        eco = "pypi"
    return f"{eco}:{name}"


def asset_scope_key(
    finding_type: str, *, github_repo_id: int, application_id: str, environment_id: int | None
) -> str:
    if finding_type == FindingType.DAST:
        return f"app:{application_id}|env:{environment_id if environment_id is not None else '-'}"
    return f"repo:{github_repo_id}"


@dataclass
class Identity:
    asset_scope_key: str
    rule: str
    finding: str
    location: str
    quality: str
    trace: dict[str, Any] = field(default_factory=dict)
    problem: str | None = None

    @property
    def fingerprint(self) -> str:
        return fingerprint_of(self.rule, self.finding, self.location)

    @property
    def material(self) -> tuple[str, str, str]:
        return (self.rule, self.finding, self.location)


def _code_location(path: str | None, symbol: str | None) -> tuple[str | None, str | None]:
    canonical, problem = canonical_path(path)
    if canonical is None:
        return None, problem
    sym = unicodedata.normalize("NFKC", symbol).strip() if symbol and not is_placeholder(symbol) else ""
    return (f"{canonical}#{sym}" if sym else canonical), None


def identify(obs: CanonicalObservation, scope_key: str) -> Identity:
    """Compute the canonical triple and its review result (strong / fallback_review / identity_ambiguous)."""
    t = obs.finding_type
    trace: dict[str, Any] = {"type": t}
    quality = IdentityQuality.STRONG
    rule: str | None
    finding: str | None
    location: str | None
    problem: str | None = None

    if t == FindingType.DEPENDENCY:
        rule = canonical_rule_id(obs.rule_id)
        trace["rule_source"] = "advisory_id"
        finding = canonical_package(obs.ecosystem, obs.package_name)
        trace["finding_source"] = "ecosystem+package"
        location, problem = canonical_path(obs.manifest_path or obs.file_path)
        trace["location_source"] = "manifest_path"
    elif t == FindingType.SECRET:
        rule = canonical_rule_id(obs.rule_id)
        trace["rule_source"] = "secret_class"
        finding = f"hmac:{obs.secret_hmac}" if obs.secret_hmac else None
        trace["finding_source"] = "hmac" if obs.secret_hmac else "missing"
        location, problem = _code_location(obs.file_path, obs.symbol)
        trace["location_source"] = "path+symbol"
    elif t == FindingType.DAST:
        rule = canonical_rule_id(obs.cwe) or canonical_rule_id(obs.rule_id)
        trace["rule_source"] = "cwe" if canonical_rule_id(obs.cwe) else "alert_rule_id"
        signature = semantic_title(obs.title)
        finding = f"title:{signature}" if signature and not is_placeholder(signature) else None
        trace["finding_source"] = "title_signature"
        endpoint, problem = canonical_endpoint(obs.endpoint)
        if endpoint is not None:
            method = (obs.http_method or "GET").upper()
            param = unicodedata.normalize("NFKC", obs.parameter or "").strip()
            location = f"{endpoint} {method} {param}".rstrip()
        else:
            location = None
        trace["location_source"] = "endpoint+method+parameter"
    elif t == FindingType.AI_REVIEW:
        rule = canonical_rule_id(obs.cwe) or canonical_rule_id(obs.category)
        trace["rule_source"] = "cwe" if canonical_rule_id(obs.cwe) else "category"
        stable = (
            obs.semantic_signature
            if obs.semantic_signature and not is_placeholder(obs.semantic_signature)
            else None
        )
        if stable:
            finding = f"id:{norm_text(stable)}"
            trace["finding_source"] = "content_id"
        else:
            signature = semantic_title(obs.title)
            finding = f"title:{_digest(signature)}" if signature else None
            trace["finding_source"] = "title_digest"
            quality = IdentityQuality.FALLBACK_REVIEW
        location, problem = _code_location(obs.file_path, obs.symbol or obs.component)
        trace["location_source"] = "path+component"
    else:  # SAST and misconfiguration
        rule = canonical_rule_id(obs.cwe) or canonical_rule_id(obs.rule_id)
        trace["rule_source"] = "cwe" if canonical_rule_id(obs.cwe) else "rule_id"
        sig = (
            obs.semantic_signature
            if obs.semantic_signature and not is_placeholder(obs.semantic_signature)
            else None
        )
        if sig and "=" in sig:
            finding = f"digest:{sig}"
            trace["finding_source"] = "stable_digest"
        elif sig:
            finding = f"snippet:{sig}"
            trace["finding_source"] = "snippet_sha256"
            quality = IdentityQuality.FALLBACK_REVIEW
        else:
            finding = None
            trace["finding_source"] = "missing"
        location, problem = _code_location(obs.file_path, obs.symbol)
        trace["location_source"] = "path+symbol"

    if rule is None:
        problem = problem or "rule.missing"
    elif finding is None:
        problem = problem or "finding.missing"
    if problem is not None or rule is None or finding is None or location is None:
        return Identity(
            scope_key, rule or "", finding or "", location or "", IdentityQuality.AMBIGUOUS, trace, problem
        )
    return Identity(scope_key, rule, finding, location, quality, trace)


@dataclass
class RunIdentityReview:
    """Same-run checks (Spec 0009 §3): ambiguity and hash integrity."""

    problems: list[dict[str, Any]] = field(default_factory=list)
    warnings: int = 0

    @property
    def ambiguous(self) -> bool:
        return bool(self.problems)


def review_run(items: list[tuple[CanonicalObservation, Identity]]) -> RunIdentityReview:
    review = RunIdentityReview()
    by_fp: dict[tuple[str, str], tuple[str, str, str]] = {}
    raw_locations: dict[tuple[str, str], set[tuple[Any, ...]]] = {}
    for obs, ident in items:
        if ident.quality == IdentityQuality.AMBIGUOUS:
            review.problems.append(
                {
                    "code": "identity.ambiguous",
                    "level": "error",
                    "message": f"{obs.source_record_key}: {ident.problem}",
                }
            )
            continue
        if ident.quality == IdentityQuality.FALLBACK_REVIEW:
            review.warnings += 1
        key = (ident.asset_scope_key, ident.fingerprint)
        if key in by_fp and by_fp[key] != ident.material:
            review.problems.append(
                {
                    "code": "identity.hash_integrity",
                    "level": "error",
                    "message": "same fingerprint, different material",
                }
            )
        by_fp[key] = ident.material
        # Two non-equivalent raw positions that normalise to the same identity cannot be told apart.
        if obs.finding_type in (FindingType.SAST, FindingType.SECRET, FindingType.AI_REVIEW):
            raw = (obs.file_path, obs.start_line, obs.symbol)
            seen = raw_locations.setdefault(key, set())
            seen.add(raw)
            lines = {r[1] for r in seen}
            if len(lines) > 1:
                review.problems.append(
                    {
                        "code": "identity.ambiguous",
                        "level": "error",
                        "message": f"{obs.source_record_key}: two positions in {obs.file_path} "
                        "share rule, content and symbol",
                    }
                )
    return review
