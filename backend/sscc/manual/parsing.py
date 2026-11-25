"""Turn an uploaded file into draft rows (Spec 0016, input-contract §7.2 / §7.6).

* SARIF / supported JSON (or a ZIP of them): the same parsers as GitHub artifacts; every parsed record becomes
  one draft row (``parser:<name>@<version>``) and the raw record count is kept for the draft counter.
* PDF / Word ``.docx``: the original is evidence only. Versioned vendor template parsers register in
  ``REPORT_PARSERS``; none exists until the first vendor samples arrive (PRD §14.2 D9), and AI extraction
  stays off until D8 is approved, so an unrecognised report gives an empty draft for manual entry next to the
  report.
* Rejected: legacy ``.doc``, anything else, oversize files and unsafe archives (path traversal, symlinks,
  bombs).
"""

from __future__ import annotations

import io
import json
import posixpath
import zipfile
from dataclasses import dataclass, field
from typing import Any, Protocol

from sscc.config import Settings
from sscc.ingestion import archive
from sscc.ingestion.parsers import classify, select_parser
from sscc.ingestion.parsers.base import CanonicalObservation, ParseContext

JSON_SUFFIXES = (".sarif", ".json")


class UploadRejected(Exception):
    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


@dataclass
class ParsedUpload:
    content_type: str  # sarif_json | zip | pdf | docx
    status: str  # parsed | unrecognised
    raw_count: int | None
    rows: list[dict[str, Any]] = field(default_factory=list)
    messages: list[dict[str, Any]] = field(default_factory=list)


class ReportParser(Protocol):
    """A versioned vendor report template (PDF / Word text in, draft rows out)."""

    name: str
    version: str

    def detect(self, text: str) -> bool: ...

    def extract(self, text: str) -> list[dict[str, Any]]: ...


REPORT_PARSERS: tuple[ReportParser, ...] = ()


def content_type_of(filename: str, data: bytes) -> str:
    lower = filename.lower()
    if lower.endswith(".doc"):
        raise UploadRejected("unsupported_format", "legacy Word .doc is not supported; save it as .docx")
    if lower.endswith(".pdf"):
        if not data.startswith(b"%PDF-"):
            raise UploadRejected("unsupported_format", "not a PDF file")
        return "pdf"
    if lower.endswith(".docx"):
        if not data.startswith(b"PK"):
            raise UploadRejected("unsupported_format", "not a Word .docx file")
        return "docx"
    if lower.endswith(".zip"):
        return "zip"
    if lower.endswith(JSON_SUFFIXES):
        return "sarif_json"
    raise UploadRejected("unsupported_format", f"unsupported file type: {posixpath.basename(filename)}")


def _limits(settings: Settings) -> archive.ArchiveLimits:
    return archive.ArchiveLimits(
        settings.archive_max_members, settings.archive_max_uncompressed_bytes, settings.archive_max_ratio
    )


def _row(obs: CanonicalObservation, extracted_by: str) -> dict[str, Any]:
    cve = obs.rule_id if (obs.rule_id or "").upper().startswith("CVE-") else None
    return {
        "title": obs.title[:500],
        "severity": obs.normalized_severity or "medium",
        "finding_type": obs.finding_type,
        "scanner": obs.scanner[:50],
        "cve": cve,
        "cwe": obs.cwe,
        "rule_id": obs.rule_id,
        "endpoint": obs.endpoint,
        "http_method": obs.http_method,
        "parameter": obs.parameter,
        "file_path": obs.file_path or obs.manifest_path,
        "symbol": obs.symbol,
        "line": obs.start_line,
        "package_name": obs.package_name,
        "package_version": obs.package_version,
        "fixed_version": obs.fixed_version,
        "ecosystem": obs.ecosystem,
        "secret_hmac": obs.secret_hmac,
        "semantic_signature": obs.semantic_signature,
        "description": obs.description or obs.message,
        "recommendation": obs.recommendation,
        "evidence": obs.evidence,
        "extracted_by": extracted_by,
        "severity_unresolved": obs.normalized_severity is None,
    }


