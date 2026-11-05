"""Reports and exports (plan 12.5): CSV/PDF with provenance header, watermark and RBAC filtering."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.authorization.policy import Cap, can, visible_application_ids
from sscc.domain import ExceptionStatus, ExceptionType, FindingStatus
from sscc.findings.query import apply_sort, finding_query
from sscc.findings.sla import effective_priority, sla_state
from sscc.identity.principal import Principal
from sscc.models import (
    AuditEvent,
    Evidence,
    ExceptionRequest,
    Finding,
    Observation,
    StatusHistory,
)
from sscc.overview.metrics import finding_metrics, scoped_apps, workflow_coverage, worst_freshness
from sscc.overview.portfolio import progress_30d
from sscc.ownership.service import owners_of
from sscc.schemas import ReportDescriptor
from sscc.timeutil import HKT, utcnow

WATERMARK = "Internal Confidential"
MAX_ROWS = 50_000

CATALOGUE = [
    ReportDescriptor(
        key="monthly-management",
        title="Management monthly report",
        description="Per-application backlog, SLA attainment, MTTR, coverage and exceptions.",
        formats=["pdf", "csv"],
    ),
    ReportDescriptor(
        key="sla-overdue",
        title="SLA & overdue",
        description="Open findings that are overdue or due soon, with owners and due dates.",
        formats=["csv", "pdf"],
    ),
    ReportDescriptor(
        key="risk-acceptance",
        title="Risk acceptance register",
        description="Approved, pending and expired risk acceptances with approvers and expiry.",
        formats=["csv", "pdf"],
    ),
    ReportDescriptor(
        key="status-changes",
        title="Finding status changes",
        description="Every status transition in the period with actor and reason.",
        formats=["csv", "pdf"],
    ),
    ReportDescriptor(
        key="closure-evidence",
        title="Closure evidence",
        description="Findings closed in the period with fix and retest evidence.",
        formats=["csv", "pdf"],
    ),
    ReportDescriptor(
        key="findings",
        title="Findings export",
        description="Findings matching the current Findings filters.",
        formats=["csv", "pdf"],
    ),
    ReportDescriptor(
        key="audit-events",
        title="Audit events",
        description="Audit trail for the period (requires audit access).",
        formats=["csv", "pdf"],
    ),
]


@dataclass
class Table:
    title: str
    columns: list[str]
    rows: list[list[Any]] = field(default_factory=list)


@dataclass
class Report:
    key: str
    title: str
    tables: list[Table]
    meta: dict[str, str]

    @property
    def row_count(self) -> int:
        return sum(len(t.rows) for t in self.tables)


def _period(params: dict[str, Any]) -> tuple[datetime, datetime]:
    today = utcnow().astimezone(HKT).date()
    try:
        end_day = date.fromisoformat(params["date_to"]) if params.get("date_to") else today
        start_day = (
            date.fromisoformat(params["date_from"])
            if params.get("date_from")
            else end_day - timedelta(days=30)
        )
    except ValueError as exc:
        raise HTTPException(422, "dates must be YYYY-MM-DD") from exc
    if start_day > end_day:
        raise HTTPException(422, "date_from is after date_to")
    start = datetime.combine(start_day, time.min, tzinfo=HKT).astimezone(UTC)
    end = datetime.combine(end_day + timedelta(days=1), time.min, tzinfo=HKT).astimezone(UTC)
    return start, end


def _app_coverage(coverage: list[Any], app: Any) -> list[Any]:
    repos = {r.full_name for r in app.repositories}
    return [c for c in coverage if c.repository in repos]


def _fmt(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.astimezone(HKT).strftime("%Y-%m-%d %H:%M HKT")
    if isinstance(value, float):
        return f"{value:.1%}" if value <= 1 else f"{value:.1f}"
    return str(value)


class ReportBuilder:
    def __init__(self, session: Session, principal: Principal, params: dict[str, Any]):
        self.session = session
        self.p = principal
        self.params = params
        visible = visible_application_ids(principal)
        requested = [a for a in (params.get("application_id") or "").split(",") if a]
        self.apps = scoped_apps(session, visible, requested, official_only=False)
        self.app_ids = [a.id for a in self.apps]
        self.app_names = {a.id: a.name for a in self.apps}
        self.owner_names = {
            app_id: " + ".join(o.name for o in owners)
            for app_id, owners in owners_of(session, self.app_ids).items()
        }

    def _scope_findings(self, findings: list[Finding]) -> list[Finding]:
        return [f for f in findings if f.application_id in self.app_ids]

    def build(self, key: str) -> Report:
        handler = {
            "monthly-management": self.monthly,
            "sla-overdue": self.sla_overdue,
            "risk-acceptance": self.risk_acceptance,
            "status-changes": self.status_changes,
            "closure-evidence": self.closure_evidence,
            "findings": self.findings,
            "audit-events": self.audit_events,
        }.get(key)
        if handler is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown report")
        title, tables = handler()
        start, end = _period(self.params)
        filters = {k: v for k, v in self.params.items() if v not in (None, "") and k != "format"}
        coverage = workflow_coverage(self.session, self.app_ids)
        meta = {
            "Classification": WATERMARK,
            "Generated by": self.p.label(),
            "Generated at": _fmt(utcnow()),
            "Filters": ", ".join(f"{k}={v}" for k, v in sorted(filters.items())) or "none",
            "Period": f"{_fmt(start)} to {_fmt(end)}",
            "Data coverage": "; ".join(
                f"{a.name}: scans {worst_freshness(_app_coverage(coverage, a))}" for a in self.apps
            )
            or "no applications in scope",
            "Sensitive code": "excluded",
        }
        return Report(key, title, tables, meta)

    # ------------------------------------------------------------------ report bodies

    def monthly(self) -> tuple[str, list[Table]]:
        metrics = finding_metrics(self.session, self.app_ids)
        progress = progress_30d(self.session, self.app_ids)
        coverage = workflow_coverage(self.session, self.app_ids)
        table = Table(
            "Application summary",
            [
                "Application",
                "Tracking",
                "Owners",
                "30d progress",
                "Open critical",
                "Open high",
                "Open medium",
                "Backlog",
                "Overdue",
                "SLA met (90d)",
                "MTTR days",
                "New 30d",
                "Closed 30d",
                "Scan freshness",
            ],
        )
        for app in self.apps:
            m = metrics[app.id]
            p = progress[app.id]
            repos = {r.full_name for r in app.repositories}
            table.rows.append(
                [
                    app.name,
                    app.tracking_mode,
                    self.owner_names.get(app.id, ""),
                    f"{p.completed}/{p.total}",
                    m.open_critical,
                    m.open_high,
                    m.open_medium,
                    m.backlog,
                    m.overdue,
                    m.sla_met_rate,
                    m.mttr_days,
                    m.new_30d,
                    m.closed_30d,
                    worst_freshness([c for c in coverage if c.repository in repos]),
                ]
            )
        cov = Table(
            "Required workflow coverage", ["Repository", "Workflow", "Freshness", "Last import", "Last DQ"]
        )
        for c in coverage:
            cov.rows.append([c.repository, c.name, c.freshness, c.last_import_at, c.last_dq_status])
        pending = self.session.scalars(
            select(ExceptionRequest)
            .join(Finding, Finding.id == ExceptionRequest.finding_id)
            .where(
                Finding.application_id.in_(self.app_ids or ["-"]),
                ExceptionRequest.status == ExceptionStatus.PENDING,
            )
        ).all()
        exc = Table("Pending exception decisions", ["Finding", "Type", "Requested by", "Requested at"])
        for e in pending:
            exc.rows.append([f"F-{e.finding_id:06d}", e.type, e.requested_by, e.created_at])
        return "Management monthly report", [table, cov, exc]

    def sla_overdue(self) -> tuple[str, list[Table]]:
        now = utcnow()
        rows = []
        findings = self._scope_findings(
            list(
                self.session.scalars(
                    apply_sort(finding_query(self.p, {"open_only": "true"}, now), "fix_due_at")
                )
            )
        )
        for f in findings:
            state, overdue = sla_state(f, now)
            if state in ("overdue", "due_soon"):
                rows.append(
                    [
                        f.key,
                        self.app_names.get(f.application_id),
                        f.title,
                        effective_priority(f),
                        f.status,
                        self.owner_names.get(f.application_id, ""),
                        f.ack_due_at,
                        f.fix_due_at,
                        state,
                        overdue,
                    ]
                )
        return "SLA & overdue", [
            Table(
                "Overdue and due-soon findings",
                [
                    "Finding",
                    "Application",
                    "Title",
                    "Priority",
                    "Status",
                    "Owners",
                    "Ack due",
                    "Fix due",
                    "SLA",
                    "Days overdue",
                ],
                rows,
            )
        ]

    def risk_acceptance(self) -> tuple[str, list[Table]]:
        rows = []
        excs = self.session.execute(
            select(ExceptionRequest, Finding)
            .join(Finding, Finding.id == ExceptionRequest.finding_id)
            .where(
                ExceptionRequest.type == ExceptionType.RISK_ACCEPTED,
                Finding.application_id.in_(self.app_ids or ["-"]),
            )
            .order_by(ExceptionRequest.expires_at)
        ).all()
        for e, f in excs:
            if f not in self._scope_findings([f]):
                continue
            rows.append(
                [
                    f.key,
                    self.app_names.get(f.application_id),
                    f.title,
                    effective_priority(f),
                    e.status,
                    e.requested_by,
                    e.security_approved_by,
                    e.owner_approved_by,
                    e.expires_at,
                    e.reason,
                ]
            )
        return "Risk acceptance register", [
            Table(
                "Risk acceptances",
                [
                    "Finding",
                    "Application",
                    "Title",
                    "Priority",
                    "Status",
                    "Requested by",
                    "Security/IT approval",
                    "Owner approval",
                    "Expires",
                    "Reason",
                ],
                rows,
            )
        ]

    def status_changes(self) -> tuple[str, list[Table]]:
        start, end = _period(self.params)
        rows = []
        history = self.session.execute(
            select(StatusHistory, Finding)
            .join(Finding, Finding.id == StatusHistory.finding_id)
            .where(
                Finding.application_id.in_(self.app_ids or ["-"]),
                StatusHistory.created_at >= start,
                StatusHistory.created_at < end,
            )
            .order_by(StatusHistory.created_at)
            .limit(MAX_ROWS)
        ).all()
        allowed = {f.id for _, f in history if self._scope_findings([f])}
        for h, f in history:
            if f.id in allowed:
                rows.append(
                    [
                        h.created_at,
                        f.key,
                        self.app_names.get(f.application_id),
                        h.from_status,
                        h.to_status,
                        h.actor,
                        h.reason,
                    ]
                )
        return "Finding status changes", [
            Table("Status changes", ["When", "Finding", "Application", "From", "To", "Actor", "Reason"], rows)
        ]

    def closure_evidence(self) -> tuple[str, list[Table]]:
        start, end = _period(self.params)
        closed = self._scope_findings(
            list(
                self.session.scalars(
                    select(Finding)
                    .where(
                        Finding.application_id.in_(self.app_ids or ["-"]),
                        Finding.status == FindingStatus.CLOSED,
                        Finding.closed_at >= start,
                        Finding.closed_at < end,
                    )
                    .order_by(Finding.closed_at)
                )
            )
        )
        rows = []
        for f in closed:
            evidence = self.session.scalars(
                select(Evidence).where(Evidence.finding_id == f.id).order_by(Evidence.id)
            ).all()
            visible = [e for e in evidence if e.visibility == "internal" or self.p.is_security_admin]
            summary = "; ".join(
                f"{e.type}{'(' + e.result + ')' if e.result else ''}: {e.uri or e.description or ''}"[:200]
                for e in visible
            )
            rows.append(
                [
                    f.key,
                    self.app_names.get(f.application_id),
                    f.title,
                    effective_priority(f),
                    f.ready_for_retest_by,
                    f.ready_for_retest_at,
                    f.closed_by,
                    f.closed_at,
                    f.close_reason,
                    summary,
                ]
            )
        return "Closure evidence", [
            Table(
                "Closed findings",
                [
                    "Finding",
                    "Application",
                    "Title",
                    "Priority",
                    "Retest requested by",
                    "Retest requested at",
                    "Closed by",
                    "Closed at",
                    "Close reason",
                    "Evidence",
                ],
                rows,
            )
        ]

    def findings(self) -> tuple[str, list[Table]]:
        now = utcnow()
        stmt = apply_sort(finding_query(self.p, self.params, now), self.params.get("sort")).limit(MAX_ROWS)
        include_code = self.params.get("include_code") == "true" and self.p.is_security_admin
        columns = [
            "Finding",
            "Application",
            "Type",
            "Scanner",
            "Title",
            "Business priority",
            "Scanner severity",
            "Status",
            "Owners",
            "First seen",
            "Last seen",
            "Fix due",
            "SLA",
            "Location",
            "Latest PR",
        ]
        if include_code:
            columns.append("Code snippet")
        rows = []
        for f in self._scope_findings(list(self.session.scalars(stmt))):
            state, _ = sla_state(f, now)
            row = [
                f.key,
                self.app_names.get(f.application_id),
                f.finding_type,
                f.scanner,
                f.title,
                f.business_priority,
                f.scanner_severity,
                f.status,
                self.owner_names.get(f.application_id, ""),
                f.first_seen_at,
                f.last_seen_at,
                f.fix_due_at,
                state,
                f.location,
                f.latest_pr_url,
            ]
            if include_code:
                latest = self.session.scalars(
                    select(Observation)
                    .where(Observation.finding_id == f.id)
                    .order_by(Observation.observed_at.desc())
                    .limit(1)
                ).first()
                row.append((latest.evidence or {}).get("code_snippet") if latest else None)
            rows.append(row)
        return "Findings export", [Table("Findings", columns, rows)]

    def audit_events(self) -> tuple[str, list[Table]]:
        if not (
            self.p.is_security_admin
            or self.p.is_global_auditor
            or any(can(self.p, Cap.VIEW_AUDIT, a) for a in self.app_ids)
        ):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "audit access required")
        start, end = _period(self.params)
        stmt = select(AuditEvent).where(AuditEvent.created_at >= start, AuditEvent.created_at < end)
        if not (self.p.is_security_admin or self.p.is_global_auditor):
            stmt = stmt.where(
                AuditEvent.application_id.in_([a for a in self.app_ids if can(self.p, Cap.VIEW_AUDIT, a)])
            )
        elif self.params.get("application_id"):
            stmt = stmt.where(AuditEvent.application_id.in_(self.app_ids))
        events = self.session.scalars(stmt.order_by(AuditEvent.id).limit(MAX_ROWS)).all()
        rows = [
            [
                e.created_at,
                e.actor_name,
                e.action,
                e.target_type,
                e.target_id,
                e.application_id,
                e.request_id,
                e.hash[:16],
            ]
            for e in events
        ]
        return "Audit events", [
            Table(
                "Audit events",
                ["When", "Actor", "Action", "Target type", "Target", "Application", "Request ID", "Hash"],
                rows,
            )
        ]


# --------------------------------------------------------------------------- renderers

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value: Any) -> str:
    text = _fmt(value)
    return "'" + text if text.startswith(_FORMULA_PREFIXES) else text


def render_csv(report: Report) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([f"# {WATERMARK}"])
    for k, v in report.meta.items():
        writer.writerow([f"# {k}", csv_safe(v)])
    for table in report.tables:
        writer.writerow([])
        writer.writerow([f"# {table.title}"])
        writer.writerow(table.columns)
        for row in table.rows:
            writer.writerow([csv_safe(v) for v in row])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def render_pdf(report: Report) -> bytes:
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    buf = io.BytesIO()
    styles = getSampleStyleSheet()
    cell = styles["BodyText"].clone("cell", fontSize=7, leading=8.5)
    head = styles["BodyText"].clone("head", fontSize=7, leading=8.5, textColor=colors.white)

    def decorate(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        width, height = landscape(A4)
        canvas.setFont("Helvetica-Bold", 60)
        canvas.setFillColor(colors.Color(0.85, 0.1, 0.1, alpha=0.08))
        canvas.translate(width / 2, height / 2)
        canvas.rotate(30)
        canvas.drawCentredString(0, 0, WATERMARK.upper())
        canvas.restoreState()
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.grey)
        canvas.drawString(
            12 * mm, 8 * mm, f"{WATERMARK} - Security Scan Control Center - {report.meta['Generated by']}"
        )
        canvas.drawRightString(width - 12 * mm, 8 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=14 * mm,
        title=report.title,
        author="SSCC",
    )
    story: list[Any] = [Paragraph(escape(report.title), styles["Title"])]
    for k, v in report.meta.items():
        story.append(Paragraph(f"<b>{escape(k)}:</b> {escape(v)}", cell))
    for table in report.tables:
        story += [Spacer(1, 5 * mm), Paragraph(escape(table.title), styles["Heading3"])]
        data = [[Paragraph(escape(c), head) for c in table.columns]]
        data += [[Paragraph(escape(_fmt(v))[:600], cell) for v in row] for row in table.rows[:5000]]
        if len(data) == 1:
            data.append([Paragraph("No rows", cell)] + [""] * (len(table.columns) - 1))
        t = LongTable(data, repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2a37")),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9ced6")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f7fa")]),
                ]
            )
        )
        story.append(t)
    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buf.getvalue()
