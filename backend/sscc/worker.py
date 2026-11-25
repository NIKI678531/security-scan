"""Ingestion worker and operational CLI.

python -m sscc.worker run                      # long-running worker (Container App)
python -m sscc.worker reconcile                # one-shot reconciliation of recent runs
python -m sscc.worker consistency-check        # daily full check (also scheduled by `run`)
python -m sscc.worker replay --scan-run-id N --reason "..."
python -m sscc.worker import-local --repository-id N --workflow-id N --run-json run.json --artifact-dir DIR
python -m sscc.worker sla-sweep | dispatch-notifications | verify-audit-chain
python -m sscc.worker backup                   # VACUUM INTO backups/ (SQLite; also scheduled daily by `run`)
python -m sscc.worker verify-projection        # Spec 0009: replay every Finding's Series history and compare
"""

from __future__ import annotations

import argparse
import json
import logging
import signal
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sscc import telemetry
from sscc.audit import service as audit
from sscc.config import Settings, get_settings
from sscc.db import get_sessionmaker
from sscc.domain import DQ_OK, DQStatus, IngestStatus, NotificationEvent
from sscc.findings.projection import Projector, active_observation_filter
from sscc.findings.sla import BusinessCalendar
from sscc.findings.sweeps import run_sweep
from sscc.github.client import GitHubClient, GitHubError, RateLimited
from sscc.identity.principal import SYSTEM, Principal
from sscc.ingestion import queue
from sscc.ingestion.blobstore import get_blob_store
from sscc.ingestion.pipeline import Pipeline, import_local_run
from sscc.models import (
    Application,
    Finding,
    FindingResponseCycle,
    Job,
    Observation,
    Repository,
    ScanRun,
    SyncState,
    Workflow,
)
from sscc.notifications import service as notify
from sscc.notifications.dispatch import LiveProvider, LogProvider, Provider, dispatch
from sscc.system import service as system
from sscc.timeutil import HKT, utcnow

log = logging.getLogger("sscc.worker")
SYNC_FAILURES_KEY = system.KEY_RECONCILE_FAILURES
SYNC_FAILURE_ALERT_THRESHOLD = 3


def _github(settings: Settings) -> GitHubClient | None:
    try:
        return GitHubClient(settings)
    except GitHubError:
        return None


def _state(session: Session, key: str, value: str | None = None) -> str | None:
    row = session.get(SyncState, key)
    if value is None:
        return row.value if row else None
    if row is None:
        session.add(SyncState(key=key, value=value))
    else:
        row.value = value
    return value


# --------------------------------------------------------------------------- reconciliation


def reconcile(session: Session, settings: Settings, github: GitHubClient | None, lookback_hours: int) -> int:
    """Re-discover recent runs so a lost webhook never loses a scan (plan 5.2 step 4)."""
    if github is None:
        log.warning("reconcile skipped: GitHub App not configured")
        return 0
    since = utcnow() - timedelta(hours=lookback_hours)
    enqueued = seen = 0
    try:
        workflows = session.execute(
            select(Workflow, Repository)
            .join(Repository, Repository.id == Workflow.repository_id)
            .join(Application, Application.id == Repository.application_id)
            .where(
                Workflow.active.is_(True),
                Repository.active.is_(True),
                Application.status != "retired",
                Application.removed_at.is_(None),  # removed Applications are no longer collected
            )
        ).all()
        for wf, repo in workflows:
            for run in github.list_workflow_runs(
                repo.installation_id, repo.org, repo.name, wf.github_workflow_id, since
            ):
                seen += 1
                existing = session.scalars(
                    select(ScanRun).where(
                        ScanRun.repository_id == repo.id, ScanRun.github_run_id == run["id"]
                    )
                ).first()
                needs = (
                    existing is None
                    or existing.status != "completed"
                    or existing.run_attempt < (run.get("run_attempt") or 1)
                    or existing.ingest_status
                    in (IngestStatus.QUEUED, IngestStatus.WAITING_ARTIFACTS, IngestStatus.ERROR)
                    or (
                        existing.dq_status == DQStatus.MISSING_ARTIFACT
                        and existing.gh_completed_at is not None
                        and utcnow() - existing.gh_completed_at < timedelta(hours=24)
                    )
                )
                if needs:
                    queue.enqueue(
                        session,
                        queue.INGEST_RUN,
                        {"repository_id": repo.id, "github_run_id": run["id"]},
                        dedupe_key=f"ingest:{repo.id}:{run['id']}:{run.get('run_attempt', 1)}",
                    )
                    enqueued += 1
        _state(session, SYNC_FAILURES_KEY, "0")
        _state(session, system.KEY_LAST_RECONCILE_AT, utcnow().isoformat())
        _state(session, system.KEY_LAST_RECONCILE_ERROR, "")
        if github.rate_remaining is not None:
            _state(session, system.KEY_GITHUB_RATE_REMAINING, str(github.rate_remaining))
        session.commit()
        telemetry.emit(
            "reconcile.completed",
            workflows=len(workflows),
            runs_seen=seen,
            runs_enqueued=enqueued,
            lookback_hours=lookback_hours,
        )
    except GitHubError as exc:
        session.rollback()
        telemetry.emit("reconcile.failed", error=exc.__class__.__name__)
        failures = int(_state(session, SYNC_FAILURES_KEY) or 0) + 1
        _state(session, SYNC_FAILURES_KEY, str(failures))
        _state(session, system.KEY_LAST_RECONCILE_ERROR, f"{utcnow().isoformat()} {exc}"[:1000])
        if failures >= SYNC_FAILURE_ALERT_THRESHOLD:
            notify.emit(
                session,
                NotificationEvent.GITHUB_SYNC_FAILING,
                application=None,
                recipients=notify.platform_recipients(None),
                subject=f"[SSCC] GitHub synchronisation failing ({failures} consecutive attempts)",
                body=f"Last error: {exc}",
                window=utcnow().astimezone(HKT).date().isoformat(),
            )
        session.commit()
        raise
    return enqueued


def consistency_check(session: Session, settings: Settings, github: GitHubClient | None) -> dict[str, Any]:
    """Daily: wide reconciliation, post-import recount of recent runs and audit-chain verification."""
    result: dict[str, Any] = {"enqueued": 0, "count_mismatches": [], "audit_chain_ok": None}
    if github is not None:
        result["enqueued"] = reconcile(session, settings, github, lookback_hours=24 * 7)
    since = utcnow() - timedelta(days=7)
    for run in session.scalars(
        select(ScanRun).where(ScanRun.dq_status.in_(DQ_OK), ScanRun.gh_completed_at >= since)
    ):
        recount = session.scalar(
            select(func.count(Observation.id)).where(
                Observation.scan_run_id == run.id, active_observation_filter()
            )
        )
        if recount != run.imported_observation_count:
            result["count_mismatches"].append(run.id)
            run.dq_status = DQStatus.FAILED
            run.dq_messages = [
                *(run.dq_messages or []),
                {
                    "code": "consistency.recount",
                    "level": "error",
                    "file": None,
                    "message": f"daily check: {recount} observations stored, "
                    f"{run.imported_observation_count} imported",
                },
            ]
            audit.record(
                session,
                SYSTEM,
                "scan_run.consistency_failed",
                "scan_run",
                run.id,
                application_id=run.application_id,
                details={"recount": recount},
            )
    chain = audit.verify_chain(session)
    result["audit_chain_ok"] = chain.ok
    if not chain.ok:
        log.error("AUDIT CHAIN VERIFICATION FAILED at event %s: %s", chain.first_bad_event_id, chain.reason)
        telemetry.emit("audit.chain_broken", first_bad_id=chain.first_bad_event_id, reason=chain.reason)
    _state(session, system.KEY_LAST_CONSISTENCY_AT, utcnow().isoformat())
    _state(session, system.KEY_LAST_CONSISTENCY_RESULT, json.dumps(result, default=str)[:1000])
    session.commit()
    compared = session.scalar(
        select(func.count(ScanRun.id)).where(ScanRun.dq_status.in_(DQ_OK), ScanRun.gh_completed_at >= since)
    )
    telemetry.emit(
        "consistency.failed" if result["count_mismatches"] or not chain.ok else "consistency.completed",
        runs_compared=compared,
        differences=len(result["count_mismatches"]),
    )
    return result


# --------------------------------------------------------------------------- job handling


def handle_job(session: Session, settings: Settings, job: Job, github: GitHubClient | None) -> None:
    pipeline = Pipeline(session, settings, get_blob_store(settings), github)
    try:
        if job.kind == queue.INGEST_RUN:
            result = pipeline.ingest(job.payload["repository_id"], job.payload["github_run_id"])
            if result.state == "retry":
                queue.retry_later(session, job, result.delay or timedelta(minutes=5), result.note or "retry")
                return
        elif job.kind == queue.PROCESS_RUN:
            run = session.get(ScanRun, job.payload["scan_run_id"])
            if run is not None:
                actor = Principal(
                    oid=job.payload.get("actor_oid", "system"), name=job.payload.get("actor_name", "SSCC")
                )
                pipeline.process_run(
                    run,
                    actor=actor if job.payload.get("actor_oid") else SYSTEM,
                    replay_reason=job.payload.get("reason"),
                )
        elif job.kind == queue.RECONCILE:
            lookback = int(job.payload.get("lookback_hours") or settings.reconcile_lookback_hours)
            reconcile(session, settings, github, lookback)
        elif job.kind == queue.CONSISTENCY_CHECK:
            consistency_check(session, settings, github)
        elif job.kind == queue.BACKUP:
            system.backup_database(session, settings)
        else:
            raise ValueError(f"unknown job kind {job.kind}")
        queue.complete(session, job)
    except RateLimited as exc:
        session.rollback()
        queue.retry_later(session, job, timedelta(seconds=max(60, exc.reset_at - time.time())), str(exc))
    except Exception as exc:  # noqa: BLE001 - any failure is recorded, retried and eventually dead-lettered
        session.rollback()
        log.exception("job %s (%s) failed", job.id, job.kind)
        if queue.fail(session, job, f"{exc.__class__.__name__}: {exc}", settings):
            log.error("job %s dead-lettered", job.id)
            if job.kind == queue.INGEST_RUN:
                telemetry.emit(
                    "webhook.processing_failed",
                    delivery_id=job.payload.get("delivery_id"),
                    job_id=job.id,
                    error=exc.__class__.__name__,
                )
                run = session.scalars(
                    select(ScanRun).where(
                        ScanRun.repository_id == job.payload["repository_id"],
                        ScanRun.github_run_id == job.payload["github_run_id"],
                    )
                ).first()
                if run is not None:
                    run.ingest_status = IngestStatus.ERROR
                    session.commit()


class Worker:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.stopping = False
        self.github = _github(settings)
        self.provider: Provider = LogProvider()
        self.last_tick: dict[str, float] = {}

    def due(self, name: str, every_seconds: float) -> bool:
        now = time.monotonic()
        if now - self.last_tick.get(name, -1e9) >= every_seconds:
            self.last_tick[name] = now
            return True
        return False

    def schedule(self, session: Session) -> None:
        if self.due("backlog", 300):
            self.report_backlog(session)
        if self.due("reconcile", self.settings.reconcile_interval_minutes * 60):
            queue.enqueue(session, queue.RECONCILE, {}, dedupe_key="reconcile")
        local: datetime = utcnow().astimezone(HKT)
        if local.hour >= 2 and _state(session, "last_consistency_day") != local.date().isoformat():
            queue.enqueue(session, queue.CONSISTENCY_CHECK, {}, dedupe_key=f"consistency:{local.date()}")
            _state(session, "last_consistency_day", local.date().isoformat())
        if (
            self.settings.is_sqlite
            and local.hour >= self.settings.backup_hour_hkt
            and _state(session, "last_backup_day") != local.date().isoformat()
        ):
            queue.enqueue(session, queue.BACKUP, {}, dedupe_key=f"backup:{local.date()}")
            _state(session, "last_backup_day", local.date().isoformat())
        session.commit()
        if self.due("sla_sweep", 3600):
            run_sweep(session)
        if self.due("notifications", 60):
            provider = (
                LiveProvider(self.settings, session)
                if self.settings.notification_mode == "live"
                else self.provider
            )
            dispatch(session, provider)

    @staticmethod
    def report_backlog(session: Session) -> None:
        counts = dict(session.execute(select(Job.status, func.count(Job.id)).group_by(Job.status)).all())
        oldest = session.scalar(select(func.min(Job.available_at)).where(Job.status == "pending"))
        telemetry.emit(
            "jobs.backlog",
            pending=counts.get("pending", 0),
            running=counts.get("running", 0),
            dead=counts.get("dead", 0),
            oldest_pending_age_s=round((utcnow() - oldest).total_seconds()) if oldest else 0,
        )

    def run(self) -> None:
        signal.signal(signal.SIGTERM, lambda *_: setattr(self, "stopping", True))
        signal.signal(signal.SIGINT, lambda *_: setattr(self, "stopping", True))
        log.info("worker started (github=%s)", "configured" if self.github else "not configured")
        maker = get_sessionmaker()
        while not self.stopping:
            with maker() as session:
                try:
                    self.schedule(session)
                    job = queue.claim(session)
                    if job is not None:
                        handle_job(session, self.settings, job, self.github)
                        continue
                except Exception:  # noqa: BLE001 - keep the worker alive; errors are logged with context
                    session.rollback()
                    log.exception("worker loop error")
            time.sleep(2)
        log.info("worker stopped")


def verify_projection(session: Session) -> list[dict[str, Any]]:
    """Replay every Finding from its Series snapshots and report differences with the stored projection."""
    projector = Projector(session, BusinessCalendar.load(session))
    out: list[dict[str, Any]] = []
    for finding in session.scalars(select(Finding)):
        cycles, _ = projector.replay_history(finding.id)
        stored = session.scalars(
            select(FindingResponseCycle)
            .where(FindingResponseCycle.finding_id == finding.id, FindingResponseCycle.superseded.is_(False))
            .order_by(FindingResponseCycle.cycle_no)
        ).all()
        stored_spans = [(c.started_at, c.done_at) for c in stored]
        replayed = [(c.started_at, c.done_at) for c in cycles]
        if cycles and stored_spans != replayed:
            out.append({"finding": finding.key, "stored": stored_spans, "replayed": replayed})
    session.rollback()
    return out


# --------------------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(prog="sscc-worker")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run")
    sub.add_parser("reconcile")
    sub.add_parser("consistency-check")
    sub.add_parser("sla-sweep")
    sub.add_parser("dispatch-notifications")
    sub.add_parser("verify-audit-chain")
    sub.add_parser("backup")
    sub.add_parser("verify-projection", help="Spec 0009: compare stored cycles with a full Series replay")
    replay = sub.add_parser("replay")
    replay.add_argument("--scan-run-id", type=int, required=True)
    replay.add_argument("--reason", required=True)
    imp = sub.add_parser("import-local")
    imp.add_argument("--repository-id", type=int, required=True)
    imp.add_argument("--workflow-id", type=int, required=True)
    imp.add_argument(
        "--run-json", type=Path, required=True, help="GitHub workflow-run JSON (GET /actions/runs/{id})"
    )
    imp.add_argument("--artifact-dir", type=Path, required=True, help="directory of artifact .zip files")
    args = parser.parse_args(argv)

    settings = get_settings()
    if args.command == "run":
        Worker(settings).run()
        return 0
    with get_sessionmaker()() as session:
        if args.command == "reconcile":
            print(
                json.dumps(
                    {
                        "enqueued": reconcile(
                            session, settings, _github(settings), settings.reconcile_lookback_hours
                        )
                    }
                )
            )
        elif args.command == "consistency-check":
            print(json.dumps(consistency_check(session, settings, _github(settings)), default=str))
        elif args.command == "sla-sweep":
            print(json.dumps(run_sweep(session).__dict__, default=str))
        elif args.command == "dispatch-notifications":
            provider = (
                LiveProvider(settings, session) if settings.notification_mode == "live" else LogProvider()
            )
            print(json.dumps(dispatch(session, provider)))
        elif args.command == "verify-audit-chain":
            result = audit.verify_chain(session)
            if not result.ok:
                telemetry.emit(
                    "audit.chain_broken", first_bad_id=result.first_bad_event_id, reason=result.reason
                )
            print(json.dumps(result.__dict__))
            return 0 if result.ok else 2
        elif args.command == "backup":
            try:
                print(json.dumps(system.backup_database(session, settings).__dict__))
            except system.BackupUnavailable as exc:
                print(str(exc), file=sys.stderr)
                return 1
        elif args.command == "verify-projection":
            mismatches = verify_projection(session)
            print(json.dumps({"mismatches": mismatches[:50], "count": len(mismatches)}, default=str))
            return 0 if not mismatches else 2
        elif args.command == "replay":
            run = session.get(ScanRun, args.scan_run_id)
            if run is None:
                print("scan run not found", file=sys.stderr)
                return 1
            operator = Principal(oid="cli", name="CLI operator")
            job = queue.enqueue(
                session,
                queue.PROCESS_RUN,
                {
                    "scan_run_id": run.id,
                    "reason": args.reason,
                    "actor_oid": operator.oid,
                    "actor_name": operator.name,
                },
                dedupe_key=f"replay:{run.id}",
            )
            audit.record(
                session,
                operator,
                "scan_run.replay_requested",
                "scan_run",
                run.id,
                application_id=run.application_id,
                details={"reason": args.reason},
            )
            session.commit()
            print(json.dumps({"job_id": job.id}))
        elif args.command == "import-local":
            repo = session.get(Repository, args.repository_id)
            workflow = session.get(Workflow, args.workflow_id)
            if repo is None or workflow is None or workflow.repository_id != repo.id:
                print("repository/workflow not found or not related", file=sys.stderr)
                return 1
            run_data = json.loads(args.run_json.read_text(encoding="utf-8"))
            artifacts = {p.stem: p.read_bytes() for p in sorted(args.artifact_dir.glob("*.zip"))}
            run = import_local_run(
                Pipeline(session, settings, get_blob_store(settings)), repo, workflow, run_data, artifacts
            )
            print(
                json.dumps(
                    {
                        "scan_run_id": run.id,
                        "dq_status": run.dq_status,
                        "raw": run.raw_record_count,
                        "imported": run.imported_observation_count,
                    }
                )
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
