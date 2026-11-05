"""Reports & Audit (plan 12.5). Holiday maintenance and on-demand audit-chain checks were removed with the
System page (ADR 0013); the Worker verifies the chain daily and ``worker verify-audit-chain`` remains."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sscc import telemetry
from sscc.audit import service as audit
from sscc.authorization.policy import Cap, can, visible_application_ids
from sscc.db import get_session
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.models import AuditEvent
from sscc.reports.service import CATALOGUE, ReportBuilder, render_csv, render_pdf
from sscc.schemas import AuditEventOut, Page, ReportDescriptor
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
