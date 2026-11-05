"""Applications (plan 12.4, spec 0002): portfolio rows, Owner workloads, detail, maintenance and Owners."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.authorization.policy import Cap, can, not_found, require, require_view, visible_application_ids
from sscc.db import get_session
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.models import Application, AuditEvent
from sscc.overview.metrics import priority_status_matrix, scoped_apps, weekly_trend, workflow_coverage
from sscc.overview.portfolio import build_portfolio, owner_workloads
from sscc.overview.remediation_board import LANES, remediation_board, remediation_lane_page
from sscc.ownership.service import OwnerValidationError, as_http_error, set_owners
from sscc.schemas import (
    ApplicationDetailOut,
    ApplicationPortfolioItem,
    ApplicationRemediationBoardOut,
    ApplicationUpdate,
    AuditEventOut,
    EnvironmentOut,
    FindingOut,
    MatrixCell,
    OwnersUpdate,
    OwnerWorkloadOut,
    Page,
    RepositoryOut,
)
from sscc.timeutil import utcnow

router = APIRouter(prefix="/api/applications", tags=["applications"])

OWNER_EDITABLE = {
    "name",
    "description",
    "escalation_contact",
    "escalation_contact_email",
    "notify_emails",
}
ADMIN_ONLY_FIELDS = {"status", "tracking_mode", "sla_tier", "auditor_group_id"}


def _conflict() -> HTTPException:
    return HTTPException(409, "This application changed since you opened it. Reload and retry.")


def _visible_apps(session: Session, principal: Principal) -> list[Application]:
    return scoped_apps(session, visible_application_ids(principal), None, official_only=False)


@router.get("", response_model=list[ApplicationPortfolioItem])
def list_applications(
    principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> list[ApplicationPortfolioItem]:
    items, _ = build_portfolio(session, _visible_apps(session, principal))
    return items


@router.get("/owner-workloads", response_model=list[OwnerWorkloadOut])
def list_owner_workloads(
    principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> list[OwnerWorkloadOut]:
    items, _ = build_portfolio(session, _visible_apps(session, principal))
    return owner_workloads(items)


BOARD_FILTERS = ("q", "application_id", "owner", "priority", "status", "finding_type", "sla_state")


@router.get("/remediation-board", response_model=Page[ApplicationRemediationBoardOut])
def get_remediation_board(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> Page[ApplicationRemediationBoardOut]:
    params = {
        key: value
        for key in BOARD_FILTERS
        if (value := request.query_params.get(key)) is not None
    }
    return remediation_board(
        session,
        principal,
        _visible_apps(session, principal),
        params,
        page=page,
        page_size=page_size,
        now=utcnow(),
    )


def _load(session: Session, principal: Principal, app_id: str) -> Application:
    app = session.get(Application, app_id)
    if app is None:
        raise not_found()
    require_view(principal, app.id)
    return app


@router.get("/{app_id}/remediation-lanes/{lane}", response_model=Page[FindingOut])
def get_remediation_lane(
    app_id: str,
    lane: str,
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=20),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> Page[FindingOut]:
    if lane not in LANES:
        raise HTTPException(422, "lane must be to_do, in_progress or done")
    params = {
        key: value
        for key in BOARD_FILTERS
        if (value := request.query_params.get(key)) is not None
    }
    return remediation_lane_page(
        session,
        principal,
        _load(session, principal, app_id),
        lane,
        params,
        page=page,
        page_size=page_size,
        now=utcnow(),
    )


def _detail(session: Session, principal: Principal, app: Application) -> ApplicationDetailOut:
    base = build_portfolio(session, [app])[0][0]
    activity = (
        session.scalars(
            select(AuditEvent)
            .where(AuditEvent.application_id == app.id)
            .order_by(AuditEvent.id.desc())
            .limit(25)
        ).all()
        if can(principal, Cap.VIEW_AUDIT, app.id)
        else []
    )
    return ApplicationDetailOut(
        **base.model_dump(),
        description=app.description,
        escalation_contact=app.escalation_contact,
        escalation_contact_email=app.escalation_contact_email,
        sla_tier=app.sla_tier,
        auditor_group_id=app.auditor_group_id,
        notify_emails=app.notify_emails or [],
        teams_channel_configured=bool(app.teams_webhook_secret_name),
        onboarded_at=app.onboarded_at,
        repositories=[
            RepositoryOut(
                id=r.id,
                full_name=r.full_name,
                default_branch=r.default_branch,
                github_repo_id=r.github_repo_id,
                active=r.active,
            )
            for r in app.repositories
        ],
        environments=[EnvironmentOut.model_validate(e) for e in app.environments],
        workflows=workflow_coverage(session, [app.id]),
        trend=weekly_trend(session, [app.id], 12),
        matrix=[MatrixCell(**c) for c in priority_status_matrix(session, app.id)],
        recent_activity=[AuditEventOut.model_validate(e) for e in activity],
        can_edit=can(principal, Cap.MAINTAIN_APP, app.id),
        can_manage_owners=can(principal, Cap.CONFIGURE_POLICY, app.id),
    )


@router.get("/{app_id}", response_model=ApplicationDetailOut)
def get_application(
    app_id: str, principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> ApplicationDetailOut:
    return _detail(session, principal, _load(session, principal, app_id))


@router.patch("/{app_id}", response_model=ApplicationDetailOut)
def update_application(
    app_id: str,
    body: ApplicationUpdate,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> ApplicationDetailOut:
    app = session.get(Application, app_id)
    if app is None:
        raise not_found()
    require(principal, Cap.MAINTAIN_APP, app.id)
    if app.row_version != body.row_version:
        raise _conflict()
    changes = body.model_dump(exclude_unset=True, exclude={"row_version"})
    admin_fields = set(changes) & ADMIN_ONLY_FIELDS
    if admin_fields:
        require(principal, Cap.CONFIGURE_POLICY, app.id)
    before = {k: getattr(app, k) for k in changes}
    for key, value in changes.items():
        setattr(app, key, value)
    if changes.get("tracking_mode") == "official" and app.onboarded_at is None:
        app.onboarded_at = utcnow()
    if changes.get("status") == "retired" and app.retired_at is None:
        app.retired_at = utcnow()
    audit.record(
        session,
        principal,
        "application.updated",
        "application",
        app.id,
        application_id=app.id,
        before=before,
        after=changes,
        details={"fields": sorted(changes)},
    )
    session.commit()
    session.refresh(app)
    return _detail(session, principal, app)


@router.put("/{app_id}/owners", response_model=ApplicationPortfolioItem)
def update_owners(
    app_id: str,
    body: OwnersUpdate,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> ApplicationPortfolioItem:
    """Replace the 1-2 Application Owners (ADR 0014). 404 out of scope, 403 non-admin, 422 invalid list,
    409 stale ``row_version``."""
    app = session.get(Application, app_id)
    if app is None:
        raise not_found()
    require(principal, Cap.CONFIGURE_POLICY, app.id)
    if app.row_version != body.row_version:
        raise _conflict()
    try:
        set_owners(session, principal, app, body.owner_oids, source="api")
    except OwnerValidationError as exc:
        raise as_http_error(exc) from exc
    session.commit()
    session.refresh(app)
    return build_portfolio(session, [app])[0][0]
