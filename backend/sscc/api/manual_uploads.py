"""Manual upload API (Spec 0016 §API): upload → pending draft → confirm / discard; void a confirmed upload.

Every endpoint needs ``upload_scan_results`` on the chosen Application (drafts are visible to the uploader and
every other holder of that permission there); outside that scope, or a removed Application, is 404.
Downloading an original needs ``view_scan_runs``; voiding needs ``void_manual_upload``. Nothing here writes to
GitHub.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from sscc.api.deps import calendar
from sscc.audit import service as audit
from sscc.authorization.policy import Cap, can, not_found, require
from sscc.config import Settings, get_settings
from sscc.db import get_session
from sscc.findings.sla import BusinessCalendar, hk_today
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.ingestion.blobstore import get_blob_store, key_from_uri
from sscc.manual import service
from sscc.manual.identity import METHODS, TEST_TYPES
from sscc.manual.parsing import UploadRejected, parse_upload
from sscc.models import Application, ManualDraftItem, ManualUpload, ScanRun

router = APIRouter(prefix="/api", tags=["manual-uploads"])

MAX_ITEMS = 500


class UploadMetadata(BaseModel):
    application_id: str = Field(max_length=64)
    method: str = Field(max_length=20)
    test_type: str = Field(max_length=20)
    test_completed_on: date
    tool_vendor: str | None = Field(default=None, max_length=200)
    version_ref: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)


class ManualEntry(UploadMetadata):
    items: list[dict[str, Any]] = Field(default_factory=list, max_length=MAX_ITEMS)


class ClosingPreview(BaseModel):
    application_id: str = Field(max_length=64)
    test_type: str = Field(max_length=20)
    test_completed_on: date
    items: list[dict[str, Any]] = Field(default_factory=list, max_length=MAX_ITEMS)


class ItemChange(BaseModel):
    row_version: int
    changes: dict[str, Any] = Field(default_factory=dict)


class Versioned(BaseModel):
    row_version: int


class ConfirmRequest(BaseModel):
    row_version: int
    closing_finding_ids: list[int] = Field(default_factory=list, max_length=2000)


class VoidRequest(BaseModel):
    row_version: int
    reason: str = Field(default="", max_length=2000)


def _error(exc: service.ManualError) -> HTTPException:
    return HTTPException(exc.status, {"code": exc.code, **exc.extra} if exc.extra else exc.code)


def _meta(raw: UploadMetadata) -> service.UploadMeta:
    if raw.method not in METHODS or raw.test_type not in TEST_TYPES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "metadata_invalid")
    if raw.test_completed_on > hk_today():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "metadata_invalid")

    def opt(value: str | None) -> str | None:
        return (value or "").strip() or None

    return service.UploadMeta(
        raw.application_id,
        raw.method,
        raw.test_type,
        raw.test_completed_on,
        opt(raw.tool_vendor),
        opt(raw.version_ref),
        opt(raw.notes),
    )


def _upload_app(session: Session, principal: Principal, app_id: str) -> Application:
    """The chosen Application must be live and inside the caller's upload scope (404 otherwise)."""
    app = session.get(Application, app_id)
    if app is None or not app.is_live or not can(principal, Cap.UPLOAD_SCAN_RESULTS, app_id):
        raise not_found()
    return app


def _draft(session: Session, principal: Principal, upload_id: int) -> ManualUpload:
    upload = session.get(ManualUpload, upload_id)
    if upload is None or upload.status == "discarded":
        raise not_found()
    _upload_app(session, principal, upload.application_id)
    return upload


def _item_dict(item: ManualDraftItem) -> dict[str, Any]:
    location = f"{item.http_method or 'GET'} {item.endpoint}" if item.endpoint else (item.file_path or None)
    return {
        "seq": item.seq,
        "title": item.title,
        "severity": item.severity,
        "cve": item.cve,
        "cwe": item.cwe,
        "vendor_issue_id": item.vendor_issue_id,
        "rule_id": item.rule_id or item.cve or item.cwe or item.vendor_issue_id,
        "endpoint": item.endpoint,
        "http_method": item.http_method,
        "parameter": item.parameter,
        "file_path": item.file_path,
        "symbol": item.symbol,
        "line": item.line,
        "location": location,
        "description": item.description,
        "recommendation": item.recommendation,
        "evidence_page": item.evidence_page,
        "extracted_by": item.extracted_by,
        "edited": item.edited,
        "included": item.included,
    }


