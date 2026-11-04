"""Finding lifecycle (plan section 9): allowed transitions, guards and close conditions."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.authorization.policy import Cap, can
from sscc.domain import FIX_EVIDENCE_TYPES, EvidenceType, FindingStatus
from sscc.identity.principal import Principal
from sscc.models import Evidence, Finding

S = FindingStatus


@dataclass(frozen=True)
class Rule:
    to: FindingStatus
    cap: Cap
    requires_confirm: bool = False
    requires_reason: bool = False


# Transitions reachable through POST /transition. Assign, retest and exception decisions have their own
# endpoints (they carry extra data) and are listed in ENDPOINT_TRANSITIONS for documentation/tests.
MANUAL_TRANSITIONS: dict[FindingStatus, tuple[Rule, ...]] = {
    S.NEW: (Rule(S.TRIAGE, Cap.TRIAGE),),
    S.TRIAGE: (),
    S.ASSIGNED: (
        Rule(S.IN_REMEDIATION, Cap.UPDATE_REMEDIATION),
        Rule(S.TRIAGE, Cap.TRIAGE, requires_reason=True),
    ),
    S.IN_REMEDIATION: (Rule(S.TRIAGE, Cap.TRIAGE, requires_reason=True),),
    S.READY_FOR_RETEST: (
        Rule(S.CLOSED, Cap.CLOSE, requires_confirm=True, requires_reason=True),
        Rule(S.IN_REMEDIATION, Cap.UPDATE_REMEDIATION, requires_reason=True),
    ),
    S.CLOSED: (Rule(S.REOPENED, Cap.TRIAGE, requires_confirm=True, requires_reason=True),),
    S.REOPENED: (Rule(S.TRIAGE, Cap.TRIAGE),),
    S.FALSE_POSITIVE: (Rule(S.TRIAGE, Cap.TRIAGE, requires_confirm=True, requires_reason=True),),
    S.RISK_ACCEPTED: (Rule(S.TRIAGE, Cap.TRIAGE, requires_confirm=True, requires_reason=True),),
    S.DUPLICATE: (),
    S.INVALIDATED: (),
}

ENDPOINT_TRANSITIONS: dict[str, tuple[set[FindingStatus], FindingStatus]] = {
    "assign": ({S.NEW, S.TRIAGE, S.REOPENED, S.ASSIGNED, S.IN_REMEDIATION}, S.ASSIGNED),
    "retest": ({S.IN_REMEDIATION}, S.READY_FOR_RETEST),
    "exception": ({S.NEW, S.TRIAGE, S.ASSIGNED, S.IN_REMEDIATION, S.REOPENED}, S.TRIAGE),
}

# Exceptions may be requested while the finding is open; approval moves it to the exception state.
EXCEPTION_SOURCE_STATUSES = ENDPOINT_TRANSITIONS["exception"][0]
CLOSE_REASON_MIN = 10


def find_rule(current: str, target: str) -> Rule | None:
    for rule in MANUAL_TRANSITIONS.get(FindingStatus(current), ()):
        if rule.to == target:
            return rule
    return None


def allowed_transitions(principal: Principal, finding: Finding) -> list[str]:
    return [
        rule.to.value
        for rule in MANUAL_TRANSITIONS.get(FindingStatus(finding.status), ())
        if can(principal, rule.cap, finding.application_id, finding)
    ]


def close_blockers(session: Session, finding: Finding) -> list[str]:
    """Every unmet close condition (plan 9.3). Empty list == closable (by a Security Admin)."""
    blockers: list[str] = []
    if finding.status != S.READY_FOR_RETEST:
        blockers.append("Finding must be in Ready for Retest")
    evidence = session.scalars(select(Evidence).where(Evidence.finding_id == finding.id)).all()
    if not any(e.type in FIX_EVIDENCE_TYPES for e in evidence):
        blockers.append("Fix evidence required (PR, commit, deployment or configuration)")
    if not finding.ready_for_retest_at or not finding.ready_for_retest_by:
        blockers.append("Ready for Retest submitter and time must be recorded")
    retest_ok = any(
        e.type in (EvidenceType.SCANNER_RETEST, EvidenceType.MANUAL_VERIFICATION)
        and e.result == "passed"
        and finding.ready_for_retest_at is not None
        and e.created_at >= finding.ready_for_retest_at
        for e in evidence
    )
    if not retest_ok:
        blockers.append(
            "Passing scanner retest or Security/IT manual verification after Ready for Retest required"
        )
    return blockers
