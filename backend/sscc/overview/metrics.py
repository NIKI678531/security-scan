"""Portfolio metrics shared by Overview, Applications and Reports."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from sscc.config import get_settings
from sscc.domain import (
    DQ_OK,
    DQ_PROBLEM,
    OPEN_STATUSES,
    REMEDIATION_DONE,
    REMEDIATION_IN_PROGRESS,
    REMEDIATION_TO_DO,
    DQStatus,
    FindingStatus,
    IngestStatus,
)
from sscc.findings.sla import effective_priority, sla_state
from sscc.models import (
    Application,
    Artifact,
    Environment,
    Finding,
    Repository,
    ScanRun,
    StatusHistory,
    Workflow,
)
from sscc.schemas import ScanRunOut, TrendPoint, WorkflowCoverageOut
from sscc.timeutil import HKT, utcnow

FRESHNESS_ORDER = {"missing": 3, "dq_failed": 2, "stale": 1, "fresh": 0}
STALE_FACTOR = 1.25
SLA_WINDOW_DAYS = 90
TERMINAL_NOT_OPEN = {
    FindingStatus.CLOSED,
    FindingStatus.FALSE_POSITIVE,
    FindingStatus.RISK_ACCEPTED,
    FindingStatus.DUPLICATE,
    FindingStatus.INVALIDATED,
}


# --------------------------------------------------------------------------- scan runs


def scan_run_out(run: ScanRun, artifact_count: int | None = None) -> ScanRunOut:
    errors = [m for m in (run.dq_messages or []) if m.get("level") == "error"]
    return ScanRunOut(
        id=run.id,
        application_id=run.repository.application_id,
        application_name=run.repository.application.name,
        repository=run.repository.full_name,
        workflow_id=run.workflow_id,
        workflow_name=run.workflow.name,
        github_run_id=run.github_run_id,
        run_number=run.run_number,
        run_attempt=run.run_attempt,
        html_url=run.html_url,
        display_title=run.display_title,
        event=run.event,
        head_branch=run.head_branch,
        head_sha=run.head_sha,
        is_default_branch=run.is_default_branch,
        environment=run.environment.name if run.environment else None,
        started_at=run.gh_started_at,
        completed_at=run.gh_completed_at,
        status=run.status,
        conclusion=run.conclusion,
        ingest_status=run.ingest_status,
        artifact_status=run.artifact_status,
        artifact_count=artifact_count if artifact_count is not None else len(run.artifacts),
        raw_record_count=run.raw_record_count,
        imported_observation_count=run.imported_observation_count,
        dq_status=run.dq_status,
        dq_summary=errors[0]["message"] if errors else None,
    )


def problem_run_filter() -> ColumnElement[bool]:
    """A Run that needs attention: DQ problem, ingestion error, or a failed run that was not imported."""
    return or_(
        ScanRun.dq_status.in_(DQ_PROBLEM),
        ScanRun.ingest_status == IngestStatus.ERROR,
        and_(
            ScanRun.conclusion.in_(("failure", "timed_out")),
            ScanRun.ingest_status != IngestStatus.IMPORTED,
        ),
    )


def artifact_counts(session: Session, run_ids: list[int]) -> dict[int, int]:
    if not run_ids:
        return {}
    rows = session.execute(
        select(Artifact.scan_run_id, func.count(Artifact.id))
        .where(Artifact.scan_run_id.in_(run_ids))
        .group_by(Artifact.scan_run_id)
    ).all()
    return dict(rows)


# --------------------------------------------------------------------------- coverage


def workflow_coverage(
    session: Session, app_ids: list[str], now: datetime | None = None
) -> list[WorkflowCoverageOut]:
    now = now or utcnow()
    if not app_ids:
        return []
    workflows = session.execute(
        select(Workflow, Repository)
        .join(Repository, Repository.id == Workflow.repository_id)
        .where(Repository.application_id.in_(app_ids), Workflow.active.is_(True), Repository.active.is_(True))
        .order_by(Repository.application_id, Workflow.name)
    ).all()
    envs = dict(session.execute(select(Environment.id, Environment.name)).all())
    out = []
    for wf, repo in workflows:
        last_run = session.scalars(
            select(ScanRun)
            .where(
                ScanRun.workflow_id == wf.id,
                ScanRun.status == "completed",
                ScanRun.is_default_branch.is_(True),
            )
            .order_by(ScanRun.gh_completed_at.desc())
            .limit(1)
        ).first()
        last_import = session.scalar(
            select(func.max(ScanRun.gh_completed_at)).where(
                ScanRun.workflow_id == wf.id,
                # A gated run that legitimately had nothing to scan still proves the schedule fired.
                ScanRun.dq_status.in_(DQ_OK | {DQStatus.NOT_APPLICABLE}),
                ScanRun.is_default_branch.is_(True),
            )
        )
        if last_import is None:
            freshness = "missing"
        elif last_run is not None and last_run.dq_status in DQ_PROBLEM:
            freshness = "dq_failed"
        elif wf.expected_cadence_hours and now - last_import > timedelta(
            hours=wf.expected_cadence_hours * STALE_FACTOR
        ):
            freshness = "stale"
        else:
            freshness = "fresh"
        out.append(
            WorkflowCoverageOut(
                workflow_id=wf.id,
                name=wf.name,
                repository=repo.full_name,
                required=wf.required,
                expected_cadence_hours=wf.expected_cadence_hours,
                last_run_at=last_run.gh_completed_at if last_run else None,
                last_run_conclusion=last_run.conclusion if last_run else None,
                last_import_at=last_import,
                last_dq_status=last_run.dq_status if last_run else None,
                freshness=freshness,
                environment=envs.get(wf.environment_id) if wf.environment_id else None,
            )
        )
    return out


def worst_freshness(items: list[WorkflowCoverageOut]) -> str:
    required = [i for i in items if i.required] or items
    if not required:
        return "missing"
    return max((i.freshness for i in required), key=lambda f: FRESHNESS_ORDER[f])


# --------------------------------------------------------------------------- finding metrics


@dataclass
class AppMetrics:
    open_critical: int = 0
    open_high: int = 0
    open_medium: int = 0
    backlog: int = 0
    overdue: int = 0
    due_soon: int = 0
    next_due_at: datetime | None = None
    new_30d: int = 0
    closed_30d: int = 0
    sla_met: int = 0
    sla_total: int = 0
    mttr_days_sum: float = 0.0
    mttr_n: int = 0
    ready_for_retest: int = 0
    remediation_to_do: int = 0
    remediation_in_progress: int = 0
    remediation_done: int = 0

    @property
    def sla_met_rate(self) -> float | None:
        return round(self.sla_met / self.sla_total, 4) if self.sla_total else None

    @property
    def mttr_days(self) -> float | None:
        return round(self.mttr_days_sum / self.mttr_n, 1) if self.mttr_n else None


def finding_metrics(
    session: Session, app_ids: list[str], now: datetime | None = None
) -> dict[str, AppMetrics]:
    now = now or utcnow()
    due_soon_days = get_settings().sla_due_soon_days
    metrics: dict[str, AppMetrics] = defaultdict(AppMetrics)
    if not app_ids:
        return metrics
    window_start = now - timedelta(days=SLA_WINDOW_DAYS)
    month_start = now - timedelta(days=30)
    for f in session.scalars(select(Finding).where(Finding.application_id.in_(app_ids))):
        m = metrics[f.application_id]
        m.remediation_to_do += f.status in REMEDIATION_TO_DO
        m.remediation_in_progress += f.status in REMEDIATION_IN_PROGRESS
        m.remediation_done += f.status in REMEDIATION_DONE
        if f.first_seen_at >= month_start:
            m.new_30d += 1
        if f.status in OPEN_STATUSES:
            m.backlog += 1
            prio = effective_priority(f)
            m.open_critical += prio == "critical"
            m.open_high += prio == "high"
            m.open_medium += prio == "medium"
            state, _ = sla_state(f, now, due_soon_days)
            m.overdue += state == "overdue"
            m.due_soon += state == "due_soon"
            active_due = f.ack_due_at if f.triaged_at is None and f.ack_due_at else f.fix_due_at
            if active_due is not None:
                m.next_due_at = min(m.next_due_at, active_due) if m.next_due_at else active_due
            m.ready_for_retest += f.status == FindingStatus.READY_FOR_RETEST
        elif f.status == FindingStatus.CLOSED and f.closed_at:
            if f.closed_at >= month_start:
                m.closed_30d += 1
            if f.closed_at >= window_start:
                m.mttr_days_sum += (f.closed_at - f.first_seen_at).total_seconds() / 86400
                m.mttr_n += 1
                if f.fix_due_at:
                    m.sla_total += 1
                    m.sla_met += f.closed_at <= f.fix_due_at
    return metrics


def merge_metrics(items: list[AppMetrics]) -> AppMetrics:
    total = AppMetrics()
    for m in items:
        for field_name in total.__dataclass_fields__:
            if field_name == "next_due_at":
                if m.next_due_at is not None:
                    total.next_due_at = (
                        min(total.next_due_at, m.next_due_at) if total.next_due_at else m.next_due_at
                    )
                continue
            setattr(total, field_name, getattr(total, field_name) + getattr(m, field_name))
    return total


def priority_status_matrix(session: Session, app_id: str) -> list[dict[str, Any]]:
    rows = session.execute(
        select(
            func.coalesce(Finding.business_priority, Finding.scanner_severity),
            Finding.status,
            func.count(Finding.id),
        )
        .where(Finding.application_id == app_id)
        .group_by(func.coalesce(Finding.business_priority, Finding.scanner_severity), Finding.status)
    ).all()
    return [{"priority": p, "status": s, "count": c} for p, s, c in rows]


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def weekly_trend(
    session: Session, app_ids: list[str], weeks: int = 12, now: datetime | None = None
) -> list[TrendPoint]:
    now = now or utcnow()
    if not app_ids:
        return []
    this_week = week_start(now.astimezone(HKT).date())
    starts = [this_week - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]
    new: dict[date, int] = defaultdict(int)
    closed: dict[date, int] = defaultdict(int)
    reopened: dict[date, int] = defaultdict(int)
    first_seen = dict(
        session.execute(
            select(Finding.id, Finding.first_seen_at).where(Finding.application_id.in_(app_ids))
        ).all()
    )
    for fs in first_seen.values():
        new[week_start(fs.astimezone(HKT).date())] += 1
    history = session.execute(
        select(StatusHistory.finding_id, StatusHistory.to_status, StatusHistory.created_at)
        .join(Finding, Finding.id == StatusHistory.finding_id)
        .where(Finding.application_id.in_(app_ids))
        .order_by(StatusHistory.created_at, StatusHistory.id)
    ).all()
    for _fid, to_status, ts in history:
        wk = week_start(ts.astimezone(HKT).date())
        if to_status == FindingStatus.CLOSED:
            closed[wk] += 1
        elif to_status == FindingStatus.REOPENED:
            reopened[wk] += 1

    # Open backlog at the end of each week, replaying status history.
    points: list[TrendPoint] = []
    by_finding: dict[int, list[tuple[datetime, str]]] = defaultdict(list)
    for fid, to_status, ts in history:
        by_finding[fid].append((ts, to_status))
    for start in starts:
        end = datetime.combine(start + timedelta(days=7), datetime.min.time(), tzinfo=HKT)
        open_total = 0
        for fid, fs in first_seen.items():
            if fs >= end:
                continue
            status = FindingStatus.NEW.value
            for ts, to_status in by_finding.get(fid, []):
                if ts >= end:
                    break
                status = to_status
            open_total += status not in TERMINAL_NOT_OPEN
        points.append(
            TrendPoint(
                period_start=start,
                new=new.get(start, 0),
                closed=closed.get(start, 0),
                reopened=reopened.get(start, 0),
                open_total=open_total,
            )
        )
    return points


def scoped_apps(
    session: Session, visible: set[str] | None, requested: list[str] | None, official_only: bool
) -> list[Application]:
    stmt = select(Application).where(Application.status != "retired").order_by(Application.name)
    if visible is not None:
        stmt = stmt.where(Application.id.in_(visible or {"-"}))
    if requested:
        stmt = stmt.where(Application.id.in_(requested))
    elif official_only:
        stmt = stmt.where(Application.tracking_mode == "official")
    return list(session.scalars(stmt))
