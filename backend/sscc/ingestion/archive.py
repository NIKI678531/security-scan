"""Defensive extraction of GitHub artifact archives (zip bombs, path traversal, symlinks).

GitHub always delivers an artifact as a zip. Some workflows (datafabric2's CI package) upload a zip
*inside* that zip, so one level of nested ``.zip`` members is expanded; member paths keep the archive
name as a directory segment (``ci-security-reports.zip/ci-security-reports/semgrep-results.sarif``).
Limits on member count and total bytes apply across all levels.
"""

from __future__ import annotations

import io
import stat
import zipfile
from dataclasses import dataclass, field

MAX_NESTING = 2  # the artifact zip itself plus one nested package


class ArchiveError(Exception):
    pass


@dataclass(frozen=True)
class ArchiveLimits:
    max_members: int
    max_total_bytes: int
    max_ratio: int
    max_member_bytes: int = 150 * 1024 * 1024


@dataclass(frozen=True)
class Member:
    path: str
    data: bytes


@dataclass
class _Budget:
    members: int = 0
    total: int = 0
    out: list[Member] = field(default_factory=list)


def _safe_name(name: str) -> str:
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or (len(normalized) > 1 and normalized[1] == ":"):
        raise ArchiveError(f"absolute path in archive: {name!r}")
    parts = [p for p in normalized.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise ArchiveError(f"path traversal in archive: {name!r}")
    return "/".join(parts)


def _expand(blob: bytes, prefix: str, depth: int, limits: ArchiveLimits, budget: _Budget) -> None:
    try:
        archive = zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile as exc:
        where = f" ({prefix.rstrip('/')})" if prefix else ""
        raise ArchiveError(f"artifact is not a valid zip archive{where}") from exc
    with archive:
        infos = [i for i in archive.infolist() if not i.is_dir()]
        budget.members += len(infos)
        if budget.members > limits.max_members:
            raise ArchiveError(f"archive has more than {limits.max_members} members")
        declared = sum(i.file_size for i in infos)
        if budget.total + declared > limits.max_total_bytes:
            raise ArchiveError(f"archive expands beyond {limits.max_total_bytes} bytes")
        for info in infos:
            name = prefix + _safe_name(info.filename)
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise ArchiveError(f"symlink in archive: {info.filename!r}")
            if info.compress_size and info.file_size / info.compress_size > limits.max_ratio:
                raise ArchiveError(f"suspicious compression ratio for {info.filename!r}")
            # Declared sizes can lie: enforce limits on the bytes actually produced.
            with archive.open(info) as handle:
                data = handle.read(limits.max_member_bytes + 1)
            if len(data) > limits.max_member_bytes:
                raise ArchiveError(f"member {info.filename!r} exceeds {limits.max_member_bytes} bytes")
            budget.total += len(data)
            if budget.total > limits.max_total_bytes:
                raise ArchiveError("archive exceeds the uncompressed size limit")
            if name.lower().endswith(".zip") and depth + 1 < MAX_NESTING:
                _expand(data, name + "/", depth + 1, limits, budget)
            else:
                budget.out.append(Member(name, data))


def extract(blob: bytes, limits: ArchiveLimits) -> list[Member]:
    budget = _Budget()
    _expand(blob, "", 0, limits, budget)
    return budget.out
