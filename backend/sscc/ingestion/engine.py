"""Applies data-quality-approved observations to Findings and Scan Series (Spec 0009).

Automatic actions only: identify each record (Rule + Finding + Location), write immutable Observations, create
Findings on first presence, keep last-seen / severity current, then hand one presence snapshot per Scan
Series to the projection engine, which alone decides To do / Done.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.domain import SEVERITY_RANK, FindingType, NotificationEvent, Severity, StatusEventKind
from sscc.findings.projection import (
    ProjectionStats,
    Projector,
    active_observation_filter,
    present_finding_ids,
)
from sscc.findings.sla import BusinessCalendar, apply_severity_change
from sscc.identity.principal import SYSTEM
from sscc.ingestion.fingerprint import Identity, RunIdentityReview, asset_scope_key, identify, review_run
from sscc.ingestion.parsers.base import CanonicalObservation
from sscc.ingestion.quality import FileResult
from sscc.models import (
    Application,
    ArtifactParse,
    Finding,
    Observation,
    ObservationCorrection,
    ScanRun,
    ScanSeries,
)
from sscc.notifications import service as notify
from sscc.timeutil import utcnow

_CVE_RULE = ("CVE-",)


@dataclass
class ApplyStats:
    observations: int = 0
    skipped_existing: int = 0
    preliminary: int = 0
    created: int = 0
    updated: int = 0
    superseded: int = 0
    snapshots: int = 0
    projection: ProjectionStats = field(default_factory=ProjectionStats)
    touched_findings: set[int] = field(default_factory=set)
    created_ids: set[int] = field(default_factory=set)


@dataclass
class PreparedRecord:
    obs: CanonicalObservation
    identity: Identity
    file: FileResult
    # Manual uploads (Spec 0016): the Asset Scope comes from each record's location, not from the Run.
    manual: bool = False
    repository_id: int | None = None
    environment_id: int | None = None
    manual_upload_id: int | None = None
    evidence_page: int | None = None


@dataclass
class PreparedRun:
    records: list[PreparedRecord]
    review: RunIdentityReview
    # (scope key, scanner) of every Series the run produced a complete snapshot for
    series: set[tuple[str, str, str]]  # (asset_scope_key, scanner, finding_type_hint)


def display_location(obs: CanonicalObservation) -> str | None:
    if obs.finding_type == FindingType.DEPENDENCY:
        version = f"@{obs.package_version}" if obs.package_version else ""
        manifest = f" ({obs.manifest_path})" if obs.manifest_path else ""
        return f"{obs.package_name}{version}{manifest}"[:1000]
    # Endpoint before path, as in the manual identity (Spec 0016): the shown location is the matched one.
    if obs.endpoint:  # DAST, and manual pentest items reported against a URL
        param = f" [{obs.parameter}]" if obs.parameter else ""
        return f"{obs.http_method or 'GET'} {obs.endpoint}{param}".strip()[:1000]
    if obs.file_path:
        return (f"{obs.file_path}:{obs.start_line}" if obs.start_line else obs.file_path)[:1000]
    return obs.component


def cve_of(obs: CanonicalObservation) -> str | None:
    rule = (obs.rule_id or "").upper()
    return rule if rule.startswith(_CVE_RULE) else None


class Engine:
    def __init__(self, session: Session, calendar: BusinessCalendar):
        self.session = session
        self.calendar = calendar
        self.projector = Projector(session, calendar)

    # ------------------------------------------------------------------ identity review (before any write)

    @staticmethod
    def prepare(run: ScanRun, app: Application, files: list[FileResult]) -> PreparedRun:
        records: list[PreparedRecord] = []
        series: set[tuple[str, str, str]] = set()
        assert run.repository is not None  # GitHub runs only
        repo_id = run.repository.github_repo_id
        for f in files:
            if f.outcome is None:
                continue
            dast = "zap" in f.outcome.parser_name or "zap" in f.outcome.scanners_covered
            for scanner in f.outcome.scanners_covered:
                scope = asset_scope_key(
                    FindingType.DAST if dast and scanner == "zap" else FindingType.SAST,
                    github_repo_id=repo_id,
                    application_id=app.id,
                    environment_id=run.environment_id,
                )
                series.add((scope, scanner, FindingType.DAST if dast and scanner == "zap" else "repo"))
            for obs in f.outcome.observations:
                scope = asset_scope_key(
                    obs.finding_type,
                    github_repo_id=repo_id,
                    application_id=app.id,
                    environment_id=run.environment_id,
                )
                records.append(PreparedRecord(obs, identify(obs, scope), f))
                series.add((scope, obs.scanner, obs.finding_type))
        review = review_run([(r.obs, r.identity) for r in records])
        # one Series per (scope, scanner): drop the type hint duplicates
        unique: dict[tuple[str, str], tuple[str, str, str]] = {}
        for item in series:
            unique.setdefault((item[0], item[1]), item)
        return PreparedRun(records, review, set(unique.values()))

    # ------------------------------------------------------------------ apply

    def apply(
        self,
        run: ScanRun,
        app: Application,
        prepared: PreparedRun,
        parse_rows: dict[tuple[int, str], ArtifactParse],
    ) -> ApplyStats:
        stats = ApplyStats()
        observed_at = run.gh_completed_at or run.gh_updated_at or utcnow()
        preliminary = not run.is_default_branch

        superseded_scopes: set[tuple[int, str, str]] = set()
        series_rows: dict[tuple[str, str], ScanSeries] = {}
        if not preliminary:
            for scope, scanner, _hint in sorted(prepared.series):
                series_rows[(scope, scanner)] = self._series(run, app, scope, scanner)

        for rec in prepared.records:
            outcome = rec.file.outcome
            assert outcome is not None
            scope_key = (rec.file.artifact_key, outcome.parser_name, outcome.parser_version)
            if scope_key not in superseded_scopes:
                superseded_scopes.add(scope_key)
                stats.superseded += self._supersede_older_versions(*scope_key)
            parse_row = parse_rows[(rec.file.artifact_key, rec.file.file_path)]
            series = series_rows.get((rec.identity.asset_scope_key, rec.obs.scanner))
            self._apply_one(run, app, rec, parse_row, series, observed_at, preliminary, stats)

        if not preliminary:
            for (_scope, _scanner), series in sorted(series_rows.items()):
                present = present_finding_ids(self.session, series.id, run.id)
                lineage = sorted({a.sha256 for a in run.artifacts if a.sha256})
                result = self.projector.apply_snapshot(
                    series, run, observed_at, present, lineage, frozenset(stats.created_ids)
                )
                stats.snapshots += 1
                self._merge(stats.projection, result)
            self._notify_transitions(app, stats.projection)
        return stats

    def apply_manual(
        self,
        run: ScanRun,
        app: Application,
        series: ScanSeries,
        records: list[PreparedRecord],
        parse_row: ArtifactParse,
        observed_at: datetime,
        snapshot_at: datetime,
    ) -> ApplyStats:
        """A confirmed manual upload: every record observed now (SLA from confirmation), then one complete
        snapshot of its manual series ordered at ``snapshot_at`` (test completion order, Spec 0016)."""
        stats = ApplyStats()
        for rec in records:
            self._apply_one(run, app, rec, parse_row, series, observed_at, False, stats)
        present = present_finding_ids(self.session, series.id, run.id)
        result = self.projector.apply_snapshot(
            series,
            run,
            snapshot_at,
            present,
            sorted({f.sha256 for f in [r.file for r in records] if f.sha256}),
            frozenset(stats.created_ids),
        )
        stats.snapshots += 1
        self._merge(stats.projection, result)
        self._notify_transitions(app, stats.projection)
        return stats

    @staticmethod
    def _merge(total: ProjectionStats, part: ProjectionStats) -> None:
        total.created_bindings += part.created_bindings
        total.to_done += part.to_done
        total.reappeared += part.reappeared
        total.corrected += part.corrected
        total.late = total.late or part.late
        total.transitions.extend(part.transitions)

    def _series(self, run: ScanRun, app: Application, scope: str, scanner: str) -> ScanSeries:
        key = f"{scope}|wf:{run.workflow_id}|scanner:{scanner}"
        series = self.session.scalars(select(ScanSeries).where(ScanSeries.series_key == key)).first()
        if series is None:
            series = ScanSeries(
                series_key=key,
                application_id=app.id,
                asset_scope_key=scope,
                workflow_id=run.workflow_id,
                scanner=scanner,
                environment_id=run.environment_id if scope.startswith("app:") else None,
            )
            self.session.add(series)
            self.session.flush()
        return series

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
        rec: PreparedRecord,
        parse_row: ArtifactParse,
        series: ScanSeries | None,
        observed_at: datetime,
        preliminary: bool,
        stats: ApplyStats,
    ) -> None:
        obs, ident = rec.obs, rec.identity
        already = self.session.scalar(
            select(Observation.id).where(
                Observation.artifact_id == rec.file.artifact_key,
                Observation.parser_version == parse_row.parser_version,
                Observation.source_record_key == obs.source_record_key,
            )
        )
        if already is not None:
            stats.skipped_existing += 1
            return

        finding: Finding | None = None
        if preliminary:
            stats.preliminary += 1
        else:
            finding = self._upsert_finding(run, app, rec, observed_at, stats)

        self.session.add(
            Observation(
                finding_id=finding.id if finding else None,
                scan_run_id=run.id,
                series_id=series.id if series else None,
                artifact_id=rec.file.artifact_key,
                artifact_parse_id=parse_row.id,
                source_record_key=obs.source_record_key,
                parser_name=parse_row.parser_name,
                parser_version=parse_row.parser_version,
                asset_scope_key=ident.asset_scope_key,
                fingerprint=ident.fingerprint,
                canonical_rule=ident.rule[:500],
                canonical_finding=ident.finding[:500],
                canonical_location=ident.location[:1200],
                identity_quality=ident.quality,
                normalization_trace=ident.trace,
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
                manual_upload_id=rec.manual_upload_id,
                evidence_page=rec.evidence_page,
                observed_at=observed_at,
                is_preliminary=preliminary,
                environment_id=rec.environment_id
                if rec.manual
                else (run.environment_id if obs.finding_type == FindingType.DAST else None),
            )
        )
        self.session.flush()
        stats.observations += 1

    def _upsert_finding(
        self, run: ScanRun, app: Application, rec: PreparedRecord, observed_at: datetime, stats: ApplyStats
    ) -> Finding:
        obs, ident = rec.obs, rec.identity
        severity = obs.normalized_severity or Severity.INFO
        finding = self.session.scalars(
            select(Finding).where(
                Finding.asset_scope_key == ident.asset_scope_key, Finding.fingerprint == ident.fingerprint
            )
        ).first()
        if finding is None:
            finding = Finding(
                application_id=app.id,
                repository_id=rec.repository_id if rec.manual else run.repository_id,
                environment_id=rec.environment_id
                if rec.manual
                else (run.environment_id if obs.finding_type == FindingType.DAST else None),
                asset_scope_key=ident.asset_scope_key,
                fingerprint=ident.fingerprint,
                canonical_rule=ident.rule[:500],
                canonical_finding=ident.finding[:500],
                canonical_location=ident.location[:1200],
                identity_quality=ident.quality,
                finding_type=obs.finding_type,
                scanner=obs.scanner,
                rule_id=obs.rule_id,
                cwe=obs.cwe,
                cve=cve_of(obs),
                category=obs.category,
                title=obs.title,
                description=obs.description or obs.message,
                recommendation=obs.recommendation,
                location=display_location(obs),
                file_path=obs.file_path or obs.manifest_path,
                component=obs.component,
                package_name=obs.package_name,
                package_version=obs.package_version,
                fixed_version=obs.fixed_version,
                ecosystem=obs.ecosystem,
                endpoint=obs.endpoint,
                pipeline=run.workflow.pipeline if run.workflow else "manual",
                severity=severity,
                state="to_do",
                cycle_no=1,
                response_started_at=observed_at,
                first_seen_at=observed_at,
                last_seen_at=observed_at,
                last_observed_run_id=run.id,
                observation_count=1,
            )
            self.session.add(finding)
            self.session.flush()
            self.projector.open_first_cycle(finding, observed_at, run.id)
            audit.record(
                self.session,
                SYSTEM,
                "finding.created",
                "finding",
                finding.id,
                application_id=app.id,
                details={
                    "run": run.github_run_id if not run.is_manual else run.manual_key,
                    "fingerprint": ident.fingerprint,
                    "severity": severity,
                },
            )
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
            stats.created_ids.add(finding.id)
            stats.touched_findings.add(finding.id)
            return finding

        stats.touched_findings.add(finding.id)
        stats.updated += 1
        finding.observation_count += 1
        finding.withdrawn_at = None  # observed again: no longer only from a voided upload
        if observed_at < finding.first_seen_at:
            finding.first_seen_at = observed_at  # historical backfill
        if observed_at >= finding.last_seen_at:
            finding.last_seen_at = observed_at
            finding.last_observed_run_id = run.id
            finding.package_version = obs.package_version or finding.package_version
            finding.fixed_version = obs.fixed_version or finding.fixed_version
            finding.location = display_location(obs) or finding.location
            if severity != finding.severity and severity in SEVERITY_RANK:
                apply_severity_change(finding, app, self.calendar, severity)
        return finding

    def _notify_transitions(self, app: Application, projection: ProjectionStats) -> None:
        by_kind: dict[str, list[int]] = defaultdict(list)
        for finding_id, kind in projection.transitions:
            by_kind[kind].append(finding_id)
        for finding_id in by_kind.get(StatusEventKind.REAPPEARED, []):
            finding = self.session.get(Finding, finding_id)
            if finding is None:
                continue
            notify.notify_finding(
                self.session,
                NotificationEvent.FINDING_REAPPEARED,
                finding,
                app,
                headline="Done finding re-appeared",
                window=str(finding.cycle_no),
                include_security=finding.severity in (Severity.CRITICAL, Severity.HIGH),
            )
