"""Overview (spec 0002, ADR 0013): four KPIs, the Application remediation matrix and Run health."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from sscc.authorization.policy import visible_application_ids
from sscc.db import get_session
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.overview.metrics import merge_metrics, scoped_apps
from sscc.overview.portfolio import build_portfolio, risk_order
from sscc.overview.run_health import run_health
from sscc.schemas import Kpis, OverviewOut, RunHealthItem
from sscc.timeutil import utcnow

router = APIRouter(prefix="/api", tags=["overview"])


def _requested(application_id: str | None) -> list[str]:
    return [a for a in (application_id or "").split(",") if a]


@router.get("/overview", response_model=OverviewOut)
def overview(
    application_id: str | None = Query(default=None, max_length=500),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> OverviewOut:
    now = utcnow()
    # Only official Applications feed the portfolio unless explicitly selected; even then a dry-run
    # Application is shown in the matrix but never added to the KPIs (plan 22 step 7).
    apps = scoped_apps(
        session, visible_application_ids(principal), _requested(application_id), official_only=True
    )
    items, metrics = build_portfolio(session, apps, now)
    official = [metrics[a.id] for a in apps if a.tracking_mode == "official"]
    total = merge_metrics(official)
    kpis = (
        Kpis(
            open_critical=total.open_critical,
            open_high=total.open_high,
            overdue=total.overdue,
            due_soon=total.due_soon,
        )
        if official
        else None
    )
    return OverviewOut(
        generated_at=now,
        scope_application_ids=[a.id for a in apps],
        kpis=kpis,
        applications=sorted(items, key=risk_order),
        run_health=run_health(session, apps, now),
    )


@router.get("/run-health", response_model=list[RunHealthItem])
def run_health_list(
    application_id: str | None = Query(default=None, max_length=500),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> list[RunHealthItem]:
    apps = scoped_apps(
        session, visible_application_ids(principal), _requested(application_id), official_only=True
    )
    return run_health(session, apps)
