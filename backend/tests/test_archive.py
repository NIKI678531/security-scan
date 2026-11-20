"""Archive extraction hardening and fingerprint stability (plan 7.2, 19.5)."""

from __future__ import annotations

import io
import stat
import zipfile

import pytest

from sscc.ingestion import archive

LIMITS = archive.ArchiveLimits(max_members=10, max_total_bytes=1_000_000, max_ratio=50)


def _zip(entries: dict[str, bytes], symlink: str | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
        if symlink:
            info = zipfile.ZipInfo(symlink)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(info, "/etc/passwd")
    return buf.getvalue()


@pytest.mark.parametrize("name", ["../evil.json", "a/../../evil.json", "/abs/path.json", "C:/win.json"])
def test_path_traversal_and_absolute_paths_rejected(name: str) -> None:
    with pytest.raises(archive.ArchiveError):
        archive.extract(_zip({name: b"{}"}), LIMITS)


def test_zip_bomb_ratio_rejected() -> None:
    with pytest.raises(archive.ArchiveError, match="ratio|exceeds|expands"):
        archive.extract(_zip({"bomb.json": b"0" * 900_000}), LIMITS)


def test_too_many_members_rejected() -> None:
    with pytest.raises(archive.ArchiveError, match="members"):
        archive.extract(_zip({f"f{i}.json": b"{}" for i in range(11)}), LIMITS)


def test_symlink_rejected() -> None:
    with pytest.raises(archive.ArchiveError, match="symlink"):
        archive.extract(_zip({"ok.json": b"{}"}, symlink="link.json"), LIMITS)


def test_not_a_zip() -> None:
    with pytest.raises(archive.ArchiveError, match="valid zip"):
        archive.extract(b"not a zip", LIMITS)


def test_valid_archive_extracts() -> None:
    members = archive.extract(_zip({"./dir/a.sarif": b"{}", "b.json": b"[]"}), LIMITS)
    assert sorted(m.path for m in members) == ["b.json", "dir/a.sarif"]
