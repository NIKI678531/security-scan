"""Applications (plan 12.4) and the Application Registry."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.authorization.policy import Cap, can, not_found, require, require_view, visible_application_ids
from sscc.db import get_session
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.models import Application, Assignment, AuditEvent, Finding, Person, Repository, ScanRun, Workflow
from sscc.overview.metrics import (
    finding_metrics,
    priority_status_matrix,
    scoped_apps,
    weekly_trend,
    workflow_coverage,
    worst_freshness,
)
from sscc.schemas import (
    ApplicationDetailOut,
    ApplicationOut,
    ApplicationUpdate,
    AuditEventOut,
    EnvironmentOut,
    MatrixCell,
    PersonOut,
    RepositoryOut,
)
from sscc.timeutil import utcnow

router = APIRouter(prefix="/api/applications", tags=["applications"])

OWNER_EDITABLE = {
    "name",
    "description",
    "business_owner",
    "business_owner_email",
    "technical_owner",
    "technical_owner_email",
    "escalation_contact",
    "escalation_contact_email",
    "notify_emails",
}
ADMIN_ONLY_FIELDS = {"status", "tracking_mode", "sla_tier", "owner_group_id", "member_group_id"}


def _last_deploy(session: Session, app: Application) -> datetime | None:
    """Latest successful default-branch release run (CD); runs titled ``target=UAT`` are not deployments
    to production, so a ``target=PRD`` title wins when the workflow publishes one."""
    return session.scalar(
        select(ScanRun.gh_completed_at)
        .join(Workflow, Workflow.id == ScanRun.workflow_id)
        .join(Repository, Repository.id == ScanRun.repository_id)
        .where(
            Repository.application_id == app.id,
            ScanRun.is_default_branch.is_(True),
            ScanRun.conclusion == "success",
            or_(Workflow.name.ilike("%release%"), Workflow.name.ilike("CD %")),
            or_(ScanRun.display_title.is_(None), ~ScanRun.display_title.ilike("%target=UAT%")),
        )
        .order_by(ScanRun.gh_completed_at.desc())
        .limit(1)
    )


def _summary(session: Session, apps: list[Application]) -> list[ApplicationOut]:
    ids = [a.id for a in apps]
    metrics = finding_metrics(session, ids)
    coverage = workflow_coverage(session, ids)
    out = []
    for app in apps:
        m = metrics[app.id]
        repos = {r.full_name for r in app.repositories}
        items = [c for c in coverage if c.repository in repos]
        out.append(
            ApplicationOut(
                id=app.id,
                name=app.name,
                status=app.status,
                tracking_mode=app.tracking_mode,
                business_owner=app.business_owner,
                technical_owner=app.technical_owner,
                freshness=worst_freshness(items),
                last_scan_at=max((c.last_run_at for c in items if c.last_run_at), default=None),
                open_critical=m.open_critical,
                open_high=m.open_high,
                backlog=m.backlog,
                overdue=m.overdue,
                sla_met_rate=m.sla_met_rate,
                new_30d=m.new_30d,
                closed_30d=m.closed_30d,
                last_deploy_at=_last_deploy(session, app),
            )
        )
    return out


@router.get("", response_model=list[ApplicationOut])
def list_applications(
    principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> list[ApplicationOut]:
    apps = scoped_apps(session, visible_application_ids(principal), None, official_only=False)
    return _summary(session, apps)


def _detail(session: Session, principal: Principal, app: Application) -> ApplicationDetailOut:
    base = _summary(session, [app])[0]
    assignee_oids = session.scalars(
        select(Assignment.assignee_oid)
        .join(Finding, Finding.id == Assignment.finding_id)
        .where(Finding.application_id == app.id)
        .distinct()
    ).all()
    people = session.scalars(select(Person).where(Person.entra_oid.in_(assignee_oids or ["-"]))).all()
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
        business_owner_email=app.business_owner_email,
        technical_owner_email=app.technical_owner_email,
        escalation_contact=app.escalation_contact,
        escalation_contact_email=app.escalation_contact_email,
        sla_tier=app.sla_tier,
        owner_group_id=app.owner_group_id,
        member_group_id=app.member_group_id,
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
        assignees=[PersonOut(oid=p.entra_oid, name=p.display_name, email=p.email) for p in people],
        recent_activity=[AuditEventOut.model_validate(e) for e in activity],
        can_edit=can(principal, Cap.MAINTAIN_APP, app.id),
        row_version=app.row_version,
    )


@router.get("/{app_id}", response_model=ApplicationDetailOut)
def get_application(
    app_id: str, principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> ApplicationDetailOut:
    app = session.get(Application, app_id)
    if app is None:
        raise not_found()
    require_view(principal, app.id)
    return _detail(session, principal, app)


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
        raise HTTPException(409, "This application changed since you opened it. Reload and retry.")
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
