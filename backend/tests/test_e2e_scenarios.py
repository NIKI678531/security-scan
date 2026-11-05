"""End-to-end scenarios from plan 19.3 (ingestion -> findings -> workflow), run through production code."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from sscc import samples
from sscc.domain import DQStatus, FindingStatus
from sscc.findings.service import FindingService
from sscc.findings.sweeps import run_sweep
from sscc.ingestion.parsers.sarif import SarifParser
from sscc.ingestion.pipeline import Pipeline
from sscc.models import (
    Evidence,
    ExceptionRequest,
    Finding,
    Notification,
    Observation,
    ObservationCorrection,
    ScanRun,
)
from sscc.schemas import (
    EvidenceRequest,
    ExceptionCreateRequest,
    ExceptionDecisionRequest,
    RetestRequest,
    TransitionRequest,
)
from sscc.seed import WF_CI, WF_UAT
from sscc.timeutil import frozen_time
from tests.conftest import Importer, persona, utc

SQL = samples.SEMGREP_RESULTS[0]


def count(session, model) -> int:  # type: ignore[no-untyped-def]
    return session.scalar(select(func.count(model.id)))


def test_1_new_run_creates_findings(importer: Importer) -> None:
    run = importer.ci(utc(2026, 10, 5), samples.SEMGREP_RESULTS)
    s = importer.session
    assert run.dq_status == DQStatus.PASSED
    assert run.raw_record_count == run.imported_observation_count == 13 + len(samples.TRIVY_VULNS)
    assert count(s, Finding) == 13 + len(samples.TRIVY_VULNS)
    assert all(f.status == FindingStatus.NEW for f in s.scalars(select(Finding)))


def test_2_next_day_same_issue_only_adds_observation(importer: Importer) -> None:
    importer.ci(utc(2026, 10, 5), [SQL])
    importer.ci(utc(2026, 10, 6), [(SQL[0], SQL[1], SQL[2] + 7, SQL[3])])  # code moved, same issue
    s = importer.session
    sast = s.scalars(select(Finding).where(Finding.finding_type == "sast")).all()
    assert len(sast) == 1
    assert sast[0].observation_count == 2
    assert sast[0].last_seen_at == utc(2026, 10, 6)


def _start_fix_retest(s, finding: Finding, when) -> None:  # type: ignore[no-untyped-def]
    """Security/IT triages; the Application Owner starts remediation, adds fix evidence, asks for retest."""
    admin, owner = persona(s, "sec-admin"), persona(s, "df2-owner")
    with frozen_time(when):
        FindingService(s, admin).transition(
            finding.id, TransitionRequest(row_version=finding.row_version, to_status="triage")
        )
        s.commit()
        s.refresh(finding)
        FindingService(s, owner).transition(
            finding.id, TransitionRequest(row_version=finding.row_version, to_status="in_remediation")
        )
        s.commit()
        svc = FindingService(s, owner)
        svc.add_evidence(
            finding.id,
            EvidenceRequest(type="pull_request", uri="https://github.com/csop-ai/datafabric2/pull/1"),
        )
        s.commit()
        s.refresh(finding)
        svc.request_retest(
            finding.id, RetestRequest(row_version=finding.row_version, comment="fixed", confirm=True)
        )
        s.commit()


def test_3_fix_retest_and_close(importer: Importer) -> None:
    s = importer.session
    importer.ci(utc(2026, 10, 5), [SQL])
    finding = s.scalars(select(Finding).where(Finding.finding_type == "sast")).one()
    _start_fix_retest(s, finding, utc(2026, 10, 5, 6))
    assert finding.status == FindingStatus.READY_FOR_RETEST

    admin = persona(s, "sec-admin")
    s.refresh(finding)
    with pytest.raises(Exception, match="422"):
        FindingService(s, admin).transition(
            finding.id,
            TransitionRequest(
                row_version=finding.row_version, to_status="closed", reason="looks fixed to me", confirm=True
            ),
        )
    s.rollback()

    importer.ci(utc(2026, 10, 7), [])  # Semgrep ran and no longer reports it
    retest = s.scalars(
        select(Evidence).where(Evidence.finding_id == finding.id, Evidence.type == "scanner_retest")
    ).one()
    assert retest.result == "passed"
    s.refresh(finding)
    assert finding.status == FindingStatus.READY_FOR_RETEST  # never auto-closed

    owner = persona(s, "df2-owner")
    with pytest.raises(Exception, match="403"):
        FindingService(s, owner).transition(
            finding.id,
            TransitionRequest(
                row_version=finding.row_version,
                to_status="closed",
                reason="owner tries to close",
                confirm=True,
            ),
        )
    s.rollback()
    s.refresh(finding)
    with frozen_time(utc(2026, 10, 7, 8)):
        FindingService(s, admin).transition(
            finding.id,
            TransitionRequest(
                row_version=finding.row_version,
                to_status="closed",
                reason="Scanner retest passed on main",
                confirm=True,
            ),
        )
        s.commit()
    assert finding.status == FindingStatus.CLOSED and finding.closed_by


def test_4_closed_finding_reappears_and_reopens(importer: Importer) -> None:
    test_3_fix_retest_and_close(importer)
    s = importer.session
    importer.ci(utc(2026, 10, 12), [SQL])
    finding = s.scalars(select(Finding).where(Finding.finding_type == "sast")).one()
    assert finding.status == FindingStatus.REOPENED
    assert finding.reopen_count == 1
    assert finding.closed_at is None
    assert count(s, Finding) == 1 + len(samples.TRIVY_VULNS)  # same Finding, history preserved


def test_5_risk_accepted_expires_back_to_triage(importer: Importer) -> None:
    s = importer.session
    importer.ci(utc(2026, 10, 5), [SQL])
    finding = s.scalars(select(Finding).where(Finding.finding_type == "sast")).one()
    owner, admin = persona(s, "df2-owner"), persona(s, "sec-admin")
    with frozen_time(utc(2026, 10, 6)):
        FindingService(s, owner).request_exception(
            finding.id,
            ExceptionCreateRequest(
                row_version=finding.row_version,
                type="risk_accepted",
                reason="Compensating control in place",
                expires_on=date(2026, 10, 20),
                confirm=True,
            ),
        )
        s.commit()
        exc = s.scalars(select(ExceptionRequest)).one()
        FindingService(s, admin).decide_exception(
            exc.id,
            ExceptionDecisionRequest(
                row_version=exc.row_version, decision="approve", comment="Security approves", confirm=True
            ),
        )
        s.commit()
        assert finding.status != FindingStatus.RISK_ACCEPTED  # owner approval still missing
        s.refresh(exc)
        FindingService(s, owner).decide_exception(
            exc.id,
            ExceptionDecisionRequest(
                row_version=exc.row_version, decision="approve", comment="owner ok", confirm=True
            ),
        )
        s.commit()
    s.refresh(finding)
    assert finding.status == FindingStatus.RISK_ACCEPTED
    with frozen_time(utc(2026, 10, 21)):
        run_sweep(s)
    s.refresh(finding)
    assert finding.status == FindingStatus.TRIAGE
    assert finding.risk_accepted_until is None


def test_6_missing_artifact_is_not_zero_findings(importer: Importer) -> None:
    # The Claude review job ran but nothing was uploaded.
    run = importer.daily(utc(2026, 10, 5), {})
    assert run.dq_status == DQStatus.MISSING_ARTIFACT
    assert run.imported_observation_count is None and run.raw_record_count is None
    # Only the copies of the CD reports arrived; the penetration report is required because its job ran.
    copies = {
        "daily-uat-static-security-report": importer.ci_package(),
        "daily-uat-dynamic-security-report": samples.zip_files(samples.dynamic_security_report()),
    }
    run2 = importer.daily(utc(2026, 10, 6), copies)
    assert run2.dq_status == DQStatus.MISSING_ARTIFACT
    assert "daily-uat-penetration-test-report" in run2.dq_messages[0]["message"]
    assert count(importer.session, Observation) == 0


def test_6b_gated_daily_run_is_not_applicable(importer: Importer) -> None:
    """No PRD release in the last 24h: Daily skips its jobs - nothing missing, nothing counted."""
    run = importer.daily(utc(2026, 10, 5), {}, ran=False)
    assert run.dq_status == DQStatus.NOT_APPLICABLE
    assert run.ingest_status == "skipped"
    assert run.imported_observation_count is None


def test_6c_unknown_job_outcomes_never_mean_nothing_expected(importer: Importer) -> None:
    run = importer.run(WF_UAT, {}, utc(2026, 10, 5), event="schedule")  # jobs unknown
    assert run.dq_status == DQStatus.MISSING_ARTIFACT


def test_7_unsupported_schema_quarantined_and_replay_is_idempotent(importer: Importer) -> None:
    s = importer.session
    run = importer.run(
        WF_CI,
        {
            "ci-security-reports-package": importer.ci_package([SQL]),
            "mystery": samples.zip_files({"mystery.json": {"tool": "unknown", "rows": [1]}}),
        },
        utc(2026, 10, 5),
    )
    assert run.dq_status == DQStatus.UNSUPPORTED_SCHEMA
    assert any(m["code"] == "artifact.unregistered" for m in run.dq_messages)
    assert count(s, Observation) == 0 and count(s, Finding) == 0

    good = importer.ci(utc(2026, 10, 6), [SQL])
    pipeline = Pipeline(s, importer.pipeline.settings, importer.pipeline.blobstore)
    before = count(s, Observation)
    pipeline.process_run(good, replay_reason="idempotency check")
    pipeline.process_run(good, replay_reason="idempotency check")
    assert count(s, Observation) == before
    assert good.dq_status == DQStatus.PASSED


def test_7b_parser_upgrade_replay_supersedes_without_duplicates(importer: Importer, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    s = importer.session
    run = importer.ci(utc(2026, 10, 5), [SQL])
    finding = s.scalars(select(Finding).where(Finding.finding_type == "sast")).one()
    assert finding.observation_count == 1
    monkeypatch.setattr(SarifParser, "version", "9.9.9")
    Pipeline(s, importer.pipeline.settings, importer.pipeline.blobstore).process_run(
        run, replay_reason="parser fix"
    )
    s.refresh(finding)
    assert finding.observation_count == 1
    assert count(s, ObservationCorrection) == 1 + len(samples.TRIVY_VULNS)
    assert run.imported_observation_count == 1 + len(samples.TRIVY_VULNS)


def test_pr_branch_is_preliminary_then_linked_on_default_branch(importer: Importer) -> None:
    s = importer.session
    importer.ci(utc(2026, 10, 5), [SQL], branch="feature/x", event="pull_request")
    assert count(s, Finding) == 0
    assert s.scalar(select(func.count(Observation.id)).where(Observation.is_preliminary)) > 0
    importer.ci(utc(2026, 10, 6), [SQL])
    finding = s.scalars(select(Finding).where(Finding.finding_type == "sast")).one()
    assert finding.observation_count == 2  # preliminary sighting linked + official one


def test_dast_findings_bind_environment(importer: Importer) -> None:
    s = importer.session
    importer.cd(utc(2026, 10, 5))
    dast = s.scalars(select(Finding).where(Finding.finding_type == "dast")).all()
    assert dast and all(f.environment_id is not None for f in dast)


def test_ai_review_findings_wait_for_confirmation_before_fix_clock(importer: Importer) -> None:
    s = importer.session
    importer.cd(utc(2026, 10, 5))
    ai = s.scalars(select(Finding).where(Finding.finding_type == "ai_review")).all()
    assert len(ai) == 3
    assert all(f.fix_due_at is None and f.ack_due_at is not None for f in ai)


def test_10_duplicate_import_of_same_run_does_not_duplicate(importer: Importer) -> None:
    s = importer.session
    importer.ci(utc(2026, 10, 5), [SQL], run_id=777)
    importer.ci(utc(2026, 10, 5), [SQL], run_id=777)
    assert s.scalar(select(func.count(ScanRun.id))) == 1
    assert count(s, Observation) == 1 + len(samples.TRIVY_VULNS)


def test_four_eyes_false_positive(importer: Importer) -> None:
    s = importer.session
    importer.ci(utc(2026, 10, 5), [SQL])
    finding = s.scalars(select(Finding).where(Finding.finding_type == "sast")).one()
    admin = persona(s, "sec-admin")
    FindingService(s, admin).request_exception(
        finding.id,
        ExceptionCreateRequest(
            row_version=finding.row_version,
            type="false_positive",
            reason="Table name comes from a constant enum",
            confirm=True,
        ),
    )
    s.commit()
    exc = s.scalars(select(ExceptionRequest)).one()
    with pytest.raises(Exception, match="403"):
        FindingService(s, admin).decide_exception(
            exc.id,
            ExceptionDecisionRequest(
                row_version=exc.row_version, decision="approve", comment="self approval", confirm=True
            ),
        )


def test_sla_sweep_notifies_overdue_once(importer: Importer) -> None:
    s = importer.session
    importer.ci(utc(2026, 10, 5), [SQL])
    with frozen_time(utc(2026, 10, 5) + timedelta(days=40)):
        run_sweep(s)
        first = count(s, Notification)
        run_sweep(s)
    assert count(s, Notification) == first  # dedupe: unchanged state never re-sends


# --------------------------------------------------------------------------- datafabric2 input contract


def test_ci_nested_package_is_expanded_and_html_never_counted(importer: Importer) -> None:
    run = importer.ci(utc(2026, 10, 5), samples.SEMGREP_RESULTS)
    assert run.dq_status == DQStatus.PASSED
    assert run.imported_observation_count == 13 + len(samples.TRIVY_VULNS)
    parses = {p.file_path: p for a in run.artifacts for p in a.parses}
    assert parses["ci-security-reports.zip/ci-security-reports/semgrep-results.sarif"].parsed_count == 13
    assert (
        parses["ci-security-reports.zip/ci-security-reports/static-security-summary.html"].status == "ignored"
    )


def test_cd_static_copy_is_archived_not_double_counted(importer: Importer) -> None:
    s = importer.session
    importer.ci(utc(2026, 10, 5), [SQL])
    before = count(s, Observation)
    cd = importer.cd(utc(2026, 10, 5, 8), ai=[])
    copy = next(a for a in cd.artifacts if a.name == "ci-static-security-reports")
    assert copy.parses and copy.parses[0].status == "ignored"
    assert "copy of CI Security Build Pipeline" in copy.parses[0].messages[0]["message"]
    sast_obs = s.scalar(
        select(func.count(Observation.id)).where(
            Observation.scan_run_id == cd.id, Observation.finding_type == "sast"
        )
    )
    assert sast_obs == 0
    assert count(s, Observation) == before + 6  # ZAP instances only (no AI findings in this review)


def test_zap_marker_disagreement_is_data_quality_failed(importer: Importer) -> None:
    run = importer.cd(utc(2026, 10, 5), tamper_marker=True)
    assert run.dq_status == DQStatus.FAILED
    assert any(m["code"] == "summary.mismatch" for m in run.dq_messages)
    assert count(importer.session, Observation) == 0


def test_claude_review_not_completed_is_a_warning_not_zero(importer: Importer) -> None:
    run = importer.cd(utc(2026, 10, 5), review_status="skipped")
    assert run.dq_status == DQStatus.PASSED_WITH_WARNINGS
    assert any(m["code"] == "ai.not_completed" for m in run.dq_messages)


def test_suppressed_semgrep_results_are_tracked_and_flagged(importer: Importer) -> None:
    s = importer.session
    run = importer.run(
        WF_CI, {"ci-security-reports-package": importer.ci_package([SQL], suppressed=True)}, utc(2026, 10, 5)
    )
    assert run.dq_status == DQStatus.PASSED_WITH_WARNINGS
    assert any(m["code"] == "results.suppressed_in_source" for m in run.dq_messages)
    obs = s.scalars(select(Observation).where(Observation.finding_type == "sast")).one()
    assert obs.evidence["suppressed_in_source"] is True
    assert s.scalars(select(Finding).where(Finding.finding_type == "sast")).one().status == FindingStatus.NEW
