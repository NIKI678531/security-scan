"""Periodic report exports (Spec 0011 §Reports & Audit): CSV and PDF over the report view's page filter.

The file states its scope (filters + role scope). Exports write an audit event and no snapshot (ADR 0024 D10,
round 6). PDFs embed a CID font so Chinese text renders without shipping a font file.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from sscc.reports.csv_safe import csv_cell
from sscc.timeutil import HKT

CJK_FONT = "STSong-Light"
_font_ready = False

LABELS: dict[str, dict[str, str]] = {
    "zh-CN": {
        "title": "SSCC 周期报告",
        "scope": "范围",
        "generated": "生成时间",
        "period": "本期",
        "previous": "上期",
        "metric": "指标",
        "to_do": "待整改",
        "critical": "严重",
        "high": "高危",
        "medium": "中危",
        "low": "低危",
        "overdue": "已逾期",
        "new": "本期新增",
        "done_in_period": "本期完成",
        "opening": "期初待整改",
        "rate": "整改率",
        "per_owner": "人均整改耗时（天）",
        "owners": "有完成的负责人",
        "total_days": "合计天数",
        "not_onboarded": "所选范围没有已接入应用：未接入，没有问题数据",
        "apps": "应用",
        "all_apps": "角色范围内全部应用",
        "role": "角色",
    },
    "en": {
        "title": "SSCC periodic report",
        "scope": "Scope",
        "generated": "Generated",
        "period": "Current",
        "previous": "Previous",
        "metric": "Metric",
        "to_do": "To do",
        "critical": "Critical",
        "high": "High",
        "medium": "Medium",
        "low": "Low",
        "overdue": "Overdue",
        "new": "New this period",
        "done_in_period": "Done this period",
        "opening": "Opening To do",
        "rate": "Remediation rate",
        "per_owner": "Days per owner",
        "owners": "Owners with Done",
        "total_days": "Total days",
        "not_onboarded": "No onboarded application in scope: not onboarded, no Finding data",
        "apps": "Applications",
        "all_apps": "all applications in role scope",
        "role": "Role",
    },
}

ROWS = (
    "to_do",
    "critical",
    "high",
    "medium",
    "low",
    "overdue",
    "new",
    "done_in_period",
    "opening",
    "rate",
    "per_owner",
    "owners",
    "total_days",
)


def _value(m: dict[str, Any] | None, key: str) -> str:
    if m is None:
        return "—"
    if key == "rate":
        r = m["remediation_rate"]
        return "—" if r["rate"] is None else f"{r['done']}/{r['denominator']} = {r['rate'] * 100:.1f}%"
    if key == "per_owner":
        v = m["remediation_time_per_owner"]["per_owner_days"]
        return "—" if v is None else f"{v:.1f}"
    if key == "owners":
        return str(m["remediation_time_per_owner"]["owners"])
    if key == "total_days":
        return f"{m['remediation_time_per_owner']['total_days']:.1f}"
    return str(m.get(key, "—"))


def scope_text(
    lang: str, filters: dict[str, Any], app_names: list[str], role: str | None, period: tuple[str, str]
) -> str:
    t = LABELS[lang]
    apps = ", ".join(app_names) if filters.get("application_id") else t["all_apps"]
    parts = [f"{t['apps']}: {apps}", f"{period[0]} – {period[1]}"]
    for key in ("owner", "severity", "state"):
        if filters.get(key) and filters[key] != "all":
            parts.append(f"{key}={filters[key]}")
    if role:
        parts.append(f"{t['role']}: {role}")
    return " / ".join(parts)


def report_csv(
    lang: str, scope: str, current: dict[str, Any] | None, previous: dict[str, Any] | None
) -> bytes:
    t = LABELS[lang]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["metric", t["period"], t["previous"]])
    w.writerow(["scope", csv_cell(scope), ""])
    if current is None:
        w.writerow(["status", "not_onboarded", ""])
    else:
        for key in ROWS:
            w.writerow([key, _value(current, key), _value(previous, key)])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def _ensure_font() -> None:
    global _font_ready
    if not _font_ready:
        pdfmetrics.registerFont(UnicodeCIDFont(CJK_FONT))
        _font_ready = True


def report_pdf(
    lang: str,
    scope: str,
    current: dict[str, Any] | None,
    previous: dict[str, Any] | None,
    generated_at: datetime,
) -> bytes:
    _ensure_font()
    t = LABELS[lang]
    out = io.BytesIO()
    doc = SimpleDocTemplate(
        out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm
    )
    title = ParagraphStyle(
        "t", fontName=CJK_FONT, fontSize=16, leading=22, textColor=colors.HexColor("#2361ad")
    )
    body = ParagraphStyle(
        "b", fontName=CJK_FONT, fontSize=9.5, leading=14, textColor=colors.HexColor("#333333")
    )
    story: list[Any] = [
        Paragraph(t["title"], title),
        Spacer(1, 4 * mm),
        Paragraph(f"{t['scope']}: {scope}", body),
        Paragraph(f"{t['generated']}: {generated_at.astimezone(HKT).strftime('%Y-%m-%d %H:%M')} HKT", body),
        Spacer(1, 6 * mm),
    ]
    if current is None:
        story.append(Paragraph(t["not_onboarded"], body))
    else:
        data = [[t["metric"], t["period"], t["previous"]]] + [
            [t[k], _value(current, k), _value(previous, k)] for k in ROWS
        ]
        table = Table(data, colWidths=[70 * mm, 50 * mm, 50 * mm])
        table.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, -1), CJK_FONT),
                    ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf1fb")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#163e73")),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#e8eaed")),
                    ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(table)
    doc.build(story)
    return out.getvalue()
