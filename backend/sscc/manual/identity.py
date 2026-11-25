"""Identity of manually uploaded records (Spec 0016 §判定规则, fingerprint-generation-rules §2 / §4.6).

Asset Scope by each record's location (ADR 0034 D10):

* repository-relative file path → the Application's registered repository (``repo:<id>``) when exactly one is
  registered; otherwise the Application (``app:<id>``), which never merges with GitHub Findings;
* URL → the registered environment whose base URL has the same host (``app:<id>|env:<env>``, the DAST scope),
  else Application + host (``app:<id>|host:<host>``);
* no location → the Application.

Records parsed from an uploaded SARIF / JSON file keep the scanner identity of §4.1–§4.5. Manual entries and
PDF / Word extractions use §4.6: Rule = CVE → CWE → vendor issue ID → normalised title; Finding = normalised
title (``manual`` when the Rule already took the title); Location = endpoint + method + parameter, or path +
symbol. Line numbers are evidence only.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.domain import FindingType, IdentityQuality
from sscc.ingestion.fingerprint import (
    Identity,
    canonical_endpoint,
    canonical_path,
    canonical_rule_id,
    identify,
    is_placeholder,
    norm_text,
)
from sscc.ingestion.parsers.base import CanonicalObservation
from sscc.models import Environment, ManualDraftItem, ManualUpload, Repository

TEST_TYPES = ("pentest", "sast", "dast", "sca", "secret", "other")
METHODS = ("file", "report", "manual_entry")
# Finding type of a hand-entered / report record by test type (parsed file rows keep their scanner's type).
TEST_TYPE_FINDING: dict[str, str] = {
    "pentest": FindingType.PENTEST,
    "sast": FindingType.SAST,
    "dast": FindingType.DAST,
    "sca": FindingType.DEPENDENCY,
    "secret": FindingType.SECRET,
    "other": FindingType.SAST,
}
SEVERITIES = ("critical", "high", "medium", "low", "info")


@dataclass(frozen=True)
class Assets:
    """Registered repositories and environment hosts of one Application."""

    application_id: str
    repositories: tuple[tuple[int, int], ...]  # (repositories.id, github_repo_id)
    environments: tuple[tuple[int, str], ...]  # (environments.id, lower-case host)


def load_assets(session: Session, application_id: str) -> Assets:
    repos = tuple(
        (r.id, r.github_repo_id)
        for r in session.scalars(
            select(Repository).where(Repository.application_id == application_id, Repository.active.is_(True))
        )
    )
    envs: list[tuple[int, str]] = []
    for env in session.scalars(
        select(Environment).where(Environment.application_id == application_id, Environment.active.is_(True))
    ):
        host = (urlsplit(env.base_url or "").hostname or "").lower()
        if host:
            envs.append((env.id, host))
    return Assets(application_id, repos, tuple(envs))


@dataclass(frozen=True)
class Scope:
    key: str
    repository_id: int | None = None
    environment_id: int | None = None


def scope_for(obs: CanonicalObservation, assets: Assets) -> Scope:
    app = assets.application_id
    if obs.endpoint and obs.endpoint.strip():
        canonical, _ = canonical_endpoint(obs.endpoint)
        host = (urlsplit(canonical).hostname or "").lower() if canonical else ""
        if host:
            for env_id, env_host in assets.environments:
                if env_host == host:
                    return Scope(f"app:{app}|env:{env_id}", environment_id=env_id)
            return Scope(f"app:{app}|host:{host}")
    if (obs.file_path or obs.manifest_path) and len(assets.repositories) == 1:
        repo_id, github_repo_id = assets.repositories[0]
        return Scope(f"repo:{github_repo_id}", repository_id=repo_id)
    return Scope(f"app:{app}")


def manual_identity(item: ManualDraftItem, obs: CanonicalObservation, scope_key: str) -> Identity:
    """§4.6: Rule = CVE → CWE → vendor issue ID → normalised title."""
    trace: dict[str, object] = {"type": obs.finding_type, "method": "manual"}
    title = norm_text(item.title)
    vendor = None if is_placeholder(item.vendor_issue_id) else norm_text(item.vendor_issue_id)
    rule: str | None = None
    for source, canonical in (
        ("cve", canonical_rule_id(item.cve)),
        ("cwe", canonical_rule_id(item.cwe)),
        ("vendor_issue_id", vendor),
    ):
        if canonical:
            rule, trace["rule_source"] = canonical, source
            break
    if rule is None:
        rule, finding = (f"title:{title}" if title else None), "manual"
        trace["rule_source"] = "title"
    else:
        finding = f"title:{title}" if title else "manual"
    trace["finding_source"] = "title"
    location = ""
    if item.endpoint and item.endpoint.strip():
        endpoint, _ = canonical_endpoint(item.endpoint)
        if endpoint:
            param = (item.parameter or "").strip()
            location = f"{endpoint} {(item.http_method or 'GET').upper()} {param}".rstrip()
            trace["location_source"] = "endpoint+method+parameter"
    elif item.file_path:
        path, _ = canonical_path(item.file_path)
        if path:
            sym = (item.symbol or "").strip()
            location = f"{path}#{sym}" if sym else path
            trace["location_source"] = "path+symbol"
    if not location:
        location, trace["location_source"] = "-", "none"
    if rule is None:
        return Identity(scope_key, "", finding, location, IdentityQuality.AMBIGUOUS, trace, "rule.missing")
    quality = IdentityQuality.STRONG if trace["rule_source"] != "title" else IdentityQuality.FALLBACK_REVIEW
    return Identity(scope_key, rule, finding, location, quality, trace)


def is_parsed(item: ManualDraftItem) -> bool:
    """Rows parsed from an uploaded SARIF / JSON file keep the scanner identity (§4.1–§4.5)."""
    return item.extracted_by.startswith("parser:") and item.finding_type is not None


def to_observation(item: ManualDraftItem, upload: ManualUpload) -> CanonicalObservation:
    finding_type = item.finding_type or TEST_TYPE_FINDING.get(upload.test_type, FindingType.SAST)
    scanner = (item.scanner or upload.tool_vendor or upload.test_type)[:50]
    rule_id = item.rule_id or item.cve or item.cwe or item.vendor_issue_id
    return CanonicalObservation(
        source_record_key=f"manual:{upload.id}:{item.seq}",
        finding_type=finding_type,
        scanner=scanner,
        title=item.title[:500],
        raw_severity=item.severity,
        severity_source="manual" if not is_parsed(item) else "scanner",
        normalized_severity=item.severity,
        rule_id=rule_id,
        cwe=item.cwe,
        message=item.description,
        description=item.description,
        recommendation=item.recommendation,
        file_path=item.file_path,
        start_line=item.line,
        symbol=item.symbol,
        package_name=item.package_name,
        package_version=item.package_version,
        fixed_version=item.fixed_version,
        ecosystem=item.ecosystem,
        manifest_path=item.file_path if finding_type == FindingType.DEPENDENCY else None,
        endpoint=item.endpoint,
        http_method=item.http_method,
        parameter=item.parameter,
        semantic_signature=item.semantic_signature,
        secret_hmac=item.secret_hmac,
        evidence=dict(item.evidence or {}),
        raw_snapshot={"manual_upload": upload.id, "seq": item.seq, "extracted_by": item.extracted_by},
    )


def identity_of(
    item: ManualDraftItem, upload: ManualUpload, assets: Assets
) -> tuple[CanonicalObservation, Scope, Identity]:
    obs = to_observation(item, upload)
    scope = scope_for(obs, assets)
    ident = identify(obs, scope.key) if is_parsed(item) else manual_identity(item, obs, scope.key)
    return obs, scope, ident
