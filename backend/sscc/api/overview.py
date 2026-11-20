"""Overview (Spec 0010 §Overview, Spec 0011 §Overview): KPI band, Application risk trend, Application list,
AI risk summary, hotspots and run anomalies. No Run health table and no CI / CD / UAT Pipeline status here."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.analytics import dataset as data
from sscc.analytics import insights
from sscc.analytics.filters import DateRange, PageFilter, page_filter
from sscc.analytics.metrics import compute, risk_score
from sscc.analytics.runs import anomalies
from sscc.api.deps import calendar, language, today
from sscc.authorization.policy import Cap, require_page
from sscc.db import get_session
from sscc.domain import DQ_OK
from sscc.findings.query import app_header
from sscc.findings.sla import BusinessCalendar
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.models import Repository, ScanRun
from sscc.timeutil import HKT, utcnow

router = APIRouter(prefix="/api/overview", tags=["overview"])

HOTSPOT_DIMS = ("rule", "cve", "component", "type")
RANGES = ("4w", "8w", "6m", "12m")
METRICS = ("to_do", "new", "overdue")


def kpi_block(
    facts: list[data.Fact], rng: DateRange, cal: BusinessCalendar, day: date, has_data: bool
) -> dict[str, Any] | None:
    if not has_data:
        return None
    current = compute(facts, rng, cal, today=day).as_dict()
    current["previous"] = compute(facts, rng.previous(), cal, today=day).as_dict()
    current["period"] = {"start": rng.start.isoformat(), "end": rng.end.isoformat()}
    return current


def application_rows(
    ds: data.Dataset, rng: DateRange, cal: BusinessCalendar, day: date
) -> list[dict[str, Any]]:
    rows = []
    for app in ds.apps:
        row: dict[str, Any] = app_header(app)
        if not app.onboarded:
            row.update(metrics=None, has_critical=False, has_overdue=False, score=-1)
            rows.append(row)
            continue
        mine = ds.facts_of(app.id)
        base = [f for f in ds.all_facts if f.app_id == app.id]
        k = compute(mine, rng, cal, today=day)
        kb_ = compute(base, rng, cal, today=day)
        row["metrics"] = {
            "to_do": k.to_do,
            "done_in_period": k.done,
            "remediation_rate": {"done": k.done, "denominator": k.denominator, "rate": k.rate},
            "critical": k.by_severity["critical"],
            "high": k.by_severity["high"],
            "medium": k.by_severity["medium"],
            "low": k.by_severity["low"],
            "overdue": k.overdue,
        }
        row["has_critical"] = kb_.by_severity["critical"] > 0
        row["has_overdue"] = kb_.overdue > 0
        row["score"] = risk_score(base, day)
        rows.append(row)
    return rows


@router.get("")
def overview(
    flt: PageFilter = Depends(page_filter),
    hs_dim: str = Query("rule"),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    lang: str = Depends(language),
    cal: BusinessCalendar = Depends(calendar),
    day: date = Depends(today),
) -> dict[str, Any]:
    require_page(principal, Cap.VIEW_OVERVIEW)
    if hs_dim not in HOTSPOT_DIMS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"hs_dim must be one of {HOTSPOT_DIMS}")
    ds = data.load(session, principal, flt)
    rng = flt.range(day)
    anoms = anomalies(session, ds.apps)
    now = utcnow()
    return {
        "filters": flt.as_dict(),
        "data_updated_at": now,
        "kpis": kpi_block(ds.facts, rng, cal, day, bool(ds.onboarded)),
        "applications": application_rows(ds, rng, cal, day),
        "ai_summary": insights.ai_overview(ds, rng, anoms, lang, day, cal, now),
        "hotspots": insights.hotspot_card(ds, hs_dim, lang, day, flt.state),
        "run_anomalies": insights.anomalies_card(anoms, lang),
    }


def periods_for(range_key: str, day: date) -> list[DateRange]:
    out: list[DateRange] = []
    if range_key in ("4w", "8w"):
        n = 4 if range_key == "4w" else 8
        for i in range(n - 1, -1, -1):
            end = day - timedelta(days=7 * i)
            out.append(DateRange(end - timedelta(days=6), end))
        return out
    months = 6 if range_key == "6m" else 12
    y, m = day.year, day.month
    for i in range(months - 1, -1, -1):
        mm, yy = m - i, y
        while mm < 1:
            mm += 12
            yy -= 1
        start = date(yy, mm, 1)
        nxt = date(yy + (mm // 12), mm % 12 + 1, 1)
        out.append(DateRange(start, day if i == 0 else nxt - timedelta(days=1)))
    return out


def _valid_run_days(
    session: Session, app_ids: list[str]
) -> tuple[set[tuple[str, date]], set[tuple[str, date]]]:
    """(app, HKT day) pairs with any Run and with a counted Run - to break the line where DQ failed."""
    if not app_ids:
        return set(), set()
    rows = session.execute(
        select(Repository.application_id, ScanRun.gh_completed_at, ScanRun.dq_status)
        .join(Repository, Repository.id == ScanRun.repository_id)
        .where(Repository.application_id.in_(app_ids), ScanRun.gh_completed_at.is_not(None))
    ).all()
    any_days: set[tuple[str, date]] = set()
    ok_days: set[tuple[str, date]] = set()
    for app_id, completed_at, dq_status in rows:
        if completed_at is None:
            continue
        d = completed_at.astimezone(HKT).date()
        any_days.add((app_id, d))
        if dq_status in DQ_OK or dq_status == "not_applicable":
            ok_days.add((app_id, d))
    return any_days, ok_days


@router.get("/risk-series")
def risk_series(
    flt: PageFilter = Depends(page_filter),
    range_key: str = Query("8w", alias="range"),
    metric: str = Query("to_do"),
    severities: str = Query("critical,high,medium,low", alias="sev"),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    day: date = Depends(today),
) -> dict[str, Any]:
    """One series per onboarded Application; ``null`` = not onboarded yet or no counted scan then."""
    require_page(principal, Cap.VIEW_OVERVIEW)
    if range_key not in RANGES or metric not in METRICS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid range or metric")
    wanted = {s for s in severities.split(",") if s in ("critical", "high", "medium", "low")}
    ds = data.load(session, principal, flt)
    periods = periods_for(range_key, day)
    ids = [a.id for a in ds.onboarded]
    any_days, ok_days = _valid_run_days(session, ids)
    series = []
    for app in ds.onboarded:
        facts = [f for f in ds.facts_of(app.id) if f.severity in wanted]
        values: list[dict[str, int] | None] = []
        blocked: list[bool] = []
        for p in periods:
            onboarded_day = app.onboarded_at.astimezone(HKT).date() if app.onboarded_at else None
            if onboarded_day is None or onboarded_day > p.end:
                values.append(None)
                blocked.append(False)
                continue
            days = [p.start + timedelta(days=i) for i in range(p.days)]
            had_runs = any((app.id, d) in any_days for d in days)
            had_ok = any((app.id, d) in ok_days for d in days)
            if had_runs and not had_ok:
                values.append(None)
                blocked.append(True)
                continue
            end_at = min(datetime.combine(p.end, time(23, 59, 59), tzinfo=HKT), utcnow().astimezone(HKT))
            counts = dict.fromkeys(("critical", "high", "medium", "low"), 0)
            for f in facts:
                if metric == "new":
                    hit = p.start_at <= f.first_seen < p.end_at
                elif metric == "overdue":
                    due = f.due_at(end_at)
                    hit = f.todo_at(end_at) and due is not None and due < p.end
                else:
                    hit = f.todo_at(end_at)
                if hit and f.severity in counts:
                    counts[f.severity] += 1
            values.append(counts)
            blocked.append(False)
        series.append(
            {
                "application_id": app.id,
                "name": app.name,
                "series_slot": app.slot,
                "values": values,
                "blocked": blocked,
            }
        )
    return {
        "range": range_key,
        "metric": metric,
        "severities": sorted(wanted),
        "periods": [{"start": p.start.isoformat(), "end": p.end.isoformat()} for p in periods],
        "series": series,
    }
