"""Findings (Spec 0010 §Findings, Spec 0011 §Findings, Spec 0014): grouped To do | Done columns, lane paging,
summary, detail and export.

No endpoint writes a Finding: To do / Done come from scans only, Priority is derived from the Application's
setting (ADR 0034 D3) and there are no manual work fields (ADR 0035 D1). ``PATCH /api/findings/{id}`` answers
405 and the retired ``POST /api/findings/bulk`` 404.
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.analytics import dataset as data
from sscc.analytics import insights
from sscc.analytics.filters import PageFilter, page_filter
from sscc.analytics.runs import anomalies, run_label, run_time
from sscc.api.deps import calendar, language, today
from sscc.api.scan_runs import run_summary, series_label, uploads_by_run
from sscc.audit import service as audit
from sscc.authorization.policy import Cap, can, not_found, require_page, require_view
from sscc.db import get_session
from sscc.domain import priority_of
from sscc.findings import lanes
from sscc.findings.query import (
    ListFilter,
    active_in,
    app_counts,
    app_header,
    list_filter,
    priority_policy_dict,
    row_dict,
    run_labels,
    select_rows,
    sla_of,
    sla_policy_dict,
)
from sscc.findings.sla import BusinessCalendar
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.knowledge import kb
from sscc.models import (
    Finding,
    FindingScanBinding,
    ManualUpload,
    Observation,
    ScanRun,
    ScanSeries,
    StatusHistory,
)
from sscc.reports.csv_safe import csv_cell
from sscc.timeutil import HKT, utcnow

router = APIRouter(prefix="/api/findings", tags=["findings"])


@router.get("")
def list_findings(
    flt: PageFilter = Depends(page_filter),
    lf: ListFilter = Depends(list_filter),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    require_page(principal, Cap.VIEW_FINDINGS)
    ds = data.load(session, principal, flt, permission=Cap.VIEW_FINDINGS)
    sel = select_rows(ds, flt, lf, lang=lang, today=day, calendar=cal)
    apps = {a.id: a for a in ds.apps}
    page = sel.rows[offset : offset + limit]
    labels = run_labels(session, page)
    return {
        "total": len(sel.rows),
        "items": [row_dict(r, apps.get(r.fact.app_id), lang, labels) for r in page],
    }


def _group_permissions(principal: Principal, app_id: str) -> dict[str, bool]:
    return {
        "package": can(principal, Cap.DOWNLOAD_PACKAGE, app_id),
        "owners": can(principal, Cap.MAINTAIN_OWNERS, app_id),
        "upload": can(principal, Cap.UPLOAD_SCAN_RESULTS, app_id),
        "sla": can(principal, Cap.SET_APPLICATION_SLA, app_id),
        "priority": can(principal, Cap.SET_PRIORITY, app_id),
    }


@router.get("/groups")
def groups(
    flt: PageFilter = Depends(page_filter),
    lf: ListFilter = Depends(list_filter),
    sort: str = Query("risk", alias="group_sort"),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    """Findings grouped by Application (Spec 0014): header counts, an AI line, the To do | Done columns (first
    five cards each plus totals) and the per-Application package count; not-onboarded Applications last."""
    require_page(principal, Cap.VIEW_FINDINGS)
    ds = data.load(session, principal, flt, permission=Cap.VIEW_FINDINGS)
    rng = flt.range(day)
    sel = select_rows(ds, flt, lf, lang=lang, today=day, calendar=cal)
    shown_lanes = lanes.lanes_shown(flt, lf)
    filtered = (
        lf.active()
        or flt.state != "all"
        or bool(flt.application_ids or flt.owner or flt.severity)
        or flt.period != "month"
    )
    anoms = anomalies(session, ds.apps)
    by_app_anoms: dict[str, list[dict[str, str]]] = {}
    for a in anoms:
        by_app_anoms.setdefault(a.app.id, []).append({"pipeline": a.pipeline, "kind": a.kind})
    out = []
    for app in ds.onboarded:
        app_facts = [f for f in ds.all_facts if f.app_id == app.id]
        counts = app_counts(app_facts, rng, day, cal)
        todo_rows, done_rows = lanes.split(sel.by_app.get(app.id, []), rng)
        todo_rows = lanes.sort_todo(todo_rows, lf.card_sort, app) if lanes.TODO in shown_lanes else []
        done_rows = lanes.sort_done(done_rows) if lanes.DONE in shown_lanes else []
        out.append(
            {
                "application": {
                    **app_header(app),
                    "counts": counts,
                    "anomalies": by_app_anoms.get(app.id, []),
                    "sla_policy": sla_policy_dict(app),
                    "priority_policy": priority_policy_dict(app),
                },
                "matched": len(todo_rows) + len(done_rows),
                "todo": lanes.lane_payload(session, todo_rows, app, lang, day, cal),
                "done": lanes.lane_payload(session, done_rows, app, lang, day, cal),
                "ai_line": insights.ai_application(app, app_facts, lang, day),
                "permissions": _group_permissions(principal, app.id),
                "package_count": sum(1 for f in app_facts if f.is_todo),
            }
        )
    key = {
        "todo": lambda g: (-g["application"]["counts"]["to_do"], g["application"]["name"]),
        "overdue": lambda g: (-g["application"]["counts"]["overdue"], -g["application"]["counts"]["to_do"]),
        "name": lambda g: (g["application"]["name"].lower(),),
    }.get(sort, lambda g: (-g["application"]["counts"]["score"], -g["application"]["counts"]["to_do"]))
    out.sort(key=key)
    shown = [g for g in out if g["matched"]] if filtered else out
    rest = [g for g in out if not g["matched"]] if filtered else []
    pending = [
        {
            **app_header(a),
            "counts": None,
            "sla_policy": sla_policy_dict(a),
            "permissions": _group_permissions(principal, a.id),
        }
        for a in ds.apps
        if not a.onboarded
    ]
    return {
        "filtered": filtered,
        "lanes": shown_lanes,
        "total": sum(g["matched"] for g in out),
        "applications_with_matches": sum(1 for g in out if g["matched"]),
        "groups": shown,
        "rest": rest,
        "not_onboarded": pending,
        "data_updated_at": utcnow(),
    }


@router.get("/groups/{app_id}/lane/{lane}")
def group_lane(
    app_id: str,
    lane: str,
    flt: PageFilter = Depends(page_filter),
    lf: ListFilter = Depends(list_filter),
    offset: int = Query(lanes.LANE_SIZE, ge=0),
    limit: int = Query(200, ge=1, le=500),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    """The rest of one column (「展开其余 n 条」), same filters and card sort as the groups."""
    if lane not in (lanes.TODO, lanes.DONE):
        raise not_found()
    require_page(principal, Cap.VIEW_FINDINGS)
    if not can(principal, Cap.VIEW_FINDINGS, app_id):
        raise not_found()
    flt.application_ids = [app_id]
    ds = data.load(session, principal, flt, permission=Cap.VIEW_FINDINGS)
    app = ds.app(app_id)
    if app is None:
        raise not_found()
    sel = select_rows(ds, flt, lf, lang=lang, today=day, calendar=cal)
    todo_rows, done_rows = lanes.split(sel.by_app.get(app_id, []), flt.range(day))
    rows = lanes.sort_todo(todo_rows, lf.card_sort, app) if lane == lanes.TODO else lanes.sort_done(done_rows)
    return {
        "lane": lane,
        **lanes.lane_payload(session, rows, app, lang, day, cal, offset=offset, limit=limit),
    }


@router.get("/summary")
def summary(
    flt: PageFilter = Depends(page_filter),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    """「集中问题 / 隐患」 summary."""
    require_page(principal, Cap.VIEW_FINDINGS)
    ds = data.load(session, principal, flt, permission=Cap.VIEW_FINDINGS)
    rng = flt.range(day)
    facts = [f for f in ds.facts if active_in(f, rng)]
    anoms = anomalies(session, ds.apps)
    return insights.findings_summary(ds, facts, anoms, lang, day)


@router.get("/export")
def export_findings(
    flt: PageFilter = Depends(page_filter),
    lf: ListFilter = Depends(list_filter),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> Response:
    require_page(principal, Cap.VIEW_FINDINGS)
    ds = data.load(session, principal, flt, permission=Cap.VIEW_FINDINGS)
    sel = select_rows(ds, flt, lf, lang=lang, today=day, calendar=cal)
    apps = {a.id: a for a in ds.apps}
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(
        [
            "id",
            "name",
            "title",
            "application",
            "severity",
            "priority",
            "state",
            "sla_state",
            "owner",
            "due",
            "source_run",
        ]
    )
    labels = run_labels(session, sel.rows)
    for r in sel.rows:
        d = row_dict(r, apps.get(r.fact.app_id), lang, labels)
        writer.writerow(
            [
                csv_cell(v)
                for v in (
                    d["key"],
                    d["name"],
                    d["title"],
                    d["application"]["name"],
                    d["severity"],
                    d["business_priority"] or "",
                    d["state"],
                    d["sla_state"],
                    " / ".join(d["owners"]),
                    d["due_date"],
                    d["source_run"]["label"] if d["source_run"] else "",
                )
            ]
        )
    audit.record(
        session,
        principal,
        "export.findings",
        "export",
        None,
        details={"filters": {**flt.as_dict(), **lf.__dict__}, "rows": len(sel.rows), "format": "csv"},
    )
    session.commit()
    name = f"sscc-findings-{day.isoformat()}.csv"
    return Response(
        content="﻿" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


@router.get("/{finding_id:int}")
def finding_detail(
    finding_id: int,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    f = session.get(Finding, finding_id)
    if f is None:
        raise not_found()
    require_view(principal, f.application_id)
    ds = data.load(session, principal, PageFilter(application_ids=[f.application_id]))
    fact = next((x for x in ds.all_facts if x.id == f.id), None)
    app = ds.app(f.application_id)
    if fact is None or app is None:
        raise not_found()
    sla, left, od = sla_of(fact, day, cal)
    expl = kb.explain(
        lang=lang,
        finding_type=f.finding_type,
        rule_id=f.rule_id,
        cve=f.cve,
        category=f.category,
        package=f.package_name,
        package_version=f.package_version,
        fixed_version=f.fixed_version,
    )
    latest = session.scalars(
        select(Observation)
        .where(Observation.finding_id == f.id)
        .order_by(Observation.observed_at.desc())
        .limit(1)
    ).first()
    events = session.scalars(
        select(StatusHistory)
        .where(StatusHistory.finding_id == f.id)
        .order_by(StatusHistory.event_at, StatusHistory.id)
    ).all()
    bindings = session.execute(
        select(FindingScanBinding, ScanSeries)
        .join(ScanSeries, ScanSeries.id == FindingScanBinding.series_id)
        .where(FindingScanBinding.finding_id == f.id)
    ).all()
    wf_ids = [s.workflow_id for _, s in bindings if s.workflow_id is not None]
    github_runs = (
        session.scalars(
            select(ScanRun)
            .where(ScanRun.workflow_id.in_(wf_ids))
            .order_by(ScanRun.gh_created_at.desc())
            .limit(6)
        ).all()
        if wf_ids
        else []
    )
    # Manual series have no workflow: their runs are the confirmed uploads that reported this Finding.
    manual_runs = session.scalars(
        select(ScanRun)
        .where(
            ScanRun.id.in_(
                select(Observation.scan_run_id).where(
                    Observation.finding_id == f.id, Observation.manual_upload_id.is_not(None)
                )
            )
        )
        .order_by(ScanRun.created_at.desc())
        .limit(6)
    ).all()
    related = sorted({*github_runs, *manual_runs}, key=run_time, reverse=True)[:6]
    uploads = uploads_by_run(session, related)
    basis = session.get(ScanRun, f.status_basis_run_id) if f.status_basis_run_id else None
    return {
        "id": f.id,
        "key": f.key,
        "name": insights.finding_name(fact, lang),
        "title": f.title,
        "description": f.description,
        "recommendation": f.recommendation,
        "application": app_header(app),
        "owners": [o.name for o in app.owners],
        "severity": f.severity,
        "state": f.state,
        "sla_state": sla,
        "days_left": left,
        "overdue_days": od,
        "due_date": f.due_date.isoformat() if f.due_date else None,
        "sla_policy": sla_policy_dict(app),
        "business_priority": priority_of(f.severity, app.priority_policy),
        "priority_policy": priority_policy_dict(app),
        "rule_id": f.rule_id,
        "cwe": f.cwe,
        "cve": kb.safe_cve(f.cve),
        "kind": fact.kind,
        "finding_type": f.finding_type,
        "scanner": f.scanner,
        "pipeline": f.pipeline,
        "location": f.location,
        "component": f.component,
        "package": {"name": f.package_name, "version": f.package_version, "fixed_version": f.fixed_version}
        if f.package_name
        else None,
        "first_seen_at": fact.first_seen,
        "response_started_at": f.response_started_at,
        "done_at": f.done_at,
        "last_seen_at": f.last_seen_at,
        "cycle_no": f.cycle_no,
        "age_days": (utcnow() - f.response_started_at).days if f.state == "to_do" else None,
        "response_days": round((f.done_at - f.response_started_at).total_seconds() / 86400, 1)
        if f.done_at
        else None,
        "status_basis_run": {"id": basis.id, "label": run_label(basis), "completed_at": basis.gh_completed_at}
        if basis
        else None,
        "explanation": {
            "source": expl.source,
            "kb_key": expl.kb_key,
            "name": expl.name,
            "summary": expl.summary,
            "risk": expl.risk,
            "fix": expl.fix,
            "acceptance": expl.acceptance,
            "references": expl.references,
        },
        "evidence": {
            "scanner": latest.scanner if latest else f.scanner,
            "rule": latest.rule_id if latest else f.rule_id,
            "location": f.location,
            "masked": (latest.evidence or {}).get("masked_secret") if latest else None,
            "snippet": (latest.evidence or {}).get("code_snippet")
            if latest and f.finding_type != "secret"
            else None,
            "message": latest.message if latest else None,
        },
        "identity": {
            "fingerprint": f.fingerprint,
            "asset_scope_key": f.asset_scope_key,
            "quality": f.identity_quality,
            "rule": f.canonical_rule,
            "location": f.canonical_location,
        },
        "lifecycle": [
            {
                "kind": e.kind,
                "from_state": e.from_state,
                "to_state": e.to_state,
                "cycle_no": e.cycle_no,
                "revision": e.projection_revision,
                "at": e.event_at,
                "run_id": e.scan_run_id,
            }
            for e in events
        ],
        "bindings": [
            {
                "series_id": s.id,
                **series_label(session, s),
                "scanner": s.scanner,
                "presence": b.presence,
                "last_present_at": b.last_present_at,
                "cleared_at": b.cleared_at,
                "watermark_at": b.watermark_at,
                "retired": s.retired_at is not None,
            }
            for b, s in bindings
        ],
        "related_runs": [run_summary(r, upload=uploads.get(r.id)) for r in related],
        "manual": _manual_source(session, latest),
        "generated_at": utcnow().astimezone(HKT),
    }


def _manual_source(session: Session, latest: Observation | None) -> dict[str, Any] | None:
    """The upload behind the latest observation of a manually reported Finding (Spec 0016): test type, vendor,
    the stored original and the report page the item was taken from."""
    if latest is None or latest.manual_upload_id is None:
        return None
    upload = session.get(ManualUpload, latest.manual_upload_id)
    if upload is None:
        return None
    run = session.get(ScanRun, upload.scan_run_id) if upload.scan_run_id else None
    source = next((x for x in upload.files if x.purpose == "source"), None)
    return {
        "upload_id": upload.id,
        "run_id": upload.scan_run_id,
        "run_label": run_label(run) if run else None,
        "test_type": upload.test_type,
        "tool_vendor": upload.tool_vendor,
        "file": source.filename if source else None,
        "page": latest.evidence_page,
    }
