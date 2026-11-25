"""Knowledge base and plain-language explanations (Spec 0011 §知识库与生成规则).

Entries live in ``entries/*.json`` (reviewed in pull requests, maintained by Security Admin). Matching order:
CVE → Rule ID → component (package) → Finding-type template (dependencies only). No match gives
``source = "fallback"``: the UI shows the scanner text and 「暂无说明」. Nothing here calls an external model.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from sscc.domain import FindingType

ENTRIES_DIR = Path(__file__).parent / "entries"
LANGS = ("zh-CN", "en")
CVE_PATTERN = re.compile(r"^CVE-\d{4}-\d{4,}$")
NVD_URL = "https://nvd.nist.gov/vuln/detail/{cve}"

# Finding type → display kind (also the 「类型」 hotspot dimension and the 「扫描类型」 filter).
TYPE_KIND: dict[str, str] = {
    FindingType.DEPENDENCY: "dep",
    FindingType.SAST: "code",
    FindingType.AI_REVIEW: "ai",
    FindingType.SECRET: "secret",
    FindingType.DAST: "dast",
    FindingType.PENTEST: "pentest",
}
KINDS = ("dep", "code", "ai", "secret", "config", "dast", "pentest")

ACCEPTANCE: dict[str, str] = {
    "zh-CN": "修复合并并部署后，下一次有效扫描不再报告这个位置，系统会自动把它移到「已完成」，不需要在 SSCC 上传材料。",
    "en": "Once the fix is merged and deployed, the next valid scan stops reporting this location and SSCC moves it "
    "to Done automatically. There is nothing to upload.",
}
ACCEPTANCE_DEP: dict[str, str] = {
    "zh-CN": "依赖清单中 {pkg} 的版本需要达到 {fixed} 或以上。",
    "en": "The dependency manifest must pin {pkg} at {fixed} or later.",
}
DEP_TEMPLATE: dict[str, dict[str, str]] = {
    "name": {"zh-CN": "{pkg} 存在已知漏洞", "en": "Vulnerable {pkg}"},
    "summary": {
        "zh-CN": "项目依赖的组件 {pkg} {ver} 存在已公开的安全漏洞（{advisory}）。",
        "en": "The dependency {pkg} {ver} has a published vulnerability ({advisory}).",
    },
    "risk": {
        "zh-CN": "攻击者可能利用该组件的漏洞影响使用它的服务，具体影响见公告。",
        "en": "Attackers may exploit the vulnerable component in the services that use it; see the advisory.",
    },
    "fix": {
        "zh-CN": "把 {pkg} 升级到 {fixed} 或以上版本，并重新生成依赖锁定文件。",
        "en": "Upgrade {pkg} to {fixed} or later and regenerate the lock file.",
    },
}


def lang_of(value: str | None) -> str:
    """``Accept-Language`` → ``zh-CN`` (default, ADR 0024) or ``en``."""
    if not value:
        return "zh-CN"
    first = value.split(",")[0].strip().lower()
    return "en" if first.startswith("en") else "zh-CN"


@dataclass(frozen=True)
class Entry:
    key: str
    kind: str
    name: dict[str, str]
    summary: dict[str, str]
    risk: dict[str, str]
    fix: dict[str, str]
    package: str | None = None
    ecosystem: str | None = None
    affected_version: str | None = None
    fixed_version: str | None = None
    raw_title: str | None = None
    default_severity: str | None = None
    references: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()


@dataclass
class Explanation:
    source: str  # kb | template | fallback
    kb_key: str | None
    kind: str
    name: str | None
    summary: str | None
    risk: str | None
    fix: str | None
    acceptance: str
    references: list[str] = field(default_factory=list)
    package: str | None = None
    fixed_version: str | None = None


def _entry(raw: dict[str, Any]) -> Entry:
    for text_field in ("name", "summary", "risk", "fix"):
        if set(raw[text_field]) != set(LANGS):
            raise ValueError(f"knowledge entry {raw['key']}: {text_field} must have zh-CN and en")
    return Entry(
        key=raw["key"],
        kind=raw["kind"],
        name=raw["name"],
        summary=raw["summary"],
        risk=raw["risk"],
        fix=raw["fix"],
        package=raw.get("package"),
        ecosystem=raw.get("ecosystem"),
        affected_version=raw.get("affected_version"),
        fixed_version=raw.get("fixed_version"),
        raw_title=raw.get("raw_title"),
        default_severity=raw.get("default_severity"),
        references=tuple(raw.get("references") or ()),
        aliases=tuple(raw.get("aliases") or ()),
    )


@lru_cache(maxsize=1)
def load() -> dict[str, Entry]:
    index: dict[str, Entry] = {}
    for path in sorted(ENTRIES_DIR.glob("*.json")):
        for raw in json.loads(path.read_text(encoding="utf-8")):
            entry = _entry(raw)
            for key in (entry.key, *entry.aliases):
                index[key.lower()] = entry
    return index


def by_package() -> dict[str, Entry]:
    return {e.package.lower(): e for e in load().values() if e.package}


def lookup(*, cve: str | None, rule_id: str | None, package: str | None) -> Entry | None:
    index = load()
    if cve and (hit := index.get(cve.lower())):
        return hit
    if rule_id:
        rid = rule_id.lower()
        if hit := index.get(rid):
            return hit
        # Semgrep registry IDs: python.lang.security.audit.formatted-sql-query.formatted-sql-query
        if hit := index.get(rid.rsplit(".", 1)[-1]):
            return hit
    if package and (hit := by_package().get(package.lower())):
        return hit
    return None


def safe_cve(value: str | None) -> str | None:
    return value if value and CVE_PATTERN.match(value) else None


def kind_of(finding_type: str, category: str | None, entry: Entry | None) -> str:
    if entry is not None:
        return entry.kind
    if category and "misconfig" in category.lower():
        return "config"
    return TYPE_KIND.get(finding_type, "code")


def _fill(text: str, **values: str | None) -> str:
    out = text
    for key, value in values.items():
        out = out.replace("{" + key + "}", value or "")
    return re.sub(r"\s{2,}", " ", out).strip()


def explain(
    *,
    lang: str,
    finding_type: str,
    rule_id: str | None,
    cve: str | None,
    category: str | None,
    package: str | None,
    package_version: str | None,
    fixed_version: str | None,
) -> Explanation:
    entry = lookup(
        cve=cve, rule_id=rule_id, package=package if finding_type == FindingType.DEPENDENCY else None
    )
    acceptance = ACCEPTANCE[lang]
    cve_ok = safe_cve(cve)
    refs = [NVD_URL.format(cve=cve_ok)] if cve_ok else []
    if entry is not None and (
        finding_type != FindingType.DEPENDENCY or entry.key.lower() == (cve or "").lower()
    ):
        ver = package_version or entry.affected_version
        fixed = fixed_version or entry.fixed_version
        if entry.kind == "dep" and entry.package and fixed:
            acceptance = f"{acceptance} {_fill(ACCEPTANCE_DEP[lang], pkg=entry.package, fixed=fixed)}"
        return Explanation(
            source="kb",
            kb_key=entry.key,
            kind=entry.kind,
            name=entry.name[lang],
            summary=_fill(entry.summary[lang], ver=ver),
            risk=entry.risk[lang],
            fix=entry.fix[lang],
            acceptance=acceptance,
            references=refs or list(entry.references),
            package=entry.package,
            fixed_version=fixed,
        )
    if finding_type == FindingType.DEPENDENCY and package:
        fixed = fixed_version or (entry.fixed_version if entry else None)
        values = {
            "pkg": package,
            "ver": package_version or "",
            "fixed": fixed or "—",
            "advisory": cve or rule_id or "",
        }
        if fixed:
            acceptance = f"{acceptance} {_fill(ACCEPTANCE_DEP[lang], pkg=package, fixed=fixed)}"
        return Explanation(
            source="template",
            kb_key=None,
            kind="dep",
            name=_fill(DEP_TEMPLATE["name"][lang], **values),
            summary=_fill(DEP_TEMPLATE["summary"][lang], **values),
            risk=DEP_TEMPLATE["risk"][lang],
            fix=_fill(DEP_TEMPLATE["fix"][lang], **values) if fixed else None,
            acceptance=acceptance,
            references=refs,
            package=package,
            fixed_version=fixed,
        )
    return Explanation(
        source="fallback",
        kb_key=None,
        kind=kind_of(finding_type, category, None),
        name=None,
        summary=None,
        risk=None,
        fix=None,
        acceptance=acceptance,
        references=refs,
    )


def short_name(
    *, lang: str, finding_type: str, rule_id: str | None, cve: str | None, package: str | None, title: str
) -> str:
    """Knowledge-base short name for lists (Chinese mode shows it; the scanner text stays the ``title``)."""
    entry = lookup(
        cve=cve, rule_id=rule_id, package=package if finding_type == FindingType.DEPENDENCY else None
    )
    if entry is not None and (
        finding_type != FindingType.DEPENDENCY or entry.key.lower() == (cve or "").lower()
    ):
        return entry.name[lang]
    if finding_type == FindingType.DEPENDENCY and package:
        return _fill(DEP_TEMPLATE["name"][lang], pkg=package)
    return title
