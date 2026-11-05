"""Findings grouped by Application, detail and workflow actions (plan 12.3, 12.6, 12.7, spec 0002)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sscc.authorization.policy import not_found, visible_application_ids
from sscc.db import get_session
from sscc.findings.query import apply_sort, detail_out, exception_out, finding_query, lookup_names, to_out
from sscc.findings.service import FindingService
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.models import Application, ExceptionRequest, Finding, SavedView
from sscc.overview.portfolio import build_portfolio, risk_order
from sscc.schemas import (
    BulkRequest,
    BulkResult,
    EvidenceRequest,
    ExceptionCreateRequest,
    ExceptionDecisionRequest,
    ExceptionOut,
    FindingDetailOut,
    FindingGroupOut,
    FindingOut,
    MergeRequest,
    Page,
    PriorityRequest,
    RetestRequest,
    SavedViewIn,
    SavedViewOut,
    SplitRequest,
    TransitionRequest,
)
from sscc.timeutil import utcnow

router = APIRouter(prefix="/api", tags=["findings"])

FILTER_KEYS = (
    "q",
    "status",
    "priority",
    "severity",
    "application_id",
    "finding_type",
    "scanner",
    "sla_state",
    "open_only",
    "sort",
)


def _filters(request: Request) -> dict[str, str]:
    return {k: v for k in FILTER_KEYS if (v := request.query_params.get(k)) is not None}


@router.get("/findings", response_model=Page[FindingOut])
def list_findings(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> Page[FindingOut]:
    params = _filters(request)
    now = utcnow()
    stmt = finding_query(principal, params, now)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        apply_sort(stmt, params.get("sort")).offset((page - 1) * page_size).limit(page_size)
    ).all()
    apps, envs = lookup_names(session)
    return Page(items=[to_out(f, apps, envs, now) for f in rows], total=total, page=page, page_size=page_size)


@router.get("/findings/groups", response_model=Page[FindingGroupOut])
def finding_groups(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> Page[FindingGroupOut]:
    """Findings matching the usual filters, grouped by Application. Lists Applications with at least one
    match plus any Application named in ``application_id`` (so a drill-down can always expand it)."""
    params = _filters(request)
    now = utcnow()
    matched_q = finding_query(principal, params, now).subquery()
    matched: dict[str, int] = {
        app_id: count
        for app_id, count in session.execute(
            select(matched_q.c.application_id, func.count()).group_by(matched_q.c.application_id)
        )
    }
    requested = {a for a in (params.get("application_id") or "").split(",") if a}
    visible = visible_application_ids(principal)
    ids = set(matched) | requested
    if visible is not None:
        ids &= visible
    apps = list(session.scalars(select(Application).where(Application.id.in_(ids or {"-"}))))
    items, _ = build_portfolio(session, apps, now)
    groups = sorted(
        (FindingGroupOut(application=item, matched=matched.get(item.id, 0)) for item in items),
        key=lambda g: (*risk_order(g.application)[:3], -g.matched, g.application.name.lower()),
    )
    start = (page - 1) * page_size
    return Page(items=groups[start : start + page_size], total=len(groups), page=page, page_size=page_size)


def _detail(session: Session, principal: Principal, finding: Finding) -> FindingDetailOut:
    session.commit()
    session.refresh(finding)
    return detail_out(session, principal, finding)


@router.get("/findings/{finding_id}", response_model=FindingDetailOut)
def get_finding(
    finding_id: int, principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> FindingDetailOut:
    return detail_out(session, principal, FindingService(session, principal).load(finding_id))


@router.post("/findings/bulk", response_model=BulkResult)
def bulk(
    body: BulkRequest, principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> BulkResult:
    result = FindingService(session, principal).bulk(body)
    session.commit()
    return result


@router.post("/findings/{finding_id}/transition", response_model=FindingDetailOut)
def transition(
    finding_id: int,
    body: TransitionRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> FindingDetailOut:
    return _detail(session, principal, FindingService(session, principal).transition(finding_id, body))


@router.post("/findings/{finding_id}/priority", response_model=FindingDetailOut)
def priority(
    finding_id: int,
    body: PriorityRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> FindingDetailOut:
    return _detail(session, principal, FindingService(session, principal).set_priority(finding_id, body))


@router.post("/findings/{finding_id}/evidence", response_model=FindingDetailOut)
def evidence(
    finding_id: int,
    body: EvidenceRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> FindingDetailOut:
    return _detail(session, principal, FindingService(session, principal).add_evidence(finding_id, body))


@router.post("/findings/{finding_id}/retest", response_model=FindingDetailOut)
def retest(
    finding_id: int,
    body: RetestRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> FindingDetailOut:
    return _detail(session, principal, FindingService(session, principal).request_retest(finding_id, body))


@router.post("/findings/{finding_id}/exceptions", response_model=FindingDetailOut)
def request_exception(
    finding_id: int,
    body: ExceptionCreateRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> FindingDetailOut:
    return _detail(session, principal, FindingService(session, principal).request_exception(finding_id, body))


@router.post("/findings/{finding_id}/merge", response_model=FindingDetailOut)
def merge(
    finding_id: int,
    body: MergeRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> FindingDetailOut:
    return _detail(session, principal, FindingService(session, principal).merge(finding_id, body))


@router.post("/findings/{finding_id}/split", response_model=FindingDetailOut)
def split(
    finding_id: int,
    body: SplitRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> FindingDetailOut:
    return _detail(session, principal, FindingService(session, principal).split(finding_id, body))


# --------------------------------------------------------------------------- exceptions


@router.get("/exceptions", response_model=list[ExceptionOut])
def list_exceptions(
    status: str = Query("pending", max_length=20),
    application_id: str | None = Query(default=None, max_length=64),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> list[ExceptionOut]:
    stmt = select(ExceptionRequest, Finding).join(Finding, Finding.id == ExceptionRequest.finding_id)
    visible = visible_application_ids(principal)
    if visible is not None:
        stmt = stmt.where(Finding.application_id.in_(visible or {"-"}))
    if status != "all":
        stmt = stmt.where(ExceptionRequest.status == status)
    if application_id:
        stmt = stmt.where(Finding.application_id == application_id)
    rows = session.execute(stmt.order_by(ExceptionRequest.created_at.desc()).limit(500)).all()
    return [exception_out(session, principal, e, f) for e, f in rows]


@router.post("/exceptions/{exception_id}/decision", response_model=ExceptionOut)
def decide(
    exception_id: int,
    body: ExceptionDecisionRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> ExceptionOut:
    exc = FindingService(session, principal).decide_exception(exception_id, body)
    session.commit()
    session.refresh(exc)
    finding = session.get_one(Finding, exc.finding_id)
    return exception_out(session, principal, exc, finding)


# --------------------------------------------------------------------------- saved views


@router.get("/saved-views", response_model=list[SavedViewOut])
def saved_views(
    principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> list[SavedViewOut]:
    rows = session.scalars(
        select(SavedView).where(SavedView.owner_oid == principal.oid).order_by(SavedView.name)
    )
    return [SavedViewOut.model_validate(v) for v in rows]


@router.post("/saved-views", response_model=SavedViewOut, status_code=201)
def create_saved_view(
    body: SavedViewIn, principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> SavedViewOut:
    count = session.scalar(select(func.count(SavedView.id)).where(SavedView.owner_oid == principal.oid)) or 0
    if count >= 50:
        raise HTTPException(422, "saved view limit reached (50)")
    view = SavedView(owner_oid=principal.oid, name=body.name, page=body.page, query=body.query.lstrip("?"))
    session.add(view)
    session.commit()
    return SavedViewOut.model_validate(view)


@router.delete("/saved-views/{view_id}", status_code=204)
def delete_saved_view(
    view_id: int, principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> None:
    view = session.get(SavedView, view_id)
    if view is None or view.owner_oid != principal.oid:
        raise not_found()
    session.delete(view)  # personal UI preference - not a governed record
    session.commit()