def _parse_documents(members: list[archive.Member], settings: Settings) -> ParsedUpload:
    decoded: dict[str, Any] = {}
    out = ParsedUpload("sarif_json", "parsed", 0)
    for m in members:
        if classify(m.path) == "human":
            continue
        try:
            decoded[m.path] = json.loads(m.data.decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError, RecursionError) as exc:
            raise UploadRejected(
                "unsupported_format", f"{m.path}: not valid JSON ({exc.__class__.__name__})"
            ) from exc
    parsed_any = False
    for path, doc in decoded.items():
        if classify(path) != "data":
            continue
        parser = select_parser(path, doc)
        if parser is None:
            raise UploadRejected("unsupported_format", f"{path}: no parser recognises this file")
        ctx = ParseContext(path, settings.secret_fingerprint_key.get_secret_value().encode(), decoded)
        try:
            outcome = parser.parse(doc, ctx)
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
            raise UploadRejected("unsupported_format", f"{path}: {parser.name} failed to parse") from exc
        if outcome.status in ("unsupported_schema", "failed"):
            reason = "; ".join(str(m.get("message")) for m in outcome.messages[:3]) or outcome.status
            raise UploadRejected("unsupported_format", f"{path}: {reason}")
        parsed_any = True
        out.raw_count = (out.raw_count or 0) + (outcome.raw_count or 0)
        out.messages.extend({**m, "file": path} for m in outcome.messages[:50])
        tag = f"parser:{outcome.parser_name}@{outcome.parser_version}"
        out.rows.extend(_row(obs, tag) for obs in outcome.observations)
    if not parsed_any:
        raise UploadRejected("unsupported_format", "no SARIF or supported JSON result file found")
    unresolved = sum(1 for r in out.rows if r.pop("severity_unresolved"))
    if unresolved:
        out.messages.append(
            {
                "code": "severity.unresolved",
                "level": "warning",
                "message": f"{unresolved} record(s) have no recognisable severity; check them in the draft",
            }
        )
    return out


def parse_upload(filename: str, data: bytes, *, method: str, settings: Settings) -> ParsedUpload:
    if len(data) > settings.upload_max_mb * 1024 * 1024:
        raise UploadRejected("file_too_large", f"files are limited to {settings.upload_max_mb} MB")
    kind = content_type_of(filename, data)
    if method == "file" and kind not in ("sarif_json", "zip"):
        raise UploadRejected("unsupported_format", "upload a PDF / Word report with the report method")
    if method == "report" and kind not in ("pdf", "docx"):
        raise UploadRejected("unsupported_format", "upload SARIF / JSON results with the file method")
    if kind == "sarif_json":
        return _parse_documents([archive.Member(posixpath.basename(filename), data)], settings)
    if kind == "zip":
        try:
            members = archive.extract(data, _limits(settings))
        except archive.ArchiveError as exc:
            raise UploadRejected("unsafe_archive", str(exc)) from exc
        parsed = _parse_documents(members, settings)
        parsed.content_type = "zip"
        return parsed
    if kind == "docx":
        try:
            archive.extract(data, _limits(settings))  # a .docx is a ZIP container: same safety checks
            zipfile.ZipFile(io.BytesIO(data)).getinfo("word/document.xml")
        except (archive.ArchiveError, KeyError, zipfile.BadZipFile) as exc:
            raise UploadRejected("unsupported_format", "not a readable Word .docx file") from exc
    # No vendor template is registered yet (D9) and AI extraction is off (D8): keep the original as evidence.
    return ParsedUpload(
        kind,
        "unrecognised",
        None,
        messages=[
            {
                "code": "report_unrecognised",
                "level": "warning",
                "message": "report template not recognised; enter the findings by hand next to the report",
            }
        ],
    )
