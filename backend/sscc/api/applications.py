"""Applications (Spec 0014 / 0015 / 0016): Application Detail, configuration and importance, Owners,
onboarding, SLA and Priority settings, one remediation package per Application, adding / removing / restoring
Applications and the Admin console › 应用 list. The former Applications page endpoints (remediation dashboard,
board, lanes, risk summary) are retired: the board lives in the Findings groups and Application Detail."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from sscc.analytics import dataset as data
from sscc.analytics import insights
from sscc.analytics.filters import DateRange, PageFilter
from sscc.analytics.runs import MANUAL_DISCARDED, latest_runs, pipeline_status, run_label, run_time
from sscc.api.deps import calendar, language, today
from sscc.api.overview import kpi_block
from sscc.api.scan_runs import run_summary, uploads_by_run
from sscc.applications import packages
from sscc.applications import sla_policy as slap
from sscc.audit import service as audit
from sscc.authorization.policy import Cap, can, forbidden, not_found, require, require_any, require_view
from sscc.config import Settings, get_settings
from sscc.db import get_session
from sscc.domain import (
    DEFAULT_PRIORITY_POLICY,
    MAX_OWNERS,
    MIN_OWNERS,
    PIPELINES,
    Role,
    ScopeRule,
)
from sscc.findings import lanes
from sscc.findings.query import (
    ListFilter,
    app_counts,
    app_header,
    priority_policy_dict,
    select_rows,
    sla_policy_dict,
)
from sscc.findings.sla import MAX_SLA_DAYS, MIN_SLA_DAYS, BusinessCalendar
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.ingestion.blobstore import get_blob_store, key_from_uri
from sscc.models import Application, Finding, RemediationPackage, ScanRun, UserRole
from sscc.ownership.service import OwnerValidationError, set_owners
from sscc.timeutil import HKT, utcnow

router = APIRouter(prefix="/api/applications", tags=["applications"])

DETAIL_DONE_DAYS = 60
IMPORTANCE_PATTERN = r"^(critical|high|medium)$"


class SlaItem(BaseModel):
    application_id: str
    row_version: int


class ClockStart(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    mode: str = Field(pattern=r"^(first_seen|date)$")
    start_date: date | None = Field(default=None, alias="date")


class SlaDays(BaseModel):
    critical: int = Field(ge=MIN_SLA_DAYS, le=MAX_SLA_DAYS)
    high: int = Field(ge=MIN_SLA_DAYS, le=MAX_SLA_DAYS)
    medium: int = Field(ge=MIN_SLA_DAYS, le=MAX_SLA_DAYS)
    low: int = Field(ge=MIN_SLA_DAYS, le=MAX_SLA_DAYS)


class SlaPolicyRequest(BaseModel):
    items: list[SlaItem] = Field(min_length=1, max_length=200)
    days: SlaDays
    clock_start: ClockStart
    reason: str = Field(min_length=1, max_length=1000)


class VersionedApp(BaseModel):
    id: str
    row_version: int


class Priorities(BaseModel):
    critical: str = Field(pattern=r"^P[0-3]$")
    high: str = Field(pattern=r"^P[0-3]$")
    medium: str = Field(pattern=r"^P[0-3]$")
    low: str = Field(pattern=r"^P[0-3]$")


class PriorityPolicyRequest(BaseModel):
    applications: list[VersionedApp] = Field(min_length=1, max_length=200)
    priorities: Priorities


class OwnersRequest(BaseModel):
    row_version: int
    owner_oids: list[str] = Field(max_length=5)


class ApplicationPatch(BaseModel):
    row_version: int
    name: str | None = Field(default=None, min_length=1, max_length=200)
    importance: str | None = Field(default=None, pattern=IMPORTANCE_PATTERN)
    notify_emails: list[str] | None = Field(default=None, max_length=20)
    cadence_hours: dict[str, int] | None = None


class NewApplication(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    importance: str = Field(default="high", pattern=IMPORTANCE_PATTERN)
    owner_oids: list[str] = Field(max_length=5)
    notify_emails: list[str] = Field(default_factory=list, max_length=20)
    repository: str | None = Field(default=None, max_length=200)


class Versioned(BaseModel):
    row_version: int


class OnboardingRequest(BaseModel):
    row_version: int
    reason: str = Field(min_length=3, max_length=1000)


class PackageRequest(BaseModel):
    finding_ids: list[int] | None = None


def _policy(body_days: SlaDays, clock: ClockStart, day: date) -> slap.Policy:
    if clock.mode == "date":
        if clock.start_date is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "clock_start.date is required")
        if clock.start_date > day + timedelta(days=365):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "clock_start.date is too far ahead")
    return slap.Policy(body_days.model_dump(), clock.start_date if clock.mode == "date" else None)


def _live_app(session: Session, principal: Principal, app_id: str) -> Application:
    app = session.get(Application, app_id)
    if app is None or not app.is_live or not principal.sees(app_id):
        raise not_found()
    return app


def _apps_with(session: Session, principal: Principal, ids: list[str], cap: Cap) -> list[Application]:
    """All-or-nothing bulk settings: any invisible Application → 404, any without ``cap`` → 403."""
    apps = [_live_app(session, principal, app_id) for app_id in ids]
    for app in apps:
        if not can(principal, cap, app.id):
            raise forbidden(f"missing permission: {cap.value}")
    if len({a.id for a in apps}) != len(apps):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "duplicate application")
    return apps


# ------------------------------------------------------------ SLA and Priority settings (fixed paths first)


@router.get("/sla-policy/preview")
def sla_preview(
    application_ids: str = Query(..., min_length=1),
    critical: int = Query(..., ge=MIN_SLA_DAYS, le=MAX_SLA_DAYS),
    high: int = Query(..., ge=MIN_SLA_DAYS, le=MAX_SLA_DAYS),
    medium: int = Query(..., ge=MIN_SLA_DAYS, le=MAX_SLA_DAYS),
    low: int = Query(..., ge=MIN_SLA_DAYS, le=MAX_SLA_DAYS),
    clock_start: date | None = Query(None),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    cal: BusinessCalendar = Depends(calendar),
) -> dict[str, Any]:
    ids = [a for a in application_ids.split(",") if a]
    apps = _apps_with(session, principal, ids, Cap.SET_APPLICATION_SLA)
    policy = slap.Policy({"critical": critical, "high": high, "medium": medium, "low": low}, clock_start)
    return slap.preview(session, apps, policy, cal).as_dict()


@router.put("/sla-policy")
def set_sla_policy(
    body: SlaPolicyRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    """Bulk SLA setting: all-or-nothing; one ``application.sla_policy_changed`` per Application."""
    apps = _apps_with(session, principal, [i.application_id for i in body.items], Cap.SET_APPLICATION_SLA)
    for app, item in zip(apps, body.items, strict=True):
        if not app.is_onboarded:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"{app.id} is not onboarded")
        if app.row_version != item.row_version:
            raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    reason = body.reason.strip()
    if not reason:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "reason is required")
    policy = _policy(body.days, body.clock_start, day)
    events = slap.apply(session, principal, apps, policy, reason, cal)
    session.commit()
    return {
        "applications": [{"id": a.id, "row_version": a.row_version} for a in apps],
        "audit_events": [f"AUD-{e}" for e in events],
    }


def _effective_priorities(app: Application) -> dict[str, str]:
    return {s: (app.priority_policy or {}).get(s) or p for s, p in DEFAULT_PRIORITY_POLICY.items()}


@router.put("/priority-policy")
def set_priority_policy(
    body: PriorityPolicyRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Priority per Application × severity (ADR 0034 D3): all-or-nothing, no reason, one audit event per
    Application. It relabels current and future Findings and never changes a due date, SLA, KPI or
    reminder."""
    apps = _apps_with(session, principal, [a.id for a in body.applications], Cap.SET_PRIORITY)
    for app, item in zip(apps, body.applications, strict=True):
        if app.row_version != item.row_version:
            raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    wanted = body.priorities.model_dump()
    stored = None if wanted == dict(DEFAULT_PRIORITY_POLICY) else wanted
    changed: list[tuple[Application, dict[str, str]]] = []
    for app in apps:
        before = _effective_priorities(app)
        if before == wanted:
            continue
        app.priority_policy = stored
        app.updated_at = utcnow()
        changed.append((app, before))
    session.flush()
    events = []
    for app, before in changed:
        event = audit.record(
            session,
            principal,
            "application.priority_policy_changed",
            "application",
            app.id,
            application_id=app.id,
            before=before,
            after=wanted,
            details={"before": before, "after": wanted, "application": app.name},
        )
        events.append(event)
    session.flush()
    session.commit()
    return {
        "applications": [{"id": a.id, "row_version": a.row_version} for a in apps],
        "audit_events": [e.key for e in events],
    }


