"""Manual upload service (Spec 0016): draft → confirm (or discard) → optionally void.

* Every upload gets a manual Scan Run at once (``M-000123``, ``ingest_status = draft``) so the draft can be
  resumed from Run Detail; drafts never reach any list, statistic or reminder.
* Confirming writes Observations and one complete snapshot of the manual series
  ``manual|{application}|{test_type}`` through the same engine as GitHub runs. Records are observed at
  confirmation (first seen, SLA and response time start then); the snapshot is ordered by test completion date
  + upload number, so an older report confirmed late does not override a newer result (it becomes a projection
  correction).
* 「确认后将转为已完成的问题」 = To do Findings present in this series, absent from the included rows, whose
  other active bindings are all already absent. It is recomputed on confirm; a different list is
  ``closing_changed``.
* Voiding invalidates the upload's Observations and snapshot and re-projects every Finding of the series:
  Findings only it reported are withdrawn (「来源已作废」), Findings it closed return to To do.
"""

from __future__ import annotations

import hashlib
import posixpath
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from sscc.analytics.runs import MANUAL_CONFIRMED, MANUAL_DISCARDED, MANUAL_DRAFT, MANUAL_VOIDED
from sscc.audit import service as audit
from sscc.config import Settings
from sscc.domain import DQStatus
from sscc.findings.projection import ProjectionStats, Projector
from sscc.findings.sla import BusinessCalendar
from sscc.identity.principal import Principal
from sscc.ingestion.blobstore import BlobStore
from sscc.ingestion.engine import Engine, PreparedRecord
from sscc.ingestion.quality import FileResult
from sscc.manual.identity import Assets, identity_of, load_assets
from sscc.manual.parsing import ParsedUpload
from sscc.models import (
    Application,
    Artifact,
    ArtifactParse,
    Finding,
    FindingScanBinding,
    ManualDraftItem,
    ManualUpload,
    ManualUploadFile,
    ManualUploadVoid,
    Observation,
    ObservationCorrection,
    ScanRun,
    ScanSeries,
    ScanSnapshot,
)
from sscc.timeutil import utcnow

ITEM_FIELDS = (
    "title",
    "severity",
    "cve",
    "cwe",
    "vendor_issue_id",
    "endpoint",
    "http_method",
    "parameter",
    "file_path",
    "symbol",
    "line",
    "description",
    "recommendation",
    "evidence_page",
)


class ManualError(Exception):
    def __init__(self, code: str, status: int = 422, **extra: Any) -> None:
        super().__init__(code)
        self.code = code
        self.status = status
        self.extra = extra


@dataclass(frozen=True)
class UploadMeta:
    application_id: str
    method: str
    test_type: str
    test_completed_on: date
    tool_vendor: str | None
    version_ref: str | None
    notes: str | None


def series_key(application_id: str, test_type: str) -> str:
    return f"manual|{application_id}|{test_type}"


def get_series(session: Session, application_id: str, test_type: str) -> ScanSeries | None:
    return session.scalars(
        select(ScanSeries).where(ScanSeries.series_key == series_key(application_id, test_type))
    ).first()


def ensure_series(session: Session, application_id: str, test_type: str) -> ScanSeries:
    series = get_series(session, application_id, test_type)
    if series is None:
        series = ScanSeries(
            series_key=series_key(application_id, test_type),
            application_id=application_id,
            asset_scope_key="manual",
            workflow_id=None,
            source="manual",
            test_type=test_type,
            scanner=test_type,
        )
        session.add(series)
        session.flush()
    return series


def upload_of_run(session: Session, run: ScanRun) -> ManualUpload | None:
    return session.scalars(select(ManualUpload).where(ManualUpload.scan_run_id == run.id)).first()


# --------------------------------------------------------------------------- create / edit


def _next_number(session: Session) -> int:
    return int(session.scalar(select(func.max(ScanRun.manual_number))) or 0) + 1


def _clean(value: Any, limit: int) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text[:limit] or None


