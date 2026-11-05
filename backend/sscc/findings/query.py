"""Finding queries and response shaping."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Select, and_, case, func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from sscc.authorization.policy import Cap, can, visible_application_ids
from sscc.config import get_settings
from sscc.domain import OPEN_STATUSES, AppRole, ExceptionStatus, ExceptionType, FindingStatus
from sscc.findings import states
from sscc.findings.sla import effective_priority, sla_state
from sscc.identity.principal import Principal
from sscc.models import (
    Application,
    Assignment,
    Environment,
    Evidence,
    ExceptionRequest,
    Finding,
    FindingLink,
    Observation,
    ObservationCorrection,
    PriorityChange,
    Repository,
    ScanRun,
    StatusHistory,
    Workflow,
)
from sscc.ownership.service import owners_of
from sscc.schemas import (
    AssignmentOut,
    EvidenceOut,
    ExceptionDecisionOut,
    ExceptionOut,
    FindingDetailOut,
    FindingLinkOut,
    FindingOut,
    FindingPermissions,
    ObservationOut,
    PriorityChangeOut,
    StatusHistoryOut,
)
from sscc.timeutil import utcnow

PRIORITY_ORDER = {"critical": 5, "high": 4, "medium": 3, "low": 2, "info": 1}
_effective = func.coalesce(Finding.business_priority, Finding.scanner_severity)
_priority_rank = case(*((_effective == k, v) for k, v in PRIORITY_ORDER.items()), else_=0)

SORTS: dict[str, Any] = {
    "priority": _priority_rank,
    "first_seen_at": Finding.first_seen_at,
    "last_seen_at": Finding.last_seen_at,
    "fix_due_at": Finding.fix_due_at,
    "status": Finding.status,
    "application": Finding.application_id,
    "title": Finding.title,
    "id": Finding.id,
}


def _csv(value: str | None) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def finding_query(principal: Principal, params: dict[str, Any], now: datetime | None = None) -> Select[Any]:
    now = now or utcnow()
    stmt = select(Finding)
    visible = visible_application_ids(principal)
    if visible is not None:
        stmt = stmt.where(Finding.application_id.in_(visible or {"-"}))
    if q := (params.get("q") or "").strip():
        like = f"%{q[:100]}%"
        conds: list[ColumnElement[bool]] = [
            Finding.title.ilike(like),
            Finding.location.ilike(like),
            Finding.rule_id.ilike(like),
            Finding.cwe.ilike(like),
            Finding.component.ilike(like),
        ]
        if q.upper().startswith("F-") and q[2:].isdigit():
            conds.append(Finding.id == int(q[2:]))
        stmt = stmt.where(or_(*conds))
    if statuses := _csv(params.get("status")):
        stmt = stmt.where(Finding.status.in_(statuses))
    elif str(params.get("open_only", "")).lower() == "true":
        stmt = stmt.where(Finding.status.in_(OPEN_STATUSES))
    if priorities := _csv(params.get("priority")):
        stmt = stmt.where(_effective.in_(priorities))
    if severities := _csv(params.get("severity")):
        stmt = stmt.where(Finding.scanner_severity.in_(severities))
    if apps := _csv(params.get("application_id")):
        stmt = stmt.where(Finding.application_id.in_(apps))
    if types := _csv(params.get("finding_type")):
        stmt = stmt.where(Finding.finding_type.in_(types))
    if scanner := params.get("scanner"):
        stmt = stmt.where(Finding.scanner == scanner)
    sla = params.get("sla_state")
    if sla == "overdue":
        stmt = stmt.where(
            Finding.status.in_(OPEN_STATUSES),
            or_(Finding.fix_due_at < now, and_(Finding.triaged_at.is_(None), Finding.ack_due_at < now)),
        )
    elif sla == "due_soon":
        stmt = stmt.where(
            Finding.status.in_(OPEN_STATUSES),
            Finding.fix_due_at >= now,
            Finding.fix_due_at <= now + timedelta(days=get_settings().sla_due_soon_days),
        )
    return stmt


def apply_sort(stmt: Select[Any], sort: str | None) -> Select[Any]:
    sort = sort or "-priority"
    desc = sort.startswith("-")
    column = SORTS.get(sort.lstrip("-"), _priority_rank)
    primary = column.desc() if desc else column.asc()
    return stmt.order_by(primary, Finding.fix_due_at.asc(), Finding.id.desc())


def apply_remediation_sort(stmt: Select[Any], lane: str, now: datetime) -> Select[Any]:
    """Jira-like board order: business importance first, then urgency, then a stable tie-break."""
    if lane == "done":
        completed = func.coalesce(Finding.closed_at, Finding.updated_at)
        return stmt.order_by(_priority_rank.desc(), completed.desc(), Finding.id.desc())
    overdue = case(
        (
            or_(
                Finding.fix_due_at < now,
                and_(Finding.triaged_at.is_(None), Finding.ack_due_at < now),
            ),
            1,
        ),
        else_=0,
    )
    active_due = case(
        (and_(Finding.triaged_at.is_(None), Finding.ack_due_at.is_not(None)), Finding.ack_due_at),
        else_=Finding.fix_due_at,
    )
    return stmt.order_by(
        _priority_rank.desc(),
        overdue.desc(),
        active_due.asc().nulls_last(),
        Finding.first_seen_at.asc(),
        Finding.id.desc(),
    )


def lookup_names(session: Session) -> tuple[dict[str, str], dict[int, str]]:
    apps = dict(session.execute(select(Application.id, Application.name)).all())
    envs = dict(session.execute(select(Environment.id, Environment.name)).all())
    return apps, envs


def to_out(f: Finding, apps: dict[str, str], envs: dict[int, str], now: datetime) -> FindingOut:
    state, overdue = sla_state(f, now, get_settings().sla_due_soon_days)
    return FindingOut(
        id=f.id,
        key=f.key,
        title=f.title,
        finding_type=f.finding_type,
        scanner=f.scanner,
        rule_id=f.rule_id,
        application_id=f.application_id,
        application_name=apps.get(f.application_id, f.application_id),
        environment=envs.get(f.environment_id) if f.environment_id else None,
        status=f.status,
        business_priority=f.business_priority,
        scanner_severity=f.scanner_severity,
        effective_priority=effective_priority(f),
        first_seen_at=f.first_seen_at,
        last_seen_at=f.last_seen_at,
        ack_due_at=f.ack_due_at,
        fix_due_at=f.fix_due_at,
        sla_state=state,
        overdue_days=overdue,
        location=f.location,
        latest_pr_url=f.latest_pr_url,
        latest_commit_sha=f.latest_commit_sha,
        observation_count=f.observation_count,
        row_version=f.row_version,
    )


def exception_out(
    session: Session, principal: Principal, exc: ExceptionRequest, finding: Finding
) -> ExceptionOut:
    dup_key = None
    if exc.duplicate_of_id:
        dup_key = f"F-{exc.duplicate_of_id:06d}"
    can_decide = False
    if exc.status == ExceptionStatus.PENDING:
        decided = {d.approver_oid for d in exc.decisions}
        if principal.oid not in decided:
            if exc.type == ExceptionType.RISK_ACCEPTED:
                is_owner = AppRole.OWNER in principal.app_roles.get(finding.application_id, frozenset())
                can_decide = (
                    principal.is_security_admin
                    and exc.security_approved_by is None
                    and exc.requested_by_oid != principal.oid
                ) or (is_owner and exc.owner_approved_by is None)
            else:
                can_decide = principal.is_security_admin and exc.requested_by_oid != principal.oid
    return ExceptionOut(
        id=exc.id,
        finding_id=finding.id,
        finding_key=finding.key,
        finding_title=finding.title,
        application_id=finding.application_id,
        type=exc.type,
        status=exc.status,
        reason=exc.reason,
        requested_by=exc.requested_by,
        expires_at=exc.expires_at,
        duplicate_of_key=dup_key,
        security_approved_by=exc.security_approved_by,
        owner_approved_by=exc.owner_approved_by,
        decided_at=exc.decided_at,
        created_at=exc.created_at,
        decisions=[ExceptionDecisionOut.model_validate(d) for d in exc.decisions],
        can_decide=can_decide,
        row_version=exc.row_version,
    )


def permissions(principal: Principal, f: Finding) -> FindingPermissions:
    app = f.application_id
    return FindingPermissions(
        triage=can(principal, Cap.TRIAGE, app),
        set_priority=can(principal, Cap.SET_PRIORITY, app),
        update_remediation=can(principal, Cap.UPDATE_REMEDIATION, app),
        submit_evidence=can(principal, Cap.SUBMIT_EVIDENCE, app),
        request_retest=can(principal, Cap.REQUEST_RETEST, app),
        close=can(principal, Cap.CLOSE, app),
        request_exception=can(principal, Cap.REQUEST_EXCEPTION, app),
        invalidate=can(principal, Cap.INVALIDATE, app),
        merge_split=can(principal, Cap.MERGE_SPLIT, app),
    )


def detail_out(session: Session, principal: Principal, f: Finding) -> FindingDetailOut:
    now = utcnow()
    apps, envs = lookup_names(session)
    base = to_out(f, apps, envs, now)
    repo = session.get(Repository, f.repository_id) if f.repository_id else None

    rows = session.execute(
        select(Observation, ScanRun, Workflow.name)
        .join(ScanRun, ScanRun.id == Observation.scan_run_id)
        .join(Workflow, Workflow.id == ScanRun.workflow_id)
        .where(Observation.finding_id == f.id)
        .order_by(Observation.observed_at.desc(), Observation.id.desc())
        .limit(500)
    ).all()
    obs_ids = [o.id for o, _, _ in rows]
    corrections: dict[int, list[str]] = {}
    if obs_ids:
        for c in session.scalars(
            select(ObservationCorrection).where(ObservationCorrection.observation_id.in_(obs_ids))
        ):
            corrections.setdefault(c.observation_id, []).append(c.kind)
    observations = [
        ObservationOut(
            id=o.id,
            scan_run_id=run.id,
            github_run_id=run.github_run_id,
            run_url=run.html_url,
            workflow_name=wf,
            head_branch=run.head_branch,
            head_sha=run.head_sha,
            observed_at=o.observed_at,
            scanner=o.scanner,
            tool_version=o.tool_version,
            parser_name=o.parser_name,
            parser_version=o.parser_version,
            source_record_key=o.source_record_key,
            rule_id=o.rule_id,
            raw_severity=o.raw_severity,
            severity_source=o.severity_source,
            normalized_severity=o.normalized_severity,
            title=o.title,
            message=o.message,
            file_path=o.file_path,
            start_line=o.start_line,
            end_line=o.end_line,
            package_name=o.package_name,
            package_version=o.package_version,
            fixed_version=o.fixed_version,
            endpoint=o.endpoint,
            http_method=o.http_method,
            parameter=o.parameter,
            evidence=o.evidence or {},
            is_preliminary=o.is_preliminary,
            corrections=corrections.get(o.id, []),
        )
        for o, run, wf in rows
    ]

    history = session.scalars(
        select(StatusHistory)
        .where(StatusHistory.finding_id == f.id)
        .order_by(StatusHistory.created_at, StatusHistory.id)
    ).all()
    prio = session.scalars(
        select(PriorityChange).where(PriorityChange.finding_id == f.id).order_by(PriorityChange.id)
    ).all()
    assignments = session.scalars(
        select(Assignment).where(Assignment.finding_id == f.id).order_by(Assignment.id)
    ).all()
    evidence = session.scalars(
        select(Evidence).where(Evidence.finding_id == f.id).order_by(Evidence.id)
    ).all()
    exceptions = session.scalars(
        select(ExceptionRequest).where(ExceptionRequest.finding_id == f.id).order_by(ExceptionRequest.id)
    ).all()
    links = session.scalars(
        select(FindingLink)
        .where(or_(FindingLink.source_finding_id == f.id, FindingLink.target_finding_id == f.id))
        .order_by(FindingLink.id)
    ).all()
    link_out = []
    for link in links:
        outgoing = link.source_finding_id == f.id
        other = link.target_finding_id if outgoing else link.source_finding_id
        link_out.append(
            FindingLinkOut(
                kind=link.kind,
                other_finding_id=other,
                other_finding_key=f"F-{other:06d}",
                direction="outgoing" if outgoing else "incoming",
                reason=link.reason,
                actor=link.actor,
                created_at=link.created_at,
            )
        )

    allowed = states.allowed_transitions(principal, f)
    blockers = states.close_blockers(session, f) if f.status == FindingStatus.READY_FOR_RETEST else []
    return FindingDetailOut(
        **base.model_dump(),
        description=f.description,
        recommendation=f.recommendation,
        cwe=f.cwe,
        category=f.category,
        component=f.component,
        repository=repo.full_name if repo else None,
        fingerprint=f.fingerprint,
        fingerprint_version=f.fingerprint_version,
        triaged_at=f.triaged_at,
        triaged_by=f.triaged_by,
        confirmed_at=f.confirmed_at,
        ready_for_retest_at=f.ready_for_retest_at,
        ready_for_retest_by=f.ready_for_retest_by,
        closed_at=f.closed_at,
        closed_by=f.closed_by,
        close_reason=f.close_reason,
        reopen_count=f.reopen_count,
        duplicate_of_key=f"F-{f.duplicate_of_id:06d}" if f.duplicate_of_id else None,
        risk_accepted_until=f.risk_accepted_until,
        owners=owners_of(session, [f.application_id]).get(f.application_id, []),
        observations=observations,
        history=[StatusHistoryOut.model_validate(h) for h in history],
        priority_changes=[PriorityChangeOut.model_validate(p) for p in prio],
        assignments=[AssignmentOut.model_validate(a) for a in assignments],
        evidence=[EvidenceOut.model_validate(e) for e in evidence],
        exceptions=[exception_out(session, principal, e, f) for e in exceptions],
        links=link_out,
        allowed_transitions=allowed,
        close_blockers=blockers,
        permissions=permissions(principal, f),
    )