# --------------------------------------------------------------------------- lists


def _console_row(session: Session, principal: Principal, app: Application) -> dict[str, Any]:
    return {
        "id": app.id,
        "name": app.name,
        "importance": app.importance,
        "owners": [{"oid": o.person_oid, "name": o.person.display_name} for o in app.owners],
        "onboarding_status": app.onboarding_status,
        "onboarding_source": app.onboarding_source,
        "row_version": app.row_version,
        "permissions": {
            "maintain_application": can(principal, Cap.MAINTAIN_APPLICATION, app.id),
            "maintain_owners": can(principal, Cap.MAINTAIN_OWNERS, app.id),
        },
    }


def _finding_counts(session: Session, app_ids: list[str]) -> dict[str, tuple[int, int]]:
    if not app_ids:
        return {}
    rows = session.execute(
        select(Finding.application_id, Finding.state, func.count(Finding.id))
        .where(Finding.application_id.in_(app_ids), Finding.withdrawn_at.is_(None))
        .group_by(Finding.application_id, Finding.state)
    ).all()
    out: dict[str, tuple[int, int]] = {}
    for app_id, state, n in rows:
        total, todo = out.get(app_id, (0, 0))
        out[app_id] = (total + n, todo + (n if state == "to_do" else 0))
    return out


@router.get("")
def list_applications(
    manage: bool = Query(False),
    removed: bool = Query(False),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """``manage=true``: Admin console › 应用 (Applications inside the maintain_application / maintain_owners
    scope); ``removed=true``: 已删除 (Dashboard Admin only); otherwise the Applications the caller can see."""
    if removed:
        if not can(principal, Cap.MANAGE_ACCESS):
            raise not_found()
        rows = list(
            session.scalars(
                select(Application)
                .where(Application.removed_at.is_not(None))
                .options(selectinload(Application.owners))
                .order_by(Application.removed_at.desc())
            )
        )
        counts = _finding_counts(session, [a.id for a in rows])
        return {
            "items": [
                {
                    "id": a.id,
                    "name": a.name,
                    "owners": [{"oid": o.person_oid, "name": o.person.display_name} for o in a.owners],
                    "removed_at": a.removed_at,
                    "removed_by": a.removed_by,
                    "findings": counts.get(a.id, (0, 0))[0],
                    "to_do": counts.get(a.id, (0, 0))[1],
                    "row_version": a.row_version,
                }
                for a in rows
            ]
        }
    if manage:
        require_any(principal, Cap.MAINTAIN_APPLICATION, Cap.MAINTAIN_OWNERS)
        apps = [
            a
            for a in data.scope_applications(session, principal)
            if can(principal, Cap.MAINTAIN_APPLICATION, a.id) or can(principal, Cap.MAINTAIN_OWNERS, a.id)
        ]
        return {
            "items": [_console_row(session, principal, a) for a in apps],
            "permissions": {
                "add": can(principal, Cap.MAINTAIN_APPLICATION) and can(principal, Cap.MAINTAIN_OWNERS),
                "restore": can(principal, Cap.MANAGE_ACCESS),
            },
        }
    apps = data.scope_applications(session, principal)
    if not apps and not principal.grants:
        raise not_found()
    return {"items": [_console_row(session, principal, a) for a in apps]}


# --------------------------------------------------------------------------- add / remove / restore


def _slug(session: Session, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:56] or "app"
    slug, n = base, 1
    while session.get(Application, slug) is not None:
        n += 1
        slug = f"{base}-{n}"
    return slug


def _clean_emails(values: list[str]) -> list[str]:
    return [e.strip().lower() for e in values if e.strip()]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_application(
    body: NewApplication,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """新增应用 (Spec 0016): not onboarded until its first confirmed upload (or its pipelines via the
    Registry). An Admin whose scope is ``selected`` gets the new Application added to that list."""
    if not can(principal, Cap.MAINTAIN_APPLICATION) or not can(principal, Cap.MAINTAIN_OWNERS):
        raise forbidden("missing permission: maintain_application + maintain_owners")
    name = body.name.strip()
    if not name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "name_required")
    if session.scalar(select(Application.id).where(func.lower(Application.name) == name.lower())):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "name_taken")
    owners = list(dict.fromkeys(body.owner_oids))
    if not MIN_OWNERS <= len(owners) <= MAX_OWNERS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "owners_count")
    repo = (body.repository or "").strip() or None
    app = Application(
        id=_slug(session, name),
        name=name,
        importance=body.importance,
        status="active",
        onboarding_status="not_onboarded",
        tracking_mode="dry_run",
        notify_emails=_clean_emails(body.notify_emails),
        onboarding_source="github" if repo else "manual",
        requested_repository=repo,
    )
    session.add(app)
    session.flush()
    try:
        set_owners(session, principal, app, owners, source="create")
    except OwnerValidationError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    added_to: list[str] = []
    admin = principal.grant(Role.ADMIN)
    if not principal.is_dashboard_admin and admin is not None and admin.scope_rule == ScopeRule.SELECTED:
        row = session.scalars(
            select(UserRole).where(
                UserRole.person_oid == principal.oid,
                UserRole.role == Role.ADMIN,
                UserRole.revoked_at.is_(None),
            )
        ).first()
        if row is not None:
            row.application_ids = sorted({*(row.application_ids or []), app.id})
            row.row_version += 1
            added_to.append(principal.oid)
    session.flush()
    audit.record(
        session,
        principal,
        "application.created",
        "application",
        app.id,
        application_id=app.id,
        after={"name": app.name, "importance": app.importance, "owners": owners},
        details={
            "name": app.name,
            "importance": app.importance,
            "owners": owners,
            "repository": repo,
            "added_to_selected_scope_of": added_to,
        },
    )
    session.commit()
    return {"id": app.id, "name": app.name, "row_version": app.row_version}