def item_values(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate one hand-entered / edited row (plain text only; nothing is rendered as HTML)."""
    title = _clean(raw.get("title"), 500)
    if not title:
        raise ManualError("item_title_required")
    severity = str(raw.get("severity") or "").lower()
    if severity not in ("critical", "high", "medium", "low", "info"):
        raise ManualError("item_severity_invalid")
    line = raw.get("line")
    page = raw.get("evidence_page")
    method = _clean(raw.get("http_method"), 10)
    return {
        "title": title,
        "severity": severity,
        "cve": _clean(raw.get("cve"), 50),
        "cwe": _clean(raw.get("cwe"), 50),
        "vendor_issue_id": _clean(raw.get("vendor_issue_id"), 100),
        "endpoint": _clean(raw.get("endpoint"), 1000),
        "http_method": method.upper() if method else None,
        "parameter": _clean(raw.get("parameter"), 255),
        "file_path": _clean(raw.get("file_path"), 1000),
        "symbol": _clean(raw.get("symbol"), 500),
        "line": int(line) if isinstance(line, int) and line > 0 else None,
        "description": _clean(raw.get("description"), 8000),
        "recommendation": _clean(raw.get("recommendation"), 8000),
        "evidence_page": int(page) if isinstance(page, int) and page > 0 else None,
    }


def create_upload(
    session: Session,
    principal: Principal,
    app: Application,
    meta: UploadMeta,
    *,
    store: BlobStore,
    settings: Settings,
    file: tuple[str, bytes] | None = None,
    parsed: ParsedUpload | None = None,
    rows: list[dict[str, Any]] | None = None,
) -> ManualUpload:
    now = utcnow()
    run = ScanRun(
        source="manual_upload",
        application_id=app.id,
        manual_number=_next_number(session),
        run_attempt=1,
        event="manual_upload",
        status="completed",
        conclusion=None,
        actor=principal.name[:100],
        is_default_branch=True,
        gh_created_at=now,
        gh_updated_at=now,
        ingest_status=MANUAL_DRAFT,
        artifact_status="present" if file else "not_expected",
        dq_status=DQStatus.PENDING,
        dq_messages=list(parsed.messages[:200]) if parsed else [],
        raw_record_count=parsed.raw_count if parsed else len(rows or []),
    )
    session.add(run)
    session.flush()
    upload = ManualUpload(
        scan_run_id=run.id,
        application_id=app.id,
        method=meta.method,
        test_type=meta.test_type,
        tool_vendor=meta.tool_vendor,
        test_completed_on=meta.test_completed_on,
        version_ref=meta.version_ref,
        notes=meta.notes,
        status="draft",
        parse_status=parsed.status if parsed else "parsed",
        parse_messages=list(parsed.messages[:200]) if parsed else [],
        raw_record_count=run.raw_record_count,
        uploaded_by_oid=principal.oid,
        uploaded_by=principal.name,
        uploaded_at=now,
    )
    session.add(upload)
    session.flush()
    if file is not None:
        name, data = file
        sha = hashlib.sha256(data).hexdigest()
        ext = posixpath.splitext(name)[1].lower()[:10]
        uri = store.put(f"manual/{app.id}/{sha}{ext}", data)
        session.add(
            ManualUploadFile(
                upload_id=upload.id,
                filename=posixpath.basename(name.replace("\\", "/"))[:255] or "upload",
                sha256=sha,
                blob_uri=uri,
                size=len(data),
                content_type=parsed.content_type if parsed else "sarif_json",
                purpose="source",
            )
        )
    seq = 0
    for row in parsed.rows if parsed else []:
        seq += 1
        session.add(ManualDraftItem(upload_id=upload.id, seq=seq, **row))
    for raw in rows or []:
        seq += 1
        session.add(ManualDraftItem(upload_id=upload.id, seq=seq, extracted_by="user", **item_values(raw)))
    session.flush()
    session.refresh(upload)
    audit.record(
        session,
        principal,
        "scan.manual_uploaded",
        "manual_upload",
        upload.id,
        application_id=app.id,
        details={
            "run": run.manual_key,
            "method": meta.method,
            "test_type": meta.test_type,
            "tool_vendor": meta.tool_vendor,
            "test_completed_on": meta.test_completed_on.isoformat(),
            "items": seq,
            "parse_status": upload.parse_status,
            "files": [{"name": f.filename, "sha256": f.sha256, "size": f.size} for f in upload.files],
        },
    )
    return upload


def add_item(
    session: Session, principal: Principal, upload: ManualUpload, raw: dict[str, Any]
) -> ManualDraftItem:
    _require_draft(upload)
    session.flush()
    last = session.scalar(select(func.max(ManualDraftItem.seq)).where(ManualDraftItem.upload_id == upload.id))
    seq = int(last or 0) + 1
    item = ManualDraftItem(upload_id=upload.id, seq=seq, extracted_by="user", edited=True, **item_values(raw))
    session.add(item)
    flag_modified(upload, "parse_messages")  # the draft changed: bump its row_version
    session.flush()
    session.expire(upload, ["items"])
    audit.record(
        session,
        principal,
        "scan.manual_draft_edited",
        "manual_upload",
        upload.id,
        application_id=upload.application_id,
        details={"added": seq, "title": item.title},
    )
    return item


def edit_item(
    session: Session, principal: Principal, upload: ManualUpload, seq: int, raw: dict[str, Any]
) -> ManualDraftItem:
    _require_draft(upload)
    item = next((i for i in upload.items if i.seq == seq), None)
    if item is None:
        raise ManualError("not_found", 404)
    before = {k: getattr(item, k) for k in (*ITEM_FIELDS, "included")}
    if "included" in raw and isinstance(raw["included"], bool):
        item.included = raw["included"]
    fields = {k: v for k, v in raw.items() if k in ITEM_FIELDS}
    if fields:
        merged = {**before, **fields}
        for key, value in item_values(merged).items():
            setattr(item, key, value)
        item.edited = True
    item.row_version += 1
    flag_modified(upload, "parse_messages")
    session.flush()
    after = {k: getattr(item, k) for k in (*ITEM_FIELDS, "included")}
    changes = {k: {"before": before[k], "after": after[k]} for k in before if before[k] != after[k]}
    if changes:
        audit.record(
            session,
            principal,
            "scan.manual_draft_edited",
            "manual_upload",
            upload.id,
            application_id=upload.application_id,
            details={"seq": seq, "changes": changes},
        )
    return item


def _require_draft(upload: ManualUpload) -> None:
    if upload.status != "draft":
        raise ManualError("not_a_draft", 409)


# --------------------------------------------------------------------------- closing list


def _identities(session: Session, upload: ManualUpload, items: list[ManualDraftItem]) -> set[tuple[str, str]]:
    assets = load_assets(session, upload.application_id)
    out: set[tuple[str, str]] = set()
    for item in items:
        _obs, _scope, ident = identity_of(item, upload, assets)
        out.add((ident.asset_scope_key, ident.fingerprint))
    return out


def _latest_confirmed_date(session: Session, upload: ManualUpload) -> date | None:
    return session.scalar(
        select(func.max(ManualUpload.test_completed_on)).where(
            ManualUpload.application_id == upload.application_id,
            ManualUpload.test_type == upload.test_type,
            ManualUpload.status == "confirmed",
            ManualUpload.id != (upload.id or -1),
        )
    )


def series_todo(session: Session, series: ScanSeries) -> list[Finding]:
    """To do Findings currently present in a manual series."""
    return list(
        session.scalars(
            select(Finding)
            .join(FindingScanBinding, FindingScanBinding.finding_id == Finding.id)
            .where(
                FindingScanBinding.series_id == series.id,
                FindingScanBinding.presence == "present",
                Finding.state == "to_do",
                Finding.withdrawn_at.is_(None),
            )
            .order_by(Finding.id)
        )
    )


def closing_findings(session: Session, upload: ManualUpload, items: list[ManualDraftItem]) -> list[Finding]:
    series = get_series(session, upload.application_id, upload.test_type)
    if series is None:
        return []
    latest = _latest_confirmed_date(session, upload)
    if latest is not None and upload.test_completed_on < latest:
        return []  # an older report confirmed late changes no current state
    seen = _identities(session, upload, [i for i in items if i.included])
    projector = Projector(session, BusinessCalendar.load(session))
    out: list[Finding] = []
    for finding in series_todo(session, series):
        if (finding.asset_scope_key, finding.fingerprint) in seen:
            continue
        others = [b for b in projector.active_bindings(finding.id) if b.series_id != series.id]
        if all(b.presence == "absent" and b.cleared_at is not None for b in others):
            out.append(finding)
    return out


def closing_dicts(findings: list[Finding]) -> list[dict[str, Any]]:
    return [{"id": f.id, "key": f.key, "title": f.title, "severity": f.severity} for f in findings]


def transient_upload(meta: UploadMeta) -> ManualUpload:
    return ManualUpload(
        application_id=meta.application_id,
        method=meta.method,
        test_type=meta.test_type,
        test_completed_on=meta.test_completed_on,
        tool_vendor=meta.tool_vendor,
        status="draft",
    )


def transient_items(rows: list[dict[str, Any]]) -> list[ManualDraftItem]:
    return [
        ManualDraftItem(seq=i, extracted_by="user", included=True, **item_values(raw))
        for i, raw in enumerate(rows, start=1)
    ]


# --------------------------------------------------------------------------- confirm / discard


def _snapshot_time(
    session: Session, upload: ManualUpload, run: ScanRun, series: ScanSeries, now: datetime
) -> datetime:
    """Order inside the series by (test completion date, upload number)."""
    rows = session.execute(
        select(ManualUpload.test_completed_on, ScanRun.manual_number, ScanSnapshot.completed_at)
        .join(ScanRun, ScanRun.id == ManualUpload.scan_run_id)
        .join(ScanSnapshot, ScanSnapshot.scan_run_id == ScanRun.id)
        .where(
            ManualUpload.application_id == upload.application_id,
            ManualUpload.test_type == upload.test_type,
            ManualUpload.status == "confirmed",
            ScanSnapshot.series_id == series.id,
            ScanSnapshot.voided_at.is_(None),
        )
    ).all()
    mine = (upload.test_completed_on, run.manual_number or 0)
    before = sorted(r.completed_at for r in rows if (r.test_completed_on, r.manual_number or 0) < mine)
    after = sorted(r.completed_at for r in rows if (r.test_completed_on, r.manual_number or 0) > mine)
    if not after:
        floor = (before[-1] + timedelta(microseconds=1)) if before else now
        return max(now, floor)
    nxt = after[0]
    if before:
        return before[-1] + (nxt - before[-1]) / 2
    return nxt - timedelta(seconds=1)


def confirm(
    session: Session,
    principal: Principal,
    upload: ManualUpload,
    submitted_closing: list[int],
    calendar: BusinessCalendar,
) -> ScanRun:
    _require_draft(upload)
    run = session.get(ScanRun, upload.scan_run_id) if upload.scan_run_id else None
    app = session.get(Application, upload.application_id)
    if run is None or app is None or not app.is_live:
        raise ManualError("not_found", 404)
    included = [i for i in upload.items if i.included]
    closing = closing_findings(session, upload, list(upload.items))
    if sorted(f.id for f in closing) != sorted(set(submitted_closing)):
        raise ManualError("closing_changed", 409, closing_findings=closing_dicts(closing))
    series = get_series(session, upload.application_id, upload.test_type)
    if not included and (series is None or not series_todo(session, series)):
        raise ManualError("draft_empty")
    now = utcnow()
    series = ensure_series(session, upload.application_id, upload.test_type)
    source = upload.files[0] if upload.files else None
    artifact = Artifact(
        scan_run_id=run.id,
        github_artifact_id=0,
        name=source.filename if source else "manual-entry",
        size_bytes=source.size if source else None,
        sha256=source.sha256 if source else None,
        blob_uri=source.blob_uri if source else None,
        download_status="stored" if source else "not_expected",
    )
    session.add(artifact)
    session.flush()
    parse_row = ArtifactParse(
        artifact_id=artifact.id,
        file_path=artifact.name,
        file_sha256=artifact.sha256,
        parser_name="manual",
        parser_version="1",
        tool_name=upload.tool_vendor,
        raw_count=upload.raw_record_count,
        parsed_count=len(included),
        status="parsed",
    )
    session.add(parse_row)
    session.flush()
    assets: Assets = load_assets(session, upload.application_id)
    records: list[PreparedRecord] = []
    for item in included:
        obs, scope, ident = identity_of(item, upload, assets)
        records.append(
            PreparedRecord(
                obs,
                ident,
                FileResult(artifact.id, artifact.name, artifact.name, artifact.sha256 or "", "data"),
                manual=True,
                repository_id=scope.repository_id,
                environment_id=scope.environment_id,
                manual_upload_id=upload.id,
                evidence_page=item.evidence_page,
            )
        )
    snapshot_at = _snapshot_time(session, upload, run, series, now)
    stats = Engine(session, calendar).apply_manual(run, app, series, records, parse_row, now, snapshot_at)
    run.gh_completed_at = now
    run.gh_updated_at = now
    run.ingest_status = MANUAL_CONFIRMED
    run.dq_status = DQStatus.PASSED
    run.conclusion = "success"
    run.imported_observation_count = len(records)
    run.last_ingested_at = now
    upload.status = "confirmed"
    upload.confirmed_by, upload.confirmed_at = principal.name, now
    upload.closing_finding_ids = sorted(f.id for f in closing)
    upload.created_finding_ids = sorted(stats.created_ids)
    session.flush()
    if not app.is_onboarded and not app.repositories:
        app.onboarding_status, app.status, app.tracking_mode, app.onboarded_at = (
            "onboarded",
            "active",
            "official",
            now,
        )
        app.onboarding_source = "manual"
        audit.record(
            session,
            principal,
            "application.onboarded_manual",
            "application",
            app.id,
            application_id=app.id,
            details={"run": run.manual_key},
        )
    audit.record(
        session,
        principal,
        "scan.manual_confirmed",
        "manual_upload",
        upload.id,
        application_id=app.id,
        details={
            "run": run.manual_key,
            "items": len(records),
            "created": sorted(stats.created_ids),
            "closing": [f.key for f in closing],
            "done": stats.projection.to_done,
            "corrected": stats.projection.corrected,
        },
    )
    return run


def discard(session: Session, principal: Principal, upload: ManualUpload) -> None:
    _require_draft(upload)
    upload.status = "discarded"
    run = session.get(ScanRun, upload.scan_run_id) if upload.scan_run_id else None
    if run is not None:
        run.ingest_status = MANUAL_DISCARDED
        run.dq_status = DQStatus.NOT_APPLICABLE
    session.flush()
    audit.record(
        session,
        principal,
        "scan.manual_discarded",
        "manual_upload",
        upload.id,
        application_id=upload.application_id,
        details={"run": run.manual_key if run else None},
    )


# --------------------------------------------------------------------------- void


def void(
    session: Session, principal: Principal, run: ScanRun, reason: str, calendar: BusinessCalendar
) -> ManualUploadVoid:
    upload = upload_of_run(session, run)
    if upload is None or not run.is_manual:
        raise ManualError("not_manual")
    if upload.status == "voided":
        raise ManualError("already_voided")
    if upload.status != "confirmed":
        raise ManualError("not_confirmed")
    now = utcnow()
    observations = list(session.scalars(select(Observation).where(Observation.scan_run_id == run.id)))
    touched: set[int] = set()
    for obs in observations:
        session.add(
            ObservationCorrection(
                observation_id=obs.id,
                kind="invalidated",
                from_finding_id=obs.finding_id,
                reason=f"manual upload {run.manual_key} voided: {reason}"[:2000],
                actor=principal.label(),
            )
        )
        if obs.finding_id:
            touched.add(obs.finding_id)
            finding = session.get(Finding, obs.finding_id)
            if finding is not None:
                finding.observation_count = max(0, finding.observation_count - 1)
    series_ids: set[int] = set()
    for snap in session.scalars(select(ScanSnapshot).where(ScanSnapshot.scan_run_id == run.id)):
        snap.voided_at = now
        series_ids.add(snap.series_id)
    session.flush()
    if series_ids:
        touched |= set(
            session.scalars(
                select(FindingScanBinding.finding_id).where(FindingScanBinding.series_id.in_(series_ids))
            ).all()
        )
    projector = Projector(session, calendar)
    stats = ProjectionStats()
    for finding_id in sorted(touched):
        projector.rebuild(finding_id, run, stats)
    upload.status = "voided"
    upload.voided_by, upload.voided_at, upload.void_reason = principal.name, now, reason
    run.ingest_status = MANUAL_VOIDED
    record = ManualUploadVoid(
        upload_id=upload.id,
        reason=reason,
        voided_by=principal.name,
        voided_at=now,
        affected_findings=len(touched),
    )
    session.add(record)
    session.flush()
    audit.record(
        session,
        principal,
        "scan.manual_voided",
        "manual_upload",
        upload.id,
        application_id=upload.application_id,
        details={
            "run": run.manual_key,
            "reason": reason,
            "affected_findings": len(touched),
            "reopened": stats.reappeared,
            "corrected": stats.corrected,
        },
    )
    return record


def withdrawn_by(session: Session, upload: ManualUpload) -> int:
    """Findings this (voided) upload created that are now withdrawn - 「来源已作废」."""
    if not upload.created_finding_ids:
        return 0
    return int(
        session.scalar(
            select(func.count(Finding.id)).where(
                Finding.id.in_(upload.created_finding_ids), Finding.withdrawn_at.is_not(None)
            )
        )
        or 0
    )
