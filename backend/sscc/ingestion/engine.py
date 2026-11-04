"""Applies data-quality-approved observations to Findings (plan 7, 9.2).

Automatic actions only: create New findings, update first/last seen and observations, Reopen closed
findings that re-appear, compute SLA deadlines, and record scanner-retest evidence. The engine never
closes, accepts, or marks anything False Positive.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import and_, exists, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from sscc.audit import service as audit
from sscc.domain import (
    SEVERITY_RANK,
    EvidenceType,
    FindingStatus,
    FindingType,
    NotificationEvent,
    Severity,
)
from sscc.findings.lifecycle import change_status
from sscc.findings.sla import BusinessCalendar, apply_deadlines
from sscc.identity.principal import SYSTEM
from sscc.ingestion.fingerprint import FINGERPRINT_VERSION, FingerprintScope, compute
from sscc.ingestion.parsers.base import CanonicalObservation
from sscc.ingestion.quality import FileResult
from sscc.models import (
    Application,
    ArtifactParse,
    Evidence,
    Finding,
    Observation,
    ObservationCorrection,
    ScanRun,
    StatusHistory,
)
from sscc.notifications import service as notify
from sscc.timeutil import utcnow


@dataclass
class ApplyStats:
    observations: int = 0
    skipped_existing: int = 0
    preliminary: int = 0
    created: int = 0
    updated: int = 0
    reopened: int = 0
    superseded: int = 0
    retest_passed: int = 0
    retest_failed: int = 0
    touched_findings: set[int] = field(default_factory=set)


def display_location(obs: CanonicalObservation) -> str | None:
    if obs.finding_type == FindingType.DEPENDENCY:
        version = f"@{obs.package_version}" if obs.package_version else ""
        manifest = f" ({obs.manifest_path})" if obs.manifest_path else ""
        return f"{obs.package_name}{version}{manifest}"[:1000]
    if obs.finding_type == FindingType.DAST:
        param = f" [{obs.parameter}]" if obs.parameter else ""
        return f"{obs.http_method or ''} {obs.endpoint}{param}".strip()[:1000]
    if obs.file_path:
        return (f"{obs.file_path}:{obs.start_line}" if obs.start_line else obs.file_path)[:1000]
    return obs.component


def active_observation_filter() -> ColumnElement[bool]:
    return ~exists().where(
        and_(
            ObservationCorrection.observation_id == Observation.id,
            ObservationCorrection.kind.in_(("superseded", "invalidated")),
        )
    )


class Engine:
    def __init__(self, session: Session, calendar: BusinessCalendar):
        self.session = session
        self.calendar = calendar

    # ------------------------------------------------------------------ public

    def apply(
        self,
        run: ScanRun,
        app: Application,
        files: list[FileResult],
        parse_rows: dict[tuple[int, str], ArtifactParse],
    ) -> ApplyStats:
        stats = ApplyStats()
        scope = FingerprintScope(
            application_id=app.id,
            github_repo_id=run.repository.github_repo_id,
            environment=run.environment.name if run.environment else None,
        )
        observed_at = run.gh_completed_at or run.gh_updated_at or utcnow()
        preliminary = not run.is_default_branch
        scanners: set[str] = set()

        superseded_scopes: set[tuple[int, str, str]] = set()
        for f in files:
            if f.outcome is None:
                continue
            scanners |= f.outcome.scanners_covered
            scope_key = (f.artifact_key, f.outcome.parser_name, f.outcome.parser_version)
            if scope_key not in superseded_scopes:  # one artifact may hold several files of one parser
                superseded_scopes.add(scope_key)
                stats.superseded += self._supersede_older_versions(*scope_key)
            parse_row = parse_rows[(f.artifact_key, f.file_path)]
            for obs in f.outcome.observations:
                self._apply_one(
                    run, app, scope, obs, f.artifact_key, parse_row, observed_at, preliminary, stats
                )

        if not preliminary:
            self._scanner_retest(run, app, scanners, stats)
        return stats

    # ------------------------------------------------------------------ internals

    def _supersede_older_versions(self, artifact_id: int, parser_name: str, parser_version: str) -> int:
        stale = self.session.scalars(
            select(Observation).where(
                Observation.artifact_id == artifact_id,
                Observation.parser_name == parser_name,
                Observation.parser_version != parser_version,
                active_observation_filter(),
            )
        ).all()
        for old in stale:
            self.session.add(
                ObservationCorrection(
                    observation_id=old.id,
                    kind="superseded",
                    from_finding_id=old.finding_id,
                    reason=f"Superseded by {parser_name} {parser_version} replay",
                    actor=SYSTEM.label(),
                )
            )
            if old.finding_id:
                finding = self.session.get(Finding, old.finding_id)
                if finding is not None:
                    finding.observation_count = max(0, finding.observation_count - 1)
        self.session.flush()
        return len(stale)

    def _apply_one(
        self,
        run: ScanRun,
        app: Application,
        scope: FingerprintScope,
        obs: CanonicalObservation,
        artifact_id: int,
        parse_row: ArtifactParse,
        observed_at: datetime,
        preliminary: bool,
        stats: ApplyStats,
    ) -> None:
        already = self.session.scalar(
            select(Observation.id).where(
                Observation.artifact_id == artifact_id,
                Observation.parser_version == parse_row.parser_version,
                Observation.source_record_key == obs.source_record_key,
            )
        )
        if already is not None:
            stats.skipped_existing += 1
            return

        fingerprint = compute(obs, scope)
        finding: Finding | None = None
        if preliminary:
            stats.preliminary += 1
        else:
            finding = self._upsert_finding(run, app, obs, fingerprint, observed_at, stats)

        self.session.add(
            Observation(
                finding_id=finding.id if finding else None,
                scan_run_id=run.id,
                artifact_id=artifact_id,
                artifact_parse_id=parse_row.id,
                source_record_key=obs.source_record_key,
                parser_name=parse_row.parser_name,
                parser_version=parse_row.parser_version,
                fingerprint=fingerprint,
                fingerprint_version=FINGERPRINT_VERSION,
                finding_type=obs.finding_type,
                scanner=obs.scanner,
                tool_version=obs.tool_version,
                rule_id=obs.rule_id,
                cwe=obs.cwe,
                raw_severity=obs.raw_severity,
                severity_source=obs.severity_source,
                normalized_severity=obs.normalized_severity or Severity.INFO,
                title=obs.title,
                message=obs.message,
                file_path=obs.file_path,
                start_line=obs.start_line,
                end_line=obs.end_line,
                symbol=obs.symbol,
                package_name=obs.package_name,
                package_version=obs.package_version,
                fixed_version=obs.fixed_version,
                ecosystem=obs.ecosystem,
                manifest_path=obs.manifest_path,
                endpoint=obs.endpoint,
                http_method=obs.http_method,
                parameter=obs.parameter,
                evidence=obs.evidence,
                raw_snapshot=obs.raw_snapshot,
                observed_at=observed_at,
                is_preliminary=preliminary,
                environment_id=run.environment_id if obs.finding_type == FindingType.DAST else None,
            )
        )
        self.session.flush()
        stats.observations += 1

    def _find_by_fingerprint(self, fingerprint: str) -> Finding | None:
        finding = self.session.scalars(
            select(Finding).where(
                Finding.fingerprint_version == FINGERPRINT_VERSION, Finding.fingerprint == fingerprint
            )
        ).first()
        seen: set[int] = set()
        # Merged findings forward new observations to their primary.
        while finding is not None and finding.status == FindingStatus.DUPLICATE and finding.duplicate_of_id:
            if finding.id in seen:
                break
            seen.add(finding.id)
            finding = self.session.get(Finding, finding.duplicate_of_id)
        return finding

    def _upsert_finding(
        self,
        run: ScanRun,
        app: Application,
        obs: CanonicalObservation,
        fingerprint: str,
        observed_at: datetime,
        stats: ApplyStats,
    ) -> Finding:
        severity = obs.normalized_severity or Severity.INFO
        finding = self._find_by_fingerprint(fingerprint)
        if finding is None:
            finding = Finding(
                application_id=app.id,
                repository_id=run.repository_id,
                environment_id=run.environment_id if obs.finding_type == FindingType.DAST else None,
                finding_type=obs.finding_type,
                scanner=obs.scanner,
                rule_id=obs.rule_id,
                cwe=obs.cwe,
                category=obs.category,
                title=obs.title,
                description=obs.description or obs.message,
                recommendation=obs.recommendation,
                location=display_location(obs),
                component=obs.component,
                fingerprint=fingerprint,
                fingerprint_version=FINGERPRINT_VERSION,
                scanner_severity=severity,
                status=FindingStatus.NEW,
                first_seen_at=observed_at,
                last_seen_at=observed_at,
                last_observed_run_id=run.id,
                observation_count=1,
                latest_commit_sha=run.head_sha,
            )
            self.session.add(finding)
            self.session.flush()
            apply_deadlines(finding, self.calendar, previous_priority=None)
            self.session.add(
                StatusHistory(
                    finding_id=finding.id,
                    from_status=None,
                    to_status=FindingStatus.NEW,
                    actor=SYSTEM.label(),
                    reason=f"First observed in run {run.github_run_id}",
                )
            )
            audit.record(
                self.session,
                SYSTEM,
                "finding.created",
                "finding",
                finding.id,
                application_id=app.id,
                details={"run": run.github_run_id, "fingerprint": fingerprint, "severity": severity},
            )
            linked = self._link_preliminary(fingerprint, finding)
            if linked:
                finding.observation_count += linked
            if severity in (Severity.CRITICAL, Severity.HIGH):
                notify.notify_finding(
                    self.session,
                    NotificationEvent.NEW_CRITICAL_HIGH,
                    finding,
                    app,
                    headline=f"New {severity} finding",
                    window="created",
                    include_security=True,
                )
            stats.created += 1
            stats.touched_findings.add(finding.id)
            return finding

        stats.touched_findings.add(finding.id)
        stats.updated += 1
        finding.observation_count += 1
        if observed_at < finding.first_seen_at:
            finding.first_seen_at = observed_at  # historical backfill
        if observed_at >= finding.last_seen_at:
            finding.last_seen_at = observed_at
            finding.last_observed_run_id = run.id
            finding.latest_commit_sha = run.head_sha
            if severity != finding.scanner_severity:
                self._severity_changed(finding, app, severity)

        if finding.status == FindingStatus.CLOSED and finding.closed_at and observed_at > finding.closed_at:
            self._reopen(finding, app, run, observed_at)
            stats.reopened += 1
        elif (
            finding.status == FindingStatus.READY_FOR_RETEST
            and finding.ready_for_retest_at
            and observed_at > finding.ready_for_retest_at
        ):
            if self._add_retest_evidence(
                finding,
                run,
                "failed",
                f"Still observed by {obs.scanner} in run #{run.run_number or run.github_run_id}",
            ):
                stats.retest_failed += 1
        return finding

    def _severity_changed(self, finding: Finding, app: Application, severity: str) -> None:
        old = finding.scanner_severity
        finding.scanner_severity = severity
        if finding.business_priority is not None:
            return  # business priority governs SLA once triaged
        apply_deadlines(finding, self.calendar, previous_priority=old)
        if SEVERITY_RANK[severity] > SEVERITY_RANK[old] and finding.status in (
            FindingStatus.NEW,
            FindingStatus.TRIAGE,
            FindingStatus.ASSIGNED,
            FindingStatus.IN_REMEDIATION,
            FindingStatus.READY_FOR_RETEST,
            FindingStatus.REOPENED,
        ):
            notify.notify_finding(
                self.session,
                NotificationEvent.PRIORITY_RAISED,
                finding,
                app,
                headline=f"Scanner severity raised {old} -> {severity}",
                window=severity,
                include_security=True,
            )

    def _reopen(self, finding: Finding, app: Application, run: ScanRun, observed_at: datetime) -> None:
        finding.reopen_count += 1
        change_status(
            self.session,
            finding,
            FindingStatus.REOPENED,
            SYSTEM,
            f"Re-observed in run {run.github_run_id} after closure",
        )
        finding.closed_at = None
        finding.closed_by = None
        finding.close_reason = None
        finding.ready_for_retest_at = None
        finding.ready_for_retest_by = None
        apply_deadlines(finding, self.calendar, previous_priority=None, clock_start=observed_at)
        notify.notify_finding(
            self.session,
            NotificationEvent.FINDING_REOPENED,
            finding,
            app,
            headline="Closed finding re-appeared",
            window=str(finding.reopen_count),
            include_security=True,
        )

    def _link_preliminary(self, fingerprint: str, finding: Finding) -> int:
        pending = self.session.scalars(
            select(Observation).where(
                Observation.fingerprint_version == FINGERPRINT_VERSION,
                Observation.fingerprint == fingerprint,
                Observation.finding_id.is_(None),
            )
        ).all()
        for obs in pending:
            obs.finding_id = finding.id  # association only; observed facts are untouched
        return len(pending)

    def _add_retest_evidence(self, finding: Finding, run: ScanRun, result: str, description: str) -> bool:
        duplicate = self.session.scalar(
            select(func.count(Evidence.id)).where(
                Evidence.finding_id == finding.id,
                Evidence.type == EvidenceType.SCANNER_RETEST,
                Evidence.uri == run.html_url,
            )
        )
        if duplicate:
            return False
        self.session.add(
            Evidence(
                finding_id=finding.id,
                type=EvidenceType.SCANNER_RETEST,
                uri=run.html_url,
                description=description,
                result=result,
                submitted_by=SYSTEM.label(),
                submitted_by_oid=SYSTEM.oid,
            )
        )
        audit.record(
            self.session,
            SYSTEM,
            "finding.retest_recorded",
            "finding",
            finding.id,
            application_id=finding.application_id,
            details={"result": result, "run": run.github_run_id},
        )
        return True

    def _scanner_retest(self, run: ScanRun, app: Application, scanners: set[str], stats: ApplyStats) -> None:
        completed = run.gh_completed_at or utcnow()
        waiting = self.session.scalars(
            select(Finding).where(
                Finding.application_id == app.id,
                Finding.repository_id == run.repository_id,
                Finding.status == FindingStatus.READY_FOR_RETEST,
                Finding.scanner.in_(scanners or {"-"}),
            )
        ).all()
        for finding in waiting:
            if finding.id in stats.touched_findings or not finding.ready_for_retest_at:
                continue
            if completed <= finding.ready_for_retest_at:
                continue
            if finding.finding_type == FindingType.DAST and finding.environment_id != run.environment_id:
                continue
            if self._add_retest_evidence(
                finding,
                run,
                "passed",
                f"Not observed by {finding.scanner} in run #{run.run_number or run.github_run_id} "
                f"({(run.head_sha or '')[:8]}) on {run.head_branch}",
            ):
                stats.retest_passed += 1
