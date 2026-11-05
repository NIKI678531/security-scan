"""Built-in SLA policy recompute (spec 0003)."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.findings.holidays import HK_GENERAL_HOLIDAYS
from sscc.findings.sla import BusinessCalendar
from sscc.findings.sla_recompute import recompute_sla_policy
from sscc.models import AuditEvent, Finding, StatusHistory
from tests.conftest import utc

CAL = BusinessCalendar(HK_GENERAL_HOLIDAYS)


def _finding(
    session: Session,
    key: str,
    *,
    status: str = "triage",
    priority: str = "high",
    first_seen=utc(2026, 9, 24, 3),
) -> Finding:
    finding = Finding(
        application_id="datafabric2",
        finding_type="sast",
        scanner="semgrep",
        title=key,
        fingerprint=f"recompute-{key}",
        fingerprint_version="t",
        scanner_severity=priority,
        status=status,
        first_seen_at=first_seen,
        last_seen_at=first_seen,
        ack_due_at=CAL.add_business_days(first_seen, 3),
        fix_due_at=first_seen + timedelta(days=30),  # former built-in High policy
    )
    session.add(finding)
    session.flush()
    return finding


def test_recompute_is_dry_run_audited_apply_and_idempotent(registry: Session) -> None:
    opened = _finding(registry, "open")
    closed = _finding(registry, "closed", status="closed")
    closed.closed_at = closed.fix_due_at
    registry.commit()
    original_open_due, original_closed_due = opened.fix_due_at, closed.fix_due_at

    dry = recompute_sla_policy(registry, apply=False)
    assert dry.changed == [opened.id]
    registry.expire_all()
    assert registry.get_one(Finding, opened.id).fix_due_at == original_open_due
    dry_events = registry.scalars(
        select(AuditEvent).where(AuditEvent.action == "finding.sla_recomputed")
    ).all()
    assert dry_events == []

    applied = recompute_sla_policy(registry, apply=True)
    registry.expire_all()
    refreshed = registry.get_one(Finding, opened.id)
    assert applied.changed == [opened.id]
    assert refreshed.fix_clock_started_at == opened.first_seen_at
    assert refreshed.fix_due_at == CAL.add_business_days(opened.first_seen_at, 5)
    assert registry.get_one(Finding, closed.id).fix_due_at == original_closed_due
    event = registry.scalars(
        select(AuditEvent).where(AuditEvent.action == "finding.sla_recomputed")
    ).one()
    assert event.request_id and event.details["policy"] == "C1/H5/M15/L30-hk-business-days"

    again = recompute_sla_policy(registry, apply=True)
    assert again.changed == []


def test_recompute_recovers_latest_reopen_clock(registry: Session) -> None:
    finding = _finding(registry, "reopened", status="reopened")
    reopened_at = utc(2026, 10, 30, 2)
    finding.fix_due_at = reopened_at + timedelta(days=30)  # former policy was anchored to the reopen
    registry.add(
        StatusHistory(
            finding_id=finding.id,
            from_status="closed",
            to_status="reopened",
            actor="system",
            created_at=reopened_at,
        )
    )
    registry.commit()

    recompute_sla_policy(registry, apply=True)
    registry.expire_all()
    refreshed = registry.get_one(Finding, finding.id)
    assert refreshed.fix_clock_started_at == reopened_at
    assert refreshed.fix_due_at == CAL.add_business_days(reopened_at, 5)


def test_recompute_cli_defaults_to_dry_run(registry: Session, capsys) -> None:
    from sscc.worker import main

    assert main(["recompute-sla-policy"]) == 0
    assert '"applied": false' in capsys.readouterr().out

