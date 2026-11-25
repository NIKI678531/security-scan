"""Read model for page analytics: Applications in scope plus their Findings and Response cycles.

Everything a page shows (KPI band, trends, lists, summaries) is computed from this one snapshot so the numbers
agree with each other. Not-onboarded Applications are listed but never contribute numbers (ADR 0025)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from sscc.analytics.filters import PageFilter
from sscc.domain import PIPELINES, FindingState
from sscc.identity.principal import Principal
from sscc.knowledge import kb
from sscc.models import Application, Finding, FindingResponseCycle, Repository, Workflow


@dataclass(frozen=True)
class OwnerRef:
    oid: str
    name: str
    email: str | None


@dataclass
class AppInfo:
    id: str
    name: str
    importance: str
    onboarded: bool
    onboarded_at: datetime | None
    owners: list[OwnerRef]
    repo: str | None
    workflows: dict[str, Workflow]
    row_version: int
    sla_days: dict[str, int] | None
    sla_clock_start: date | None
    sla_reason: str | None
    sla_changed_by: str | None
    sla_changed_at: datetime | None
    priority_policy: dict[str, str] | None = None
    onboarding_source: str | None = None
    repo_count: int = 0
    slot: int | None = None  # 0-based onboarding order → colour (ADR 0024)

    @property
    def owner_oids(self) -> list[str]:
        return [o.oid for o in self.owners]


@dataclass
class CycleFact:
    no: int
    started_at: datetime
    done_at: datetime | None
    due_date: date | None
    owner_oids: list[str]


@dataclass
class Fact:
    finding: Finding
    cycles: list[CycleFact]
    kind: str
    entry_key: str | None = None
    tags: dict[str, str] = field(default_factory=dict)

    @property
    def id(self) -> int:
        return self.finding.id

    @property
    def app_id(self) -> str:
        return self.finding.application_id

    @property
    def severity(self) -> str:
        return self.finding.severity

    @property
    def is_todo(self) -> bool:
        return self.finding.state == FindingState.TO_DO

    def cycle_at(self, moment: datetime) -> CycleFact | None:
        for c in self.cycles:
            if c.started_at <= moment and (c.done_at is None or c.done_at > moment):
                return c
        return None

    def todo_at(self, moment: datetime) -> bool:
        return self.cycle_at(moment) is not None

    def due_at(self, moment: datetime) -> date | None:
        """Deadline of the cycle open at ``moment`` (current cycle → the live due date)."""
        c = self.cycle_at(moment)
        if c is None:
            return None
        if c.done_at is None:
            return self.finding.due_date
        return c.due_date

    @property
    def first_seen(self) -> datetime:
        return self.cycles[0].started_at if self.cycles else self.finding.first_seen_at


def series_slots(session: Session) -> dict[str, int]:
    """Colour slot of every onboarded Application, fixed by onboarding order, never by rank (ADR 0024)."""
    rows = list(
        session.execute(
            select(Application.id, Application.name, Application.onboarded_at).where(
                Application.onboarding_status == "onboarded",
                Application.status != "retired",
                Application.removed_at.is_(None),
            )
        ).all()
    )
    rows.sort(key=lambda r: (r.onboarded_at.timestamp() if r.onboarded_at else float("inf"), r.name))
    return {r.id: i for i, r in enumerate(rows)}


def scope_applications(
    session: Session, principal: Principal, permission: str | None = None
) -> list[Application]:
    """Live Applications inside ``permission``'s scope (a page's view permission), or any view scope."""
    stmt = (
        select(Application)
        .where(Application.status != "retired", Application.removed_at.is_(None))
        .options(
            selectinload(Application.owners),
            selectinload(Application.repositories).selectinload(Repository.workflows),
        )
        .order_by(Application.name)
    )
    apps = list(session.scalars(stmt))
    if permission is None:
        return [a for a in apps if principal.sees(a.id)]
    return [a for a in apps if principal.can(permission, a.id)]


def app_info(app: Application, slots: dict[str, int]) -> AppInfo:
    workflows: dict[str, Workflow] = {}
    repo_name = None
    for repo in app.repositories:
        repo_name = repo_name or repo.full_name
        for wf in repo.workflows:
            if wf.active and wf.pipeline in PIPELINES and wf.pipeline not in workflows:
                workflows[wf.pipeline] = wf
    return AppInfo(
        id=app.id,
        name=app.name,
        importance=app.importance,
        onboarded=app.is_onboarded,
        onboarded_at=app.onboarded_at,
        owners=[OwnerRef(o.person_oid, o.person.display_name, o.person.email) for o in app.owners],
        repo=repo_name,
        workflows=workflows,
        row_version=app.row_version,
        sla_days=app.sla_days,
        sla_clock_start=app.sla_clock_start,
        sla_reason=app.sla_reason,
        sla_changed_by=app.sla_changed_by,
        sla_changed_at=app.sla_changed_at,
        priority_policy=app.priority_policy,
        onboarding_source=app.onboarding_source,
        repo_count=sum(1 for r in app.repositories if r.active),
        slot=slots.get(app.id),
    )


@dataclass
class Dataset:
    apps: list[AppInfo]  # filtered Applications (scope ∩ page filter), onboarded and not
    facts: list[Fact]  # Findings of the onboarded Applications in ``apps`` (severity filter applied)
    all_facts: list[Fact]  # same, before the severity filter (for "has Critical" style checks)

    @property
    def onboarded(self) -> list[AppInfo]:
        return [a for a in self.apps if a.onboarded]

    def app(self, app_id: str) -> AppInfo | None:
        return next((a for a in self.apps if a.id == app_id), None)

    def facts_of(self, app_id: str) -> list[Fact]:
        return [f for f in self.facts if f.app_id == app_id]


def load_facts(session: Session, app_ids: list[str]) -> list[Fact]:
    if not app_ids:
        return []
    # Findings whose only source was a voided manual upload are withdrawn (Spec 0016): no list, KPI or report.
    findings = list(
        session.scalars(
            select(Finding).where(Finding.application_id.in_(app_ids), Finding.withdrawn_at.is_(None))
        )
    )
    if not findings:
        return []
    cycles: dict[int, list[CycleFact]] = defaultdict(list)
    for c in session.scalars(
        select(FindingResponseCycle)
        .where(FindingResponseCycle.application_id.in_(app_ids), FindingResponseCycle.superseded.is_(False))
        .order_by(FindingResponseCycle.finding_id, FindingResponseCycle.cycle_no)
    ):
        cycles[c.finding_id].append(
            CycleFact(c.cycle_no, c.started_at, c.done_at, c.due_date, list(c.owner_oids or []))
        )
    out: list[Fact] = []
    for f in findings:
        entry = kb.lookup(
            cve=f.cve, rule_id=f.rule_id, package=f.package_name if f.finding_type == "dependency" else None
        )
        kind = kb.kind_of(f.finding_type, f.category, entry)
        out.append(Fact(f, cycles.get(f.id, []), kind, entry.key if entry else None))
    return out


def load(
    session: Session,
    principal: Principal,
    flt: PageFilter,
    *,
    permission: str | None = None,
    ignore_app_filter: bool = False,
) -> Dataset:
    """``permission``: the page's view permission (its data scope); ``None`` = any view scope (detail
    pages)."""
    slots = series_slots(session)
    apps = [app_info(a, slots) for a in scope_applications(session, principal, permission)]
    if flt.application_ids and not ignore_app_filter:
        wanted = set(flt.application_ids)
        apps = [a for a in apps if a.id in wanted]
    if flt.owner:
        apps = [a for a in apps if flt.owner in a.owner_oids]
    onboarded_ids = [a.id for a in apps if a.onboarded]
    all_facts = load_facts(session, onboarded_ids)
    facts = [f for f in all_facts if flt.severity is None or f.severity == flt.severity]
    return Dataset(apps, facts, all_facts)
