"""Scan Run facts for Findings → Scan Runs, Run Detail, run anomalies and Pipeline summaries.

Four processing stages (Spec 0010): receive report → format parsing → rule processing → write results.
A Run counts only when its data quality is ``passed`` / ``passed_with_warnings``; anything else is shown as a
status, never as 0 (CLAUDE.md iron rule 3).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.analytics.dataset import AppInfo
from sscc.domain import DQ_OK, PIPELINES, DQStatus
from sscc.models import ScanRun, Workflow
from sscc.timeutil import utcnow

FAILED_CONCLUSIONS = {"failure", "timed_out", "startup_failure", "action_required"}
ANOMALY_ORDER = {"failed": 0, "parse": 1, "incomplete": 2, "stale": 3}
ANOMALY_WINDOW_DAYS = 14


# Manual upload runs (Spec 0016): draft → confirmed (imported) or discarded; a confirmed one may be voided.
MANUAL_DRAFT, MANUAL_CONFIRMED, MANUAL_DISCARDED, MANUAL_VOIDED = "draft", "imported", "discarded", "voided"


def run_label(run: ScanRun) -> str:
    if run.is_manual:
        return run.manual_key or f"M-{run.id}"
    return f"RUN-{run.github_run_id}"


def counted(run: ScanRun) -> bool:
    if run.is_manual:
        return run.ingest_status == MANUAL_CONFIRMED
    return run.dq_status in DQ_OK


def stages(run: ScanRun) -> list[str]:
    if run.is_manual:
        return {
            MANUAL_DRAFT: ["ok", "ok", "wait", "na"],
            MANUAL_VOIDED: ["ok", "ok", "ok", "void"],
            MANUAL_DISCARDED: ["ok", "ok", "na", "na"],
        }.get(run.ingest_status, ["ok", "ok", "ok", "ok"])
    dq = run.dq_status
    if (
        run.conclusion in FAILED_CONCLUSIONS
        and not counted(run)
        and dq in (DQStatus.MISSING_ARTIFACT, DQStatus.PENDING)
    ):
        return ["fail", "na", "na", "na"]
    if dq == DQStatus.MISSING_ARTIFACT:
        return ["fail", "na", "na", "na"]
    if dq == DQStatus.UNSUPPORTED_SCHEMA:
        return ["ok", "fail", "na", "na"]
    if dq == DQStatus.PARTIAL_IMPORT:
        return ["ok", "warn", "ok", "fail"]
    if dq == DQStatus.FAILED:
        return ["ok", "ok", "fail", "na"]
    if dq == DQStatus.PASSED_WITH_WARNINGS:
        return ["ok", "ok", "warn", "ok"]
    if dq == DQStatus.PASSED:
        return ["ok", "ok", "ok", "ok"]
    if dq == DQStatus.NOT_APPLICABLE:
        return ["ok", "na", "na", "na"]
    return (
        ["warn", "na", "na", "na"] if run.ingest_status == "waiting_artifacts" else ["na", "na", "na", "na"]
    )


def failed_stage(run: ScanRun) -> int | None:
    for i, s in enumerate(stages(run)):
        if s == "fail":
            return i
    return None


def error_summary(run: ScanRun) -> str | None:
    for m in run.dq_messages or []:
        if m.get("level") == "error":
            return str(m.get("message"))[:500]
    if run.conclusion in FAILED_CONCLUSIONS and not counted(run):
        return f"workflow concluded {run.conclusion}"
    return None


def anomaly_kind(run: ScanRun) -> str | None:
    if run.is_manual or counted(run) or run.dq_status in (DQStatus.NOT_APPLICABLE, DQStatus.PENDING):
        return None
    if run.conclusion in FAILED_CONCLUSIONS and run.dq_status in (DQStatus.MISSING_ARTIFACT,):
        return "failed"
    if run.dq_status == DQStatus.UNSUPPORTED_SCHEMA:
        return "parse"
    return "incomplete"


def run_time(run: ScanRun) -> datetime:
    return run.gh_completed_at or run.gh_updated_at or run.gh_created_at or run.created_at


@dataclass
class Anomaly:
    kind: str
    app: AppInfo
    pipeline: str
    workflow: Workflow
    run: ScanRun | None
    at: datetime | None
    days: int | None = None


def latest_runs(session: Session, apps: Iterable[AppInfo]) -> dict[tuple[str, str], ScanRun]:
    """Latest Run of each Application × Pipeline (default branch first, any branch as fallback)."""
    wf_index: dict[int, tuple[str, str]] = {}
    for a in apps:
        for pipeline, wf in a.workflows.items():
            wf_index[wf.id] = (a.id, pipeline)
    if not wf_index:
        return {}
    out: dict[tuple[str, str], ScanRun] = {}
    rows = session.scalars(
        select(ScanRun)
        .where(ScanRun.workflow_id.in_(list(wf_index)))
        .order_by(ScanRun.gh_created_at.desc(), ScanRun.id.desc())
    )
    for run in rows:
        if run.workflow_id is None:
            continue
        key = wf_index[run.workflow_id]
        if key not in out:
            out[key] = run
    return out


def latest_manual_runs(session: Session, app_ids: Iterable[str]) -> dict[str, ScanRun]:
    """Latest manual upload of each Application that is not a discarded draft (Scan Runs 「手动上传」
    column)."""
    ids = list(app_ids)
    if not ids:
        return {}
    out: dict[str, ScanRun] = {}
    rows = session.scalars(
        select(ScanRun)
        .where(
            ScanRun.source == "manual_upload",
            ScanRun.application_id.in_(ids),
            ScanRun.ingest_status != MANUAL_DISCARDED,
        )
        .order_by(ScanRun.created_at.desc(), ScanRun.id.desc())
    )
    for run in rows:
        if run.application_id and run.application_id not in out:
            out[run.application_id] = run
    return out


def anomalies(session: Session, apps: list[AppInfo], *, now: datetime | None = None) -> list[Anomaly]:
    now = now or utcnow()
    onboarded = [a for a in apps if a.onboarded]
    latest = latest_runs(session, onboarded)
    recent = now - timedelta(days=ANOMALY_WINDOW_DAYS)
    out: list[Anomaly] = []
    for app in onboarded:
        for pipeline in PIPELINES:
            wf = app.workflows.get(pipeline)
            if wf is None:
                continue
            run = latest.get((app.id, pipeline))
            if run is None:
                if (
                    app.onboarded_at
                    and wf.expected_cadence_hours
                    and now - app.onboarded_at > timedelta(hours=wf.expected_cadence_hours * 2)
                ):
                    out.append(Anomaly("stale", app, pipeline, wf, None, None, (now - app.onboarded_at).days))
                continue
            at = run_time(run)
            kind = anomaly_kind(run)
            if kind and at >= recent:
                out.append(Anomaly(kind, app, pipeline, wf, run, at))
            if wf.expected_cadence_hours and now - at > timedelta(hours=wf.expected_cadence_hours * 2):
                out.append(
                    Anomaly("stale", app, pipeline, wf, run, at, int((now - at).total_seconds() // 86400))
                )
    out.sort(key=lambda x: (ANOMALY_ORDER[x.kind], -(x.at.timestamp() if x.at else 0)))
    return out


def pipeline_status(
    run: ScanRun | None, wf: Workflow | None, now: datetime | None = None, *, latest: bool = True
) -> str:
    """Compact Pipeline status for Applications / Scan Runs: ok · failed · not_counted · stale · none.

    Only a Pipeline's latest Run can be stale; older Runs in a history list are judged on their own outcome.
    """
    if run is None or wf is None:
        return "none"
    now = now or utcnow()
    if anomaly_kind(run) == "failed":
        return "failed"
    if not counted(run):
        return "not_counted"
    if (
        latest
        and wf.expected_cadence_hours
        and now - run_time(run) > timedelta(hours=wf.expected_cadence_hours * 2)
    ):
        return "stale"
    return "ok"
