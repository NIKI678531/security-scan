"""Applications (Spec 0010 §Applications, Spec 0011 §Applications): Owner work overview, remediation board
sections, Application list, opportunities, detail, configuration, Owners, onboarding, SLA setting and
remediation packages. Packages exist only here (ADR 0023)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.analytics import dataset as data
from sscc.analytics import insights
from sscc.analytics.filters import DateRange, PageFilter, page_filter
from sscc.analytics.metrics import compute, risk_score
from sscc.analytics.runs import latest_runs, pipeline_status, run_label, run_time, stages
from sscc.api.deps import calendar, language, today
from sscc.api.overview import kpi_block
from sscc.applications import packages
from sscc.applications import sla_policy as slap
from sscc.audit import service as audit
from sscc.authorization.policy import Cap, can, not_found, require, require_page
from sscc.config import Settings, get_settings
from sscc.db import get_session
from sscc.domain import PIPELINES
from sscc.findings.query import app_counts, app_header, sla_of, sla_policy_dict
from sscc.findings.sla import MAX_SLA_DAYS, MIN_SLA_DAYS, BusinessCalendar
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.ingestion.blobstore import get_blob_store, key_from_uri
from sscc.knowledge import kb
from sscc.models import Application, RemediationPackage, ScanRun
from sscc.ownership.service import OwnerValidationError, set_owners
from sscc.timeutil import HKT, utcnow

router = APIRouter(prefix="/api/applications", tags=["applications"])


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


class OwnersRequest(BaseModel):
    row_version: int
    owner_oids: list[str] = Field(max_length=5)


class ApplicationPatch(BaseModel):
    row_version: int
    name: str | None = Field(default=None, min_length=1, max_length=200)
    importance: str | None = Field(default=None, pattern=r"^(critical|high|medium)$")
    notify_emails: list[str] | None = Field(default=None, max_length=20)
    cadence_hours: dict[str, int] | None = None


class OnboardingRequest(BaseModel):
    row_version: int
    reason: str = Field(min_length=3, max_length=1000)


class PackageRequest(BaseModel):
    finding_ids: list[int] = Field(min_length=1, max_length=200)
    filters: dict[str, Any] = Field(default_factory=dict)


def _policy(body_days: SlaDays, clock: ClockStart, day: date) -> slap.Policy:
    if clock.mode == "date":
        if clock.start_date is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "clock_start.date is required")
        if clock.start_date > day + timedelta(days=365):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "clock_start.date is too far ahead")
    return slap.Policy(body_days.model_dump(), clock.start_date if clock.mode == "date" else None)


def _visible_apps(session: Session, principal: Principal, ids: list[str]) -> list[Application]:
    apps = []
    for app_id in ids:
        app = session.get(Application, app_id)
        if app is None or app.status == "retired" or not principal.sees(app_id):
            raise not_found()
        apps.append(app)
    return apps


# ------------------------------------------------------------ SLA setting (registered first: fixed paths)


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
    apps = _visible_apps(session, principal, [a for a in application_ids.split(",") if a])
    require(principal, Cap.SET_APPLICATION_SLA)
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
    apps = _visible_apps(session, principal, [i.application_id for i in body.items])
    require(principal, Cap.SET_APPLICATION_SLA)
    if len({a.id for a in apps}) != len(apps):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "duplicate application")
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


# ------------------------------------------------------------ remediation dashboard (Applications page)


def _pipelines(session: Session, apps: list[data.AppInfo]) -> dict[tuple[str, str], ScanRun]:
    return latest_runs(session, apps)


def application_row(
    app: data.AppInfo,
    facts: list[data.Fact],
    rng: DateRange,
    cal: BusinessCalendar,
    day: date,
    latest: dict[tuple[str, str], ScanRun],
) -> dict[str, Any]:
    row = app_header(app)
    if not app.onboarded:
        row.update(metrics=None, pipelines=None, latest_scan_at=None)
        return row
    counts = app_counts(facts, rng, day, cal)
    pipes: dict[str, Any] = {}
    last: datetime | None = None
    for p in PIPELINES:
        run = latest.get((app.id, p))
        wf = app.workflows.get(p)
        if run is not None:
            at = run_time(run)
            last = at if last is None or at > last else last
        pipes[p] = {
            "status": pipeline_status(run, wf),
            "run_id": run.id if run else None,
            "label": run_label(run) if run else None,
            "completed_at": run_time(run) if run else None,
            "workflow": wf.name if wf else None,
        }
    row.update(metrics=counts, pipelines=pipes, latest_scan_at=last)
    return row


@router.get("/remediation-dashboard")
def remediation_dashboard(
    flt: PageFilter = Depends(page_filter),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    """The Applications page: KPI band = sum over the applied Applications, one board section each."""
    require_page(principal, Cap.VIEW_APPLICATIONS)
    ds = data.load(session, principal, flt)
    scope_total = len(data.scope_applications(session, principal))
    rng = flt.range(day)
    latest = _pipelines(session, ds.onboarded)
    sections: list[dict[str, Any]] = []
    for app in ds.apps:
        facts = ds.facts_of(app.id)
        if not app.onboarded:
            sections.append({"application": app_header(app), "onboarded": False, "counts": None, "score": -1})
            continue
        k = compute(facts, rng, cal, today=day)
        sections.append(
            {
                "application": app_header(app),
                "onboarded": True,
                "counts": {"to_do": k.to_do, "overdue": k.overdue, "done_in_period": k.done},
                "score": risk_score(facts, day),
            }
        )
    sections.sort(key=lambda s: (0 if s["onboarded"] else 1, -s["score"], s["application"]["name"]))
    sev_counts = dict.fromkeys(("critical", "high", "medium", "low"), 0)
    for f in ds.facts:
        if f.is_todo and f.severity in sev_counts:
            sev_counts[f.severity] += 1
    return {
        "filters": flt.as_dict(),
        "data_updated_at": utcnow(),
        "applied": {
            "count": len(ds.apps),
            "scope_total": scope_total,
            "names": [a.name for a in ds.apps][:2],
        },
        "kpis": kpi_block(ds.facts, rng, cal, day, bool(ds.onboarded)),
        "sections": sections,
        "board_severity_counts": sev_counts,
        "applications": [application_row(a, ds.facts_of(a.id), rng, cal, day, latest) for a in ds.apps],
        "opportunities": insights.opportunities(ds, lang),
    }


def card(
    fact: data.Fact, lang: str, day: date, cal: BusinessCalendar, runs: dict[int, ScanRun]
) -> dict[str, Any]:
    f = fact.finding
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
    basis = runs.get(f.status_basis_run_id or -1)
    return {
        "id": f.id,
        "key": f.key,
        "name": insights.finding_name(fact, lang),
        "title": f.title,
        "severity": f.severity,
        "cve": kb.safe_cve(f.cve),
        "rule_id": f.rule_id,
        "kind": fact.kind,
        "state": f.state,
        "sla_state": sla,
        "days_left": left,
        "overdue_days": od,
        "processing": f.processing,
        "due_date": f.due_date.isoformat() if f.due_date else None,
        "explanation": {"summary": expl.summary, "risk": expl.risk, "fix": expl.fix, "source": expl.source},
        "location": f.location,
        "scanner": f.scanner,
        "run": {"id": basis.id, "label": run_label(basis)} if basis else None,
        "done_at": f.done_at,
    }


def board_payload(
    session: Session,
    app: data.AppInfo,
    facts: list[data.Fact],
    lang: str,
    day: date,
    cal: BusinessCalendar,
    rng: DateRange | None,
) -> dict[str, Any]:
    run_ids = {f.finding.status_basis_run_id for f in facts if f.finding.status_basis_run_id}
    runs = (
        {r.id: r for r in session.scalars(select(ScanRun).where(ScanRun.id.in_(run_ids)))} if run_ids else {}
    )
    todo = sorted([f for f in facts if f.is_todo], key=insights.urgency_key)
    horizon = datetime.combine(day - timedelta(days=60), datetime.min.time(), tzinfo=HKT)
    done = [
        f
        for f in facts
        if not f.is_todo
        and f.finding.done_at is not None
        and (rng.contains(f.finding.done_at) if rng else f.finding.done_at >= horizon)
    ]
    done.sort(key=lambda f: f.finding.done_at or horizon, reverse=True)
    return {
        "application": app_header(app),
        "ai": insights.ai_application(app, facts, lang, day),
        "to_do": [card(f, lang, day, cal, runs) for f in todo],
        "done": [card(f, lang, day, cal, runs) for f in done],
        "done_window": "period" if rng else "60d",
    }


def _app_dataset(
    session: Session, principal: Principal, app_id: str, flt: PageFilter
) -> tuple[data.Dataset, data.AppInfo]:
    flt.application_ids = [app_id]
    ds = data.load(session, principal, flt)
    app = ds.app(app_id)
    if app is None:
        raise not_found()
    return ds, app


@router.get("/{app_id}/remediation-board")
def remediation_board(
    app_id: str,
    flt: PageFilter = Depends(page_filter),
    scoped_period: bool = Query(True, alias="period_done"),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    """One board section: AI line, To do lane (most urgent first) and Done lane."""
    if not principal.sees(app_id):
        raise not_found()
    require_page(principal, Cap.VIEW_APPLICATIONS)
    ds, app = _app_dataset(session, principal, app_id, flt)
    if not app.onboarded:
        return {"application": app_header(app), "ai": None, "to_do": [], "done": [], "done_window": None}
    return board_payload(session, app, ds.facts, lang, day, cal, flt.range(day) if scoped_period else None)


@router.get("/{app_id}/remediation-lanes/{lane}")
def remediation_lane(
    app_id: str,
    lane: str,
    flt: PageFilter = Depends(page_filter),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    if lane not in ("to_do", "done"):
        raise not_found()
    board = remediation_board(app_id, flt, True, principal, session, lang, cal, day)
    return {"lane": lane, "items": board[lane], "total": len(board[lane])}


@router.get("/{app_id}/risk-summary")
def risk_summary(
    app_id: str,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    day: date = Depends(today),
) -> dict[str, Any]:
    if not principal.sees(app_id):
        raise not_found()
    require_page(principal, Cap.VIEW_APPLICATIONS)
    ds, app = _app_dataset(session, principal, app_id, PageFilter())
    if not app.onboarded:
        return {"lead": None, "more": []}
    return insights.ai_application(app, ds.facts, lang, day)


# --------------------------------------------------------------------------- list / detail / configuration


@router.get("")
def list_applications(
    flt: PageFilter = Depends(page_filter),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    if not (can(principal, Cap.VIEW_APPLICATIONS) or can(principal, Cap.VIEW_FINDINGS)):
        raise not_found()
    ds = data.load(session, principal, flt)
    latest = _pipelines(session, ds.onboarded)
    rng = flt.range(day)
    return {"items": [application_row(a, ds.facts_of(a.id), rng, cal, day, latest) for a in ds.apps]}


@router.get("/{app_id}")
def application_detail(
    app_id: str,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    if not principal.sees(app_id):
        raise not_found()
    require_page(principal, Cap.VIEW_APPLICATIONS)
    flt = PageFilter()
    ds, app = _app_dataset(session, principal, app_id, flt)
    rng = flt.range(day)
    latest = _pipelines(session, [app])
    history = (
        session.scalars(
            select(ScanRun)
            .where(ScanRun.workflow_id.in_([wf.id for wf in app.workflows.values()]))
            .order_by(ScanRun.gh_created_at.desc())
            .limit(12)
        ).all()
        if app.workflows
        else []
    )
    row = application_row(app, ds.facts, rng, cal, day, latest)
    model = session.get(Application, app_id)
    return {
        **row,
        "description": model.description if model else None,
        "notify_emails": model.notify_emails if model else [],
        "sla_policy": sla_policy_dict(app),
        "workflows": {
            p: {"id": wf.id, "name": wf.name, "cadence_hours": wf.expected_cadence_hours, "path": wf.path}
            for p, wf in app.workflows.items()
        },
        "kpis": kpi_block(ds.facts, rng, cal, day, app.onboarded),
        "history": [
            {
                "id": r.id,
                "label": run_label(r),
                "pipeline": r.workflow.pipeline,
                "workflow": r.workflow.name,
                "completed_at": run_time(r),
                "dq_status": r.dq_status,
                "conclusion": r.conclusion,
                "results": r.imported_observation_count
                if r.dq_status in ("passed", "passed_with_warnings")
                else None,
                "stages": stages(r),
            }
            for r in history
        ],
        "opportunities": insights.opportunities(ds, lang),
        "permissions": {
            "configure": can(principal, Cap.MAINTAIN_APPLICATION, app_id),
            "package": can(principal, Cap.DOWNLOAD_PACKAGE, app_id),
        },
    }


@router.patch("/{app_id}")
def update_application(
    app_id: str,
    body: ApplicationPatch,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    app = _visible_apps(session, principal, [app_id])[0]
    require(principal, Cap.MAINTAIN_APPLICATION, app_id)
    if body.row_version != app.row_version:
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")
    before = {"name": app.name, "importance": app.importance, "notify_emails": list(app.notify_emails or [])}
    if body.name is not None:
        app.name = body.name.strip()
    if body.importance is not None:
        app.importance = body.importance
    if body.notify_emails is not None:
        app.notify_emails = [e.strip().lower() for e in body.notify_emails if e.strip()]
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
    after = {"name": app.name, "importance": app.importance, "notify_emails": list(app.notify_emails or [])}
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
    return {"id": app.id, "row_version": app.row_version}


@router.put("/{app_id}/owners")
def put_owners(
    app_id: str,
    body: OwnersRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    app = _visible_apps(session, principal, [app_id])[0]
    require(principal, Cap.MAINTAIN_APPLICATION, app_id)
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
    app = _visible_apps(session, principal, [app_id])[0]
    require(principal, Cap.MAINTAIN_APPLICATION, app_id)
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
    body: PackageRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
    lang: str = Depends(language),
) -> dict[str, Any]:
    """Generate the ZIP for one Application; Scope re-checked now and again at download (ADR 0023)."""
    if not principal.sees(app_id):
        raise not_found()
    require(principal, Cap.DOWNLOAD_PACKAGE, app_id)
    ds, app = _app_dataset(session, principal, app_id, PageFilter())
    facts = {f.id: f for f in ds.all_facts}
    chosen = []
    for fid in dict.fromkeys(body.finding_ids):
        fact = facts.get(fid)
        if fact is None:
            raise not_found()  # another Application's Finding never joins this package
        if not fact.is_todo:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"{fact.finding.key} is Done")
        chosen.append(fact)
    now = utcnow()
    built = packages.build(session, app, chosen, lang=lang, generated_at=now, actor=principal.name)
    store = get_blob_store(settings)
    uri = store.put(f"packages/{app.id}/{built.sha256}.zip", built.data)
    row = RemediationPackage(
        application_id=app.id,
        finding_ids=[f.id for f in chosen],
        language=lang,
        filters=body.filters,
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
            "filters": body.filters,
            "language": lang,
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
        "audit_event": event.key,
        "download_url": f"/api/applications/{app.id}/remediation-packages/{row.id}/download",
    }


@router.get("/{app_id}/remediation-packages/{package_id}/download")
def download_package(
    app_id: str,
    package_id: int,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    if not principal.sees(app_id):
        raise not_found()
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
        details={"sha256": row.sha256, "findings": len(row.finding_ids), "file": row.file_name},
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
