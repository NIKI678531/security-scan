"""Reports (Spec 0010 §Reports, Spec 0011, ADR 0035 D4): report view (period comparison and remediation pace)
and CSV / PDF export, limited to the caller's ``view_reports`` scope. There is no audit page: events are still
written (append-only, hash-chained) and ``GET /api/audit-events`` is gone (404)."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from sscc.analytics import dataset as data
from sscc.analytics.filters import PageFilter, page_filter
from sscc.analytics.metrics import compute
from sscc.api.deps import calendar, language, today
from sscc.audit import service as audit
from sscc.authorization.policy import Cap, can, not_found, require_page
from sscc.db import get_session
from sscc.findings.sla import BusinessCalendar
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.reports import export
from sscc.timeutil import utcnow

router = APIRouter(prefix="/api", tags=["reports"])

ROLE_LABEL = {
    "zh-CN": {"dashboard_admin": "平台管理员", "admin": "管理员", "application_owner": "应用负责人"},
    "en": {"dashboard_admin": "Dashboard Admin", "admin": "Admin", "application_owner": "Application Owner"},
}


def _check_scope(principal: Principal, flt: PageFilter) -> None:
    """An explicit Application outside the report scope is 404, never a silently empty report."""
    for app_id in flt.application_ids:
        if not can(principal, Cap.VIEW_REPORTS, app_id):
            raise not_found()


def report_data(
    session: Session, principal: Principal, flt: PageFilter, cal: BusinessCalendar, day: date
) -> dict[str, Any]:
    ds = data.load(session, principal, flt, permission=Cap.VIEW_REPORTS)
    rng = flt.range(day)
    has = bool(ds.onboarded)
    current = compute(ds.facts, rng, cal, today=day).as_dict() if has else None
    previous = compute(ds.facts, rng.previous(), cal, today=day).as_dict() if has else None
    return {
        "filters": flt.as_dict(),
        "period": {"start": rng.start.isoformat(), "end": rng.end.isoformat()},
        "previous_period": {"start": rng.previous().start.isoformat(), "end": rng.previous().end.isoformat()},
        "current": current,
        "previous": previous,
        "applications": [{"id": a.id, "name": a.name, "onboarded": a.onboarded} for a in ds.apps],
        "data_updated_at": utcnow(),
    }


@router.get("/reports")
def reports(
    flt: PageFilter = Depends(page_filter),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    require_page(principal, Cap.VIEW_REPORTS)
    _check_scope(principal, flt)
    return report_data(session, principal, flt, cal, day)


@router.get("/reports/export")
def export_report(
    fmt: str = Query("csv", alias="format"),
    flt: PageFilter = Depends(page_filter),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> Response:
    require_page(principal, Cap.VIEW_REPORTS)
    if fmt not in ("csv", "pdf"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "format must be csv or pdf")
    _check_scope(principal, flt)
    rep = report_data(session, principal, flt, cal, day)
    names = [a["name"] for a in rep["applications"]] if flt.application_ids else []
    labels = ROLE_LABEL.get(lang, ROLE_LABEL["en"])
    role = " + ".join(labels.get(r, r) for r in principal.roles) or None
    scope = export.scope_text(
        lang, rep["filters"], names, role, (rep["period"]["start"], rep["period"]["end"])
    )
    now = utcnow()
    if fmt == "csv":
        content = export.report_csv(lang, scope, rep["current"], rep["previous"])
        media = "text/csv; charset=utf-8"
    else:
        content = export.report_pdf(lang, scope, rep["current"], rep["previous"], now)
        media = "application/pdf"
    report_scope = principal.applications_for(Cap.VIEW_REPORTS)
    audit.record(
        session,
        principal,
        "export.report",
        "export",
        None,
        application_id=flt.application_ids[0] if len(flt.application_ids) == 1 else None,
        details={
            "format": fmt,
            "filters": rep["filters"],
            "role_scope": "all" if report_scope is None else sorted(report_scope),
            "rows": 0 if rep["current"] is None else len(export.ROWS),
            "applications": [a["id"] for a in rep["applications"]],
        },
    )
    session.commit()
    name = f"sscc-report-{day.isoformat()}.{fmt}"
    return Response(
        content=content, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )
