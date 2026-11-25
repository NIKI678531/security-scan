"""Ingestion pipeline: GitHub run -> raw artifacts in Blob -> parse -> DQ gate -> Findings.

``process_run`` is the single code path for live ingestion, admin replay and offline imports of golden
samples, so every route is subject to exactly the same data-quality rules and idempotency keys.
"""

from __future__ import annotations

import hashlib
import json
import logging
import posixpath
import time
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sscc import telemetry
from sscc.audit import service as audit
from sscc.config import Settings
from sscc.domain import ArtifactStatus, DQStatus, IngestStatus, NotificationEvent
from sscc.findings.projection import active_observation_filter
from sscc.findings.sla import BusinessCalendar
from sscc.github.client import ArtifactGone, GitHubClient
from sscc.identity.principal import SYSTEM, Principal
from sscc.ingestion import archive
from sscc.ingestion.blobstore import BlobStore, artifact_key, key_from_uri
from sscc.ingestion.contract import evaluate as evaluate_contract
from sscc.ingestion.contract import parse_rules
from sscc.ingestion.engine import ApplyStats, Engine, PreparedRun
from sscc.ingestion.parsers import classify, select_parser
from sscc.ingestion.parsers.base import ParseContext
from sscc.ingestion.quality import DQResult, FileResult, evaluate
from sscc.models import Application, Artifact, ArtifactParse, Observation, Repository, ScanRun, Workflow
from sscc.notifications import service as notify
from sscc.timeutil import parse_github_time, utcnow

log = logging.getLogger(__name__)

SKIPPED_CONCLUSIONS = {"cancelled", "skipped", "stale", "startup_failure"}
PR_EVENTS = {"pull_request", "pull_request_target", "merge_group"}


@dataclass
class IngestResult:
    state: str  # done | retry
    delay: timedelta | None = None
    note: str | None = None


def upsert_run(session: Session, repo: Repository, workflow: Workflow, data: dict[str, Any]) -> ScanRun:
    run = session.scalars(
        select(ScanRun).where(ScanRun.repository_id == repo.id, ScanRun.github_run_id == data["id"])
    ).first()
    if run is None:
        run = ScanRun(
            source="github",
            application_id=repo.application_id,
            repository_id=repo.id,
            workflow_id=workflow.id,
            github_run_id=data["id"],
        )
        session.add(run)
    run.repository = repo
    run.workflow = workflow
    run.run_number = data.get("run_number")
    run.run_attempt = data.get("run_attempt") or 1
    run.event = data.get("event")
    run.status = data.get("status")
    run.conclusion = data.get("conclusion")
    run.head_branch = data.get("head_branch")
    run.head_sha = data.get("head_sha")
    run.pull_requests = [
        {"number": pr.get("number"), "url": pr.get("url")} for pr in data.get("pull_requests") or []
    ]
    run.actor = ((data.get("actor") or {}).get("login") or "")[:100] or None
    run.html_url = data.get("html_url")
    run.display_title = (data.get("display_title") or data.get("name") or "")[:500] or None
    if isinstance(data.get("jobs"), list):  # offline imports may carry job outcomes
        run.jobs = [{"name": j.get("name"), "conclusion": j.get("conclusion")} for j in data["jobs"]]
    run.environment_id = workflow.environment_id
    run.is_default_branch = run.head_branch == repo.default_branch and run.event not in PR_EVENTS
    run.gh_created_at = parse_github_time(data.get("created_at"))
    run.gh_started_at = parse_github_time(data.get("run_started_at")) or run.gh_created_at
    run.gh_updated_at = parse_github_time(data.get("updated_at"))
    if run.status == "completed":
        run.gh_completed_at = run.gh_updated_at
    session.flush()
    return run


def upsert_artifact(session: Session, run: ScanRun, data: dict[str, Any]) -> Artifact:
    artifact = session.scalars(
        select(Artifact).where(Artifact.scan_run_id == run.id, Artifact.github_artifact_id == data["id"])
    ).first()
    if artifact is None:
        artifact = Artifact(scan_run=run, github_artifact_id=data["id"], name=data["name"][:255])
        session.add(artifact)
    artifact.size_bytes = data.get("size_in_bytes")
    artifact.gh_created_at = parse_github_time(data.get("created_at"))
    artifact.gh_expires_at = parse_github_time(data.get("expires_at"))
    artifact.expired = bool(data.get("expired"))
    session.flush()
    return artifact


class Pipeline:
    def __init__(
        self, session: Session, settings: Settings, blobstore: BlobStore, github: GitHubClient | None = None
    ):
        self.session = session
        self.settings = settings
        self.blobstore = blobstore
        self.github = github
        self.download_seconds: float | None = None

    # ------------------------------------------------------------------ GitHub ingestion

    def ingest(self, repository_id: int, github_run_id: int) -> IngestResult:
        if self.github is None:
            raise RuntimeError("GitHub client not configured")
        repo = self.session.get(Repository, repository_id)
        if repo is None or not repo.active or not repo.application.is_live:
            # Retired or removed Applications are no longer collected (Spec 0016 删除应用).
            return IngestResult("done", note="repository inactive, retired or removed")
        data = self.github.get_run(repo.installation_id, repo.org, repo.name, github_run_id)
        workflow = self.session.scalars(
            select(Workflow).where(
                Workflow.repository_id == repo.id,
                Workflow.github_workflow_id == data.get("workflow_id"),
                Workflow.active.is_(True),
            )
        ).first()
        if workflow is None:
            return IngestResult("done", note="workflow not registered")
        run = upsert_run(self.session, repo, workflow, data)
        run.ingest_attempts += 1
        if run.status != "completed":
            # Release runs can wait days for a PRD approval; poll gently.
            run.ingest_status = IngestStatus.QUEUED
            self.session.commit()
            return IngestResult("retry", timedelta(minutes=15), f"run {run.status}; not completed yet")

        run.jobs = self.github.list_run_jobs(repo.installation_id, repo.org, repo.name, github_run_id)

        listed = self.github.list_run_artifacts(repo.installation_id, repo.org, repo.name, github_run_id)
        for item in listed:
            upsert_artifact(self.session, run, item)
        self.session.flush()
        if not listed:
            return self._no_artifacts(run)

        for artifact in run.artifacts:
            if artifact.download_status == "stored":
                continue
            if artifact.expired:
                artifact.download_status = "expired"
                continue
            started = time.perf_counter()
            try:
                data_bytes, sha = self.github.download_artifact(
                    repo.installation_id,
                    repo.org,
                    repo.name,
                    artifact.github_artifact_id,
                    self.settings.artifact_max_bytes,
                )
            except ArtifactGone:
                artifact.download_status = "expired"
                artifact.expired = True
                continue
            self.download_seconds = round((self.download_seconds or 0) + time.perf_counter() - started, 2)
            self.store_artifact(run, artifact, data_bytes, sha)
        run.artifact_status = ArtifactStatus.PRESENT
        self.session.commit()
        self.process_run(run)
        return IngestResult("done")

    def _no_artifacts(self, run: ScanRun) -> IngestResult:
        assert run.gh_completed_at is not None and run.workflow is not None
        contract = evaluate_contract(parse_rules(run.workflow.expected_artifacts), [], run.jobs)
        if run.conclusion in SKIPPED_CONCLUSIONS or (run.jobs is not None and contract.nothing_expected):
            self.mark_not_applicable(run, "no scan output expected: producing jobs skipped by the workflow")
            return IngestResult("done")
        if utcnow() - run.gh_completed_at < timedelta(minutes=self.settings.artifact_wait_minutes):
            run.ingest_status = IngestStatus.WAITING_ARTIFACTS
            self.session.commit()
            return IngestResult("retry", timedelta(minutes=5), "waiting for artifacts")
        self.mark_missing(run, "workflow run completed without uploading any artifact")
        return IngestResult("done")

    def mark_not_applicable(self, run: ScanRun, reason: str) -> None:
        run.artifact_status = ArtifactStatus.NOT_EXPECTED
        run.dq_status = DQStatus.NOT_APPLICABLE
        run.ingest_status = IngestStatus.SKIPPED
        run.dq_messages = [{"code": "results.not_expected", "level": "info", "message": reason, "file": None}]
        run.raw_record_count = None
        run.imported_observation_count = None
        run.last_ingested_at = utcnow()
        audit.record(
            self.session,
            SYSTEM,
            "scan_run.not_applicable",
            "scan_run",
            run.id,
            application_id=run.application_id,
            details={"github_run_id": run.github_run_id, "reason": reason},
        )
        telemetry.emit(
            "ingest.completed",
            scan_run_id=run.id,
            dq_status=DQStatus.NOT_APPLICABLE,
            raw=None,
            imported=None,
            download_s=None,
            end_to_end_s=None,
        )
        self.session.commit()

    def mark_missing(self, run: ScanRun, reason: str) -> None:
        run.artifact_status = ArtifactStatus.MISSING
        run.dq_status = DQStatus.MISSING_ARTIFACT
        run.ingest_status = IngestStatus.QUARANTINED
        run.dq_messages = [{"code": "artifact.missing", "level": "error", "message": reason, "file": None}]
        run.raw_record_count = None
        run.imported_observation_count = None
        assert run.repository is not None  # GitHub runs only
        app = run.repository.application
        audit.record(
            self.session,
            SYSTEM,
            "scan_run.missing_artifact",
            "scan_run",
            run.id,
            application_id=app.id,
            details={"github_run_id": run.github_run_id, "reason": reason},
        )
        self._notify_dq(run, app, NotificationEvent.MISSING_ARTIFACT, reason)
        telemetry.emit(
            "ingest.missing_artifact",
            scan_run_id=run.id,
            application_id=app.id,
            workflow=run.workflow.name if run.workflow else None,
            code="artifact.missing",
        )
        self.session.commit()

    def store_artifact(self, run: ScanRun, artifact: Artifact, data: bytes, sha: str | None = None) -> None:
        sha = sha or hashlib.sha256(data).hexdigest()
        assert run.repository is not None and run.github_run_id is not None  # GitHub runs only
        key = artifact_key(run.repository.github_repo_id, run.github_run_id, artifact.github_artifact_id, sha)
        artifact.blob_uri = self.blobstore.put(key, data)
        artifact.sha256 = sha
        artifact.download_status = "stored"
        artifact.download_error = None

    # ------------------------------------------------------------------ parse + DQ + apply

    def process_run(
        self, run: ScanRun, actor: Principal = SYSTEM, replay_reason: str | None = None
    ) -> DQResult:
        assert run.repository is not None and run.workflow is not None  # GitHub runs only
        app: Application = run.repository.application
        workflow = run.workflow
        artifacts = list(run.artifacts)
        contract = evaluate_contract(
            parse_rules(workflow.expected_artifacts), [a.name for a in artifacts], run.jobs
        )
        artifact_errors: list[dict[str, Any]] = list(contract.errors)
        if not artifacts and run.conclusion in SKIPPED_CONCLUSIONS:
            self.mark_not_applicable(run, f"run {run.conclusion}; no scan output expected")
            return DQResult(DQStatus.NOT_APPLICABLE, run.dq_messages)
        if not artifacts and not artifact_errors:
            if contract.nothing_expected and run.jobs is not None:
                self.mark_not_applicable(
                    run, "no scan output expected: producing jobs skipped by the workflow"
                )
                return DQResult(DQStatus.NOT_APPLICABLE, run.dq_messages)
            artifact_errors.append(
                {
                    "code": "artifact.missing",
                    "level": "error",
                    "message": "no artifacts recorded for this run",
                    "file": None,
                }
            )
        files: list[FileResult] = []
        for artifact in artifacts:
            if artifact.name in contract.copies:
                # Re-upload of another registered workflow's results: keep as evidence, never count twice.
                files.append(
                    FileResult(
                        artifact.id,
                        artifact.name,
                        "(artifact)",
                        artifact.sha256 or "",
                        "copy",
                        copy_of=contract.copies[artifact.name],
                    )
                )
                continue
            if artifact.download_status != "stored" or not artifact.blob_uri:
                artifact_errors.append(
                    {
                        "code": "artifact.unavailable",
                        "level": "error",
                        "file": artifact.name,
                        "message": f"artifact {artifact.name!r} not stored ({artifact.download_status})",
                    }
                )
                continue
            try:
                members = archive.extract(
                    self.blobstore.get(key_from_uri(artifact.blob_uri)),
                    archive.ArchiveLimits(
                        self.settings.archive_max_members,
                        self.settings.archive_max_uncompressed_bytes,
                        self.settings.archive_max_ratio,
                    ),
                )
            except archive.ArchiveError as exc:
                artifact_errors.append(
                    {
                        "code": "extract.failed",
                        "level": "error",
                        "file": artifact.name,
                        "message": f"{artifact.name}: {exc}",
                    }
                )
                continue
            files.extend(self._parse_members(artifact, members))

        prior = {
            (p.artifact_id, p.file_path, p.parser_version): (p.raw_count, p.parsed_count)
            for a in artifacts
            for p in a.parses
            if p.status == "parsed"
        }
        dq = evaluate(
            files=files,
            artifact_errors=artifact_errors,
            environment_name=run.environment.name if run.environment else None,
            prior_counts=prior,
            contract_warnings=contract.warnings,
            nothing_expected=contract.nothing_expected,
        )
        prepared: PreparedRun | None = None
        if dq.importable:
            prepared = Engine.prepare(run, app, files)
            dq = self._identity_gate(dq, prepared)
        parse_rows = self._record_parses(files)
        if dq.status == DQStatus.NOT_APPLICABLE:
            self.mark_not_applicable(run, dq.messages[0]["message"])
            run.dq_messages = dq.messages[:200]
            self.session.commit()
            return dq

        stats: ApplyStats | None = None
        if dq.importable and prepared is not None:
            stats = Engine(self.session, BusinessCalendar.load(self.session)).apply(
                run, app, prepared, parse_rows
            )
            expected = sum(f.outcome.parsed_count for f in files if f.outcome is not None)
            recount = self.session.scalar(
                select(func.count(Observation.id)).where(
                    Observation.scan_run_id == run.id, active_observation_filter()
                )
            )
            if recount != expected:
                # Post-write reconciliation failed: undo the whole import and quarantine.
                self.session.rollback()
                dq = DQResult(
                    DQStatus.FAILED,
                    [
                        {
                            "code": "count.recount",
                            "level": "error",
                            "file": None,
                            "message": f"post-write recount {recount} != parsed {expected}",
                        }
                    ],
                )
                parse_rows = self._record_parses(files)
                stats = None
            else:
                run.imported_observation_count = recount

        outcomes = [f.outcome for f in files if f.outcome is not None]
        # No parsed file means "unknown", never 0 raw records.
        run.raw_record_count = sum((o.raw_count or 0) for o in outcomes) if outcomes else None
        run.dq_status = dq.status
        run.dq_messages = dq.messages[:200]
        run.artifact_status = (
            ArtifactStatus.MISSING if dq.status == DQStatus.MISSING_ARTIFACT else ArtifactStatus.PRESENT
        )
        run.ingest_status = IngestStatus.IMPORTED if stats is not None else IngestStatus.QUARANTINED
        if stats is None:
            run.imported_observation_count = None
        run.last_ingested_at = utcnow()

        action = (
            "scan_run.replayed"
            if replay_reason
            else ("scan_run.imported" if stats else "scan_run.quarantined")
        )
        details: dict[str, Any] = {
            "github_run_id": run.github_run_id,
            "dq_status": dq.status,
            "raw": run.raw_record_count,
            "imported": run.imported_observation_count,
        }
        if replay_reason:
            details["reason"] = replay_reason
        if stats:
            details.update(
                created=stats.created,
                updated=stats.updated,
                done=stats.projection.to_done,
                reappeared=stats.projection.reappeared,
                corrected=stats.projection.corrected,
                snapshots=stats.snapshots,
                preliminary=stats.preliminary,
                skipped_existing=stats.skipped_existing,
                superseded=stats.superseded,
            )
        audit.record(self.session, actor, action, "scan_run", run.id, application_id=app.id, details=details)
        for f in files:
            if f.outcome is not None:
                telemetry.emit(
                    "parser.count_mismatch"
                    if f.outcome.raw_count != f.outcome.parsed_count
                    else "parser.result",
                    parser=f.outcome.parser_name,
                    version=f.outcome.parser_version,
                    file=f"{f.artifact_name}/{f.file_path}",
                    raw=f.outcome.raw_count,
                    parsed=f.outcome.parsed_count,
                    scan_run_id=run.id,
                )
        telemetry.emit(
            "ingest.completed",
            scan_run_id=run.id,
            dq_status=dq.status,
            raw=run.raw_record_count,
            imported=run.imported_observation_count,
            download_s=self.download_seconds,
            end_to_end_s=round((run.last_ingested_at - run.gh_completed_at).total_seconds(), 1)
            if run.gh_completed_at
            else None,
        )
        if not dq.importable:
            event = (
                NotificationEvent.MISSING_ARTIFACT
                if dq.status == DQStatus.MISSING_ARTIFACT
                else NotificationEvent.DATA_QUALITY_FAILED
            )
            self._notify_dq(run, app, event, dq.messages[0]["message"] if dq.messages else dq.status)
            telemetry.emit(
                telemetry.DQ_EVENTS.get(dq.status, "ingest.dq_failed"),
                scan_run_id=run.id,
                application_id=app.id,
                workflow=workflow.name,
                code=dq.messages[0]["code"] if dq.messages else dq.status,
            )
        self.session.commit()
        return dq

    @staticmethod
    def _identity_gate(dq: DQResult, prepared: PreparedRun) -> DQResult:
        """Spec 0009 §3: an ambiguous identity quarantines the whole run; fallback identities warn."""
        if prepared.review.ambiguous:
            return DQResult(DQStatus.FAILED, [*prepared.review.problems[:50], *dq.messages])
        if prepared.review.warnings:
            message = {
                "code": "identity.fallback_review",
                "level": "warning",
                "file": None,
                "message": f"{prepared.review.warnings} records identified by an approved fallback "
                "(snippet or title digest); imported and monitored",
            }
            status = DQStatus.PASSED_WITH_WARNINGS if dq.status == DQStatus.PASSED else dq.status
            return DQResult(status, [*dq.messages, message])
        return dq

    def _parse_members(self, artifact: Artifact, members: list[archive.Member]) -> list[FileResult]:
        decoded: dict[str, Any] = {}
        results: list[FileResult] = []
        for m in members:
            category = classify(m.path)
            result = FileResult(
                artifact.id, artifact.name, m.path, hashlib.sha256(m.data).hexdigest(), category
            )
            results.append(result)
            if category == "human":
                continue
            try:
                decoded[m.path] = json.loads(m.data.decode("utf-8-sig"))
            except (UnicodeDecodeError, ValueError, RecursionError) as exc:
                result.decode_error = f"not valid JSON ({exc.__class__.__name__})"
        for result in results:
            if result.category != "data" or result.decode_error:
                continue
            doc = decoded[result.file_path]
            parser = select_parser(result.file_path, doc)
            if parser is None:
                continue
            ctx = ParseContext(
                result.file_path, self.settings.secret_fingerprint_key.get_secret_value().encode(), decoded
            )
            try:
                result.outcome = parser.parse(doc, ctx)
            except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
                result.decode_error = f"parser {parser.name} crashed: {exc.__class__.__name__}"
        return results

    def _record_parses(self, files: list[FileResult]) -> dict[tuple[int, str], ArtifactParse]:
        rows: dict[tuple[int, str], ArtifactParse] = {}
        for f in files:
            out = f.outcome
            parser_name = out.parser_name if out else ("none" if f.category == "data" else f.category)
            parser_version = out.parser_version if out else "-"
            row = self.session.scalars(
                select(ArtifactParse).where(
                    ArtifactParse.artifact_id == f.artifact_key,
                    ArtifactParse.file_path == f.file_path,
                    ArtifactParse.parser_version == parser_version,
                )
            ).first()
            if row is None:
                row = ArtifactParse(
                    artifact_id=f.artifact_key,
                    file_path=f.file_path,
                    parser_version=parser_version,
                    parser_name=parser_name,
                    status="pending",
                )
                self.session.add(row)
            row.parser_name = parser_name
            row.file_sha256 = f.sha256
            row.parsed_at = utcnow()
            if out is not None:
                row.schema_id, row.tool_name, row.tool_version = (
                    out.schema_id,
                    out.tool_name,
                    out.tool_version,
                )
                row.raw_count, row.parsed_count = out.raw_count, out.parsed_count
                row.status = out.status
                row.messages = out.messages[:100]
            elif f.category == "data":
                row.status = "failed" if f.decode_error else "unsupported_schema"
                row.messages = [
                    {
                        "code": "file",
                        "level": "error",
                        "message": f.decode_error or "no parser recognises this file",
                    }
                ]
            else:
                row.status = "ignored"
                if f.category == "copy":
                    message = (
                        f"copy of {f.copy_of} results - stored as evidence, not parsed (no double counting)"
                    )
                elif f.category == "auxiliary":
                    message = "derived/companion file - consumed for cross-checks, not parsed as findings"
                else:
                    message = "human-readable report - stored as evidence, not a data source"
                row.messages = [{"code": "file.ignored", "level": "info", "message": message}]
            rows[(f.artifact_key, f.file_path)] = row
        self.session.flush()
        for artifact_id in {
            f.artifact_key for f in files
        }:  # parse rows were added by id: refresh collections
            artifact = self.session.get(Artifact, artifact_id)
            if artifact is not None:
                self.session.expire(artifact, ["parses"])
        return rows

    def _notify_dq(self, run: ScanRun, app: Application, event: NotificationEvent, reason: str) -> None:
        workflow = run.workflow.name if run.workflow else "-"
        notify.emit(
            self.session,
            event,
            application=app,
            run=run,
            recipients=notify.platform_recipients(app),
            subject=f"[SSCC] {event.value.replace('_', ' ').title()}: {app.name} / {workflow} "
            f"#{run.run_number or run.github_run_id}",
            body=f"{reason}\n\nRun: {run.html_url or run.github_run_id}\nThe run is quarantined and is NOT "
            "counted as zero findings. See the Scan Runs page for details.",
            window=f"{run.run_attempt}:{run.dq_status}",
        )


def import_local_run(
    pipeline: Pipeline,
    repo: Repository,
    workflow: Workflow,
    run_data: dict[str, Any],
    artifacts: dict[str, bytes],
) -> ScanRun:
    """Offline import (golden samples, UAT dry runs, demo seed) through the same DQ path."""
    if not repo.application.is_live:
        raise ValueError(f"application {repo.application_id} is retired or removed; nothing is imported")
    run = upsert_run(pipeline.session, repo, workflow, run_data)
    for idx, (name, blob) in enumerate(sorted(artifacts.items()), start=1):
        sha = hashlib.sha256(blob).hexdigest()
        artifact = upsert_artifact(
            pipeline.session,
            run,
            {
                "id": int(sha[:12], 16) + idx,
                "name": name,
                "size_in_bytes": len(blob),
                "created_at": run_data.get("updated_at"),
                "expires_at": None,
                "expired": False,
            },
        )
        if artifact.download_status != "stored":
            pipeline.store_artifact(run, artifact, blob, sha)
    pipeline.session.flush()
    # Same contract-driven path as live ingestion: gated runs without artifacts become Not Applicable.
    pipeline.process_run(run)
    return run


def artifact_file_name(path: str) -> str:
    return posixpath.basename(path)
