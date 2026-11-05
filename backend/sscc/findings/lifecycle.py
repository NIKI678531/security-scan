"""Low-level, audited mutations shared by the API services and the ingestion engine."""

from __future__ import annotations

from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.context import request_id_var
from sscc.identity.principal import Principal
from sscc.models import Finding, StatusHistory


def change_status(
    session: Session, finding: Finding, to_status: str, actor: Principal, reason: str | None
) -> None:
    from_status = finding.status
    if from_status == to_status:
        return
    finding.status = to_status
    session.add(
        StatusHistory(
            finding_id=finding.id,
            from_status=from_status,
            to_status=to_status,
            actor=actor.label(),
            reason=reason,
            request_id=request_id_var.get(),
        )
    )
    audit.record(
        session,
        actor,
        "finding.status_changed",
        "finding",
        finding.id,
        application_id=finding.application_id,
        details={"from": from_status, "to": to_status, "reason": reason},
    )


def snapshot(finding: Finding) -> dict[str, object]:
    """Business-relevant state used for audit before/after digests."""
    return {
        "status": finding.status,
        "business_priority": finding.business_priority,
        "fix_clock_started_at": finding.fix_clock_started_at,
        "ack_due_at": finding.ack_due_at,
        "fix_due_at": finding.fix_due_at,
        "duplicate_of_id": finding.duplicate_of_id,
        "risk_accepted_until": finding.risk_accepted_until,
        "closed_at": finding.closed_at,
    }