def draft_payload(session: Session, upload: ManualUpload) -> dict[str, Any]:
    run = session.get(ScanRun, upload.scan_run_id) if upload.scan_run_id else None
    app = session.get(Application, upload.application_id)
    items = list(upload.items)
    closing = service.closing_findings(session, upload, items) if upload.status == "draft" else []
    included = sum(1 for i in items if i.included)
    series = service.get_series(session, upload.application_id, upload.test_type)
    series_has_todo = bool(series and service.series_todo(session, series))
    return {
        "id": upload.id,
        "scan_run_id": upload.scan_run_id,
        "run_label": run.manual_key if run else None,
        "application": {"id": upload.application_id, "name": app.name if app else upload.application_id},
        "method": upload.method,
        "test_type": upload.test_type,
        "tool_vendor": upload.tool_vendor,
        "test_completed_on": upload.test_completed_on.isoformat(),
        "version_ref": upload.version_ref,
        "notes": upload.notes,
        "status": upload.status,
        "parse_status": upload.parse_status,
        "messages": upload.parse_messages[:50],
        "raw_count": upload.raw_record_count,
        "items": [_item_dict(i) for i in items],
        "counts": {"total": len(items), "included": included},
        "files": [
            {
                "id": f.id,
                "name": f.filename,
                "size": f.size,
                "sha256": f.sha256,
                "content_type": f.content_type,
            }
            for f in upload.files
        ],
        "closing_findings": service.closing_dicts(closing),
        "can_confirm": upload.status == "draft" and (included > 0 or series_has_todo),
        "uploaded_by": upload.uploaded_by,
        "uploaded_at": upload.uploaded_at,
        "row_version": upload.row_version,
    }


def _create(
    session: Session,
    principal: Principal,
    settings: Settings,
    meta: service.UploadMeta,
    file: tuple[str, bytes] | None,
    rows: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    app = _upload_app(session, principal, meta.application_id)
    parsed = None
    if meta.method == "manual_entry":
        if file is not None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "metadata_invalid")
    elif file is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "file_required")
    else:
        try:
            parsed = parse_upload(file[0], file[1], method=meta.method, settings=settings)
        except UploadRejected as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, {"code": exc.code, "message": str(exc)}
            ) from exc
    try:
        upload = service.create_upload(
            session,
            principal,
            app,
            meta,
            store=get_blob_store(settings),
            settings=settings,
            file=file,
            parsed=parsed,
            rows=rows,
        )
    except service.ManualError as exc:
        session.rollback()
        raise _error(exc) from exc
    session.commit()
    return draft_payload(session, upload)


