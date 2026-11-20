"""Findings (Spec 0010 §Findings, Spec 0011 §Findings): grouped list, summary, detail, work fields and export.

No endpoint can write To do / Done; bulk and single updates accept the manual work fields only.
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.analytics import dataset as data
from sscc.analytics import insights
from sscc.analytics.filters import PageFilter, page_filter
from sscc.analytics.runs import anomalies, run_label
from sscc.api.deps import calendar, language, today
from sscc.api.scan_runs import run_summary
from sscc.audit import service as audit
from sscc.authorization.policy import Cap, can, require, require_finding_view, require_page
from sscc.db import get_session
from sscc.findings.query import (
    ListFilter,
    active_in,
    app_counts,
    app_header,
    list_filter,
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
    Observation,
    PriorityChange,
    ScanRun,
    ScanSeries,
    StatusHistory,
    Workflow,
)
from sscc.reports.csv_safe import csv_cell
from sscc.timeutil import HKT, utcnow

router = APIRouter(prefix="/api/findings", tags=["findings"])

PRIORITIES = ("P0", "P1", "P2", "P3")
GROUP_ROWS = 5


class WorkFields(BaseModel):
    """Manual work fields (Spec 0010). ``state`` and every lifecycle field are rejected (extra=forbid)."""

    model_config = ConfigDict(extra="forbid")

    business_priority: str | None = Field(default=None, pattern=r"^P[0-3]$")
    expected_completion: date | None = None
    work_note: str | None = Field(default=None, max_length=4000)
    processing: bool | None = None


class FindingPatch(WorkFields):
    row_version: int


class BulkItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    row_version: int


class BulkUpdate(WorkFields):
    """Every Finding carries the ``row_version`` the user saw; one stale row rejects the whole request."""

    items: list[BulkItem] = Field(min_length=1, max_length=500)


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
    if not (can(principal, Cap.VIEW_FINDINGS) or can(principal, Cap.VIEW_APPLICATIONS)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    ds = data.load(session, principal, flt)
    sel = select_rows(ds, flt, lf, lang=lang, today=day, calendar=cal)
    apps = {a.id: a for a in ds.apps}
    page = sel.rows[offset : offset + limit]
    labels = run_labels(session, page)
    return {
        "total": len(sel.rows),
        "items": [row_dict(r, apps.get(r.fact.app_id), lang, labels) for r in page],
    }


@router.get("/groups")
def groups(
    flt: PageFilter = Depends(page_filter),
    lf: ListFilter = Depends(list_filter),
    sort: str = Query("risk", alias="group_sort"),
    per_group: int = Query(GROUP_ROWS, ge=1, le=500),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    """Findings grouped by Application (Spec 0011): header counts, first rows, then not-onboarded last."""
    require_page(principal, Cap.VIEW_FINDINGS)
    ds = data.load(session, principal, flt)
    rng = flt.range(day)
    sel = select_rows(ds, flt, lf, lang=lang, today=day, calendar=cal)
    filtered = (
        lf.active()
        or flt.state != "to_do"
        or bool(flt.application_ids or flt.owner or flt.severity)
        or flt.period != "month"
    )
    anoms = anomalies(session, ds.apps)
    by_app_anoms: dict[str, list[dict[str, str]]] = {}
    for a in anoms:
        by_app_anoms.setdefault(a.app.id, []).append({"pipeline": a.pipeline, "kind": a.kind})
    apps_map = {a.id: a for a in ds.apps}
    labels = run_labels(session, [r for rows in sel.by_app.values() for r in rows[:per_group]])
    out = []
    for app in ds.onboarded:
        app_facts = [f for f in ds.all_facts if f.app_id == app.id]
        counts = app_counts(app_facts, rng, day, cal)
        rows = sel.by_app.get(app.id, [])
        state_total = sum(1 for f in app_facts if flt.state == "all" or (flt.state == "to_do") == f.is_todo)
        out.append(
            {
                "application": {
                    **app_header(app),
                    "counts": counts,
                    "anomalies": by_app_anoms.get(app.id, []),
                    "sla_policy": sla_policy_dict(app),
                },
                "matched": len(rows),
                "total": state_total,
                "items": [row_dict(r, apps_map.get(app.id), lang, labels) for r in rows[:per_group]],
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
        {**app_header(a), "counts": None, "sla_policy": sla_policy_dict(a)}
        for a in ds.apps
        if not a.onboarded
    ]
    return {
        "filtered": filtered,
        "total": len(sel.rows),
        "applications_with_matches": sum(1 for g in out if g["matched"]),
        "groups": shown,
        "rest": rest,
        "not_onboarded": pending,
        "data_updated_at": utcnow(),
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
    """「集中问题 / 隐患」 summary (replaces the former analytics endpoint)."""
    require_page(principal, Cap.VIEW_FINDINGS)
    ds = data.load(session, principal, flt)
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
    require(principal, Cap.EXPORT)
    ds = data.load(session, principal, flt)
    sel = select_rows(ds, flt, lf, lang=lang, today=day, calendar=cal)
    apps = {a.id: a for a in ds.apps}
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(
        ["id", "name", "title", "application", "severity", "state", "sla_state", "owner", "due", "source_run"]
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


def _load_finding(session: Session, principal: Principal, finding_id: int) -> Finding:
    finding = session.get(Finding, finding_id)
    if finding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
    require_finding_view(principal, finding.application_id)
    return finding


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


@router.get("/{finding_id}")
def finding_detail(
    finding_id: int,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    f = _load_finding(session, principal, finding_id)
    flt = PageFilter(application_ids=[f.application_id])
    ds = data.load(session, principal, flt)
    fact = next((x for x in ds.all_facts if x.id == f.id), None)
    app = ds.app(f.application_id)
    if fact is None or app is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not found")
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
        select(FindingScanBinding, ScanSeries, Workflow)
        .join(ScanSeries, ScanSeries.id == FindingScanBinding.series_id)
        .join(Workflow, Workflow.id == ScanSeries.workflow_id)
        .where(FindingScanBinding.finding_id == f.id)
    ).all()
    wf_ids = [wf.id for _, _, wf in bindings]
    related = (
        session.scalars(
            select(ScanRun)
            .where(ScanRun.workflow_id.in_(wf_ids))
            .order_by(ScanRun.gh_created_at.desc())
            .limit(6)
        ).all()
        if wf_ids
        else []
    )
    basis = session.get(ScanRun, f.status_basis_run_id) if f.status_basis_run_id else None
    priority_allowed = can(principal, Cap.SET_PRIORITY, f.application_id)
    work_allowed = can(principal, Cap.UPDATE_WORK_FIELDS, f.application_id)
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
                "pipeline": wf.pipeline,
                "workflow": wf.name,
                "scanner": s.scanner,
                "presence": b.presence,
                "last_present_at": b.last_present_at,
                "cleared_at": b.cleared_at,
                "watermark_at": b.watermark_at,
                "retired": s.retired_at is not None,
            }
            for b, s, wf in bindings
        ],
        "related_runs": [run_summary(r) for r in related],
        "work": {
            "business_priority": f.business_priority,
            "expected_completion": f.expected_completion.isoformat() if f.expected_completion else None,
            "work_note": f.work_note,
            "processing": f.processing,
        },
        "permissions": {"set_priority": priority_allowed, "update_work_fields": work_allowed},
        "row_version": f.row_version,
        "generated_at": utcnow().astimezone(HKT),
    }


def _apply_work(
    session: Session, principal: Principal, f: Finding, body: WorkFields, fields: set[str], bulk: bool
) -> dict[str, Any]:
    if "business_priority" in fields and body.business_priority != f.business_priority:
        require(principal, Cap.SET_PRIORITY, f.application_id)
    elif fields - {"business_priority"}:
        require(principal, Cap.UPDATE_WORK_FIELDS, f.application_id)
    if not fields:
        require(principal, Cap.UPDATE_WORK_FIELDS, f.application_id)
    before = {
        "business_priority": f.business_priority,
        "expected_completion": f.expected_completion,
        "work_note": f.work_note,
        "processing": f.processing,
    }
    if "business_priority" in fields and body.business_priority != f.business_priority:
        session.add(
            PriorityChange(
                finding_id=f.id,
                from_priority=f.business_priority,
                to_priority=body.business_priority,
                reason="bulk update" if bulk else None,
                actor=principal.label(),
            )
        )
        f.business_priority = body.business_priority
    if "expected_completion" in fields:
        f.expected_completion = body.expected_completion
    if "work_note" in fields:
        f.work_note = (body.work_note or "").strip() or None
    if "processing" in fields and body.processing is not None:
        f.processing = body.processing
    after = {
        "business_priority": f.business_priority,
        "expected_completion": f.expected_completion,
        "work_note": f.work_note,
        "processing": f.processing,
    }
    changed = {k: {"before": before[k], "after": after[k]} for k in before if before[k] != after[k]}
    if changed:
        audit.record(
            session,
            principal,
            "finding.priority_changed" if set(changed) == {"business_priority"} else "finding.work_updated",
            "finding",
            f.id,
            application_id=f.application_id,
            before=before,
            after=after,
            details={"changes": changed, "bulk": bulk, "finding": f.key},
        )
    return changed


@router.patch("/{finding_id}")
def update_finding(
    finding_id: int,
    body: FindingPatch,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    f = _load_finding(session, principal, finding_id)
    if body.row_version != f.row_version:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This record changed since you opened it. Reload and retry."
        )
    changed = _apply_work(
        session, principal, f, body, set(body.model_fields_set) - {"row_version"}, bulk=False
    )
    session.commit()
    return {"id": f.id, "row_version": f.row_version, "state": f.state, "changed": sorted(changed)}


@router.post("/bulk")
def bulk_update(
    body: BulkUpdate,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    fields = set(body.model_fields_set) - {"items"}
    if not fields:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "nothing to update")
    versions = {item.id: item.row_version for item in body.items}
    findings = [_load_finding(session, principal, fid) for fid in versions]
    stale = [f.key for f in findings if f.row_version != versions[f.id]]
    if stale:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Changed since you selected them: {', '.join(stale[:10])}. Reload and retry.",
        )
    updated = 0
    for f in findings:
        if _apply_work(session, principal, f, body, fields, bulk=True):
            updated += 1
    session.commit()
    return {"updated": updated, "requested": len(findings)}
