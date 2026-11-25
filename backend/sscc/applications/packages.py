"""Remediation packages (Spec 0010 §整改包下载, ADR 0023).

One Application per package with every current To do Finding of it (ADR 0035 D5). Content is assembled from the
stored Finding / Observation records: no repository code, no secrets (masked values only), no tokens. The ZIP
is written to the blob store and its SHA-256 recorded; every download is audited.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.analytics.dataset import AppInfo, Fact
from sscc.analytics.insights import finding_name, urgency_key
from sscc.analytics.runs import run_label
from sscc.domain import priority_of
from sscc.knowledge import kb
from sscc.models import Artifact, Observation, ScanRun
from sscc.reports.csv_safe import csv_cell
from sscc.timeutil import HKT

PACKAGE_VERSION = "2"
FILES = [
    "README.md",
    "findings.json",
    "findings.csv",
    "report-evidence/",
    "remediation-guide.md",
    "AI_PROMPT.md",
    "manifest.json",
]

TEXT: dict[str, dict[str, str]] = {
    "zh-CN": {
        "readme.title": "# SSCC 整改包",
        "app": "应用",
        "repo": "仓库",
        "workflows": "工作流",
        "runs": "来源运行",
        "generated": "生成时间",
        "count": "问题数量",
        "order": "## 建议处理顺序",
        "overdue": "（已逾期 {n} 天）",
        "use": "## 使用说明",
        "use.text": "本整改包只包含问题记录、脱敏证据和修复建议，不包含完整代码仓库、密钥或令牌。请只在公司批准的 AI 环境中使用 "
        "AI_PROMPT.md，并人工复核 AI 生成的修改、测试结果和安全影响。修复合并并部署后，下一次有效扫描不再报告该位置即自动完成，"
        "无需在 SSCC 上传材料。",
        "guide.title": "# 整改指南",
        "sev": "严重程度",
        "loc": "位置",
        "ref": "参考",
        "what": "这是什么问题",
        "risk": "有什么风险",
        "fix": "怎么修",
        "scope": "可能受影响范围",
        "accept": "怎样算修好",
        "tests": "建议执行的安全回归测试",
        "nokb": "知识库暂无说明，请参考扫描器原文：",
        "tests.dep": "运行依赖漏洞扫描（与 CI 相同的扫描器）确认该组件版本已升级，并运行受影响功能的回归测试。",
        "tests.code": "为修复的代码路径补充单元测试，覆盖恶意输入；重新运行 SAST 扫描确认该位置不再报告。",
        "tests.dast": "在 UAT 重新运行 DAST 基线扫描，确认该接口与参数不再报告。",
        "tests.secret": "确认旧密钥已作废并轮换；重新运行密钥扫描确认该文件不再包含密钥。",
        "tests.config": "重新构建镜像并运行配置扫描，确认该配置项已修复。",
        "tests.ai": "按审查描述补充越权 / 输入校验等安全测试，并重新运行 AI 审查。",
        "scope.text": "{app} · {loc}",
    },
    "en": {
        "readme.title": "# SSCC remediation package",
        "app": "Application",
        "repo": "Repository",
        "workflows": "Workflows",
        "runs": "Source runs",
        "generated": "Generated",
        "count": "Findings",
        "order": "## Suggested order",
        "overdue": " (overdue {n} d)",
        "use": "## How to use",
        "use.text": "This package holds Finding records, redacted evidence and fix guidance only - no repository code, secrets "
        "or tokens. Use AI_PROMPT.md only in a company-approved AI environment and review the generated changes, tests and "
        "security impact yourself. Once the fix is merged and deployed, the next valid scan that no longer reports the "
        "location closes it automatically; nothing needs to be uploaded to SSCC.",
        "guide.title": "# Remediation guide",
        "sev": "Severity",
        "loc": "Location",
        "ref": "Reference",
        "what": "What is this",
        "risk": "Why it matters",
        "fix": "How to fix",
        "scope": "Possible impact",
        "accept": "How it gets closed",
        "tests": "Suggested security regression tests",
        "nokb": "No knowledge-base entry; scanner text: ",
        "tests.dep": "Run the dependency scan used in CI to confirm the upgraded version, then regression-test the affected features.",
        "tests.code": "Add unit tests for the fixed code path with hostile input; re-run SAST to confirm the location is clean.",
        "tests.dast": "Re-run the UAT DAST baseline to confirm the endpoint and parameter are no longer reported.",
        "tests.secret": "Confirm the old secret is revoked and rotated; re-run the secret scan on the file.",
        "tests.config": "Rebuild the image and re-run the configuration scan to confirm the setting is fixed.",
        "tests.ai": "Add access-control / input-validation tests described by the review and re-run the AI review.",
        "scope.text": "{app} · {loc}",
    },
}

AI_PROMPT: dict[str, str] = {
    "zh-CN": "# 给 AI 编程助手的说明\n\n"
    "1. 先核对 findings.json 中每个问题的规则与位置，确认问题确实存在。\n"
    "2. 只修改修复所必需的代码，不做无关重构。\n"
    "3. 为每个修复补充或更新测试，并说明安全影响。\n"
    "4. 上下文不足时，只请求最少量的相关代码。\n"
    "5. 不要在输出中包含密钥、令牌或个人数据。\n",
    "en": "# Instructions for an AI coding assistant\n\n"
    "1. Verify each Finding's rule and location in findings.json before changing code.\n"
    "2. Change only the code required for the fix; no unrelated refactoring.\n"
    "3. Add or update tests for each fix and explain the security impact.\n"
    "4. If context is missing, ask for the smallest relevant code excerpt.\n"
    "5. Never include secrets, tokens or personal data in your output.\n",
}

SEV_LABEL = {
    "zh-CN": {"critical": "严重", "high": "高危", "medium": "中危", "low": "低危", "info": "信息"},
    "en": {"critical": "Critical", "high": "High", "medium": "Medium", "low": "Low", "info": "Info"},
}

_TEST_KEY = {
    "dep": "tests.dep",
    "code": "tests.code",
    "dast": "tests.dast",
    "secret": "tests.secret",
    "config": "tests.config",
    "ai": "tests.ai",
}


@dataclass
class BuiltPackage:
    data: bytes
    sha256: str
    file_name: str
    manifest: dict[str, Any]


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build(
    session: Session,
    app: AppInfo,
    facts: list[Fact],
    *,
    lang: str,
    generated_at: datetime,
    actor: str,
    audit_ref: str | None = None,
) -> BuiltPackage:
    t = TEXT[lang]
    items = sorted(facts, key=urgency_key)
    local = generated_at.astimezone(HKT)
    stamp = local.strftime("%Y-%m-%d %H:%M HKT")
    runs: dict[int, ScanRun] = {}
    for f in items:
        rid = f.finding.last_observed_run_id
        if rid and rid not in runs:
            run = session.get(ScanRun, rid)
            if run is not None:
                runs[rid] = run
    files: dict[str, bytes] = {}

    today = local.date()
    order_lines = []
    for i, f in enumerate(items, start=1):
        due = f.finding.due_date
        od = f" {t['overdue'].format(n=(today - due).days)}" if due and today > due else ""
        order_lines.append(
            f"{i}. {f.finding.key} · {SEV_LABEL[lang][f.severity]} · {finding_name(f, lang)}{od.rstrip()}"
        )
    readme = [
        t["readme.title"],
        "",
        f"- {t['app']}: {app.name}",
        f"- {t['repo']}: {app.repo or '—'}",
        f"- {t['workflows']}: " + " / ".join(f"{p.upper()} {wf.name}" for p, wf in app.workflows.items()),
        f"- {t['runs']}: " + ", ".join(run_label(r) for r in runs.values()),
        f"- {t['generated']}: {stamp}",
        f"- {t['count']}: {len(items)}",
        "",
        t["order"],
        "",
        *order_lines,
        "",
        t["use"],
        "",
        t["use.text"],
        "",
    ]
    files["README.md"] = "\n".join(readme).encode()

    rows = []
    for f in items:
        fd = f.finding
        run = runs.get(fd.last_observed_run_id or -1)
        rows.append(
            {
                "id": fd.key,
                "title": fd.title,
                "name": finding_name(f, lang),
                "severity": fd.severity,
                "priority": priority_of(fd.severity, app.priority_policy),
                "rule": fd.rule_id,
                "cve": kb.safe_cve(fd.cve),
                "location": fd.location,
                "first_seen": f.first_seen.astimezone(HKT).isoformat(),
                "last_seen": fd.last_seen_at.astimezone(HKT).isoformat(),
                "due": fd.due_date.isoformat() if fd.due_date else None,
                "sla_state": "overdue" if fd.due_date and today > fd.due_date else "open",
                "source_run": run_label(run) if run else None,
            }
        )
    files["findings.json"] = json.dumps(rows, ensure_ascii=False, indent=2).encode()
    buf = io.StringIO()
    cols = list(rows[0].keys()) if rows else ["id"]
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(cols)
    for r in rows:
        writer.writerow([csv_cell(r[c]) for c in cols])
    files["findings.csv"] = ("﻿" + buf.getvalue()).encode()

    for f in items:
        obs = session.scalars(
            select(Observation)
            .where(Observation.finding_id == f.id)
            .order_by(Observation.observed_at.desc())
            .limit(1)
        ).first()
        artifact = session.get(Artifact, obs.artifact_id) if obs else None
        run = runs.get(f.finding.last_observed_run_id or -1)
        evidence = {
            "finding": f.finding.key,
            "scanner": obs.scanner if obs else f.finding.scanner,
            "rule": f.finding.rule_id,
            "location": f.finding.location,
            "record": _redacted(obs.raw_snapshot if obs else {}),
            "evidence": _redacted(obs.evidence if obs else {}),
            "artifact": {"name": artifact.name, "sha256": artifact.sha256} if artifact else None,
            # Manual uploads (Spec 0016): the confirmed upload and the page of the original report.
            "manual": {"upload": run_label(run) if run else None, "report_page": obs.evidence_page}
            if obs is not None and obs.manual_upload_id is not None
            else None,
            "run": {
                "id": run_label(run),
                "dq_status": run.dq_status,
                "log_summary": [m.get("message") for m in (run.dq_messages or [])[:5]],
            }
            if run
            else None,
        }
        files[f"report-evidence/{f.finding.key}.json"] = json.dumps(
            evidence, ensure_ascii=False, indent=2, default=str
        ).encode()

    guide = [t["guide.title"], ""]
    for f in items:
        fd = f.finding
        expl = kb.explain(
            lang=lang,
            finding_type=fd.finding_type,
            rule_id=fd.rule_id,
            cve=fd.cve,
            category=fd.category,
            package=fd.package_name,
            package_version=fd.package_version,
            fixed_version=fd.fixed_version,
        )
        guide += [
            f"## {fd.key} · {finding_name(f, lang)}",
            "",
            f"- {t['sev']}: {SEV_LABEL[lang][fd.severity]}",
            f"- {t['loc']}: `{fd.location}`",
        ]
        cve = kb.safe_cve(fd.cve)
        if cve:
            guide.append(f"- {t['ref']}: {kb.NVD_URL.format(cve=cve)}")
        guide.append("")
        if expl.summary:
            guide += [f"**{t['what']}**", "", expl.summary, "", f"**{t['risk']}**", "", expl.risk or "", ""]
            if expl.fix:
                guide += [f"**{t['fix']}**", "", expl.fix, ""]
        else:
            guide += [f"{t['nokb']}{fd.title}", ""]
        guide += [
            f"**{t['scope']}**",
            "",
            t["scope.text"].format(app=app.name, loc=fd.location or "—"),
            "",
            f"**{t['accept']}**",
            "",
            expl.acceptance,
            "",
            f"**{t['tests']}**",
            "",
            t[_TEST_KEY.get(f.kind, "tests.code")],
            "",
        ]
    files["remediation-guide.md"] = "\n".join(guide).encode()
    files["AI_PROMPT.md"] = AI_PROMPT[lang].encode()

    manifest = {
        "version": PACKAGE_VERSION,
        "application": app.id,
        "generated_at": local.isoformat(),
        "generated_by": actor,
        "language": lang,
        "scope_revalidated": True,
        "finding_ids": [f.finding.key for f in items],
        "source_runs": [run_label(r) for r in runs.values()],
        "audit_event": audit_ref,
        "files": [{"path": name, "sha256": _sha(data)} for name, data in files.items()],
    }
    files["manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=2).encode()

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    blob = out.getvalue()
    name = f"sscc-{app.id}-remediation-{local.strftime('%Y%m%d-%H%M')}.zip"
    return BuiltPackage(blob, _sha(blob), name, manifest)


_SENSITIVE_KEYS = ("secret", "token", "password", "authorization", "cookie", "apikey", "api_key")


def _redacted(value: Any) -> Any:
    """Raw snapshots are already sanitised at parse time; drop anything that still looks like a credential."""
    if isinstance(value, dict):
        return {
            k: (
                "[redacted]"
                if any(s in str(k).lower() for s in _SENSITIVE_KEYS) and k != "masked_secret"
                else _redacted(v)
            )
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_redacted(v) for v in value]
    return value
