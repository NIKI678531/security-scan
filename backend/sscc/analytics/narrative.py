"""Evidence-cited narrative text (Spec 0011 §知识库与生成规则, ADR 0024).

Sentences are deterministic templates over computed facts - never an external model. Each sentence is a list
of typed segments (text, number, Application / Finding / Run reference, code, drill-down query) so the UI can
render links without HTML, plus ``citations`` pointing at the records the sentence is based on. Text is
returned in the caller's language (``Accept-Language``); IDs are language-independent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

Segment = dict[str, Any]

TEMPLATES: dict[str, dict[str, str]] = {
    "zh-CN": {
        "ai.lead": "全公司 {apps} 个已接入应用共有 {todo} 个待整改问题（严重 {c}、高危 {h}），其中 {o} 个已逾期；风险最集中在 {top}，最常见的是{type}问题。",
        "ai.lead.one": "{app} 共有 {todo} 个待整改问题（严重 {c}、高危 {h}），其中 {o} 个已逾期；最常见的是{type}问题。",
        "ai.lead.none": "当前筛选下没有待整改问题。",
        "ai.change": "本期新增 {nw} 个、完成 {dn} 个，待整改{dir}，当前共 {todo} 个。",
        "ai.dir.up": "净增 {n} 个",
        "ai.dir.down": "净减 {n} 个",
        "ai.dir.flat": "持平",
        "ai.watch": "{app} 风险最高：{todo} 个待整改，含 {c} 个严重、{o} 个已逾期，最久的已逾期 {d} 天。",
        "ai.watch.noOverdue": "{app} 风险最高：{todo} 个待整改，含 {c} 个严重，目前没有逾期。",
        "ai.concentrate": "{name}在 {apps} 个应用重复出现，共 {n} 个待整改。{fix}",
        "ai.next.anomaly": "先排查 {app} 的{kind}，这批结果暂不计入统计；再优先处理 {n} 个已逾期的严重和高危问题。",
        "ai.next.plain": "优先处理 {n} 个已逾期的严重和高危问题，其中 {f} 逾期最久。",
        "ai.next.none": "没有逾期的严重或高危问题，按到期日推进即可。",
        "ai.blind.both": "{pending} 尚未接入扫描，{stale} 的流水线长时间未运行；这些范围的风险目前无法确认。",
        "ai.blind.pendingOnly": "{pending} 尚未接入扫描，这些应用的风险目前无法确认。",
        "ai.blind.staleOnly": "{stale} 的流水线长时间未运行，最新风险无法确认。",
        "ai.blind.none": "所有应用都已接入，扫描按时运行。",
        "ai.partial": "部分结果不可用：{list}，相关数字未计入。",
        "hs.lead": "{name}在 {apps} 个应用重复出现，共 {n} 个待整改，近 4 周{trend}，适合统一修复或统一沟通。",
        "hs.trend.up": "增加 {n} 个",
        "hs.trend.down": "减少 {n} 个",
        "hs.trend.flat": "没有变化",
        "an.lead": "{apps} 个应用的扫描需要排查：{parts}。这些结果暂不计入统计。",
        "an.part": "{n} 处{kind}",
        "ai.app.lead": "{app} 当前有 {todo} 个待整改，其中 {o} 个已逾期{crit}。",
        "ai.app.crit": "、{c} 个严重",
        "ai.app.dep": "{n} 个是依赖组件漏洞，升级 {pkgs} 即可一并关闭。",
        "ai.app.code": "{n} 个是代码问题，集中在 {mod}。",
        "ai.app.first": "建议先处理 {f}：{name}。",
        "ai.app.none": "{app} 目前没有待整改问题。最近一次完成：{f}。",
        "ai.app.noneEver": "{app} 目前没有待整改问题。",
        "fs.concLead": "{k} 类问题在多个应用重复出现，共 {n} 个待整改（占 {p}），其中 {o} 个已逾期。",
        "fs.concNone": "当前筛选下没有在多个应用重复出现的问题。",
        "fs.blindLead2": "{parts}，这些范围的风险目前无法确认。",
        "fs.part.pending": "{n} 个应用未接入",
        "fs.part.stale": "{n} 条流水线超期未运行",
        "fs.part.uncounted": "{n} 次扫描结果未计入",
        "fs.blindNone": "所有应用都已接入，扫描按时运行，结果都已计入。",
        "opp.lead": "{where} 共 {n} 处待整改。{fix}",
        "an.staleText": "上次运行在 {d} 天前，预期每{c}运行一次。",
        "an.staleNever": "接入后还没有运行记录，预期每{c}运行一次。",
    },
    "en": {
        "ai.lead": "{apps} onboarded applications carry {todo} open Findings ({c} Critical, {h} High), {o} of them overdue. Risk concentrates in {top}; {type} issues are the most common.",
        "ai.lead.one": "{app} has {todo} open Findings ({c} Critical, {h} High), {o} of them overdue; {type} issues are the most common.",
        "ai.lead.none": "No open Findings under the current filters.",
        "ai.change": "{nw} new and {dn} done this period; open Findings {dir}, now {todo}.",
        "ai.dir.up": "up {n}",
        "ai.dir.down": "down {n}",
        "ai.dir.flat": "unchanged",
        "ai.watch": "{app} carries the most risk: {todo} open, {c} Critical, {o} overdue; the oldest is {d} days late.",
        "ai.watch.noOverdue": "{app} carries the most risk: {todo} open, {c} Critical, none overdue.",
        "ai.concentrate": "{name} repeats across {apps} applications with {n} open. {fix}",
        "ai.next.anomaly": "Investigate the {kind} in {app} first; that batch is not counted. Then work the {n} overdue Critical and High Findings.",
        "ai.next.plain": "Work the {n} overdue Critical and High Findings first; {f} is the most overdue.",
        "ai.next.none": "No overdue Critical or High Findings; keep working to due dates.",
        "ai.blind.both": "Not onboarded to scanning: {pending}. Pipelines for {stale} have not run recently. Risk in these areas can't be confirmed.",
        "ai.blind.pendingOnly": "Not onboarded to scanning: {pending}. Their risk can't be confirmed.",
        "ai.blind.staleOnly": "Pipelines for {stale} have not run recently; their latest risk can't be confirmed.",
        "ai.blind.none": "All applications are onboarded and scanning on schedule.",
        "ai.partial": "Some results are unavailable: {list}; their numbers are excluded.",
        "hs.lead": "{name} repeats across {apps} applications with {n} open, {trend} over 4 weeks — a candidate for one coordinated fix.",
        "hs.trend.up": "up {n}",
        "hs.trend.down": "down {n}",
        "hs.trend.flat": "unchanged",
        "an.lead": "Scans in {apps} applications need attention: {parts}. These results are not counted.",
        "an.part": "{n} × {kind}",
        "ai.app.lead": "{app} has {todo} open Findings, {o} overdue{crit}.",
        "ai.app.crit": ", {c} Critical",
        "ai.app.dep": "{n} are vulnerable dependencies; upgrading {pkgs} closes them together.",
        "ai.app.code": "{n} are code issues, concentrated in {mod}.",
        "ai.app.first": "Start with {f}: {name}.",
        "ai.app.none": "{app} has no open Findings. Most recently done: {f}.",
        "ai.app.noneEver": "{app} has no open Findings.",
        "fs.concLead": "{k} issues repeat across applications: {n} To do ({p}), {o} of them overdue.",
        "fs.concNone": "No issue repeats across applications under the current filters.",
        "fs.blindLead2": "{parts}; risk there can't be confirmed yet.",
        "fs.part.pending": "{n} applications not onboarded",
        "fs.part.stale": "{n} pipelines overdue to run",
        "fs.part.uncounted": "{n} scan results not counted",
        "fs.blindNone": "Every application is onboarded, scanning on schedule and counted.",
        "opp.lead": "{n} open across {where}. {fix}",
        "an.staleText": "Last ran {d} days ago; expected every {c}.",
        "an.staleNever": "No run since onboarding; expected every {c}.",
    },
}

WORDS: dict[str, dict[str, str]] = {
    "zh-CN": {
        "kind.dep": "依赖组件",
        "kind.code": "代码",
        "kind.ai": "AI 审查",
        "kind.secret": "密钥泄露",
        "kind.config": "配置与容器",
        "kind.dast": "运行时（DAST）",
        "an.n.failed": "扫描失败",
        "an.n.stale": "流水线长时间未运行",
        "an.n.parse": "报告解析失败",
        "an.n.incomplete": "结果不完整",
        "sep": "、",
        "and": "、",
        "cad.24": "天",
        "cad.72": " 3 天",
        "cad.168": "周",
        "clause": "，",
    },
    "en": {
        "kind.dep": "dependency",
        "kind.code": "code",
        "kind.ai": "AI review",
        "kind.secret": "secret",
        "kind.config": "configuration",
        "kind.dast": "runtime (DAST)",
        "an.n.failed": "failed scan",
        "an.n.stale": "stale pipeline",
        "an.n.parse": "parsing failure",
        "an.n.incomplete": "incomplete result",
        "sep": ", ",
        "and": " and ",
        "cad.24": "day",
        "cad.72": "3 days",
        "cad.168": "week",
        "clause": "; ",
    },
}

_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def text(value: str) -> Segment:
    return {"t": "text", "v": value}


def num(value: int | float | str, tone: str | None = None) -> Segment:
    seg: Segment = {"t": "num", "v": value}
    if tone and isinstance(value, int | float) and value > 0:
        seg["tone"] = tone
    return seg


def app_ref(app_id: str, label: str) -> Segment:
    return {"t": "app", "id": app_id, "label": label}


def finding_ref(finding_id: int) -> Segment:
    return {"t": "finding", "id": finding_id, "label": f"F-{finding_id:06d}"}


def run_ref(run_id: int, label: str) -> Segment:
    return {"t": "run", "id": run_id, "label": label}


def strong(value: str) -> Segment:
    return {"t": "strong", "v": value}


def code(value: str) -> Segment:
    return {"t": "code", "v": value}


def query(q: str, label: str, *, dim: str | None = None, kind: str | None = None) -> Segment:
    return {"t": "query", "q": q, "label": label, "dim": dim, "kind": kind}


Param = Segment | list[Segment] | str


def join(parts: list[list[Segment]], sep: str) -> list[Segment]:
    out: list[Segment] = []
    for i, part in enumerate(parts):
        if i:
            out.append(text(sep))
        out.extend(part)
    return out


def render(lang: str, key: str, **params: Param) -> list[Segment]:
    template = TEMPLATES[lang][key]
    out: list[Segment] = []
    pos = 0
    for match in _PLACEHOLDER.finditer(template):
        if match.start() > pos:
            out.append(text(template[pos : match.start()]))
        value = params.get(match.group(1), "")
        if isinstance(value, str):
            if value:
                out.append(text(value))
        elif isinstance(value, list):
            out.extend(value)
        else:
            out.append(value)
        pos = match.end()
    if pos < len(template):
        out.append(text(template[pos:]))
    return _merge(out)


def _merge(segments: list[Segment]) -> list[Segment]:
    merged: list[Segment] = []
    for seg in segments:
        if seg["t"] == "text" and merged and merged[-1]["t"] == "text":
            merged[-1] = text(merged[-1]["v"] + seg["v"])
        else:
            merged.append(seg)
    return merged


def word(lang: str, key: str) -> str:
    return WORDS[lang][key]


def cadence_word(lang: str, hours: int | None) -> str:
    h = hours or 24
    return word(lang, "cad.168" if h >= 168 else "cad.72" if h >= 72 else "cad.24")


def plain(segments: list[Segment]) -> str:
    """Plain text of a sentence (exports, PDF, notifications)."""
    return "".join(str(s.get("v", s.get("label", ""))) for s in segments)


@dataclass
class Citation:
    type: str  # finding | run | app
    id: int | str
    label: str
    tip: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"type": self.type, "id": self.id, "label": self.label, "tip": self.tip}


@dataclass
class Sentence:
    segments: list[Segment]
    citations: list[Citation] = field(default_factory=list)
    key: str | None = None
    icon: str | None = None

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"segments": self.segments, "citations": [c.as_dict() for c in self.citations]}
        if self.key:
            out["key"] = self.key
        if self.icon:
            out["icon"] = self.icon
        return out