@router.post("/manual-uploads", status_code=status.HTTP_201_CREATED)
async def create_upload(
    request: Request,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Multipart (``metadata`` JSON + ``file``) for SARIF / JSON files and PDF / Word reports, or a JSON body
    with the hand-entered items. Parsed synchronously into a pending draft."""
    content_type = request.headers.get("content-type", "")
    file: tuple[str, bytes] | None = None
    rows: list[dict[str, Any]] | None = None
    try:
        if content_type.startswith("multipart/form-data"):
            form = await request.form(max_files=1, max_fields=5)
            raw_meta = form.get("metadata")
            meta_model = UploadMetadata.model_validate(
                json.loads(raw_meta if isinstance(raw_meta, str) else "{}")
            )
            upload_file = form.get("file")
            if upload_file is not None and not isinstance(upload_file, str):
                limit = settings.upload_max_mb * 1024 * 1024
                data = await upload_file.read(limit + 1)
                if len(data) > limit:
                    raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "file_too_large")
                file = (upload_file.filename or "upload", data)
        else:
            entry = ManualEntry.model_validate(await request.json())
            meta_model, rows = entry, entry.items
    except (ValidationError, ValueError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "metadata_invalid") from exc
    meta = _meta(meta_model)
    return await run_in_threadpool(_create, session, principal, settings, meta, file, rows)


@router.post("/manual-uploads/closing-preview")
def closing_preview(
    body: ClosingPreview,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """「确认后将转为已完成的问题」 for the manual-entry form, before anything is saved."""
    if body.test_type not in TEST_TYPES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "metadata_invalid")
    _upload_app(session, principal, body.application_id)
    meta = service.UploadMeta(
        body.application_id, "manual_entry", body.test_type, body.test_completed_on, None, None, None
    )
    try:
        items = service.transient_items(body.items)
    except service.ManualError as exc:
        raise _error(exc) from exc
    upload = service.transient_upload(meta)
    closing = service.closing_findings(session, upload, items)
    series = service.get_series(session, body.application_id, body.test_type)
    return {
        "closing_findings": service.closing_dicts(closing),
        "can_confirm": bool(items) or bool(series and service.series_todo(session, series)),
    }


@router.get("/manual-uploads/{upload_id}")
def get_upload(
    upload_id: int, principal: Principal = Depends(get_principal), session: Session = Depends(get_session)
) -> dict[str, Any]:
    return draft_payload(session, _draft(session, principal, upload_id))


def _check_version(upload: ManualUpload, row_version: int) -> None:
    if upload.row_version != row_version:
        raise HTTPException(status.HTTP_409_CONFLICT, "row_version_conflict")


@router.post("/manual-uploads/{upload_id}/items", status_code=status.HTTP_201_CREATED)
def add_item(
    upload_id: int,
    body: ItemChange,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    upload = _draft(session, principal, upload_id)
    _check_version(upload, body.row_version)
    if len(upload.items) >= MAX_ITEMS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "too_many_items")
    try:
        service.add_item(session, principal, upload, body.changes)
    except service.ManualError as exc:
        session.rollback()
        raise _error(exc) from exc
    session.commit()
    session.refresh(upload)
    return draft_payload(session, upload)


@router.patch("/manual-uploads/{upload_id}/items/{seq}")
def edit_item(
    upload_id: int,
    seq: int,
    body: ItemChange,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Edit a row or exclude it (``included``); the response carries the recomputed closing list."""
    upload = _draft(session, principal, upload_id)
    _check_version(upload, body.row_version)
    try:
        service.edit_item(session, principal, upload, seq, body.changes)
    except service.ManualError as exc:
        session.rollback()
        raise _error(exc) from exc
    session.commit()
    session.refresh(upload)
    return draft_payload(session, upload)


@router.post("/manual-uploads/{upload_id}/confirm")
def confirm_upload(
    upload_id: int,
    body: ConfirmRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    cal: BusinessCalendar = Depends(calendar),
) -> dict[str, Any]:
    upload = _draft(session, principal, upload_id)
    _check_version(upload, body.row_version)
    try:
        run = service.confirm(session, principal, upload, body.closing_finding_ids, cal)
    except service.ManualError as exc:
        session.rollback()
        raise _error(exc) from exc
    session.commit()
    return {
        "scan_run_id": run.id,
        "run_label": run.manual_key,
        "closing_finding_ids": upload.closing_finding_ids,
    }


@router.post("/manual-uploads/{upload_id}/discard")
def discard_upload(
    upload_id: int,
    body: Versioned,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    upload = _draft(session, principal, upload_id)
    _check_version(upload, body.row_version)
    try:
        service.discard(session, principal, upload)
    except service.ManualError as exc:
        session.rollback()
        raise _error(exc) from exc
    session.commit()
    return {"id": upload.id, "status": upload.status}


@router.get("/manual-uploads/{upload_id}/files/{file_id}")
def download_file(
    upload_id: int,
    file_id: int,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    """The uploaded original, always as an attachment (never rendered inline)."""
    upload = session.get(ManualUpload, upload_id)
    if upload is None or not can(principal, Cap.VIEW_SCAN_RUNS, upload.application_id):
        raise not_found()
    if upload.status == "draft" and not can(principal, Cap.UPLOAD_SCAN_RESULTS, upload.application_id):
        raise not_found()
    item = next((f for f in upload.files if f.id == file_id), None)
    if item is None:
        raise not_found()
    blob = get_blob_store(settings).get(key_from_uri(item.blob_uri))
    audit.record(
        session,
        principal,
        "scan.manual_file_downloaded",
        "manual_upload",
        upload.id,
        application_id=upload.application_id,
        details={"file": item.filename, "sha256": item.sha256},
    )
    session.commit()
    safe = item.filename.replace('"', "").replace("\r", "").replace("\n", "")
    return Response(
        content=blob,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{safe}"',
            "X-Content-SHA256": item.sha256,
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/scan-runs/{run_id:int}/void")
def void_upload(
    run_id: int,
    body: VoidRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    cal: BusinessCalendar = Depends(calendar),
) -> dict[str, Any]:
    run = session.get(ScanRun, run_id)
    if run is None:
        raise not_found()
    app_id = run.application_id or (run.repository.application_id if run.repository else "")
    require(principal, Cap.VOID_MANUAL_UPLOAD, app_id)
    if not run.is_manual:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "not_manual")
    upload = service.upload_of_run(session, run)
    if upload is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "not_manual")
    reason = body.reason.strip()
    if not reason:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "reason_required")
    if upload.status == "voided":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "already_voided")
    _check_version(upload, body.row_version)
    try:
        record = service.void(session, principal, run, reason, cal)
    except service.ManualError as exc:
        session.rollback()
        raise _error(exc) from exc
    session.commit()
    return {"id": upload.id, "status": upload.status, "affected_findings": record.affected_findings}
