"""Findings list filters, sorting and row shapes shared by the list, groups, summary and export APIs.

The page filter (time / Application / Owner / severity / state) and the list filters (SLA state, search,
quick views, scan type, workflow, discovered) are applied in one place so every view of Findings agrees.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.analytics.dataset import AppInfo, Dataset, Fact
from sscc.analytics.filters import DateRange, PageFilter
from sscc.analytics.insights import finding_name, urgency_key
from sscc.analytics.metrics import compute
from sscc.domain import SEVERITY_WEIGHT, priority_of
from sscc.findings.sla import DEFAULT_SLA_DAYS, BusinessCalendar
from sscc.knowledge import kb
from sscc.models import ScanRun

PRESETS = ("all", "ch", "overdue", "due", "done")
SLA_FILTERS = ("all", "overdue", "due", "track")
SCAN_KINDS = ("all", *kb.KINDS)
PIPELINE_FILTERS = ("all", "ci", "uat", "cd", "manual")
FOUND_WITHIN = ("all", "30", "90", "180")
SORT_KEYS = ("sev", "due", "found")
# Card order inside each To do column (Spec 0014): urgency (default), due date, first seen, severity,
# Priority.
CARD_SORTS = ("urgency", "due", "found", "severity", "priority")


@dataclass
class ListFilter:
    sla: str = "all"
    q: str = ""
    preset: str = "all"
    scan: str = "all"
    pipeline: str = "all"
    found_within: str = "all"
    sort: str = "sev"
    direction: int = 1
    card_sort: str = "urgency"

    def active(self) -> bool:
        return (self.sla, self.q, self.preset, self.scan, self.pipeline, self.found_within) != (
            "all",
            "",
            "all",
            "all",
            "all",
            "all",
        )


def list_filter(
    sla: str = Query("all"),
    q: str = Query("", max_length=200),
    preset: str = Query("all"),
    scan: str = Query("all"),
    pipeline: str = Query("all", alias="wf"),
    found_within: str = Query("all", alias="found"),
    sort: str = Query("sev"),
    direction: str = Query("asc", alias="dir"),
    card_sort: str = Query("urgency"),
) -> ListFilter:
    for value, allowed, name in (
        (sla, SLA_FILTERS, "sla"),
        (preset, PRESETS, "preset"),
        (scan, SCAN_KINDS, "scan"),
        (pipeline, PIPELINE_FILTERS, "wf"),
        (found_within, FOUND_WITHIN, "found"),
        (sort, SORT_KEYS, "sort"),
        (card_sort, CARD_SORTS, "card_sort"),
    ):
        if value not in allowed:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"{name} must be one of {allowed}")
    return ListFilter(
        sla,
        q.strip(),
        preset,
        scan,
        pipeline,
        found_within,
        sort,
        -1 if direction == "desc" else 1,
        card_sort,
    )


@dataclass
class Row:
    fact: Fact
    sla: str  # done | overdue | due_soon | on_track | none
    days_left: int | None
    overdue_days: int


@dataclass
class Selection:
    rows: list[Row]
    by_app: dict[str, list[Row]] = field(default_factory=dict)


def sla_of(fact: Fact, today: date, calendar: BusinessCalendar) -> tuple[str, int | None, int]:
    f = fact.finding
    if not fact.is_todo:
        return "done", None, 0
    if f.due_date is None:
        return "none", None, 0
    if today > f.due_date:
        return "overdue", None, (today - f.due_date).days
    left = calendar.working_days_between(today, f.due_date)
    return ("due_soon" if left <= 3 else "on_track"), left, 0


def active_in(fact: Fact, rng: DateRange) -> bool:
    """「所选期间内曾处于待整改」: some cycle overlaps the period."""
    start, end = rng.start_at, rng.end_at
    return any(c.started_at < end and (c.done_at is None or c.done_at >= start) for c in fact.cycles)


def matches_search(fact: Fact, needle: str, lang: str) -> bool:
    f = fact.finding
    hay = " ".join(
        str(v)
        for v in (
            f.rule_id,
            f.cve,
            f.title,
            finding_name(fact, lang),
            f.key,
            f.location,
            f.package_name,
            f.id,
        )
        if v
    ).lower()
    return needle.lower() in hay


def select_rows(
    ds: Dataset,
    page: PageFilter,
    lf: ListFilter,
    *,
    lang: str,
    today: date,
    calendar: BusinessCalendar,
    apply_state: bool = True,
) -> Selection:
    rng = page.range(today)
    rows: list[Row] = []
    for fact in ds.facts:
        if not active_in(fact, rng):
            continue
        f = fact.finding
        if lf.scan != "all" and fact.kind != lf.scan:
            continue
        if lf.pipeline != "all" and (f.pipeline or "") != lf.pipeline:
            continue
        if lf.found_within != "all" and fact.first_seen.date() < today - timedelta(days=int(lf.found_within)):
            continue
        if lf.q and not matches_search(fact, lf.q, lang):
            continue
        sla, left, od = sla_of(fact, today, calendar)
        if apply_state:
            if page.state == "to_do" and not fact.is_todo:
                continue
            if page.state == "done" and fact.is_todo:
                continue
            if lf.sla == "overdue" and sla != "overdue":
                continue
            if lf.sla == "due" and sla != "due_soon":
                continue
            if lf.sla == "track" and sla not in ("on_track", "none"):
                continue
            if lf.preset == "ch" and f.severity not in ("critical", "high"):
                continue
            if lf.preset == "overdue" and sla != "overdue":
                continue
            if lf.preset == "due" and sla != "due_soon":
                continue
            if lf.preset == "done" and not (
                f.done_at and f.done_at.date() >= today - timedelta(days=30) and not fact.is_todo
            ):
                continue
        rows.append(Row(fact, sla, left, od))
    rows.sort(key=lambda r: sort_key(r, lf))
    if lf.direction < 0:
        rows.reverse()
    by_app: dict[str, list[Row]] = {}
    for r in rows:
        by_app.setdefault(r.fact.app_id, []).append(r)
    return Selection(rows, by_app)


def sort_key(row: Row, lf: ListFilter) -> tuple[Any, ...]:
    f = row.fact.finding
    if lf.sort == "due":
        return (f.due_date or date.max, urgency_key(row.fact))
    if lf.sort == "found":
        return (-row.fact.first_seen.timestamp(), urgency_key(row.fact))
    return (*urgency_key(row.fact), f.id)


def sla_policy_dict(app: AppInfo) -> dict[str, Any]:
    days = dict(DEFAULT_SLA_DAYS)
    if app.sla_days:
        days.update(app.sla_days)
    adjusted = bool(app.sla_clock_start) or days != DEFAULT_SLA_DAYS
    return {
        "adjusted": adjusted,
        "days": days,
        "default_days": dict(DEFAULT_SLA_DAYS),
        "clock_start": app.sla_clock_start.isoformat() if app.sla_clock_start else None,
        "reason": app.sla_reason if adjusted else None,
        "changed_by": app.sla_changed_by if adjusted else None,
        "changed_at": app.sla_changed_at if adjusted else None,
    }


def row_dict(
    row: Row, app: AppInfo | None, lang: str, run_labels: dict[int, str] | None = None
) -> dict[str, Any]:
    fact = row.fact
    f = fact.finding
    return {
        "id": f.id,
        "key": f.key,
        "title": f.title,
        "name": finding_name(fact, lang),
        "explained": fact.entry_key is not None or f.finding_type == "dependency",
        "application": {"id": f.application_id, "name": app.name if app else f.application_id},
        "owners": [o.name for o in app.owners] if app else [],
        "rule_id": f.rule_id,
        "cve": kb.safe_cve(f.cve),
        "kind": fact.kind,
        "finding_type": f.finding_type,
        "pipeline": f.pipeline,
        "scanner": f.scanner,
        "severity": f.severity,
        "state": f.state,
        "sla_state": row.sla,
        "days_left": row.days_left,
        "overdue_days": row.overdue_days,
        "first_seen_at": fact.first_seen,
        "response_started_at": f.response_started_at,
        "done_at": f.done_at,
        "due_date": f.due_date.isoformat() if f.due_date else None,
        "location": f.location,
        "source_run": {
            "id": f.status_basis_run_id,
            "label": (run_labels or {}).get(f.status_basis_run_id, ""),
        }
        if f.status_basis_run_id
        else None,
        "business_priority": priority_of(f.severity, app.priority_policy if app else None),
        "sla_adjusted": sla_policy_dict(app)["adjusted"] if app else False,
        "row_version": f.row_version,
    }


def app_counts(facts: list[Fact], rng: DateRange, today: date, calendar: BusinessCalendar) -> dict[str, Any]:
    k = compute(facts, rng, calendar, today=today)
    next_due = min(
        (
            f.finding.due_date
            for f in facts
            if f.is_todo and f.finding.due_date and f.finding.due_date >= today
        ),
        default=None,
    )
    score = 0
    for f in facts:
        if f.is_todo:
            score += SEVERITY_WEIGHT.get(f.severity, 0) + (
                3 if f.finding.due_date and f.finding.due_date < today else 0
            )
    return {
        "to_do": k.to_do,
        "critical": k.by_severity["critical"],
        "high": k.by_severity["high"],
        "medium": k.by_severity["medium"],
        "low": k.by_severity["low"],
        "overdue": k.overdue,
        "due_soon": k.due_soon,
        "done_in_period": k.done,
        "remediation_rate": {"done": k.done, "denominator": k.denominator, "rate": k.rate},
        "remediation_time_per_owner": {
            "total_days": k.total_days,
            "owners": k.owners,
            "per_owner_days": k.per_owner_days,
            "done": k.done,
        },
        "next_due": next_due.isoformat() if next_due else None,
        "score": score,
    }


def owners_list(app: AppInfo) -> list[dict[str, Any]]:
    return [{"oid": o.oid, "name": o.name, "email": o.email} for o in app.owners]


def app_header(app: AppInfo) -> dict[str, Any]:
    return {
        "id": app.id,
        "name": app.name,
        "importance": app.importance,
        "owners": owners_list(app),
        "onboarding_status": "onboarded" if app.onboarded else "not_onboarded",
        "onboarded_at": app.onboarded_at,
        "onboarding_source": app.onboarding_source,
        "repository": app.repo,
        "series_slot": app.slot,
        "row_version": app.row_version,
    }


def priority_policy_dict(app: AppInfo) -> dict[str, str]:
    """Effective Priority per severity (ADR 0034 D3); ``adjusted`` when it differs from the default."""
    return {s: priority_of(s, app.priority_policy) or "" for s in ("critical", "high", "medium", "low")}


def iso(value: datetime | date | None) -> str | None:
    return value.isoformat() if value else None


def run_labels(session: Session, rows: list[Row]) -> dict[int, str]:
    """``RUN-<GitHub run id>`` for the status-basis Runs of ``rows`` (one query)."""
    ids = {r.fact.finding.status_basis_run_id for r in rows if r.fact.finding.status_basis_run_id}
    if not ids:
        return {}
    return {
        rid: f"RUN-{gh}"
        for rid, gh in session.execute(select(ScanRun.id, ScanRun.github_run_id).where(ScanRun.id.in_(ids)))
    }
