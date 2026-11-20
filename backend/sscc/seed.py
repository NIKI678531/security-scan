"""Seed the database.

    sscc-seed --registry registry/datafabric2.json   # load an Application Registry document (real onboarding)
    sscc-seed --demo                                 # dev/test only: synthetic history for the v2 pages

The demo builds scanner files (SARIF, ZAP JSON, Codex Security bundles) for every Run and pushes them
through the real ingestion pipeline with time pinned to the Run, so Findings, Scan Series bindings, To do /
Done cycles, SLA dates and anomalies are all produced by production code paths. Dates follow the prototype's
timeline (docs/design/prototype/index.html), shifted so that its snapshot day is today.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import random
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc import samples
from sscc.audit import service as audit
from sscc.config import Environment, get_settings
from sscc.db import get_sessionmaker
from sscc.domain import Role
from sscc.identity.principal import REMINDER_SERVICE, Principal
from sscc.ingestion.blobstore import get_blob_store
from sscc.ingestion.pipeline import Pipeline, import_local_run
from sscc.knowledge import kb
from sscc.models import Application, Finding, Repository, UserRole, Workflow
from sscc.models import Environment as EnvModel
from sscc.ownership.service import set_owners, upsert_person
from sscc.registry import ensure_holidays, load_registry_file
from sscc.timeutil import HKT, frozen_time, utcnow

log = logging.getLogger("sscc.seed")

PROTOTYPE_DAY = date(2026, 11, 18)
INSTALLATION_ID = 51_234_567
ADMIN = Principal(
    oid="local:niki.li@csopasset.com",
    name="Niki Li",
    email="niki.li@csopasset.com",
    active_role=Role.DASHBOARD_ADMIN,
    scope_all=True,
)

PEOPLE: dict[str, tuple[str, str]] = {
    # oid suffix → (name, email)
    "niki": ("Niki Li", "niki.li@csopasset.com"),
    "grace": ("Grace Ho", "grace.ho@example.invalid"),
    "kelvin": ("Kelvin Ng", "kelvin.ng@example.invalid"),
    "daniel": ("Daniel Chan", "daniel.chan@example.invalid"),
    "jeremy": ("Jeremy Lu", "jeremy.lu@example.invalid"),
    "john": ("John Wang", "john.wang@example.invalid"),
    "priya": ("Priya Nair", "priya.nair@example.invalid"),
    "lincoln": ("Lincoln Lin", "lincoln.lin@example.invalid"),
    "chenxu": ("Chenxu Wang", "chenxu.wang@example.invalid"),
    "jairus": ("Jairus Chan", "jairus.chan@example.invalid"),
    "himper": ("Himper He", "himper.he@example.invalid"),
    "liang": ("Liang Chen", "liang.chen@example.invalid"),
    "amy": ("Amy Li", "amy.li@example.invalid"),
    "bright": ("Bright Chen", "bright.chen@example.invalid"),
    "mandy": ("Mandy Wu", "mandy.wu@example.invalid"),
    "oscar": ("Oscar Lam", "oscar.lam@example.invalid"),
}
FIXED_OIDS = {
    "niki": "local:niki.li@csopasset.com",
    "grace": "00000000-0000-4000-8000-00000000a001",
    "kelvin": "00000000-0000-4000-8000-00000000a002",
    "daniel": "00000000-0000-4000-8000-00000000b001",
    "priya": "00000000-0000-4000-8000-00000000b003",
}


def oid_of(key: str) -> str:
    return (
        FIXED_OIDS.get(key)
        or f"00000000-0000-4000-8000-{int(hashlib.sha256(key.encode()).hexdigest()[:10], 16) % 10**12:012d}"
    )


@dataclass
class AppSpec:
    id: str
    name: str
    owners: list[str]
    importance: str
    lang: str
    onboarded_at: str | None
    host: str = ""
    cadence: dict[str, int] = field(default_factory=lambda: {"ci": 24, "uat": 24, "cd": 168})
    workflows: dict[str, str] = field(default_factory=dict)


APPS: list[AppSpec] = [
    AppSpec(
        "datafabric2",
        "Datafabric2",
        ["daniel"],
        "critical",
        "python",
        "2026-03-02",
        "datafabric2-uat.example.internal",
        {"ci": 24, "uat": 24, "cd": 168},
        {"ci": "CI Security Build Pipeline", "uat": "Daily UAT Security Scan", "cd": "Release Security Gate"},
    ),
    AppSpec(
        "intelligence-hub",
        "Intelligence Hub",
        ["jeremy", "john"],
        "high",
        "python",
        "2026-04-13",
        "ihub-uat.example.internal",
        {"ci": 24, "uat": 24, "cd": 24},
        {"ci": "Security CI", "uat": "UAT DAST", "cd": "Release Scan"},
    ),
    AppSpec(
        "gold-bar",
        "Gold Bar management system",
        ["priya"],
        "medium",
        "node",
        "2026-05-04",
        "goldbar-uat.example.internal",
        {"ci": 24, "uat": 24, "cd": 168},
        {"ci": "Gold Bar CI", "uat": "Gold Bar UAT", "cd": "Production Release Scan"},
    ),
    AppSpec(
        "new-bight",
        "New Bight system",
        ["lincoln"],
        "high",
        "java",
        "2026-05-18",
        "newbight-uat.example.internal",
        {"ci": 24, "uat": 24, "cd": 168},
        {"ci": "Java Security CI", "uat": "UAT ZAP Baseline", "cd": "Release Gate"},
    ),
    AppSpec(
        "csop-website",
        "CSOP Website",
        ["chenxu"],
        "high",
        "php",
        "2026-06-01",
        "www-uat.example.internal",
        {"ci": 24, "uat": 24, "cd": 168},
        {"ci": "Website CI Scan", "uat": "Website DAST", "cd": "Website Release Scan"},
    ),
    AppSpec(
        "business-hub-portal",
        "Business Hub Portal",
        ["jairus"],
        "medium",
        "java",
        "2026-06-15",
        "bizhub-uat.example.internal",
        {"ci": 24, "uat": 24, "cd": 168},
        {"ci": "Portal CI", "uat": "Portal UAT Scan", "cd": "Portal Release Gate"},
    ),
    AppSpec("business-hub-report", "Business Hub report", ["himper"], "medium", "java", None),
    AppSpec(
        "oms",
        "OMS",
        ["liang"],
        "critical",
        "java",
        "2026-05-25",
        "oms-uat.example.internal",
        {"ci": 24, "uat": 24, "cd": 168},
        {"ci": "OMS Security CI", "uat": "OMS UAT Scan", "cd": "OMS Release Gate"},
    ),
    AppSpec(
        "pma",
        "PMA",
        ["liang"],
        "medium",
        "python",
        "2026-07-06",
        "pma-uat.example.internal",
        {"ci": 24, "uat": 24, "cd": 168},
        {"ci": "PMA CI", "uat": "PMA UAT", "cd": "PMA Release"},
    ),
    AppSpec(
        "advisory-mini",
        "投顾小程序",
        ["amy"],
        "high",
        "node",
        "2026-07-20",
        "advisory-uat.example.internal",
        {"ci": 24, "uat": 24, "cd": 168},
        {"ci": "Mini Program CI", "uat": "Mini Program DAST", "cd": "Mini Program Release"},
    ),
    AppSpec(
        "csop-oa",
        "CSOP OA",
        ["amy"],
        "medium",
        "java",
        "2026-06-22",
        "oa-uat.example.internal",
        {"ci": 24, "uat": 24, "cd": 72},
        {"ci": "OA CI", "uat": "OA UAT Scan", "cd": "OA Release Gate"},
    ),
    AppSpec(
        "sales-hub",
        "Sales Hub",
        ["bright"],
        "medium",
        "node",
        "2026-08-17",
        "saleshub-uat.example.internal",
        {"ci": 24, "uat": 24, "cd": 168},
        {"ci": "Sales Hub CI", "uat": "Sales Hub UAT", "cd": "Sales Hub Release"},
    ),
    AppSpec("research-flow", "ResearchFlow", ["jeremy", "john"], "medium", "python", None),
]

# datafabric2 hand-written set (prototype F-000001 … F-000032): (rule, found, resolved, location, extra)
DF2: list[tuple[str, str, str | None, str, dict[str, Any]]] = [
    (
        "CVE-2024-28219",
        "2026-09-03",
        None,
        "requirements.txt",
        {"processing": True, "eta": "2026-11-21", "note": "已在分支 fix/pillow-10.3 升级，等待 UAT 回归。"},
    ),
    ("unverified-jwt-decode", "2026-09-25", None, "src/datafabric/api/auth.py:33", {"processing": True}),
    ("CC-002", "2026-10-05", None, "src/datafabric/connectors/base.py:64", {}),
    ("subprocess-shell-true", "2026-09-03", None, "scripts/rebuild_index.py:18", {}),
    ("formatted-sql-query", "2026-09-03", None, "src/datafabric/ingest/loader.py:88", {"processing": True}),
    ("formatted-sql-query", "2026-09-03", None, "src/datafabric/api/reports.py:131", {}),
    ("disabled-cert-validation", "2026-09-03", None, "src/datafabric/connectors/bloomberg.py:71", {}),
    ("disabled-cert-validation", "2026-09-03", None, "src/datafabric/connectors/refinitiv.py:39", {}),
    ("CVE-2024-6345", "2026-09-03", None, "requirements.txt", {}),
    ("CVE-2023-50782", "2026-09-03", None, "requirements.txt", {}),
    ("avoid-pickle", "2026-09-03", None, "src/datafabric/jobs/checkpoint.py:57", {}),
    ("CVE-2024-35195", "2026-09-03", None, "requirements.txt", {}),
    ("10038-1", "2026-09-07", None, "GET https://datafabric2-uat.example.internal/", {}),
    ("CVE-2024-1135", "2026-11-06", None, "requirements.txt", {}),
    ("CVE-2024-34064", "2026-11-12", None, "requirements.txt", {"processing": True}),
    ("avoid-pickle", "2026-09-03", "2026-11-10", "src/datafabric/cache/store.py:23", {}),
    ("generic-api-key", "2026-09-03", "2026-09-08", "config/settings_uat.py:12", {}),
    ("formatted-sql-query", "2026-07-14", "2026-10-28", "src/datafabric/api/positions.py:57", {}),
    ("CVE-2023-30861", "2026-06-20", "2026-08-15", "requirements.txt", {}),
    ("subprocess-shell-true", "2026-05-12", "2026-07-02", "scripts/export_nav.py:41", {}),
    ("10035", "2026-06-03", "2026-11-14", "GET https://datafabric2-uat.example.internal/login", {}),
    ("disabled-cert-validation", "2026-04-20", "2026-06-30", "src/datafabric/connectors/wind.py:22", {}),
    ("CVE-2024-35195", "2026-08-02", "2026-11-03", "services/scheduler/requirements.txt", {}),
]
OTHERS: list[tuple[str, str, str, str | None, str, dict[str, Any]]] = [
    (
        "intelligence-hub",
        "oauth-wildcard-redirect",
        "2026-11-08",
        None,
        "src/auth/oauth.ts:84",
        {"processing": True, "eta": "2026-11-21"},
    ),
    ("intelligence-hub", "CIS-4.1", "2026-11-10", None, "deploy/Dockerfile:2", {}),
    (
        "intelligence-hub",
        "CVE-2025-27152",
        "2026-11-02",
        "2026-11-16",
        "web/package-lock.json",
        {"note": "Updated dependency"},
    ),
    (
        "gold-bar",
        "AUTHZ-EXPORT-01",
        "2026-11-11",
        None,
        "src/api/export.ts:112",
        {"processing": True, "eta": "2026-11-23"},
    ),
    (
        "gold-bar",
        "cookie-secure-flags",
        "2026-11-12",
        None,
        "GET https://goldbar-uat.example.internal/session",
        {},
    ),
    (
        "gold-bar",
        "verbose-error",
        "2026-11-01",
        "2026-11-15",
        "GET https://goldbar-uat.example.internal/portfolio",
        {},
    ),
]
GEN: dict[str, list[tuple[str, int, int]]] = {
    "intelligence-hub": [
        ("CVE-2024-28219", 1, 0),
        ("CVE-2024-35195", 1, 1),
        ("formatted-sql-query", 1, 1),
        ("CVE-2024-21538", 1, 0),
        ("10038-1", 1, 0),
        ("DS001", 1, 0),
    ],
    "gold-bar": [
        ("CVE-2024-45590", 1, 0),
        ("CVE-2022-24999", 1, 1),
        ("10202", 1, 0),
        ("10038-1", 0, 1),
        ("CVE-2024-29041", 1, 0),
    ],
    "new-bight": [
        ("CVE-2021-44228", 1, 0),
        ("CVE-2022-42889", 1, 1),
        ("xxe-documentbuilderfactory", 2, 0),
        ("tainted-sql-string", 1, 1),
        ("10038-1", 1, 0),
        ("cookie-secure-flags", 0, 1),
        ("CIS-4.1", 1, 0),
        ("CVE-2023-44487", 1, 0),
    ],
    "csop-website": [
        ("CVE-2024-4577", 1, 0),
        ("unserialize-use", 2, 0),
        ("formatted-sql-query", 2, 1),
        ("10038-1", 1, 0),
        ("cookie-secure-flags", 1, 0),
        ("10202", 2, 1),
        ("10035", 1, 0),
        ("verbose-error", 1, 1),
        ("10098", 1, 0),
    ],
    "business-hub-portal": [
        ("CVE-2022-22965", 1, 0),
        ("CVE-2024-38816", 1, 0),
        ("CVE-2025-27152", 1, 0),
        ("CVE-2024-45590", 1, 1),
        ("tainted-sql-string", 1, 0),
        ("10038-1", 1, 1),
        ("generic-api-key", 0, 1),
    ],
    "oms": [
        ("CVE-2021-44228", 2, 1),
        ("CVE-2022-22965", 1, 0),
        ("xxe-documentbuilderfactory", 1, 1),
        ("tainted-sql-string", 2, 0),
        ("CVE-2023-44487", 1, 1),
        ("CVE-2022-42889", 1, 0),
        ("CIS-4.1", 1, 0),
        ("DS001", 1, 0),
        ("aws-access-token", 1, 0),
    ],
    "pma": [
        ("CVE-2024-28219", 1, 1),
        ("CVE-2024-6345", 1, 0),
        ("avoid-pickle", 1, 0),
        ("disabled-cert-validation", 1, 1),
        ("CVE-2024-1135", 1, 0),
    ],
    "advisory-mini": [
        ("CVE-2025-27152", 1, 1),
        ("CVE-2024-21538", 1, 0),
        ("CVE-2024-29041", 1, 0),
        ("10038-1", 1, 0),
        ("cookie-secure-flags", 1, 0),
        ("10035", 1, 1),
    ],
    "csop-oa": [
        ("CVE-2021-44228", 1, 1),
        ("CVE-2024-4577", 1, 0),
        ("unserialize-use", 1, 0),
        ("xxe-documentbuilderfactory", 1, 0),
        ("CVE-2024-38816", 1, 0),
        ("10202", 1, 0),
        ("10038-1", 1, 1),
        ("generic-api-key", 1, 0),
    ],
    "sales-hub": [
        ("CVE-2025-27152", 1, 0),
        ("CVE-2022-24999", 1, 0),
        ("CVE-2024-45590", 0, 1),
        ("DS001", 1, 0),
        ("10035", 1, 0),
    ],
}
UNKNOWN_DAST = {"10098": ("Cross-Domain Misconfiguration", "medium")}
MANIFEST = {"pip": "requirements.txt", "npm": "package-lock.json", "maven": "pom.xml", "php": "Dockerfile"}
CODE_PATHS = {
    "python": ["src/{m}/api/{f}.py", "src/{m}/services/{f}.py", "src/{m}/jobs/{f}.py"],
    "java": [
        "src/main/java/com/csop/{m}/web/{F}Controller.java",
        "src/main/java/com/csop/{m}/service/{F}Service.java",
        "src/main/java/com/csop/{m}/xml/{F}Parser.java",
    ],
    "php": ["app/Http/Controllers/{F}Controller.php", "app/Services/{F}Service.php", "public/{f}.php"],
    "node": ["src/routes/{f}.ts", "src/services/{f}.ts", "src/api/{f}.ts"],
}
NOUNS = [
    "report",
    "export",
    "login",
    "order",
    "client",
    "profile",
    "upload",
    "search",
    "settings",
    "account",
    "position",
    "fund",
]
DAST_PATHS = [
    "",
    "login",
    "api/orders",
    "portal/home",
    "report/export",
    "account/settings",
    "api/users",
    "help",
]
SEV_SCORE = {"critical": "9.5", "high": "8.1", "medium": "5.6", "low": "3.1"}
CWE = {
    "formatted-sql-query": "CWE-89",
    "tainted-sql-string": "CWE-89",
    "subprocess-shell-true": "CWE-78",
    "disabled-cert-validation": "CWE-295",
    "avoid-pickle": "CWE-502",
    "unverified-jwt-decode": "CWE-347",
    "oauth-wildcard-redirect": "CWE-601",
    "xxe-documentbuilderfactory": "CWE-611",
    "unserialize-use": "CWE-502",
}
RULE_PREFIX = {
    "python": "python.lang.security.audit",
    "java": "java.lang.security.audit",
    "php": "php.lang.security",
    "node": "javascript.express.security",
}
ZAP_RISK = {"critical": "3", "high": "3", "medium": "2", "low": "1"}
ZAP_CWE = {
    "10038-1": "693",
    "10202": "352",
    "10035": "319",
    "cookie-secure-flags": "614",
    "verbose-error": "209",
    "10098": "264",
}


@dataclass
class FSpec:
    app: str
    rule: str
    kind: str
    severity: str
    found: date
    resolved: date | None
    location: str
    pipeline: str
    seed: str
    extra: dict[str, Any] = field(default_factory=dict)


def shift_days() -> int:
    return (utcnow().astimezone(HKT).date() - PROTOTYPE_DAY).days


def d(value: str, shift: int) -> date:
    return date.fromisoformat(value) + timedelta(days=shift)


def rule_meta(rule: str) -> tuple[str, str, kb.Entry | None]:
    entry = kb.load().get(rule.lower())
    if entry is not None:
        return entry.kind, entry.default_severity or "medium", entry
    if rule in UNKNOWN_DAST:
        return "dast", UNKNOWN_DAST[rule][1], None
    return "code", "medium", None


def pipeline_for(kind: str) -> str:
    return "uat" if kind == "dast" else ("cd" if kind in ("ai", "config") else "ci")


def build_specs(shift: int) -> list[FSpec]:
    specs: list[FSpec] = []

    def add(app: str, rule: str, found: date, resolved: date | None, loc: str, extra: dict[str, Any]) -> None:
        kind, sev, _ = rule_meta(rule)
        specs.append(
            FSpec(
                app,
                rule,
                kind,
                sev,
                found,
                resolved,
                loc,
                pipeline_for(kind),
                f"{app}:{rule}:{loc}:{found}",
                extra,
            )
        )

    for rule, found_s, resolved_s, loc, extra in DF2:
        add("datafabric2", rule, d(found_s, shift), d(resolved_s, shift) if resolved_s else None, loc, extra)
    for app_id, rule, found_s, resolved_s, loc, extra in OTHERS:
        add(app_id, rule, d(found_s, shift), d(resolved_s, shift) if resolved_s else None, loc, extra)
    today = PROTOTYPE_DAY + timedelta(days=shift)
    for ai, app in enumerate(APPS):
        spec = GEN.get(app.id)
        if not spec or not app.onboarded_at:
            continue
        rng = random.Random(1000 + ai * 31)
        start = max(d(app.onboarded_at, shift), today - timedelta(days=200))
        used_locs: set[tuple[str, str]] = set()
        manifest_n: dict[str, int] = {}
        dast_n: dict[str, int] = {}
        for rule, open_n, done_n in spec:
            kind, _sev, entry = rule_meta(rule)
            for i in range(open_n + done_n):
                done = i >= open_n
                span = (today - timedelta(days=2) - start).days
                found = today - timedelta(days=2 + int((rng.random() ** 1.7) * span))
                resolved = None
                if done:
                    lo = found + timedelta(days=4)
                    room = max(1, (today - timedelta(days=1) - lo).days)
                    resolved = min(
                        lo + timedelta(days=int(rng.random() * min(room, 70))), today - timedelta(days=1)
                    )
                    if resolved <= found:
                        resolved = found + timedelta(days=1)
                if kind == "dep":
                    eco = entry.ecosystem if entry and entry.ecosystem else "pip"
                    base = MANIFEST[eco]
                    if eco == "npm" and app.lang != "node":
                        base = "web/" + base
                    n = manifest_n.get(rule, 0)
                    manifest_n[rule] = n + 1
                    loc = base if n == 0 else f"modules/{NOUNS[n % len(NOUNS)]}/{base.split('/')[-1]}"
                elif kind == "dast":
                    n = dast_n.get(rule, 0)
                    dast_n[rule] = n + 1
                    loc = f"GET https://{app.host}/{DAST_PATHS[n % len(DAST_PATHS)]}"
                elif kind == "config":
                    loc = f"deploy/Dockerfile:{1 + int(rng.random() * 14)}"
                elif kind == "secret":
                    loc = (
                        rng.choice(["config/application-uat.yml", "config/settings.py", ".env.example"])
                        + f":{2 + int(rng.random() * 40)}"
                    )
                else:
                    lang = (
                        "php"
                        if rule == "unserialize-use"
                        else (
                            "java"
                            if rule in ("xxe-documentbuilderfactory", "tainted-sql-string")
                            else app.lang
                        )
                    )
                    while True:
                        noun = rng.choice(NOUNS)
                        path = rng.choice(CODE_PATHS[lang]).format(
                            m=app.id.split("-")[0], f=noun, F=noun.capitalize()
                        )
                        if (rule, path) not in used_locs:
                            used_locs.add((rule, path))
                            break
                    loc = f"{path}:{12 + int(rng.random() * 180)}"
                work: dict[str, Any] = {"processing": True} if not done and rng.random() < 0.3 else {}
                add(app.id, rule, found, resolved, loc, work)
    return specs


# --------------------------------------------------------------------------- scanner documents


def _digest(*parts: object) -> str:
    return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()


def _split_loc(loc: str) -> tuple[str, int]:
    path, _, line = loc.partition(":")
    return path, int(line) if line.isdigit() else 1


def semgrep_doc(items: list[FSpec], lang_of: dict[str, str]) -> dict[str, Any]:
    rules: dict[str, dict[str, Any]] = {}
    results = []
    for f in items:
        entry = kb.load().get(f.rule.lower())
        rid = f"{RULE_PREFIX[lang_of[f.app]]}.{f.rule}.{f.rule}"
        raw = entry.raw_title if entry and entry.raw_title else f.rule
        tags = ["security"] + ([CWE[f.rule] + ": weakness"] if f.rule in CWE else [])
        rules[rid] = {
            "id": rid,
            "name": rid,
            "shortDescription": {"text": raw},
            "fullDescription": {"text": raw},
            "help": {"text": entry.fix["en"] if entry else ""},
            "defaultConfiguration": {"level": "error" if f.severity in ("critical", "high") else "warning"},
            "properties": {"tags": tags, "security-severity": SEV_SCORE[f.severity]},
        }
        path, line = _split_loc(f.location)
        snippet = f"{f.rule}({_digest(f.seed)[:12]})"
        results.append(
            {
                "ruleId": rid,
                "message": {"text": raw},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": path},
                            "region": {"startLine": line, "endLine": line, "snippet": {"text": snippet}},
                        }
                    }
                ],
                "fingerprints": {"matchBasedId/v1": _digest("match", f.seed)[:32]},
                "properties": {"security-severity": SEV_SCORE[f.severity]},
            }
        )
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "Semgrep OSS",
                        "semanticVersion": "1.183.0",
                        "rules": list(rules.values()),
                    }
                },
                "results": results,
                "invocations": [{"executionSuccessful": True}],
            }
        ],
    }


def trivy_doc(items: list[FSpec], *, config: bool) -> dict[str, Any]:
    rules = []
    results = []
    for idx, f in enumerate(items):
        entry = kb.load().get(f.rule.lower())
        sev = f.severity.upper()
        if config:
            rules.append(
                {
                    "id": f.rule,
                    "name": "Misconfiguration",
                    "shortDescription": {"text": entry.raw_title if entry and entry.raw_title else f.rule},
                    "properties": {"tags": ["misconfiguration", sev]},
                }
            )
            path, line = _split_loc(f.location)
            results.append(
                {
                    "ruleId": f.rule,
                    "ruleIndex": idx,
                    "level": "error",
                    "message": {"text": entry.raw_title if entry and entry.raw_title else f.rule},
                    "locations": [
                        {
                            "physicalLocation": {
                                "artifactLocation": {"uri": path},
                                "region": {
                                    "startLine": line,
                                    "endLine": line,
                                    "snippet": {"text": f"{f.rule}:{path}"},
                                },
                            }
                        }
                    ],
                    "fingerprints": {"trivy/v1": _digest("cfg", f.seed)[:32]},
                }
            )
            continue
        pkg = entry.package if entry and entry.package else "unknown"
        installed = entry.affected_version if entry and entry.affected_version else "0.0.1"
        fixed = entry.fixed_version if entry and entry.fixed_version else "0.0.2"
        rules.append(
            {
                "id": f.rule,
                "name": "LanguageSpecificPackageVulnerability",
                "shortDescription": {"text": f"{pkg}: security advisory {f.rule}"},
                "properties": {
                    "tags": ["vulnerability", "security", sev],
                    "security-severity": SEV_SCORE[f.severity],
                },
            }
        )
        results.append(
            {
                "ruleId": f.rule,
                "ruleIndex": idx,
                "level": "error",
                "message": {
                    "text": f"Package: {pkg}\nInstalled Version: {installed}\nVulnerability {f.rule}\nSeverity: {sev}\nFixed Version: {fixed}\nLink: [{f.rule}](https://avd.aquasec.com/nvd/{f.rule.lower()})"
                },
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": f.location},
                            "region": {"startLine": 1, "endLine": 1},
                        }
                    }
                ],
            }
        )
    return {
        "version": "2.1.0",
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "runs": [
            {"tool": {"driver": {"name": "Trivy", "version": "0.54.1", "rules": rules}}, "results": results}
        ],
    }


def gitleaks_doc(items: list[FSpec]) -> dict[str, Any]:
    results = []
    for f in items:
        path, line = _split_loc(f.location)
        secret = f"FAKE-{_digest('secret', f.seed)[:24]}"
        results.append(
            {
                "ruleId": f.rule,
                "message": {"text": f"{f.rule} has detected secret for file {path}."},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": path},
                            "region": {"startLine": line, "snippet": {"text": secret}},
                        }
                    }
                ],
                "properties": {"security-severity": SEV_SCORE[f.severity]},
            }
        )
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "gitleaks",
                        "semanticVersion": "v8.18.4",
                        "rules": [{"id": r, "name": r} for r in sorted({f.rule for f in items})],
                    }
                },
                "results": results,
            }
        ],
    }


def zap_doc(items: list[FSpec], host: str) -> dict[str, Any]:
    alerts: dict[str, dict[str, Any]] = {}
    for f in items:
        entry = kb.load().get(f.rule.lower())
        name = entry.raw_title if entry and entry.raw_title else UNKNOWN_DAST.get(f.rule, (f.rule, ""))[0]
        alert = alerts.setdefault(
            f.rule,
            {
                "pluginid": f.rule.split("-")[0] if f.rule[0].isdigit() else "10000",
                "alertRef": f.rule,
                "alert": name,
                "name": name,
                "riskcode": ZAP_RISK[f.severity],
                "confidence": "2",
                "cweid": ZAP_CWE.get(f.rule, "16"),
                "desc": f"<p>{name}</p>",
                "solution": "<p>See SSCC guidance.</p>",
                "instances": [],
            },
        )
        method, _, url = f.location.partition(" ")
        alert["instances"].append({"uri": url, "method": method, "param": "", "attack": "", "evidence": ""})
    for a in alerts.values():
        a["count"] = str(len(a["instances"]))
        a["riskdesc"] = {"3": "High", "2": "Medium", "1": "Low"}[a["riskcode"]]
    return {
        "@programName": "ZAP",
        "@version": "2.15.0",
        "@generated": "demo",
        "site": [
            {
                "@name": f"https://{host}",
                "@host": host,
                "@port": "443",
                "@ssl": "true",
                "alerts": list(alerts.values()),
            }
        ],
    }


def codex_files(items: list[FSpec]) -> dict[str, bytes]:
    findings = []
    for f in items:
        entry = kb.load().get(f.rule.lower())
        path, line = _split_loc(f.location)
        findings.append(
            {
                "id": f.rule,
                "title": entry.raw_title if entry and entry.raw_title else f.rule,
                "severity": f.severity,
                "category": "access-control" if "AUTHZ" in f.rule else "ssrf",
                "location": {"path": path, "startLine": line},
                "fingerprint": f"codex:{_digest('ai', f.seed)[:16]}",
                "summary": entry.summary["en"] if entry else "",
            }
        )
    return samples.codex_bundle(findings)


# --------------------------------------------------------------------------- demo


@dataclass
class RunPlan:
    at: datetime
    conclusion: str = "success"
    variant: str = "ok"  # ok | none (no artifact) | unsupported | partial | failed


class Demo:
    def __init__(self, session: Session):
        self.session = session
        self.settings = get_settings()
        self.pipeline = Pipeline(session, self.settings, get_blob_store(self.settings))
        self.shift = shift_days()
        self.today = PROTOTYPE_DAY + timedelta(days=self.shift)
        self.run_seq = 17_000_000_200
        self.repos: dict[str, Repository] = {}
        self.workflows: dict[tuple[str, str], Workflow] = {}

    def at(self, day: date, hh: int, mm: int = 0) -> datetime:
        return datetime.combine(day, time(hh, mm), tzinfo=HKT).astimezone(UTC)

    # ---------------------------------------------------------------- registry
    def people(self) -> None:
        for key, (name, email) in PEOPLE.items():
            upsert_person(
                self.session, oid_of(key), name, email, source="local" if key == "niki" else "registry"
            )
        for key, role in (
            ("niki", Role.DASHBOARD_ADMIN),
            ("grace", Role.SECURITY_ADMIN),
            ("kelvin", Role.IT_HEAD),
        ):
            if not self.session.scalars(
                select(UserRole).where(UserRole.person_oid == oid_of(key), UserRole.role == role)
            ).first():
                self.session.add(UserRole(person_oid=oid_of(key), role=role, granted_by="seed"))
        self.session.flush()

    def applications(self) -> None:
        for i, spec in enumerate(APPS):
            app = self.session.get(Application, spec.id)
            if app is None:
                app = Application(id=spec.id, name=spec.name, importance=spec.importance, status="active")
                self.session.add(app)
            if spec.onboarded_at:
                app.onboarding_status, app.tracking_mode = "onboarded", "official"
                app.onboarded_at = self.at(d(spec.onboarded_at, self.shift), 10)
            self.session.flush()
            with frozen_time(
                self.at(d(spec.onboarded_at, self.shift), 9)
                if spec.onboarded_at
                else utcnow() - timedelta(days=30)
            ):
                set_owners(self.session, ADMIN, app, [oid_of(k) for k in spec.owners], source="seed")
            repo = Repository(
                installation_id=INSTALLATION_ID,
                github_repo_id=900_000_000 + i,
                org="csop-ai",
                name=spec.id,
                default_branch="main",
                application_id=spec.id,
            )
            self.session.add(repo)
            self.session.flush()
            self.repos[spec.id] = repo
            if not spec.onboarded_at:
                continue
            env = EnvModel(application_id=spec.id, name="UAT", type="uat", base_url=f"https://{spec.host}")
            self.session.add(env)
            self.session.flush()
            for j, (pipe, artifact) in enumerate(
                (("ci", "ci-security-reports"), ("uat", "uat-dast-report"), ("cd", "release-security-report"))
            ):
                wf = Workflow(
                    repository_id=repo.id,
                    github_workflow_id=310_000_000 + i * 10 + j,
                    name=spec.workflows[pipe],
                    path=f".github/workflows/{pipe}-security.yml",
                    pipeline=pipe,
                    expected_cadence_hours=spec.cadence[pipe],
                    required=True,
                    environment_id=env.id if pipe != "ci" else None,
                    expected_artifacts=[artifact],
                )
                self.session.add(wf)
                self.session.flush()
                self.workflows[(spec.id, pipe)] = wf
        self.session.commit()

    # ---------------------------------------------------------------- runs
    def plans(self, spec: AppSpec, pipe: str, findings: list[FSpec]) -> list[RunPlan]:
        assert spec.onboarded_at
        start = d(spec.onboarded_at, self.shift)
        hour = {"ci": 9, "uat": 0, "cd": 18}[pipe]
        days: set[date] = set()
        day = start
        while day <= self.today:
            days.add(day)
            day += timedelta(days=7)
        step = {24: 1, 72: 3}.get(spec.cadence[pipe], 7)
        for k in range(0, 22, step):
            days.add(self.today - timedelta(days=k) if pipe != "cd" else self.today - timedelta(days=1 + k))
        for f in findings:
            days.add(f.found)
            if f.resolved:
                days.add(f.resolved)
        days = {x for x in days if start <= x <= self.today}
        overrides: dict[str, tuple[date | None, RunPlan | None]] = {
            "intelligence-hub:cd": (self.today - timedelta(days=5), None),
            "csop-oa:cd": (self.today - timedelta(days=9), None),
        }
        cutoff, _ = overrides.get(f"{spec.id}:{pipe}", (None, None))
        if cutoff is not None:
            days = {x for x in days if x <= cutoff}
        plans = [
            RunPlan(self.at(x, hour, 0 if pipe != "ci" else 10 * (x.toordinal() % 5))) for x in sorted(days)
        ]
        latest_variant = {
            "datafabric2:uat": ("success", "partial"),
            "csop-website:ci": ("failure", "none"),
            "oms:ci": ("success", "unsupported"),
            "new-bight:uat": ("success", "none"),
        }.get(f"{spec.id}:{pipe}")
        if latest_variant and plans:
            plans[-1].conclusion, plans[-1].variant = latest_variant
            if spec.id == "csop-website":
                plans[-1].at = self.at(self.today - timedelta(days=1), 21, 10)
            if spec.id == "oms":
                plans[-1].at = self.at(self.today, 9, 30)
            if spec.id == "new-bight":
                plans[-1].at = self.at(self.today - timedelta(days=1), 23, 0)
        if spec.id == "datafabric2" and pipe == "ci" and len(plans) > 4:
            plans[-4].variant = "failed"
        return plans

    def artifacts(self, spec: AppSpec, pipe: str, present: list[FSpec], variant: str) -> dict[str, bytes]:
        lang_of = {a.id: a.lang for a in APPS}
        if variant == "none":
            return {}
        files: dict[str, Any] = {}
        if pipe == "ci":
            sem = semgrep_doc([f for f in present if f.kind in ("code",)], lang_of)
            if variant == "unsupported":
                sem["version"] = "2.0.0"
            if variant == "failed":
                sem["runs"][0]["invocations"] = [{"executionSuccessful": False}]
            files["semgrep.sarif"] = sem
            files["trivy-dependencies.sarif"] = trivy_doc(
                [f for f in present if f.kind == "dep"], config=False
            )
            files["gitleaks.sarif"] = gitleaks_doc([f for f in present if f.kind == "secret"])
            name = "ci-security-reports"
        elif pipe == "uat":
            zap = zap_doc([f for f in present if f.kind == "dast"], spec.host)
            if variant == "partial" and zap["site"][0]["alerts"]:
                zap["site"][0]["alerts"][0]["instances"].append({"uri": "", "method": "GET", "param": ""})
            elif variant == "partial":
                zap["site"][0]["alerts"] = [
                    {"alertRef": "10038-1", "alert": "CSP", "riskcode": "2", "instances": [{"uri": ""}]}
                ]
            files["zap-report.json"] = zap
            name = "uat-dast-report"
        else:
            files["trivy-config.sarif"] = trivy_doc([f for f in present if f.kind == "config"], config=True)
            for path, data in codex_files([f for f in present if f.kind == "ai"]).items():
                files[path] = data
            name = "release-security-report"
        return {name: samples.zip_files(files)}

    def run(self, spec: AppSpec, pipe: str, plan: RunPlan, present: list[FSpec]) -> None:
        repo = self.repos[spec.id]
        wf = self.workflows[(spec.id, pipe)]
        self.run_seq += 1
        completed = plan.at
        data = {
            "id": self.run_seq,
            "run_number": self.run_seq % 10_000,
            "run_attempt": 1,
            "event": "schedule" if pipe == "uat" else ("workflow_dispatch" if pipe == "cd" else "push"),
            "status": "completed",
            "conclusion": plan.conclusion,
            "head_branch": "main",
            "head_sha": _digest("sha", self.run_seq)[:40],
            "created_at": (completed - timedelta(minutes=14)).isoformat().replace("+00:00", "Z"),
            "run_started_at": (completed - timedelta(minutes=13)).isoformat().replace("+00:00", "Z"),
            "updated_at": completed.isoformat().replace("+00:00", "Z"),
            "html_url": f"https://github.com/csop-ai/{spec.id}/actions/runs/{self.run_seq}",
            "display_title": f"{wf.name} #{self.run_seq % 10_000}",
            "jobs": [{"name": "scan", "conclusion": plan.conclusion}],
        }
        with frozen_time(completed + timedelta(minutes=45)):
            import_local_run(self.pipeline, repo, wf, data, self.artifacts(spec, pipe, present, plan.variant))

    def history(self, specs: list[FSpec]) -> None:
        for spec in APPS:
            if not spec.onboarded_at:
                continue
            for pipe in ("ci", "uat", "cd"):
                mine = [f for f in specs if f.app == spec.id and f.pipeline == pipe]
                for plan in self.plans(spec, pipe, mine):
                    day = plan.at.astimezone(HKT).date()
                    present = [f for f in mine if f.found <= day and (f.resolved is None or f.resolved > day)]
                    self.run(spec, pipe, plan, present)
            log.info("seeded runs for %s", spec.id)

    # ---------------------------------------------------------------- work fields and audit history
    def work_fields(self, specs: list[FSpec]) -> None:
        rows = self.session.scalars(select(Finding)).all()
        by_loc = {
            (f.application_id, (f.location or "").split(" (")[-1].rstrip(")"), f.rule_id or ""): f
            for f in rows
        }
        for s in specs:
            if not s.extra:
                continue
            target = None
            for f in rows:
                if f.application_id != s.app or f.state != "to_do":
                    continue
                rid = (f.rule_id or "").lower()
                if s.rule.lower() not in (rid, rid.rsplit(".", 1)[-1], (f.cve or "").lower()):
                    continue
                if s.location.split(":")[0] in (f.location or "") or s.location in (f.location or ""):
                    target = f
                    break
            if target is None:
                continue
            owner = next((o for o in target.application.owners), None)
            actor = Principal(
                oid=owner.person_oid if owner else ADMIN.oid,
                name=owner.person.display_name if owner else ADMIN.name,
                active_role=Role.APPLICATION_OWNER,
            )
            before = {
                "processing": target.processing,
                "expected_completion": target.expected_completion,
                "work_note": target.work_note,
            }
            target.processing = bool(s.extra.get("processing"))
            if s.extra.get("eta"):
                target.expected_completion = d(s.extra["eta"], self.shift)
            if s.extra.get("note"):
                target.work_note = s.extra["note"]
            with frozen_time(utcnow() - timedelta(hours=random.Random(s.seed).randint(2, 200))):
                audit.record(
                    self.session,
                    actor,
                    "finding.work_updated",
                    "finding",
                    target.id,
                    application_id=target.application_id,
                    before=before,
                    after={"processing": target.processing},
                    details={
                        "finding": target.key,
                        "changes": {
                            "processing": {"before": before["processing"], "after": target.processing}
                        },
                    },
                )
        del by_loc
        self.session.commit()

    def audit_history(self) -> None:
        rng = random.Random(20261118)
        apps = [a for a in APPS if a.onboarded_at]
        people = {
            k: Principal(oid=oid_of(k), name=PEOPLE[k][0], email=PEOPLE[k][1], active_role=r)
            for k, r in (
                ("grace", Role.SECURITY_ADMIN),
                ("kelvin", Role.IT_HEAD),
                ("niki", Role.DASHBOARD_ADMIN),
                ("daniel", Role.APPLICATION_OWNER),
                ("jeremy", Role.APPLICATION_OWNER),
                ("amy", Role.APPLICATION_OWNER),
                ("priya", Role.APPLICATION_OWNER),
            )
        }
        findings = self.session.scalars(select(Finding)).all()
        for back in range(13, -1, -1):
            day = self.today - timedelta(days=back)
            weekend = day.weekday() >= 5
            for _ in range(rng.randint(0, 1) if weekend else rng.randint(3, 6)):
                at = self.at(day, 9 + rng.randint(0, 8), rng.randint(0, 5) * 10)
                if at > utcnow():
                    continue
                cat = rng.choices(
                    ["access", "work", "package", "export", "notify", "replay"],
                    [0.3, 0.3, 0.12, 0.12, 0.1, 0.06],
                )[0]
                with frozen_time(at):
                    self._audit_one(cat, rng, people, apps, findings)
        self.session.commit()

    def _audit_one(
        self,
        cat: str,
        rng: random.Random,
        people: dict[str, Principal],
        apps: list[AppSpec],
        findings: Sequence[Finding],
    ) -> None:
        if cat == "access":
            who = people[rng.choice(["grace", "daniel", "amy", "priya", "jeremy", "kelvin"])]
            if rng.random() < 0.7:
                audit.record(
                    self.session, who, "auth.signed_in", "session", None, details={"auth_mode": "entra"}
                )
            else:
                audit.record(
                    self.session,
                    people["grace"],
                    "me.role_switched",
                    "person",
                    people["grace"].oid,
                    details={"from": "it_head", "to": "security_admin"},
                )
        elif cat == "work":
            f = rng.choice(findings)
            owner = f.application.owners[0] if f.application.owners else None
            if rng.random() < 0.5 and owner is not None:
                who = Principal(
                    oid=owner.person_oid, name=owner.person.display_name, active_role=Role.APPLICATION_OWNER
                )
                audit.record(
                    self.session,
                    who,
                    "finding.work_updated",
                    "finding",
                    f.id,
                    application_id=f.application_id,
                    details={"finding": f.key},
                )
            else:
                p = rng.choice(["P0", "P1", "P2"])
                audit.record(
                    self.session,
                    people["grace"],
                    "finding.priority_changed",
                    "finding",
                    f.id,
                    application_id=f.application_id,
                    details={
                        "finding": f.key,
                        "changes": {"business_priority": {"before": None, "after": p}},
                    },
                )
        elif cat == "package":
            spec = rng.choice(apps)
            owner_key = spec.owners[0]
            who = Principal(
                oid=oid_of(owner_key), name=PEOPLE[owner_key][0], active_role=Role.APPLICATION_OWNER
            )
            n = rng.randint(1, 6)
            audit.record(
                self.session,
                who,
                "package.downloaded",
                "remediation_package",
                None,
                application_id=spec.id,
                details={"findings": n, "application": spec.name},
            )
        elif cat == "export":
            if rng.random() < 0.5:
                audit.record(
                    self.session,
                    people["grace"],
                    "export.findings",
                    "export",
                    None,
                    details={"rows": rng.randint(20, 90), "format": "csv"},
                )
            else:
                audit.record(
                    self.session, people["kelvin"], "export.report", "export", None, details={"format": "pdf"}
                )
        elif cat == "notify":
            spec = rng.choice(apps)
            audit.record(
                self.session,
                REMINDER_SERVICE,
                "notification.sent",
                "notification",
                None,
                application_id=spec.id,
                details={"event": "sla_due_soon", "subject": f"Due-soon reminder for {spec.name}"},
            )
        else:
            spec = rng.choice(apps)
            audit.record(
                self.session,
                people["niki"],
                "scan_run.replay_requested",
                "scan_run",
                None,
                application_id=spec.id,
                details={
                    "reason": "re-parse after parser update",
                    "run": f"RUN-{self.run_seq - rng.randint(1, 400)}",
                },
            )


def seed_demo(session: Session) -> dict[str, int]:
    settings = get_settings()
    if settings.environment not in (Environment.DEV, Environment.TEST):
        raise SystemExit("--demo is only allowed in dev/test environments")
    if session.scalar(select(Application.id).limit(1)) is not None:
        raise SystemExit("database is not empty; create a new database file before seeding the demo")
    ensure_holidays(session)
    demo = Demo(session)
    demo.people()
    demo.applications()
    specs = build_specs(demo.shift)
    demo.history(specs)
    demo.work_fields(specs)
    demo.audit_history()
    findings = session.scalars(select(Finding)).all()
    return {"applications": len(APPS), "findings": len(findings), "runs": demo.run_seq - 17_000_000_200}


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(prog="sscc-seed")
    parser.add_argument("--registry", type=Path, help="load an Application Registry JSON document")
    parser.add_argument("--demo", action="store_true", help="dev/test only: synthetic v2 history")
    args = parser.parse_args(argv)
    with get_sessionmaker()() as session:
        if args.registry:
            print(json.dumps({"loaded": load_registry_file(session, args.registry)}))
        if args.demo:
            print(json.dumps(seed_demo(session)))
        if not args.registry and not args.demo:
            parser.print_help()
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
