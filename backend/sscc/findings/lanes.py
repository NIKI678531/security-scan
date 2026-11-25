"""To do | Done columns of one Application (Spec 0014): the Findings list group body and Application Detail.

* To do: the selected rows that are To do, ordered by the card sort (urgency by default).
* Done: the selected rows confirmed Done inside the period (Application Detail: the last 60 days), newest
  first.
* Cards carry the derived Priority (P0-P3 from the Application's setting; Info has none). Priority only labels
  and orders cards; it never changes a due date, SLA state, KPI or reminder (ADR 0034 D3).
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.analytics import insights
from sscc.analytics.dataset import AppInfo, Fact
from sscc.analytics.filters import DateRange, PageFilter
from sscc.analytics.runs import run_label
from sscc.domain import PRIORITIES, priority_of
from sscc.findings.query import ListFilter, Row, sla_of
from sscc.findings.sla import BusinessCalendar
from sscc.knowledge import kb
from sscc.models import ScanRun

LANE_SIZE = 5
TODO, DONE = "todo", "done"
_SEV = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
_SLA_RANK = {"overdue": 0, "due_soon": 1}


def lanes_shown(flt: PageFilter, lf: ListFilter) -> list[str]:
    """Which columns the filters leave (问题状态 / quick view / SLA state pick one side)."""
    if flt.state == "to_do" or lf.preset in ("overdue", "due") or lf.sla != "all":
        return [TODO]
    if flt.state == "done" or lf.preset == "done":
        return [DONE]
    return [TODO, DONE]


def _urgency(row: Row) -> tuple[Any, ...]:
    f = row.fact.finding
    return (_SEV.get(f.severity, 9), _SLA_RANK.get(row.sla, 2), f.due_date or date.max, f.id)


def sort_todo(rows: list[Row], card_sort: str, app: AppInfo | None) -> list[Row]:
    policy = app.priority_policy if app else None

    def key(row: Row) -> tuple[Any, ...]:
        f = row.fact.finding
        if card_sort == "due":
            return (f.due_date or date.max, *_urgency(row))
        if card_sort == "found":
            return (-row.fact.first_seen.timestamp(), *_urgency(row))
        if card_sort == "severity":
            return (*insights.urgency_key(row.fact), f.id)
        if card_sort == "priority":
            p = priority_of(f.severity, policy)
            return (PRIORITIES.index(p) if p else len(PRIORITIES), *_urgency(row))
        return _urgency(row)

    return sorted(rows, key=key)


def sort_done(rows: list[Row]) -> list[Row]:
    """Most recently confirmed Done first."""
    return sorted(
        rows,
        key=lambda r: (r.fact.finding.done_at.timestamp() if r.fact.finding.done_at else 0.0, r.fact.id),
        reverse=True,
    )


def split(rows: list[Row], done_window: DateRange | None) -> tuple[list[Row], list[Row]]:
    todo = [r for r in rows if r.fact.is_todo]
    done = [
        r
        for r in rows
        if not r.fact.is_todo
        and r.fact.finding.done_at is not None
        and (done_window is None or done_window.contains(r.fact.finding.done_at))
    ]
    return todo, done


def runs_of(session: Session, rows: list[Row]) -> dict[int, ScanRun]:
    ids = {r.fact.finding.status_basis_run_id for r in rows if r.fact.finding.status_basis_run_id}
    if not ids:
        return {}
    return {r.id: r for r in session.scalars(select(ScanRun).where(ScanRun.id.in_(ids)))}


def card(
    fact: Fact, app: AppInfo | None, lang: str, day: date, cal: BusinessCalendar, runs: dict[int, ScanRun]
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
        "business_priority": priority_of(f.severity, app.priority_policy if app else None),
        "cve": kb.safe_cve(f.cve),
        "rule_id": f.rule_id,
        "kind": fact.kind,
        "state": f.state,
        "sla_state": sla,
        "days_left": left,
        "overdue_days": od,
        "due_date": f.due_date.isoformat() if f.due_date else None,
        "explanation": {"summary": expl.summary, "risk": expl.risk, "fix": expl.fix, "source": expl.source},
        "location": f.location,
        "scanner": f.scanner,
        "run": {"id": basis.id, "label": run_label(basis)} if basis else None,
        "done_at": f.done_at,
    }


def lane_payload(
    session: Session,
    rows: list[Row],
    app: AppInfo | None,
    lang: str,
    day: date,
    cal: BusinessCalendar,
    *,
    offset: int = 0,
    limit: int | None = LANE_SIZE,
) -> dict[str, Any]:
    page = rows[offset:] if limit is None else rows[offset : offset + limit]
    runs = runs_of(session, page)
    return {"items": [card(r.fact, app, lang, day, cal, runs) for r in page], "total": len(rows)}
