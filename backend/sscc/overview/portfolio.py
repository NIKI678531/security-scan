"""Application portfolio rows (spec 0002).

One row per Application: Owners, 30-day remediation progress, open risk by priority, SLA attainment and scan
health. Every rate is returned with its numerator and denominator; Owner workloads add numerators and
denominators across Applications and never average percentages. An Application with two Owners is one
"Owner group" row, so nothing is counted twice.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sscc.domain import HISTORICAL_OPEN_STATUSES, FindingStatus
from sscc.models import Application, Finding, Repository, ScanRun, StatusHistory
from sscc.overview.metrics import AppMetrics, finding_metrics, workflow_coverage, worst_freshness
from sscc.ownership.service import owners_of
from sscc.schemas import (
    ApplicationPortfolioItem,
    OwnerOut,
    OwnerWorkloadOut,
    Progress30d,
    RemediationCounts,
    ScanSummary,
    SlaSummary,
)
from sscc.timeutil import utcnow

PROGRESS_WINDOW_DAYS = 30


@dataclass
class Progress:
    completed: int = 0
    total: int = 0

    def add(self, other: Progress30d) -> None:
        self.completed += other.completed
        self.total += other.total

    def out(self) -> Progress30d:
        rate = round(self.completed / self.total, 4) if self.total else None
        return Progress30d(completed=self.completed, total=self.total, rate=rate)


def progress_30d(session: Session, app_ids: list[str], now: datetime | None = None) -> dict[str, Progress]:
    """Denominator: findings still open 30 days ago (status replayed from ``status_history``; legacy
    Assigned counts as open) plus findings first seen since. Numerator: those whose current status is
    Closed - reopened-and-not-closed and exception states are not completions."""
    now = now or utcnow()
    out: dict[str, Progress] = defaultdict(Progress)
    if not app_ids:
        return out
    start = now - timedelta(days=PROGRESS_WINDOW_DAYS)
    status_at_start: dict[int, str] = {}
    for finding_id, to_status in session.execute(
        select(StatusHistory.finding_id, StatusHistory.to_status)
        .join(Finding, Finding.id == StatusHistory.finding_id)
        .where(Finding.application_id.in_(app_ids), StatusHistory.created_at <= start)
        .order_by(StatusHistory.created_at, StatusHistory.id)
    ):
        status_at_start[finding_id] = to_status  # the last transition before the window wins
    for finding_id, app_id, first_seen_at, status in session.execute(
        select(Finding.id, Finding.application_id, Finding.first_seen_at, Finding.status).where(
            Finding.application_id.in_(app_ids)
        )
    ):
        if first_seen_at > now:
            continue
        in_scope = first_seen_at > start or (
            status_at_start.get(finding_id, FindingStatus.NEW.value) in HISTORICAL_OPEN_STATUSES
        )
        if in_scope:
            out[app_id].total += 1
            out[app_id].completed += status == FindingStatus.CLOSED
    return out


def runs_30d(session: Session, app_ids: list[str], now: datetime | None = None) -> dict[str, int]:
    """Runs completed in the last 30 days on any branch ("are scans running at all")."""
    now = now or utcnow()
    if not app_ids:
        return {}
    rows = session.execute(
        select(Repository.application_id, func.count(ScanRun.id))
        .join(Repository, Repository.id == ScanRun.repository_id)
        .where(
            Repository.application_id.in_(app_ids),
            ScanRun.gh_completed_at >= now - timedelta(days=PROGRESS_WINDOW_DAYS),
        )
        .group_by(Repository.application_id)
    ).all()
    return {app_id: count for app_id, count in rows}


def build_portfolio(
    session: Session, apps: list[Application], now: datetime | None = None
) -> tuple[list[ApplicationPortfolioItem], dict[str, AppMetrics]]:
    """Portfolio rows in the order of ``apps`` plus the raw per-Application finding metrics."""
    now = now or utcnow()
    ids = [a.id for a in apps]
    metrics = finding_metrics(session, ids, now)
    progress = progress_30d(session, ids, now)
    coverage = workflow_coverage(session, ids, now)
    runs = runs_30d(session, ids, now)
    owners = owners_of(session, ids)
    items: list[ApplicationPortfolioItem] = []
    for app in apps:
        m = metrics[app.id]
        repos = {r.full_name for r in app.repositories}
        app_coverage = [c for c in coverage if c.repository in repos]
        required = [c for c in app_coverage if c.required]
        items.append(
            ApplicationPortfolioItem(
                id=app.id,
                name=app.name,
                status=app.status,
                tracking_mode=app.tracking_mode,
                owner_migration_required=app.owner_migration_required,
                owners=owners.get(app.id, []),
                progress_30d=progress[app.id].out(),
                open_critical=m.open_critical,
                open_high=m.open_high,
                open_medium=m.open_medium,
                backlog=m.backlog,
                overdue=m.overdue,
                next_due_at=m.next_due_at,
                remediation=RemediationCounts(
                    to_do=m.remediation_to_do,
                    in_progress=m.remediation_in_progress,
                    done=m.remediation_done,
                ),
                sla=SlaSummary(met=m.sla_met, total=m.sla_total, rate=m.sla_met_rate),
                closed_30d=m.closed_30d,
                scans=ScanSummary(
                    healthy_required=sum(c.freshness == "fresh" for c in required),
                    required_total=len(required),
                    runs_30d=runs.get(app.id, 0),
                    freshness=worst_freshness(app_coverage),
                ),
                row_version=app.row_version,
            )
        )
    return items, metrics


def risk_order(item: ApplicationPortfolioItem) -> tuple[int, int, int, str]:
    """Default ranking: Critical, then High, then Overdue (all descending), then name."""
    return (-item.open_critical, -item.open_high, -item.overdue, item.name.lower())


def owner_group_key(owners: list[OwnerOut]) -> str:
    """Order-independent key of an Owner combination; "" = no owners."""
    return ",".join(sorted(o.oid for o in owners))


def owner_workloads(items: list[ApplicationPortfolioItem]) -> list[OwnerWorkloadOut]:
    groups: dict[str, list[ApplicationPortfolioItem]] = defaultdict(list)
    for item in items:
        groups[owner_group_key(item.owners)].append(item)
    out: list[OwnerWorkloadOut] = []
    for key, members in groups.items():
        progress = Progress()
        for item in members:
            progress.add(item.progress_30d)
        out.append(
            OwnerWorkloadOut(
                key=key,
                owners=sorted(members[0].owners, key=lambda o: o.name.lower()),
                application_ids=[i.id for i in members],
                applications=len(members),
                progress_30d=progress.out(),
                open_critical=sum(i.open_critical for i in members),
                open_high=sum(i.open_high for i in members),
                open_medium=sum(i.open_medium for i in members),
                overdue=sum(i.overdue for i in members),
            )
        )
    out.sort(key=lambda w: (-w.open_critical, -w.open_high, -w.overdue, w.key == "", w.key))
    return out
