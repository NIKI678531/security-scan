"""Spec 0011 §知识库: matching order CVE → Rule → component → template, fallback, bilingual entries."""

from __future__ import annotations

from sscc.knowledge import kb


def test_every_entry_is_bilingual_and_loads() -> None:
    entries = kb.load()
    assert len(entries) >= 30
    for entry in entries.values():
        for text in (entry.name, entry.summary, entry.risk, entry.fix):
            assert text["zh-CN"] and text["en"]


def test_cve_wins_and_inserts_versions() -> None:
    e = kb.explain(
        lang="zh-CN",
        finding_type="dependency",
        rule_id="CVE-2024-28219",
        cve="CVE-2024-28219",
        category=None,
        package="pillow",
        package_version="10.2.0",
        fixed_version="10.3.0",
    )
    assert e.source == "kb" and e.kb_key == "CVE-2024-28219"
    assert "10.2.0" in (e.summary or "")
    assert "10.3.0" in e.acceptance
    assert e.references == ["https://nvd.nist.gov/vuln/detail/CVE-2024-28219"]


def test_semgrep_registry_id_matches_by_last_segment() -> None:
    e = kb.explain(
        lang="en",
        finding_type="sast",
        rule_id="python.lang.security.audit.formatted-sql-query.formatted-sql-query",
        cve=None,
        category=None,
        package=None,
        package_version=None,
        fixed_version=None,
    )
    assert e.kb_key == "formatted-sql-query"
    assert e.name == "SQL built by string formatting"


def test_unknown_dependency_uses_template_and_unknown_rule_falls_back() -> None:
    dep = kb.explain(
        lang="en",
        finding_type="dependency",
        rule_id="CVE-2099-0001",
        cve="CVE-2099-0001",
        category=None,
        package="leftpad",
        package_version="1.0.0",
        fixed_version="1.0.1",
    )
    assert dep.source == "template" and "leftpad" in (dep.name or "")
    other = kb.explain(
        lang="zh-CN",
        finding_type="dast",
        rule_id="10098",
        cve=None,
        category=None,
        package=None,
        package_version=None,
        fixed_version=None,
    )
    assert other.source == "fallback" and other.summary is None


def test_only_well_formed_cves_get_links() -> None:
    assert kb.safe_cve("CVE-2024-6345") == "CVE-2024-6345"
    assert kb.safe_cve('CVE-2024-6345" onclick=x') is None
    assert kb.safe_cve("javascript:alert(1)") is None


def test_language_negotiation_defaults_to_chinese() -> None:
    assert kb.lang_of(None) == "zh-CN"
    assert kb.lang_of("en-GB,en;q=0.9") == "en"
    assert kb.lang_of("fr") == "zh-CN"
