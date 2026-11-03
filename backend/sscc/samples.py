"""Synthetic scanner outputs shaped like the real tools' files.

Used for the golden regression fixtures (``tests/fixtures``), the local demo seed and UAT dry runs before
Phase 0 delivers real ``datafabric2`` artifacts. All secrets are obviously fake placeholders.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

SEMGREP_RULES: dict[str, dict[str, Any]] = {
    "python.lang.security.audit.formatted-sql-query.formatted-sql-query": {
        "level": "error",
        "cwe": "CWE-89: Improper Neutralization of Special Elements used in an SQL Command",
        "text": "Detected possible formatted SQL query. Use parameterized queries instead.",
        "help": "Use parameterised queries (cursor.execute(sql, params)) instead of string formatting.",
    },
    "python.lang.security.deserialization.pickle.avoid-pickle": {
        "level": "warning",
        "cwe": "CWE-502: Deserialization of Untrusted Data",
        "text": "Avoid using pickle, which is known to lead to code execution vulnerabilities.",
        "help": "Use a safe serialisation format such as JSON for untrusted data.",
    },
    "python.requests.security.disabled-cert-validation.disabled-cert-validation": {
        "level": "error",
        "cwe": "CWE-295: Improper Certificate Validation",
        "text": "Certificate verification has been explicitly disabled.",
        "help": "Remove verify=False and trust the corporate CA bundle instead.",
    },
    "python.lang.security.audit.subprocess-shell-true.subprocess-shell-true": {
        "level": "error",
        "cwe": "CWE-78: OS Command Injection",
        "text": "Found 'subprocess' function with 'shell=True'.",
        "help": "Pass an argument list and shell=False.",
    },
    "python.flask.security.audit.debug-enabled.debug-enabled": {
        "level": "warning",
        "cwe": "CWE-489: Active Debug Code",
        "text": "Detected Flask app with debug=True.",
        "help": "Never enable debug mode outside local development.",
    },
    "python.lang.security.audit.insecure-hash-algorithms.insecure-hash-algorithm-md5": {
        "level": "warning",
        "cwe": "CWE-327: Use of a Broken or Risky Cryptographic Algorithm",
        "text": "Detected MD5 hash algorithm which is considered insecure.",
        "help": "Use hashlib.sha256 or stronger.",
    },
    "python.jwt.security.unverified-jwt-decode.unverified-jwt-decode": {
        "level": "error",
        "cwe": "CWE-287: Improper Authentication",
        "text": "Detected JWT token decoded with 'verify=False'.",
        "help": "Always verify JWT signatures.",
    },
}

# (rule, file, line, snippet) - 13 results: the regression set where the HTML report showed 0.
SEMGREP_RESULTS: list[tuple[str, str, int, str]] = [
    (
        "python.lang.security.audit.formatted-sql-query.formatted-sql-query",
        "src/datafabric/ingest/loader.py",
        42,
        'cursor.execute(f"SELECT * FROM {table} WHERE batch_id = {batch_id}")',
    ),
    (
        "python.lang.security.audit.formatted-sql-query.formatted-sql-query",
        "src/datafabric/ingest/loader.py",
        88,
        'cursor.execute("DELETE FROM staging WHERE run = %s" % run_id)',
    ),
    (
        "python.lang.security.audit.formatted-sql-query.formatted-sql-query",
        "src/datafabric/api/reports.py",
        131,
        'conn.execute(f"SELECT * FROM report_{name}")',
    ),
    (
        "python.lang.security.deserialization.pickle.avoid-pickle",
        "src/datafabric/cache/store.py",
        23,
        "return pickle.loads(blob)",
    ),
    (
        "python.lang.security.deserialization.pickle.avoid-pickle",
        "src/datafabric/jobs/checkpoint.py",
        57,
        "state = pickle.load(handle)",
    ),
    (
        "python.requests.security.disabled-cert-validation.disabled-cert-validation",
        "src/datafabric/connectors/bloomberg.py",
        71,
        "requests.get(url, verify=False, timeout=30)",
    ),
    (
        "python.requests.security.disabled-cert-validation.disabled-cert-validation",
        "src/datafabric/connectors/refinitiv.py",
        39,
        "session.post(endpoint, json=body, verify=False)",
    ),
    (
        "python.lang.security.audit.subprocess-shell-true.subprocess-shell-true",
        "scripts/rebuild_index.py",
        18,
        "subprocess.run(cmd, shell=True, check=True)",
    ),
    (
        "python.lang.security.audit.subprocess-shell-true.subprocess-shell-true",
        "src/datafabric/jobs/export.py",
        102,
        "subprocess.call(f'gzip {path}', shell=True)",
    ),
    (
        "python.flask.security.audit.debug-enabled.debug-enabled",
        "src/datafabric/api/app.py",
        210,
        "app.run(host='0.0.0.0', debug=True)",
    ),
    (
        "python.lang.security.audit.insecure-hash-algorithms.insecure-hash-algorithm-md5",
        "src/datafabric/util/ids.py",
        9,
        "hashlib.md5(raw.encode()).hexdigest()",
    ),
    (
        "python.lang.security.audit.insecure-hash-algorithms.insecure-hash-algorithm-md5",
        "src/datafabric/cache/store.py",
        61,
        "key = hashlib.md5(payload).hexdigest()",
    ),
    (
        "python.jwt.security.unverified-jwt-decode.unverified-jwt-decode",
        "src/datafabric/api/auth.py",
        33,
        'jwt.decode(token, options={"verify_signature": False})',
    ),
]

TRIVY_VULNS: list[tuple[str, str, str, str, str, str, str]] = [
    # (cve, package, installed, fixed, severity, cvss, manifest)
    ("CVE-2024-35195", "requests", "2.31.0", "2.32.0", "MEDIUM", "5.6", "requirements.txt"),
    ("CVE-2024-6345", "setuptools", "68.0.0", "70.0.0", "HIGH", "8.8", "requirements.txt"),
    ("CVE-2023-50782", "cryptography", "41.0.4", "42.0.0", "HIGH", "7.5", "requirements.txt"),
    ("CVE-2024-34064", "jinja2", "3.1.3", "3.1.4", "MEDIUM", "5.4", "requirements.txt"),
    ("CVE-2024-22195", "jinja2", "3.1.2", "3.1.3", "MEDIUM", "6.1", "requirements.txt"),
    ("CVE-2024-1135", "gunicorn", "21.2.0", "22.0.0", "HIGH", "8.2", "requirements.txt"),
    ("CVE-2023-45803", "urllib3", "2.0.6", "2.0.7", "LOW", "4.2", "requirements.txt"),
    ("CVE-2024-28219", "pillow", "10.2.0", "10.3.0", "CRITICAL", "9.8", "requirements.txt"),
]

GITLEAKS_FINDINGS: list[tuple[str, str, int, str]] = [
    # Placeholders that do not match real credential formats (keeps SSCC's own secret scanning quiet).
    ("generic-api-key", "config/settings_uat.py", 12, "FAKE-SSCC-PLACEHOLDER-0001-NOT-A-SECRET"),
    ("generic-api-key", "deploy/helm/values-uat.yaml", 44, "FAKE-SSCC-PLACEHOLDER-0002-NOT-A-SECRET"),
]

ZAP_ALERTS: list[dict[str, Any]] = [
    {
        "pluginid": "10038",
        "alertRef": "10038-1",
        "alert": "Content Security Policy (CSP) Header Not Set",
        "riskcode": "2",
        "confidence": "3",
        "cweid": "693",
        "wascid": "15",
        "desc": "<p>Content Security Policy (CSP) is an added layer of security that helps to detect and mitigate XSS.</p>",
        "solution": "<p>Configure the web server to return the Content-Security-Policy header.</p>",
        "instances": [("GET", "/", ""), ("GET", "/datasets", ""), ("GET", "/datasets/4711", "")],
    },
    {
        "pluginid": "10011",
        "alertRef": "10011",
        "alert": "Cookie Without Secure Flag",
        "riskcode": "1",
        "confidence": "2",
        "cweid": "614",
        "wascid": "13",
        "desc": "<p>A cookie has been set without the secure flag.</p>",
        "solution": "<p>Set the Secure flag on all cookies.</p>",
        "instances": [("GET", "/login", "session")],
    },
    {
        "pluginid": "40018",
        "alertRef": "40018",
        "alert": "SQL Injection",
        "riskcode": "3",
        "confidence": "2",
        "cweid": "89",
        "wascid": "19",
        "desc": "<p>SQL injection may be possible.</p>",
        "solution": "<p>Use parameterised queries on the server side.</p>",
        "instances": [("GET", "/api/v1/datasets/4711/rows?filter=1&page=2", "filter")],
    },
    {
        "pluginid": "10021",
        "alertRef": "10021",
        "alert": "X-Content-Type-Options Header Missing",
        "riskcode": "1",
        "confidence": "2",
        "cweid": "693",
        "wascid": "15",
        "desc": "<p>The Anti-MIME-Sniffing header is not set.</p>",
        "solution": "<p>Set X-Content-Type-Options: nosniff.</p>",
        "instances": [("GET", "/static/app.js", "")],
    },
]

AI_FINDINGS: list[dict[str, Any]] = [
    {
        "id": "csf-001",
        "title": "Dataset export endpoint lacks tenant ownership check",
        "severity": "high",
        "confidence": 0.82,
        "category": "broken-access-control",
        "cwe": "CWE-639",
        "summary": "Any authenticated user can export another tenant's dataset by changing the dataset ID.",
        "rootCause": "export_dataset() loads by ID without comparing dataset.tenant_id to the caller's tenant.",
        "attackPath": "Authenticated user -> GET /api/v1/datasets/{id}/export -> unrestricted read.",
        "validation": "Traced from route to repository call; no tenant filter on the query path.",
        "recommendation": "Enforce tenant ownership in the repository layer and add a negative authorization test.",
        "rootControl": {"path": "src/datafabric/api/datasets.py", "startLine": 148, "endLine": 171},
        "fingerprint": "codex:7d1f0a-export-tenant-check",
    },
    {
        "id": "csf-002",
        "title": "Connector URL allows server-side request forgery",
        "severity": "critical",
        "confidence": 0.74,
        "category": "ssrf",
        "cwe": "CWE-918",
        "summary": "Connector test endpoint fetches arbitrary user-supplied URLs including internal metadata services.",
        "rootCause": "No allow-list or private-range check before requests.get(url).",
        "attackPath": "Owner role -> POST /api/v1/connectors/test {url: http://169.254.169.254/...}.",
        "validation": "URL flows from request body to requests.get without validation.",
        "recommendation": "Restrict connector hosts to an allow-list and block link-local/private ranges.",
        "rootControl": {"path": "src/datafabric/connectors/base.py", "startLine": 64, "endLine": 80},
        "fingerprint": "codex:91b2c4-connector-ssrf",
    },
    {
        "id": "csf-003",
        "title": "Unhandled exceptions return stack traces to clients",
        "severity": "low",
        "confidence": 0.9,
        "category": "information-exposure",
        "cwe": "CWE-209",
        "summary": "Debug error handler returns tracebacks in API responses.",
        "rootCause": "Global error handler renders traceback.format_exc() into JSON.",
        "attackPath": "Any client -> malformed request -> traceback disclosure.",
        "validation": "Handler registered unconditionally in create_app().",
        "recommendation": "Return a generic error body and log details server-side.",
        "rootControl": {"path": "src/datafabric/api/app.py", "startLine": 188, "endLine": 199},
        "fingerprint": "codex:c03e55-traceback-leak",
    },
]


def _hash(*parts: object) -> str:
    return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:32]


def semgrep_sarif(
    results: list[tuple[str, str, int, str]] | None = None,
    *,
    with_result_level: bool = False,
    strip_rule_defaults: bool = False,
) -> dict[str, Any]:
    results = SEMGREP_RESULTS if results is None else results
    used = sorted({r[0] for r in results})
    rules = []
    for rule_id in used:
        meta = SEMGREP_RULES[rule_id]
        rule: dict[str, Any] = {
            "id": rule_id,
            "name": rule_id,
            "shortDescription": {"text": f"Semgrep Finding: {rule_id}"},
            "fullDescription": {"text": meta["text"]},
            "help": {"text": meta["help"]},
            "properties": {
                "precision": "very-high",
                "tags": [meta["cwe"], "OWASP-A03:2021 - Injection", "security"],
            },
        }
        if not strip_rule_defaults:
            rule["defaultConfiguration"] = {"level": meta["level"]}
        rules.append(rule)
    sarif_results = []
    for rule_id, path, line, snippet in results:
        result: dict[str, Any] = {
            "ruleId": rule_id,
            "message": {"text": SEMGREP_RULES[rule_id]["text"]},
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {"uri": path, "uriBaseId": "%SRCROOT%"},
                        "region": {"startLine": line, "endLine": line, "snippet": {"text": snippet}},
                    }
                }
            ],
            "fingerprints": {"matchBasedId/v1": _hash(rule_id, path, snippet)},
            "properties": {},
        }
        if with_result_level:
            result["level"] = SEMGREP_RULES[rule_id]["level"]
        sarif_results.append(result)
    return {
        "$schema": "https://docs.oasis-open.org/sarif/sarif/v2.1.0/os/schemas/sarif-schema-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "Semgrep OSS", "semanticVersion": "1.85.0", "rules": rules}},
                "results": sarif_results,
                "invocations": [{"executionSuccessful": True}],
            }
        ],
    }


def trivy_sarif(vulns: list[tuple[str, str, str, str, str, str, str]] | None = None) -> dict[str, Any]:
    vulns = TRIVY_VULNS if vulns is None else vulns
    rules, results = [], []
    for idx, (cve, pkg, installed, fixed, sev, cvss, manifest) in enumerate(vulns):
        rules.append(
            {
                "id": cve,
                "name": "LanguageSpecificPackageVulnerability",
                "shortDescription": {"text": f"{pkg}: security advisory {cve}"},
                "fullDescription": {"text": f"Vulnerability {cve} in {pkg}."},
                "defaultConfiguration": {"level": "error" if sev in ("HIGH", "CRITICAL") else "warning"},
                "help": {"text": f"Upgrade {pkg} to {fixed}"},
                "properties": {
                    "precision": "very-high",
                    "security-severity": cvss,
                    "tags": ["vulnerability", "security", sev],
                },
            }
        )
        results.append(
            {
                "ruleId": cve,
                "ruleIndex": idx,
                "level": "error" if sev in ("HIGH", "CRITICAL") else "warning",
                "message": {
                    "text": f"Package: {pkg}\nInstalled Version: {installed}\nVulnerability {cve}\n"
                    f"Severity: {sev}\nFixed Version: {fixed}\nLink: [{cve}](https://avd.aquasec.com/nvd/{cve.lower()})"
                },
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": manifest, "uriBaseId": "ROOTPATH"},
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
            {
                "tool": {
                    "driver": {
                        "name": "Trivy",
                        "fullName": "Trivy Vulnerability Scanner",
                        "version": "0.54.1",
                        "rules": rules,
                    }
                },
                "results": results,
                "columnKind": "utf16CodeUnits",
            }
        ],
    }


def gitleaks_sarif(findings: list[tuple[str, str, int, str]] | None = None) -> dict[str, Any]:
    findings = GITLEAKS_FINDINGS if findings is None else findings
    rule_ids = sorted({f[0] for f in findings})
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "gitleaks",
                        "semanticVersion": "v8.18.4",
                        "rules": [
                            {"id": r, "name": r, "shortDescription": {"text": "Detected a Generic API Key"}}
                            for r in rule_ids
                        ],
                    }
                },
                "results": [
                    {
                        "ruleId": rule,
                        "message": {"text": f"{rule} has detected secret for file {path}."},
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": path},
                                    "region": {"startLine": line, "snippet": {"text": secret}},
                                }
                            }
                        ],
                        "partialFingerprints": {
                            "commitSha": "0" * 40,
                            "author": "ci",
                            "email": "ci@example.invalid",
                        },
                    }
                    for rule, path, line, secret in findings
                ],
            }
        ],
    }


def zap_json(
    alerts: list[dict[str, Any]] | None = None, base: str = "https://datafabric2-uat.example.internal"
) -> dict[str, Any]:
    alerts = ZAP_ALERTS if alerts is None else alerts
    return {
        "@programName": "ZAP",
        "@version": "2.15.0",
        "@generated": "Tue, 3 Nov 2026 02:10:00",
        "site": [
            {
                "@name": base,
                "@host": base.split("//")[1],
                "@port": "443",
                "@ssl": "true",
                "alerts": [
                    {
                        **{k: v for k, v in a.items() if k != "instances"},
                        "name": a["alert"],
                        "riskdesc": {"3": "High", "2": "Medium", "1": "Low", "0": "Informational"}[
                            a["riskcode"]
                        ],
                        "count": str(len(a["instances"])),
                        "instances": [
                            {"uri": base + path, "method": m, "param": p, "attack": "", "evidence": ""}
                            for m, path, p in a["instances"]
                        ],
                    }
                    for a in alerts
                ],
            }
        ],
    }


def codex_bundle(
    findings: list[dict[str, Any]] | None = None, *, sealed: bool = True, deferred: int = 0
) -> dict[str, bytes]:
    findings = AI_FINDINGS if findings is None else findings
    manifest = {
        "scan": {
            "scanId": "csc_demo",
            "mode": "standard",
            "target": "csop-ai/datafabric2",
            "toolVersion": "codex-security-1.4",
            **({"sealedAt": "2026-11-03T02:00:00Z"} if sealed else {}),
        }
    }
    coverage = {
        "mode": "repository",
        "inventoryStrategy": "repository",
        "complete": deferred == 0,
        "deferred": [{"id": f"d{i}", "reason": "time budget"} for i in range(deferred)],
        "resolvedDeferred": [],
    }
    return {
        "codex-security/findings.json": json.dumps({"schemaVersion": 1, "findings": findings}).encode(),
        "codex-security/scan-manifest.json": json.dumps(manifest).encode(),
        "codex-security/coverage.json": json.dumps(coverage).encode(),
        "codex-security/report.md": b"# Codex Security report\n\nHuman-readable summary (not a data source).\n",
    }


def zip_files(files: Mapping[str, bytes | str | dict[str, Any] | list[Any]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            if isinstance(content, dict | list):
                data = json.dumps(content, indent=1).encode()
            elif isinstance(content, str):
                data = content.encode()
            else:
                data = content
            archive.writestr(name, data)
    return buf.getvalue()


@dataclass
class RunSpec:
    run_id: int
    workflow_id: int
    run_number: int
    completed_at: datetime
    branch: str = "main"
    event: str = "schedule"
    conclusion: str = "success"
    sha: str | None = None

    def to_github(self, repo_full_name: str) -> dict[str, Any]:
        sha = self.sha or _hash("sha", self.run_id)[:40].ljust(40, "0")
        ts = self.completed_at.strftime("%Y-%m-%dT%H:%M:%SZ")
        return {
            "id": self.run_id,
            "workflow_id": self.workflow_id,
            "run_number": self.run_number,
            "run_attempt": 1,
            "event": self.event,
            "status": "completed",
            "conclusion": self.conclusion,
            "head_branch": self.branch,
            "head_sha": sha,
            "pull_requests": [{"number": 400 + self.run_number, "url": ""}]
            if self.event == "pull_request"
            else [],
            "actor": {"login": "datafabric2-ci"},
            "html_url": f"https://github.com/{repo_full_name}/actions/runs/{self.run_id}",
            "created_at": ts,
            "run_started_at": ts,
            "updated_at": ts,
        }
