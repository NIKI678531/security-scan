"""Defensive extraction of GitHub artifact archives (zip bombs, path traversal, symlinks)."""

from __future__ import annotations

import io
import stat
import zipfile
from dataclasses import dataclass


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


def _safe_name(name: str) -> str:
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or (len(normalized) > 1 and normalized[1] == ":"):
        raise ArchiveError(f"absolute path in archive: {name!r}")
    parts = [p for p in normalized.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise ArchiveError(f"path traversal in archive: {name!r}")
    return "/".join(parts)


def extract(blob: bytes, limits: ArchiveLimits) -> list[Member]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile as exc:
        raise ArchiveError("artifact is not a valid zip archive") from exc
    with archive:
        infos = [i for i in archive.infolist() if not i.is_dir()]
        if len(infos) > limits.max_members:
            raise ArchiveError(f"archive has {len(infos)} members (limit {limits.max_members})")
        declared = sum(i.file_size for i in infos)
        if declared > limits.max_total_bytes:
            raise ArchiveError(f"archive expands to {declared} bytes (limit {limits.max_total_bytes})")
        members: list[Member] = []
        total = 0
        for info in infos:
            name = _safe_name(info.filename)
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
            total += len(data)
            if total > limits.max_total_bytes:
                raise ArchiveError("archive exceeds the uncompressed size limit")
            members.append(Member(name, data))
        return members
