"""Reports & Audit (plan 12.5), plus administrator configuration (holidays)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sscc import telemetry
from sscc.audit import service as audit
from sscc.authorization.policy import Cap, can, require, visible_application_ids
from sscc.db import get_session
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.models import AuditEvent, Holiday
from sscc.reports.service import CATALOGUE, ReportBuilder, render_csv, render_pdf
from sscc.schemas import AuditEventOut, HolidayIn, HolidayOut, Page, ReportDescriptor
from sscc.timeutil import HKT

router = APIRouter(prefix="/api", tags=["reports"])


@router.get("/reports", response_model=list[ReportDescriptor])
def catalogue(principal: Principal = Depends(get_principal)) -> list[ReportDescriptor]:
    return CATALOGUE


@router.get("/reports/{key}")
def export(
    key: str,
    request: Request,
    fmt: str = Query("csv", alias="format", pattern="^(csv|pdf)$"),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> Response:
    params = {k: v for k, v in request.query_params.items() if k != "format"}
    report = ReportBuilder(session, principal, params).build(key)
    body = render_pdf(report) if fmt == "pdf" else render_csv(report)
    app_filter = params.get("application_id", "")
    audit.record(
        session,
        principal,
        "report.exported",
        "report",
        key,
        application_id=app_filter if app_filter and "," not in app_filter else None,
        details={"format": fmt, "filters": params, "rows": report.row_count, "bytes": len(body)},
    )
    session.commit()
    telemetry.emit("export.generated", kind=key, format=fmt, rows=report.row_count, actor_oid=principal.oid)
    stamp = datetime.now(HKT).strftime("%Y%m%d-%H%M")
    media = "application/pdf" if fmt == "pdf" else "text/csv; charset=utf-8"
    return Response(
        body,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="sscc-{key}-{stamp}.{fmt}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/audit-events", response_model=Page[AuditEventOut])
def audit_events(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> Page[AuditEventOut]:
    p = request.query_params
    stmt = select(AuditEvent)
    visible = visible_application_ids(principal)
    if visible is not None:
        allowed = [a for a in visible if can(principal, Cap.VIEW_AUDIT, a)]
        if not allowed:
            raise HTTPException(403, "audit access required")
        stmt = stmt.where(AuditEvent.application_id.in_(allowed))
    if app_id := p.get("application_id"):
        stmt = stmt.where(AuditEvent.application_id == app_id)
    if actor := p.get("actor"):
        stmt = stmt.where(AuditEvent.actor_name.ilike(f"%{actor[:100]}%"))
    if action := p.get("action"):
        stmt = stmt.where(AuditEvent.action.ilike(f"{action[:80]}%"))
    if target_type := p.get("target_type"):
        stmt = stmt.where(AuditEvent.target_type == target_type)
    if target_id := p.get("target_id"):
        stmt = stmt.where(AuditEvent.target_id == target_id)
    try:
        if p.get("date_from"):
            stmt = stmt.where(
                AuditEvent.created_at
                >= datetime.combine(date.fromisoformat(p["date_from"]), time.min, tzinfo=HKT)
            )
        if p.get("date_to"):
            stmt = stmt.where(
                AuditEvent.created_at
                < datetime.combine(date.fromisoformat(p["date_to"]) + timedelta(days=1), time.min, tzinfo=HKT)
            )
    except ValueError as exc:
        raise HTTPException(422, "dates must be YYYY-MM-DD") from exc
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        stmt.order_by(AuditEvent.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return Page(
        items=[AuditEventOut.model_validate(r) for r in rows], total=total, page=page, page_size=page_size
    )


@router.get("/admin/audit-chain")
def verify_audit_chain(
    principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> dict[str, object]:
    if not (principal.is_security_admin or principal.is_global_auditor):
        raise HTTPException(403, "audit access required")
    result = audit.verify_chain(session)
    return {
        "ok": result.ok,
        "checked": result.checked,
        "first_bad_event_id": result.first_bad_event_id,
        "reason": result.reason,
    }


@router.get("/admin/holidays", response_model=list[HolidayOut])
def holidays(
    year: int | None = Query(default=None, ge=2000, le=2100),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> list[HolidayOut]:
    stmt = select(Holiday).order_by(Holiday.day)
    if year:
        stmt = stmt.where(Holiday.day >= date(year, 1, 1), Holiday.day <= date(year, 12, 31))
    return [HolidayOut.model_validate(h) for h in session.scalars(stmt)]


@router.post("/admin/holidays", response_model=HolidayOut, status_code=201)
def add_holiday(
    body: HolidayIn, principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> HolidayOut:
    require(principal, Cap.CONFIGURE_POLICY, None)
    if session.get(Holiday, body.day) is not None:
        raise HTTPException(409, "holiday already exists")
    holiday = Holiday(day=body.day, name=body.name, source="company", created_by=principal.label())
    session.add(holiday)
    audit.record(
        session,
        principal,
        "policy.holiday_added",
        "holiday",
        body.day.isoformat(),
        details={"name": body.name},
    )
    session.commit()
    return HolidayOut.model_validate(holiday)


@router.delete("/admin/holidays/{day}", status_code=204)
def remove_holiday(
    day: date, principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> None:
    require(principal, Cap.CONFIGURE_POLICY, None)
    holiday = session.get(Holiday, day)
    if holiday is None:
        raise HTTPException(404, "not found")
    audit.record(
        session,
        principal,
        "policy.holiday_removed",
        "holiday",
        day.isoformat(),
        details={"name": holiday.name, "source": holiday.source},
    )
    session.delete(holiday)  # calendar configuration, fully audited; findings keep their computed deadlines
    session.commit()
