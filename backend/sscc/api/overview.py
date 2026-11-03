"""Overview: portfolio KPIs, coverage, trends and rankings (plan 12.1)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from sscc.authorization.policy import visible_application_ids
from sscc.db import get_session
from sscc.domain import DQ_PROBLEM, IngestStatus
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.models import Repository, ScanRun
from sscc.overview.metrics import (
    SLA_WINDOW_DAYS,
    artifact_counts,
    distributions,
    finding_metrics,
    merge_metrics,
    pending_exceptions,
    scan_run_out,
    scoped_apps,
    weekly_trend,
    workflow_coverage,
    worst_freshness,
)
from sscc.schemas import AppRankingItem, CoverageSummary, Kpis, OverviewOut
from sscc.timeutil import utcnow

router = APIRouter(prefix="/api", tags=["overview"])


@router.get("/overview", response_model=OverviewOut)
def overview(
    application_id: str | None = Query(default=None, max_length=500),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> OverviewOut:
    now = utcnow()
    requested = [a for a in (application_id or "").split(",") if a]
    # Dry-run applications never feed portfolio KPIs unless explicitly selected (plan 22 step 7).
    apps = scoped_apps(session, visible_application_ids(principal), requested, official_only=True)
    app_ids = [a.id for a in apps]
    coverage = workflow_coverage(session, app_ids, now)
    required = [c for c in coverage if c.required]
    metrics = finding_metrics(session, app_ids, now)
    total = merge_metrics(list(metrics.values()))
    prio, stat, types = distributions(session, app_ids)

    ranking = []
    for app in apps:
        m = metrics[app.id]
        repos = {r.full_name for r in app.repositories}
        ranking.append(
            AppRankingItem(
                application_id=app.id,
                application_name=app.name,
                open_critical=m.open_critical,
                open_high=m.open_high,
                overdue=m.overdue,
                backlog=m.backlog,
                sla_met_rate=m.sla_met_rate,
                closed_30d=m.closed_30d,
                freshness=worst_freshness([c for c in coverage if c.repository in repos]),
            )
        )
    ranking.sort(key=lambda r: (-r.open_critical, -r.open_high, -r.overdue, -r.backlog))

    problems = session.scalars(
        select(ScanRun)
        .join(Repository, Repository.id == ScanRun.repository_id)
        .where(
            Repository.application_id.in_(app_ids or ["-"]),
            or_(
                ScanRun.dq_status.in_(DQ_PROBLEM),
                (ScanRun.conclusion.in_(("failure", "timed_out")))
                & (ScanRun.ingest_status != IngestStatus.IMPORTED),
            ),
        )
        .order_by(ScanRun.gh_completed_at.desc())
        .limit(10)
    ).all()
    counts = artifact_counts(session, [r.id for r in problems])

    return OverviewOut(
        generated_at=now,
        scope_application_ids=app_ids,
        coverage=CoverageSummary(
            required_workflows=len(required),
            fresh=sum(c.freshness == "fresh" for c in required),
            stale=sum(c.freshness == "stale" for c in required),
            missing=sum(c.freshness == "missing" for c in required),
            dq_failed=sum(c.freshness == "dq_failed" for c in required),
            items=coverage,
        ),
        kpis=Kpis(
            open_critical=total.open_critical,
            open_high=total.open_high,
            open_total=total.backlog,
            overdue=total.overdue,
            due_soon=total.due_soon,
            sla_met_rate=total.sla_met_rate,
            sla_window_days=SLA_WINDOW_DAYS,
            mttr_days=total.mttr_days,
            pending_exceptions=pending_exceptions(session, app_ids),
            ready_for_retest=total.ready_for_retest,
        ),
        trend=weekly_trend(session, app_ids, 12, now),
        priority_distribution=prio,
        status_distribution=stat,
        type_distribution=types,
        app_ranking=ranking,
        recent_problems=[scan_run_out(r, counts.get(r.id, 0)) for r in problems],
    )
