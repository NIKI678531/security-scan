"""Audited, idempotent recompute for the built-in spec 0003 SLA policy."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from uuid import uuid4

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.context import request_id_var
from sscc.domain import OPEN_STATUSES, FindingStatus
from sscc.findings.sla import BusinessCalendar, compute_deadlines
from sscc.identity.principal import Principal
from sscc.models import Finding, StatusHistory

OPERATOR = Principal(oid="cli", name="SLA policy recompute (CLI)")
POLICY_ID = "C1/H5/M15/L30-hk-business-days"


@dataclass
class RecomputeReport:
    applied: bool
    changed: list[int] = field(default_factory=list)
    unchanged: list[int] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def _recover_clock_start(session: Session, finding: Finding) -> datetime | None:
    if finding.fix_clock_started_at is not None:
        return finding.fix_clock_started_at
    initial = finding.confirmed_at if finding.finding_type == "ai_review" else finding.first_seen_at
    reset = session.scalars(
        select(StatusHistory)
        .where(
            StatusHistory.finding_id == finding.id,
            or_(
                StatusHistory.to_status == FindingStatus.REOPENED,
                and_(
                    StatusHistory.from_status == FindingStatus.RISK_ACCEPTED,
                    StatusHistory.to_status == FindingStatus.TRIAGE,
                ),
            ),
        )
        .order_by(StatusHistory.created_at.desc(), StatusHistory.id.desc())
        .limit(1)
    ).first()
    return reset.created_at if reset is not None else initial


def recompute_sla_policy(session: Session, *, apply: bool) -> RecomputeReport:
    """Recompute open Findings only. Dry-run uses the real mutation path then rolls the transaction back."""
    report = RecomputeReport(applied=apply)
    calendar = BusinessCalendar.load(session)
    previous_request_id = request_id_var.get()
    token = None
    if previous_request_id is None:
        token = request_id_var.set(f"cli-sla-{uuid4()}")
    try:
        findings = session.scalars(
            select(Finding).where(Finding.status.in_(OPEN_STATUSES)).order_by(Finding.id)
        ).all()
        for finding in findings:
            before = {
                "fix_clock_started_at": finding.fix_clock_started_at,
                "fix_due_at": finding.fix_due_at,
            }
            start = _recover_clock_start(session, finding)
            finding.fix_clock_started_at = start
            _, policy_due = compute_deadlines(finding, calendar)
            if finding.fix_due_at is None:
                finding.fix_due_at = policy_due
            elif policy_due is not None:
                finding.fix_due_at = min(finding.fix_due_at, policy_due)
            after = {
                "fix_clock_started_at": finding.fix_clock_started_at,
                "fix_due_at": finding.fix_due_at,
            }
            if before == after:
                report.unchanged.append(finding.id)
                continue
            report.changed.append(finding.id)
            audit.record(
                session,
                OPERATOR,
                "finding.sla_recomputed",
                "finding",
                finding.id,
                application_id=finding.application_id,
                before=before,
                after=after,
                details={"policy": POLICY_ID},
            )
        if apply:
            session.commit()
        else:
            session.rollback()
        return report
    finally:
        if token is not None:
            request_id_var.reset(token)

