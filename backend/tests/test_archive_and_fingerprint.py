"""Archive extraction hardening and fingerprint stability (plan 7.2, 19.5)."""

from __future__ import annotations

import io
import stat
import zipfile

import pytest

from sscc import samples
from sscc.ingestion import archive
from sscc.ingestion.fingerprint import FingerprintScope, compute
from sscc.ingestion.parsers.base import ParseContext
from sscc.ingestion.parsers.json_tools import ZapJsonParser
from sscc.ingestion.parsers.sarif import SarifParser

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


# --------------------------------------------------------------------------- fingerprints

SCOPE = FingerprintScope("datafabric2", 812345678, None)


def _semgrep(results: list[tuple[str, str, int, str]]) -> list:  # type: ignore[type-arg]
    doc = samples.semgrep_sarif(results)
    return SarifParser().parse(doc, ParseContext("s.sarif", b"k", {})).observations


def test_sast_fingerprint_stable_when_code_moves_lines() -> None:
    rule, path, line, snippet = samples.SEMGREP_RESULTS[0]
    before = _semgrep([(rule, path, line, snippet)])[0]
    after = _semgrep([(rule, path, line + 40, snippet)])[0]
    assert compute(before, SCOPE) == compute(after, SCOPE)


def test_sast_fingerprint_differs_by_file_and_snippet() -> None:
    rule, path, line, snippet = samples.SEMGREP_RESULTS[0]
    base = compute(_semgrep([(rule, path, line, snippet)])[0], SCOPE)
    assert compute(_semgrep([(rule, "other.py", line, snippet)])[0], SCOPE) != base
    assert compute(_semgrep([(rule, path, line, snippet + " -- changed")])[0], SCOPE) != base


def test_fingerprint_is_repository_scoped() -> None:
    obs = _semgrep(samples.SEMGREP_RESULTS[:1])[0]
    assert compute(obs, SCOPE) != compute(obs, FingerprintScope("datafabric2", 999, None))


def test_dast_fingerprint_separates_environments() -> None:
    obs = ZapJsonParser().parse(samples.zap_json(), ParseContext("z.json", b"k", {})).observations[0]
    uat = compute(obs, FingerprintScope("datafabric2", 1, "UAT"))
    prod = compute(obs, FingerprintScope("datafabric2", 1, "Production"))
    assert uat != prod


def test_dast_fingerprint_ignores_volatile_ids_in_path() -> None:
    alerts = [{**samples.ZAP_ALERTS[0], "instances": [("GET", "/datasets/1", "")]}]
    alerts2 = [{**samples.ZAP_ALERTS[0], "instances": [("GET", "/datasets/2", "")]}]
    a = ZapJsonParser().parse(samples.zap_json(alerts), ParseContext("z", b"k", {})).observations[0]
    b = ZapJsonParser().parse(samples.zap_json(alerts2), ParseContext("z", b"k", {})).observations[0]
    scope = FingerprintScope("datafabric2", 1, "UAT")
    assert compute(a, scope) == compute(b, scope)


def test_placeholder_fingerprints_do_not_merge_distinct_results() -> None:
    """Semgrep OSS without login writes matchBasedId/v1 = "requires login" for every result (datafabric2)."""
    rule, path, line, snippet = samples.SEMGREP_RESULTS[0]
    doc = samples.semgrep_sarif(
        [(rule, path, line, snippet), (rule, path, line + 120, snippet + " # other call")]
    )
    for result in doc["runs"][0]["results"]:
        result["fingerprints"] = {"matchBasedId/v1": "requires login"}
    first, second = SarifParser().parse(doc, ParseContext("s.sarif", b"k", {})).observations
    assert compute(first, SCOPE) != compute(second, SCOPE)
