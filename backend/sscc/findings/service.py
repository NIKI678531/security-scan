"""Finding workflow operations (plan 9, 10, 12.7). Every write: authorise -> version check -> guard ->
mutate -> status/priority history -> audit -> notifications, in one transaction."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime, time, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.authorization.policy import Cap, can, forbidden, not_found, require, require_view
from sscc.domain import (
    FIX_EVIDENCE_TYPES,
    OPEN_STATUSES,
    SEVERITY_RANK,
    AppRole,
    EvidenceType,
    ExceptionStatus,
    ExceptionType,
    FindingStatus,
    FindingType,
    NotificationEvent,
)
from sscc.findings import states
from sscc.findings.lifecycle import change_status, snapshot
from sscc.findings.sla import BusinessCalendar, apply_deadlines, effective_priority
from sscc.identity.principal import Principal
from sscc.ingestion.engine import active_observation_filter
from sscc.models import (
    Application,
    Assignment,
    Evidence,
    ExceptionDecision,
    ExceptionRequest,
    Finding,
    FindingLink,
    Observation,
    ObservationCorrection,
    Person,
    PriorityChange,
)
from sscc.notifications import service as notify
from sscc.schemas import (
    AssignRequest,
    BulkRequest,
    BulkResult,
    BulkResultItem,
    EvidenceRequest,
    ExceptionCreateRequest,
    ExceptionDecisionRequest,
    MergeRequest,
    PriorityRequest,
    RetestRequest,
    SplitRequest,
    TransitionRequest,
)
from sscc.timeutil import HKT, utcnow

MAX_RISK_ACCEPTANCE_DAYS = 365


def unprocessable(message: str, blockers: list[str] | None = None) -> HTTPException:
    detail: object = {"message": message, "blockers": blockers} if blockers else message
    return HTTPException(422, detail)


def conflict() -> HTTPException:
    return HTTPException(
        status.HTTP_409_CONFLICT, "This finding changed since you opened it. Reload and retry."
    )


class FindingService:
    def __init__(self, session: Session, principal: Principal):
        self.session = session
        self.p = principal

    # ------------------------------------------------------------------ helpers

    def load(self, finding_id: int) -> Finding:
        finding = self.session.get(Finding, finding_id)
        if finding is None:
            raise not_found()
        require_view(self.p, finding.application_id)
        return finding

    def _versioned(self, finding_id: int, row_version: int) -> Finding:
        finding = self.load(finding_id)
        if finding.row_version != row_version:
            raise conflict()
        return finding

    def _calendar(self) -> BusinessCalendar:
        return BusinessCalendar.load(self.session)

    def _app(self, finding: Finding) -> Application:
        return self.session.get_one(Application, finding.application_id)

    def _confirm_ai(self, finding: Finding) -> None:
        """AI Review remediation clock starts when Security/IT confirms the finding (plan 10.2)."""
        if (
            finding.finding_type == FindingType.AI_REVIEW
            and finding.confirmed_at is None
            and self.p.is_security_admin
        ):
            finding.confirmed_at = utcnow()
            apply_deadlines(finding, self._calendar(), previous_priority=None)

    def _acknowledge(self, finding: Finding) -> None:
        if finding.triaged_at is None:
            finding.triaged_at = utcnow()
            finding.triaged_by = self.p.label()

    def _audit(self, finding: Finding, action: str, before: object, details: dict[str, object]) -> None:
        audit.record(
            self.session,
            self.p,
            action,
            "finding",
            finding.id,
            application_id=finding.application_id,
            before=before,
            after=snapshot(finding),
            details=details,
        )

    # ------------------------------------------------------------------ assign

    def assign(self, finding_id: int, req: AssignRequest) -> Finding:
        finding = self._versioned(finding_id, req.row_version)
        require(self.p, Cap.ASSIGN, finding.application_id, finding)
        sources, _ = states.ENDPOINT_TRANSITIONS["assign"]
        if finding.status not in sources:
            raise unprocessable(f"Cannot assign a finding in status {finding.status}")
        before = snapshot(finding)
        now = utcnow()
        for current in self.session.scalars(
            select(Assignment).where(Assignment.finding_id == finding.id, Assignment.ended_at.is_(None))
        ):
            current.ended_at = now
        self.session.add(
            Assignment(
                finding_id=finding.id,
                assignee_oid=req.assignee_oid,
                assignee_name=req.assignee_name,
                assigned_by=self.p.label(),
            )
        )
        if self.session.get(Person, req.assignee_oid) is None:
            self.session.add(Person(entra_oid=req.assignee_oid, display_name=req.assignee_name))
        finding.assignee_oid = req.assignee_oid
        finding.assignee_name = req.assignee_name
        if finding.status in (FindingStatus.NEW, FindingStatus.REOPENED):
            change_status(
                self.session, finding, FindingStatus.TRIAGE, self.p, "Triaged as part of assignment"
            )
        if finding.status == FindingStatus.TRIAGE:
            change_status(self.session, finding, FindingStatus.ASSIGNED, self.p, req.comment)
        self._acknowledge(finding)
        self._confirm_ai(finding)
        self._audit(
            finding, "finding.assigned", before, {"assignee": req.assignee_name, "comment": req.comment}
        )
        return finding

    # ------------------------------------------------------------------ transition

    def transition(self, finding_id: int, req: TransitionRequest) -> Finding:
        finding = self._versioned(finding_id, req.row_version)
        rule = states.find_rule(finding.status, req.to_status)
        if rule is None:
            raise unprocessable(f"Transition {finding.status} -> {req.to_status} is not allowed")
        require(self.p, rule.cap, finding.application_id, finding)
        reason = (req.reason or "").strip()
        if rule.requires_reason and len(reason) < 3:
            raise unprocessable("A reason is required for this transition")
        if rule.requires_confirm and not req.confirm:
            raise unprocessable("This action must be explicitly confirmed")
        before = snapshot(finding)
        target = FindingStatus(req.to_status)

        if target == FindingStatus.CLOSED:
            if len(reason) < states.CLOSE_REASON_MIN:
                raise unprocessable(f"Close reason must be at least {states.CLOSE_REASON_MIN} characters")
            blockers = states.close_blockers(self.session, finding)
            if blockers:
                raise unprocessable("Close conditions not met", blockers)
            finding.closed_at = utcnow()
            finding.closed_by = self.p.label()
            finding.close_reason = reason
        elif target == FindingStatus.TRIAGE:
            self._acknowledge(finding)
            if finding.status == FindingStatus.RISK_ACCEPTED:
                finding.risk_accepted_until = None
        elif target == FindingStatus.IN_REMEDIATION and finding.status == FindingStatus.READY_FOR_RETEST:
            finding.ready_for_retest_at = None
            finding.ready_for_retest_by = None
        elif target == FindingStatus.REOPENED:
            finding.reopen_count += 1
            finding.closed_at = finding.closed_by = finding.close_reason = None
            finding.ready_for_retest_at = finding.ready_for_retest_by = None
            apply_deadlines(finding, self._calendar(), previous_priority=None, clock_start=utcnow())

        change_status(self.session, finding, target, self.p, reason or None)
        self._audit(finding, "finding.transitioned", before, {"to": target.value, "reason": reason})
        return finding

    # ------------------------------------------------------------------ priority

    def set_priority(self, finding_id: int, req: PriorityRequest) -> Finding:
        finding = self._versioned(finding_id, req.row_version)
        require(self.p, Cap.SET_PRIORITY, finding.application_id, finding)
        if finding.status not in OPEN_STATUSES:
            raise unprocessable("Business Priority can only be set on open findings")
        if finding.business_priority == req.priority:
            return finding
        before = snapshot(finding)
        previous = effective_priority(finding)
        self.session.add(
            PriorityChange(
                finding_id=finding.id,
                from_priority=finding.business_priority,
                to_priority=req.priority,
                reason=req.reason,
                actor=self.p.label(),
            )
        )
        finding.business_priority = req.priority
        if finding.finding_type == FindingType.AI_REVIEW and finding.confirmed_at is None:
            finding.confirmed_at = utcnow()
            apply_deadlines(finding, self._calendar(), previous_priority=None)
        else:
            apply_deadlines(finding, self._calendar(), previous_priority=previous)
        if finding.status == FindingStatus.NEW:
            change_status(self.session, finding, FindingStatus.TRIAGE, self.p, "Business Priority set")
        self._acknowledge(finding)
        if SEVERITY_RANK[req.priority] > SEVERITY_RANK[previous]:
            notify.notify_finding(
                self.session,
                NotificationEvent.PRIORITY_RAISED,
                finding,
                self._app(finding),
                headline=f"Business Priority raised {previous} -> {req.priority}",
                window=req.priority,
                include_security=True,
            )
        self._audit(
            finding,
            "finding.priority_changed",
            before,
            {"from": previous, "to": req.priority, "reason": req.reason},
        )
        return finding

    # ------------------------------------------------------------------ evidence

    def add_evidence(self, finding_id: int, req: EvidenceRequest) -> Finding:
        finding = self.load(finding_id)
        require(self.p, Cap.SUBMIT_EVIDENCE, finding.application_id, finding)
        if finding.status == FindingStatus.INVALIDATED:
            raise unprocessable("Invalidated findings do not accept evidence")
        if req.type == EvidenceType.MANUAL_VERIFICATION:
            if not can(self.p, Cap.CLOSE, finding.application_id, finding):
                raise forbidden("Only Security/IT can record manual verification")
            if req.result is None:
                raise unprocessable("Manual verification requires a result (passed/failed)")
        if req.type in FIX_EVIDENCE_TYPES and not req.uri and not req.description:
            raise unprocessable("Provide a link or a description for fix evidence")
        evidence = Evidence(
            finding_id=finding.id,
            type=req.type,
            uri=req.uri,
            description=req.description,
            result=req.result if req.type == EvidenceType.MANUAL_VERIFICATION else None,
            visibility=req.visibility,
            submitted_by=self.p.label(),
            submitted_by_oid=self.p.oid,
            sha256=hashlib.sha256((req.uri or req.description or "").encode()).hexdigest(),
        )
        self.session.add(evidence)
        if req.type == EvidenceType.PULL_REQUEST and req.uri:
            finding.latest_pr_url = req.uri
        if req.type == EvidenceType.COMMIT and req.uri:
            match = re.search(r"/commit/([0-9a-f]{7,40})", req.uri)
            if match:
                finding.latest_commit_sha = match.group(1)
        finding.updated_at = utcnow()  # bumps row_version: concurrent editors must reload
        self.session.flush()
        audit.record(
            self.session,
            self.p,
            "finding.evidence_added",
            "finding",
            finding.id,
            application_id=finding.application_id,
            details={
                "type": req.type,
                "evidence_id": evidence.id,
                "result": req.result,
                "visibility": req.visibility,
            },
        )
        return finding

    # ------------------------------------------------------------------ retest

    def request_retest(self, finding_id: int, req: RetestRequest) -> Finding:
        finding = self._versioned(finding_id, req.row_version)
        require(self.p, Cap.REQUEST_RETEST, finding.application_id, finding)
        if not req.confirm:
            raise unprocessable("Retest requests must be explicitly confirmed")
        if finding.status not in (FindingStatus.ASSIGNED, FindingStatus.IN_REMEDIATION):
            raise unprocessable(f"Cannot request retest from status {finding.status}")
        has_fix = self.session.scalar(
            select(func.count(Evidence.id)).where(
                Evidence.finding_id == finding.id, Evidence.type.in_(FIX_EVIDENCE_TYPES)
            )
        )
        if not has_fix:
            raise unprocessable(
                "Submit fix evidence (PR, commit, deployment or configuration) before requesting retest"
            )
        before = snapshot(finding)
        if finding.status == FindingStatus.ASSIGNED:
            change_status(
                self.session, finding, FindingStatus.IN_REMEDIATION, self.p, "Remediation completed"
            )
        finding.ready_for_retest_at = utcnow()
        finding.ready_for_retest_by = self.p.label()
        change_status(self.session, finding, FindingStatus.READY_FOR_RETEST, self.p, req.comment)
        notify.notify_finding(
            self.session,
            NotificationEvent.READY_FOR_RETEST,
            finding,
            self._app(finding),
            headline="Ready for retest",
            window=finding.ready_for_retest_at.isoformat(),
            include_security=True,
        )
        self._audit(finding, "finding.retest_requested", before, {"comment": req.comment})
        return finding

    # ------------------------------------------------------------------ exceptions

    def request_exception(self, finding_id: int, req: ExceptionCreateRequest) -> Finding:
        finding = self._versioned(finding_id, req.row_version)
        if not req.confirm:
            raise unprocessable("Exception requests must be explicitly confirmed")
        if req.type == ExceptionType.INVALIDATED:
            require(self.p, Cap.INVALIDATE, finding.application_id, finding)
        else:
            require(self.p, Cap.REQUEST_EXCEPTION, finding.application_id, finding)
            if finding.status not in states.EXCEPTION_SOURCE_STATUSES:
                raise unprocessable(f"Exceptions cannot be requested from status {finding.status}")
        pending = self.session.scalar(
            select(func.count(ExceptionRequest.id)).where(
                ExceptionRequest.finding_id == finding.id, ExceptionRequest.status == ExceptionStatus.PENDING
            )
        )
        if pending:
            raise unprocessable("An exception request is already pending for this finding")

        expires_at = None
        if req.type == ExceptionType.RISK_ACCEPTED:
            if req.expires_on is None:
                raise unprocessable("Risk Accepted requires an expiry date")
            today = utcnow().astimezone(HKT).date()
            if req.expires_on <= today or req.expires_on > today + timedelta(days=MAX_RISK_ACCEPTANCE_DAYS):
                raise unprocessable(f"Expiry must be within the next {MAX_RISK_ACCEPTANCE_DAYS} days")
            expires_at = datetime.combine(req.expires_on, time(23, 59, 59), tzinfo=HKT).astimezone(UTC)
        if req.type == ExceptionType.DUPLICATE:
            self._validate_primary(finding, req.duplicate_of_id)

        exc = ExceptionRequest(
            finding_id=finding.id,
            type=req.type,
            reason=req.reason,
            requested_by=self.p.label(),
            requested_by_oid=self.p.oid,
            expires_at=expires_at,
            duplicate_of_id=req.duplicate_of_id if req.type == ExceptionType.DUPLICATE else None,
        )
        self.session.add(exc)
        self.session.flush()
        audit.record(
            self.session,
            self.p,
            "exception.requested",
            "finding",
            finding.id,
            application_id=finding.application_id,
            details={
                "exception_id": exc.id,
                "type": req.type,
                "reason": req.reason,
                "expires_at": expires_at,
            },
        )

        if req.type == ExceptionType.INVALIDATED:
            # Data-error correction by an administrator: recorded as an approved exception immediately.
            self._record_decision(exc, finding, "approve", "security_admin", req.reason)
            self._apply_approved(exc, finding)
        else:
            app = self._app(finding)
            notify.emit(
                self.session,
                NotificationEvent.EXCEPTION_DECISION_NEEDED,
                application=app,
                recipients=notify.platform_recipients(
                    app if req.type == ExceptionType.RISK_ACCEPTED else None
                ),
                subject=f"[SSCC] Decision needed: {req.type.replace('_', ' ')} for {finding.key}",
                body=f"{self.p.name} requested {req.type} for {finding.key} {finding.title}.\n"
                f"Reason: {req.reason}\n\n{notify.finding_link(finding)}",
                window=f"exception:{exc.id}",
                finding=finding,
            )
        finding.updated_at = utcnow()
        return finding

    def _validate_primary(self, finding: Finding, primary_id: int | None) -> Finding:
        if primary_id is None:
            raise unprocessable("Duplicate requires the primary finding")
        if primary_id == finding.id:
            raise unprocessable("A finding cannot duplicate itself")
        primary = self.session.get(Finding, primary_id)
        if primary is None or primary.application_id != finding.application_id:
            raise unprocessable("Primary finding must exist in the same Application")
        if primary.status in (FindingStatus.DUPLICATE, FindingStatus.INVALIDATED):
            raise unprocessable("Primary finding must not itself be Duplicate or Invalidated")
        return primary

    def _decision_role(self, exc: ExceptionRequest, finding: Finding) -> str:
        if exc.type == ExceptionType.RISK_ACCEPTED:
            is_owner = AppRole.OWNER in self.p.app_roles.get(finding.application_id, frozenset())
            if self.p.is_security_admin and exc.security_approved_by is None:
                return "security_admin"
            if is_owner and exc.owner_approved_by is None:
                return "app_owner"
            raise forbidden("You cannot add a further decision to this Risk Acceptance")
        if not self.p.is_security_admin:
            raise forbidden("Only Security/IT can decide this exception")
        return "security_admin"

    def decide_exception(self, exception_id: int, req: ExceptionDecisionRequest) -> ExceptionRequest:
        exc = self.session.get(ExceptionRequest, exception_id)
        if exc is None:
            raise not_found()
        finding = self.load(exc.finding_id)
        if exc.row_version != req.row_version:
            raise conflict()
        if exc.status != ExceptionStatus.PENDING:
            raise unprocessable(f"Exception is already {exc.status}")
        if not req.confirm:
            raise unprocessable("Decisions must be explicitly confirmed")
        role = self._decision_role(exc, finding)
        if exc.requested_by_oid == self.p.oid and role == "security_admin":
            raise forbidden("Four-eyes rule: the requester cannot give the Security/IT approval")
        if any(d.approver_oid == self.p.oid for d in exc.decisions):
            raise forbidden("You have already decided on this request")

        self._record_decision(exc, finding, req.decision, role, req.comment)
        if req.decision == "reject":
            exc.status = ExceptionStatus.REJECTED
            exc.decided_at = utcnow()
        elif exc.type != ExceptionType.RISK_ACCEPTED or (exc.security_approved_by and exc.owner_approved_by):
            self._apply_approved(exc, finding)
        audit.record(
            self.session,
            self.p,
            "exception.decided",
            "exception",
            exc.id,
            application_id=finding.application_id,
            details={
                "finding_id": finding.id,
                "decision": req.decision,
                "role": role,
                "comment": req.comment,
                "status": exc.status,
            },
        )
        return exc

    def _record_decision(
        self, exc: ExceptionRequest, finding: Finding, decision: str, role: str, comment: str | None
    ) -> None:
        self.session.add(
            ExceptionDecision(
                exception_id=exc.id,
                approver=self.p.label(),
                approver_oid=self.p.oid,
                approver_role=role,
                decision=decision,
                comment=comment,
            )
        )
        if decision == "approve":
            if role == "security_admin":
                exc.security_approved_by = self.p.label()
            else:
                exc.owner_approved_by = self.p.label()
        self.session.flush()
        self.session.refresh(exc, ["decisions"])

    def _apply_approved(self, exc: ExceptionRequest, finding: Finding) -> None:
        exc.status = ExceptionStatus.APPROVED
        exc.decided_at = utcnow()
        before = snapshot(finding)
        target = {
            ExceptionType.FALSE_POSITIVE: FindingStatus.FALSE_POSITIVE,
            ExceptionType.RISK_ACCEPTED: FindingStatus.RISK_ACCEPTED,
            ExceptionType.DUPLICATE: FindingStatus.DUPLICATE,
            ExceptionType.INVALIDATED: FindingStatus.INVALIDATED,
        }[ExceptionType(exc.type)]
        if target == FindingStatus.RISK_ACCEPTED:
            finding.risk_accepted_until = exc.expires_at
        if target == FindingStatus.DUPLICATE:
            finding.duplicate_of_id = exc.duplicate_of_id
            assert exc.duplicate_of_id is not None
            self.session.add(
                FindingLink(
                    kind="merge",
                    source_finding_id=finding.id,
                    target_finding_id=exc.duplicate_of_id,
                    reason=exc.reason,
                    actor=self.p.label(),
                )
            )
        if finding.status == FindingStatus.NEW:
            change_status(
                self.session, finding, FindingStatus.TRIAGE, self.p, "Triaged via exception decision"
            )
        self._acknowledge(finding)
        change_status(self.session, finding, target, self.p, exc.reason)
        self._audit(finding, "finding.exception_applied", before, {"exception_id": exc.id, "type": exc.type})

    # ------------------------------------------------------------------ merge / split

    def merge(self, finding_id: int, req: MergeRequest) -> Finding:
        finding = self._versioned(finding_id, req.row_version)
        require(self.p, Cap.MERGE_SPLIT, finding.application_id, finding)
        if finding.status in (FindingStatus.DUPLICATE, FindingStatus.INVALIDATED):
            raise unprocessable(f"Cannot merge a finding in status {finding.status}")
        primary = self._validate_primary(finding, req.primary_finding_id)
        before = snapshot(finding)
        finding.duplicate_of_id = primary.id
        self.session.add(
            FindingLink(
                kind="merge",
                source_finding_id=finding.id,
                target_finding_id=primary.id,
                reason=req.reason,
                actor=self.p.label(),
            )
        )
        change_status(
            self.session, finding, FindingStatus.DUPLICATE, self.p, f"Merged into {primary.key}: {req.reason}"
        )
        if finding.last_seen_at > primary.last_seen_at:
            primary.last_seen_at = finding.last_seen_at
        if finding.first_seen_at < primary.first_seen_at:
            primary.first_seen_at = finding.first_seen_at
        self._audit(finding, "finding.merged", before, {"primary": primary.id, "reason": req.reason})
        return finding

    def split(self, finding_id: int, req: SplitRequest) -> Finding:
        source = self._versioned(finding_id, req.row_version)
        require(self.p, Cap.MERGE_SPLIT, source.application_id, source)
        observations = self.session.scalars(
            select(Observation).where(
                Observation.id.in_(req.observation_ids),
                Observation.finding_id == source.id,
                active_observation_filter(),
            )
        ).all()
        if len(observations) != len(set(req.observation_ids)):
            raise unprocessable("All observations must be active observations of this finding")
        if len(observations) >= source.observation_count:
            raise unprocessable("Leave at least one observation on the original finding")
        moved = ",".join(str(o.id) for o in sorted(observations, key=lambda o: o.id))
        material = f"split|{source.fingerprint}|{moved}"
        new = Finding(
            application_id=source.application_id,
            repository_id=source.repository_id,
            environment_id=source.environment_id,
            finding_type=source.finding_type,
            scanner=source.scanner,
            rule_id=source.rule_id,
            cwe=source.cwe,
            category=source.category,
            title=req.title,
            description=source.description,
            recommendation=source.recommendation,
            location=source.location,
            component=source.component,
            fingerprint=hashlib.sha256(material.encode()).hexdigest(),
            fingerprint_version="split",
            scanner_severity=source.scanner_severity,
            business_priority=source.business_priority,
            status=FindingStatus.TRIAGE,
            first_seen_at=min(o.observed_at for o in observations),
            last_seen_at=max(o.observed_at for o in observations),
            observation_count=len(observations),
            confirmed_at=source.confirmed_at,
            triaged_at=utcnow(),
            triaged_by=self.p.label(),
        )
        self.session.add(new)
        self.session.flush()
        apply_deadlines(new, self._calendar(), previous_priority=None)
        for obs in observations:
            self.session.add(
                ObservationCorrection(
                    observation_id=obs.id,
                    kind="relinked",
                    from_finding_id=source.id,
                    to_finding_id=new.id,
                    reason=req.reason,
                    actor=self.p.label(),
                )
            )
            obs.finding_id = new.id
        source.observation_count -= len(observations)
        self.session.add(
            FindingLink(
                kind="split",
                source_finding_id=source.id,
                target_finding_id=new.id,
                reason=req.reason,
                actor=self.p.label(),
            )
        )
        change_status(
            self.session, new, FindingStatus.TRIAGE, self.p, f"Split from {source.key}: {req.reason}"
        )
        audit.record(
            self.session,
            self.p,
            "finding.split",
            "finding",
            source.id,
            application_id=source.application_id,
            details={
                "new_finding": new.id,
                "observations": [o.id for o in observations],
                "reason": req.reason,
            },
        )
        return new

    # ------------------------------------------------------------------ bulk

    def bulk(self, req: BulkRequest) -> BulkResult:
        results: list[BulkResultItem] = []
        for fid in dict.fromkeys(req.finding_ids):
            savepoint = self.session.begin_nested()
            try:
                finding = self.load(fid)
                if req.action == "assign":
                    if not req.assignee_oid or not req.assignee_name:
                        raise unprocessable("assignee_oid and assignee_name are required")
                    self.assign(
                        fid,
                        AssignRequest(
                            row_version=finding.row_version,
                            assignee_oid=req.assignee_oid,
                            assignee_name=req.assignee_name,
                            comment=req.reason,
                        ),
                    )
                elif req.action == "set_priority":
                    if not req.priority:
                        raise unprocessable("priority is required")
                    self.set_priority(
                        fid,
                        PriorityRequest(
                            row_version=finding.row_version, priority=req.priority, reason=req.reason
                        ),
                    )
                else:
                    self.request_retest(
                        fid, RetestRequest(row_version=finding.row_version, comment=req.reason, confirm=True)
                    )
                self.session.flush()
                savepoint.commit()
                results.append(BulkResultItem(finding_id=fid, ok=True))
            except HTTPException as exc:
                savepoint.rollback()
                detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
                results.append(BulkResultItem(finding_id=fid, ok=False, error=detail))
        audit.record(
            self.session,
            self.p,
            "finding.bulk_action",
            "finding",
            None,
            details={
                "action": req.action,
                "requested": len(req.finding_ids),
                "succeeded": sum(1 for r in results if r.ok),
            },
        )
        return BulkResult(results=results)