@router.post("/{app_id}/remove")
def remove_application(
    app_id: str,
    body: Versioned,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """删除应用: hidden from every page, filter, statistic, export and reminder and no longer collected;
    nothing is deleted (Findings, Runs, uploads, Owners and audit stay) and a Dashboard Admin can restore
    it."""
    app = _live_app(session, principal, app_id)
    require(principal, Cap.MAINTAIN_APPLICATION, app_id)
    if body.row_version != app.row_version:
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    counts = _finding_counts(session, [app_id]).get(app_id, (0, 0))
    app.removed_at, app.removed_by = utcnow(), principal.name
    session.flush()
    event = audit.record(
        session,
        principal,
        "application.removed",
        "application",
        app.id,
        application_id=app.id,
        details={"name": app.name, "findings": counts[0], "to_do": counts[1]},
    )
    session.commit()
    return {"id": app.id, "row_version": app.row_version, "audit_event": event.key}


@router.post("/{app_id}/restore")
def restore_application(
    app_id: str,
    body: Versioned,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    if not can(principal, Cap.MANAGE_ACCESS):
        raise not_found()
    app = session.get(Application, app_id)
    if app is None or app.removed_at is None:
        raise not_found()
    if body.row_version != app.row_version:
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    removed = {"removed_at": app.removed_at, "removed_by": app.removed_by}
    app.removed_at, app.removed_by = None, None
    session.flush()
    event = audit.record(
        session,
        principal,
        "application.restored",
        "application",
        app.id,
        application_id=app.id,
        details={"name": app.name, **removed},
    )
    session.commit()
    return {"id": app.id, "row_version": app.row_version, "audit_event": event.key}


# --------------------------------------------------------------------------- detail / configuration


def _detail_lanes(
    session: Session,
    ds: data.Dataset,
    app: data.AppInfo,
    lang: str,
    day: date,
    cal: BusinessCalendar,
) -> dict[str, Any]:
    """Application Detail's always-open columns: every To do card, Done of the last 60 days."""
    flt = PageFilter(application_ids=[app.id])
    rows = select_rows(ds, flt, ListFilter(), lang=lang, today=day, calendar=cal, apply_state=False)
    window = DateRange(day - timedelta(days=DETAIL_DONE_DAYS - 1), day)
    todo, done = lanes.split(rows.by_app.get(app.id, []), window)
    return {
        "todo": lanes.lane_payload(
            session, lanes.sort_todo(todo, "urgency", app), app, lang, day, cal, limit=None
        ),
        "done": lanes.lane_payload(session, lanes.sort_done(done), app, lang, day, cal, limit=None),
    }


@router.get("/{app_id}")
def application_detail(
    app_id: str,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    require_view(principal, app_id)
    ds = data.load(session, principal, PageFilter(application_ids=[app_id]))
    app = ds.app(app_id)
    model = session.get(Application, app_id)
    if app is None or model is None:
        raise not_found()
    rng = PageFilter().range(day)
    latest = latest_runs(session, [app])
    history = list(
        session.scalars(
            select(ScanRun)
            .where(ScanRun.application_id == app_id, ScanRun.ingest_status != MANUAL_DISCARDED)
            .order_by(ScanRun.created_at.desc(), ScanRun.id.desc())
            .limit(12)
        )
    )
    manual_confirmed = bool(
        session.scalar(
            select(func.count(ScanRun.id)).where(
                ScanRun.application_id == app_id,
                ScanRun.source == "manual_upload",
                ScanRun.ingest_status == "imported",
            )
        )
    )
    facts = ds.facts_of(app_id)
    total, to_do = _finding_counts(session, [app_id]).get(app_id, (0, 0))
    uploads = uploads_by_run(session, history)
    pipes = {}
    for p in PIPELINES:
        run = latest.get((app.id, p))
        wf = app.workflows.get(p)
        pipes[p] = {
            "status": pipeline_status(run, wf),
            "run_id": run.id if run else None,
            "label": run_label(run) if run else None,
            "completed_at": run_time(run) if run else None,
            "workflow": wf.name if wf else None,
        }
    return {
        **app_header(app),
        "metrics": app_counts(facts, rng, day, cal) if app.onboarded else None,
        "pipelines": pipes if app.onboarded else None,
        "description": model.description,
        "notify_emails": model.notify_emails or [],
        "requested_repository": model.requested_repository,
        "sources": {"github": bool(app.workflows), "manual": manual_confirmed},
        "sla_policy": sla_policy_dict(app),
        "priority_policy": priority_policy_dict(app),
        "workflows": {
            p: {"id": wf.id, "name": wf.name, "cadence_hours": wf.expected_cadence_hours, "path": wf.path}
            for p, wf in app.workflows.items()
        },
        "kpis": kpi_block(facts, rng, cal, day, app.onboarded),
        "history": [run_summary(r, upload=uploads.get(r.id)) for r in history],
        "lanes": _detail_lanes(session, ds, app, lang, day, cal) if app.onboarded else None,
        "ai_line": insights.ai_application(app, facts, lang, day) if app.onboarded else None,
        "package_count": sum(1 for f in facts if f.is_todo),
        "finding_counts": {"total": total, "to_do": to_do},
        "permissions": {
            "configure": can(principal, Cap.MAINTAIN_APPLICATION, app_id),
            "owners": can(principal, Cap.MAINTAIN_OWNERS, app_id),
            "package": can(principal, Cap.DOWNLOAD_PACKAGE, app_id),
            "upload": can(principal, Cap.UPLOAD_SCAN_RESULTS, app_id),
            "onboard": principal.is_dashboard_admin,
        },
    }


@router.patch("/{app_id}")
def update_application(
    app_id: str,
    body: ApplicationPatch,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """配置应用 / 「负责人与重要程度」: importance changes are ``application.importance_changed``; the other
    fields stay ``application.updated``. No reason."""
    app = _live_app(session, principal, app_id)
    require(principal, Cap.MAINTAIN_APPLICATION, app_id)
    if body.row_version != app.row_version:
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    before = {"name": app.name, "notify_emails": list(app.notify_emails or [])}
    importance_before = app.importance
    if body.name is not None:
        app.name = body.name.strip()
    if body.importance is not None:
        app.importance = body.importance
    if body.notify_emails is not None:
        app.notify_emails = _clean_emails(body.notify_emails)
    cadence_before: dict[str, int | None] = {}
    if body.cadence_hours:
        for repo in app.repositories:
            for wf in repo.workflows:
                if wf.pipeline in body.cadence_hours:
                    hours = body.cadence_hours[wf.pipeline]
                    if not 1 <= hours <= 24 * 60:
                        raise HTTPException(
                            status.HTTP_422_UNPROCESSABLE_ENTITY, "cadence must be 1-1440 hours"
                        )
                    cadence_before[wf.pipeline] = wf.expected_cadence_hours
                    wf.expected_cadence_hours = hours
    app.updated_at = utcnow()
    session.flush()
    after = {"name": app.name, "notify_emails": list(app.notify_emails or [])}
    if app.importance != importance_before:
        audit.record(
            session,
            principal,
            "application.importance_changed",
            "application",
            app.id,
            application_id=app.id,
            before=importance_before,
            after=app.importance,
            details={"before": importance_before, "after": app.importance, "application": app.name},
        )
    if after != before or cadence_before:
        audit.record(
            session,
            principal,
            "application.updated",
            "application",
            app.id,
            application_id=app.id,
            before=before,
            after=after,
            details={
                "before": before,
                "after": after,
                "cadence_before": cadence_before,
                "cadence_after": body.cadence_hours or {},
            },
        )
    session.commit()
    return {"id": app.id, "row_version": app.row_version, "importance": app.importance}


@router.put("/{app_id}/owners")
def put_owners(
    app_id: str,
    body: OwnersRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    app = _live_app(session, principal, app_id)
    require(principal, Cap.MAINTAIN_OWNERS, app_id)
    if body.row_version != app.row_version:
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    try:
        set_owners(session, principal, app, body.owner_oids, source="api")
    except OwnerValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    session.commit()
    return {
        "id": app.id,
        "row_version": app.row_version,
        "owners": [{"oid": o.person_oid, "name": o.person.display_name} for o in app.owners],
    }


def _onboarding(
    app_id: str, body: OnboardingRequest, principal: Principal, session: Session, complete: bool
) -> dict[str, Any]:
    """GitHub onboarding stays a Dashboard Admin decision (ADR 0025 D1)."""
    app = _live_app(session, principal, app_id)
    if not principal.is_dashboard_admin:
        raise forbidden("only a Dashboard Admin completes or reopens scan onboarding")
    if body.row_version != app.row_version:
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    if complete:
        if not app.owners:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "owners are required before onboarding")
        app.onboarding_status, app.status, app.tracking_mode, app.onboarded_at = (
            "onboarded",
            "active",
            "official",
            utcnow(),
        )
    else:
        app.onboarding_status, app.tracking_mode = "not_onboarded", "dry_run"
    app.updated_at = utcnow()
    session.flush()
    audit.record(
        session,
        principal,
        "application.onboarding_completed" if complete else "application.onboarding_reopened",
        "application",
        app.id,
        application_id=app.id,
        details={"reason": body.reason},
    )
    session.commit()
    return {"id": app.id, "onboarding_status": app.onboarding_status, "row_version": app.row_version}


@router.post("/{app_id}/onboarding/complete")
def onboarding_complete(
    app_id: str,
    body: OnboardingRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    return _onboarding(app_id, body, principal, session, True)


@router.post("/{app_id}/onboarding/reopen")
def onboarding_reopen(
    app_id: str,
    body: OnboardingRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    return _onboarding(app_id, body, principal, session, False)


# --------------------------------------------------------------------------- remediation packages


@router.post("/{app_id}/remediation-package", status_code=status.HTTP_201_CREATED)
def create_package(
    app_id: str,
    body: PackageRequest | None = None,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
    lang: str = Depends(language),
) -> dict[str, Any]:
    """One package per Application (ADR 0035 D5): every current To do Finding of it, whatever the page
    filters; the scope is re-checked now and again at download."""
    require(principal, Cap.DOWNLOAD_PACKAGE, app_id)
    if body is not None and body.finding_ids is not None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "finding_ids_not_supported")
    ds = data.load(session, principal, PageFilter(application_ids=[app_id]))
    app = ds.app(app_id)
    if app is None:
        raise not_found()
    chosen = [f for f in ds.all_facts if f.is_todo]
    if not chosen:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "package_empty")
    now = utcnow()
    built = packages.build(session, app, chosen, lang=lang, generated_at=now, actor=principal.name)
    store = get_blob_store(settings)
    uri = store.put(f"packages/{app.id}/{built.sha256}.zip", built.data)
    row = RemediationPackage(
        application_id=app.id,
        finding_ids=[f.id for f in chosen],
        language=lang,
        filters={},
        sha256=built.sha256,
        size_bytes=len(built.data),
        blob_uri=uri,
        file_name=built.file_name,
        manifest=built.manifest,
        generated_by_oid=principal.oid,
        generated_by_name=principal.name,
        generated_at=now,
    )
    session.add(row)
    session.flush()
    event = audit.record(
        session,
        principal,
        "package.generated",
        "remediation_package",
        row.id,
        application_id=app.id,
        details={
            "findings": [f.finding.key for f in chosen],
            "sha256": built.sha256,
            "language": lang,
            "files": built.manifest.get("files", []),
        },
    )
    session.commit()
    return {
        "id": row.id,
        "file_name": row.file_name,
        "sha256": row.sha256,
        "size_bytes": row.size_bytes,
        "files": packages.FILES,
        "manifest": built.manifest,
        "findings": [f.finding.key for f in chosen],
        "audit_event": event.key,
        "download_url": f"/api/applications/{app.id}/remediation-packages/{row.id}/download",
        "generated_at": now.astimezone(HKT),
    }


@router.get("/{app_id}/remediation-packages/{package_id}/download")
def download_package(
    app_id: str,
    package_id: int,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    require(principal, Cap.DOWNLOAD_PACKAGE, app_id)
    row = session.get(RemediationPackage, package_id)
    if row is None or row.application_id != app_id or row.generated_by_oid != principal.oid:
        raise not_found()
    blob = get_blob_store(settings).get(key_from_uri(row.blob_uri))
    audit.record(
        session,
        principal,
        "package.downloaded",
        "remediation_package",
        row.id,
        application_id=app_id,
        details={"sha256": row.sha256, "findings": row.finding_ids, "file": row.file_name},
    )
    session.commit()
    return Response(
        content=blob,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{row.file_name}"',
            "X-Content-SHA256": row.sha256,
        },
    )
