"""Reports & Audit (Spec 0010 §Reports & Audit, Spec 0011, ADR 0027): report view (period comparison and
remediation pace), CSV / PDF export and the audit view. Application Owners see only their Applications."""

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
from sscc.authorization.policy import Cap, not_found, require, require_page
from sscc.db import get_session
from sscc.domain import AUDIT_VIEW_CATEGORIES
from sscc.findings.sla import BusinessCalendar
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.reports import export
from sscc.reports.audit_view import ROLE_LABEL, audit_view
from sscc.timeutil import utcnow

router = APIRouter(prefix="/api", tags=["reports"])


def _check_scope(principal: Principal, flt: PageFilter) -> None:
    """An explicit out-of-scope Application is 404, never a silently empty report (ADR 0027)."""
    for app_id in flt.application_ids:
        if not principal.sees(app_id):
            raise not_found()


def report_data(
    session: Session, principal: Principal, flt: PageFilter, cal: BusinessCalendar, day: date
) -> dict[str, Any]:
    ds = data.load(session, principal, flt)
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
    require(principal, Cap.EXPORT)
    if fmt not in ("csv", "pdf"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "format must be csv or pdf")
    _check_scope(principal, flt)
    rep = report_data(session, principal, flt, cal, day)
    names = [a["name"] for a in rep["applications"]] if flt.application_ids else []
    role = ROLE_LABEL[lang].get(principal.active_role or "", principal.active_role)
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
            "role_scope": "all" if principal.scope_all else sorted(principal.scope),
            "rows": 0 if rep["current"] is None else len(export.ROWS),
            "applications": [a["id"] for a in rep["applications"]],
        },
    )
    session.commit()
    name = f"sscc-report-{day.isoformat()}.{fmt}"
    return Response(
        content=content, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )


@router.get("/audit-events")
def audit_events(
    days: int = Query(14),
    actor: str | None = Query(None, max_length=80),
    category: str | None = Query(None),
    q: str = Query("", max_length=200),
    application_id: str | None = Query(None),
    limit: int = Query(12, ge=1, le=500),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    day: date = Depends(today),
) -> dict[str, Any]:
    require_page(principal, Cap.VIEW_AUDIT)
    if days not in (7, 14, 30):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "days must be 7, 14 or 30")
    if category in ("", "all"):
        category = None
    if category is not None and category not in AUDIT_VIEW_CATEGORIES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "unknown category")
    if application_id and not principal.sees(application_id):
        raise not_found()
    return audit_view(
        session,
        principal,
        days=days,
        actor=actor if actor not in ("", "all") else None,
        category=category,
        q=q,
        application_id=application_id,
        limit=limit,
        lang=lang,
        today=day,
    )
