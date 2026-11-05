"""Run health (spec 0002): for every required workflow, the latest default-branch Run and its pipeline
progress, plus recent problem Runs.

Progress maps the Run's own Workflow / Artifact / Import / DQ status fields to step states - it is never a
fabricated percentage. The Result (Scanner Severity counts) is only returned for a Run that was imported with
data quality passed; anything else is reported as a status, never as zero (iron rule 3).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sscc.domain import DQ_OK, DQ_PROBLEM, ArtifactStatus, DQStatus, IngestStatus
from sscc.ingestion.engine import active_observation_filter
from sscc.models import Application, Environment, Observation, Repository, ScanRun, Workflow
from sscc.overview.metrics import problem_run_filter, workflow_coverage
from sscc.schemas import RunHealthItem, RunHealthRun, RunProgress, RunResult, StepState
from sscc.timeutil import utcnow

PROBLEM_WINDOW_DAYS = 30
MAX_PROBLEMS = 5

_run_time = func.coalesce(ScanRun.gh_completed_at, ScanRun.gh_created_at)


def _workflow_step(run: ScanRun) -> StepState:
    if run.status != "completed":
        return "active"
    if run.conclusion == "success":
        return "done"
    if run.conclusion in ("cancelled", "skipped", "neutral"):
        return "skipped"
    return "failed"


_ARTIFACT_STEP: dict[str, StepState] = {
    ArtifactStatus.PRESENT: "done",
    ArtifactStatus.PENDING: "active",
    ArtifactStatus.MISSING: "failed",
    ArtifactStatus.EXPIRED: "failed",
    ArtifactStatus.NOT_EXPECTED: "skipped",
}
_INGEST_STEP: dict[str, StepState] = {
    IngestStatus.IMPORTED: "done",
    IngestStatus.QUEUED: "active",
    IngestStatus.WAITING_ARTIFACTS: "active",
    IngestStatus.QUARANTINED: "failed",
    IngestStatus.ERROR: "failed",
    IngestStatus.SKIPPED: "skipped",
}


def _dq_step(dq_status: str) -> StepState:
    if dq_status == DQStatus.PASSED:
        return "done"
    if dq_status == DQStatus.PASSED_WITH_WARNINGS:
        return "warn"
    if dq_status in DQ_PROBLEM:
        return "failed"
    if dq_status == DQStatus.NOT_APPLICABLE:
        return "skipped"
    return "pending"


def progress_of(run: ScanRun) -> RunProgress:
    return RunProgress(
        workflow=_workflow_step(run),
        artifact=_ARTIFACT_STEP.get(run.artifact_status, "pending"),
        ingest=_INGEST_STEP.get(run.ingest_status, "pending"),
        dq=_dq_step(run.dq_status),
    )


def result_status(run: ScanRun) -> str:
    if run.dq_status in DQ_PROBLEM or run.ingest_status in (IngestStatus.QUARANTINED, IngestStatus.ERROR):
        return "not_counted"
    if run.dq_status == DQStatus.NOT_APPLICABLE or run.ingest_status == IngestStatus.SKIPPED:
        return "not_applicable"
    if run.ingest_status == IngestStatus.IMPORTED and run.dq_status in DQ_OK:
        return "counted"
    return "pending"


def severity_counts(session: Session, run_ids: list[int]) -> dict[int, dict[str, int]]:
    out: dict[int, dict[str, int]] = defaultdict(dict)
    if not run_ids:
        return out
    for run_id, severity, count in session.execute(
        select(Observation.scan_run_id, Observation.normalized_severity, func.count(Observation.id))
        .where(Observation.scan_run_id.in_(run_ids), active_observation_filter())
        .group_by(Observation.scan_run_id, Observation.normalized_severity)
    ):
        out[run_id][severity] = count
    return out


def run_health_run(run: ScanRun, counts: dict[str, int] | None) -> RunHealthRun:
    status = result_status(run)
    result = None
    if status == "counted":
        c = counts or {}
        # Missing keys are genuine zeros here: the run imported and passed data quality.
        result = RunResult(
            critical=c.get("critical", 0),
            high=c.get("high", 0),
            medium=c.get("medium", 0),
            low=c.get("low", 0),
            info=c.get("info", 0),
        )
    payload: dict[str, Any] = {
        "id": run.id,
        "github_run_id": run.github_run_id,
        "run_number": run.run_number,
        "run_attempt": run.run_attempt,
        "html_url": run.html_url,
        "event": run.event,
        "head_branch": run.head_branch,
        "started_at": run.gh_started_at,
        "completed_at": run.gh_completed_at,
        "status": run.status,
        "conclusion": run.conclusion,
        "ingest_status": run.ingest_status,
        "dq_status": run.dq_status,
        "progress": progress_of(run),
        "result": result,
        "result_status": status,
    }
    return RunHealthRun.model_validate(payload)


def run_health(session: Session, apps: list[Application], now: datetime | None = None) -> list[RunHealthItem]:
    now = now or utcnow()
    if not apps:
        return []
    by_id = {a.id: a for a in apps}
    freshness = {c.workflow_id: c.freshness for c in workflow_coverage(session, list(by_id), now)}
    envs = dict(session.execute(select(Environment.id, Environment.name)).all())
    workflows = session.execute(
        select(Workflow, Repository)
        .join(Repository, Repository.id == Workflow.repository_id)
        .where(
            Repository.application_id.in_(list(by_id)),
            Workflow.active.is_(True),
            Workflow.required.is_(True),
            Repository.active.is_(True),
        )
    ).all()
    rows: list[tuple[Workflow, Repository, ScanRun | None, list[ScanRun]]] = []
    for wf, repo in workflows:
        default_branch = select(ScanRun).where(
            ScanRun.workflow_id == wf.id, ScanRun.is_default_branch.is_(True)
        )
        latest = session.scalars(
            default_branch.order_by(_run_time.desc(), ScanRun.id.desc()).limit(1)
        ).first()
        problems = list(
            session.scalars(
                default_branch.where(
                    problem_run_filter(),
                    _run_time >= now - timedelta(days=PROBLEM_WINDOW_DAYS),
                    ScanRun.id != (latest.id if latest else -1),
                )
                .order_by(_run_time.desc(), ScanRun.id.desc())
                .limit(MAX_PROBLEMS)
            )
        )
        rows.append((wf, repo, latest, problems))
    counts = severity_counts(
        session,
        [latest.id for _, _, latest, _ in rows if latest is not None and result_status(latest) == "counted"],
    )
    out = [
        RunHealthItem(
            application_id=repo.application_id,
            application_name=by_id[repo.application_id].name,
            tracking_mode=by_id[repo.application_id].tracking_mode,
            workflow_id=wf.id,
            workflow_name=wf.name,
            repository=repo.full_name,
            environment=envs.get(wf.environment_id) if wf.environment_id else None,
            freshness=freshness.get(wf.id, "missing"),
            latest=run_health_run(latest, counts.get(latest.id)) if latest else None,
            recent_problems=[run_health_run(r, None) for r in problems],
        )
        for wf, repo, latest, problems in rows
    ]
    out.sort(key=lambda i: (i.application_name.lower(), i.workflow_name.lower()))
    return out
