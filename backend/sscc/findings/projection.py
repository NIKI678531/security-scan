"""Scan Series state projection (Spec 0009 §4–§6).

For a Finding ``F`` and all its active Series Bindings:

    if any latest valid binding snapshot contains F:                      state = to_do
    elif every active binding has a valid absent snapshot after its last presence:   state = done
    else:                                                                 keep state (waiting / blocker)

* A Binding is created on the first presence of F in a Series; Series that never saw F do not block it.
* ``all-clear`` = the latest of each binding's first absent snapshot after its last presence.
* Each Series is ordered by ``(completed_at, github_run_id, run_attempt)``; import time never matters.
* In-order snapshots update bindings incrementally. A late (out-of-order) snapshot rebuilds the affected
  Findings from the full snapshot history; when the rebuilt history differs from the stored one a new
  projection revision is written with a ``projection_corrected`` event. Old rows are kept.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import and_, exists, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from sscc.context import request_id_var
from sscc.domain import FindingState, StatusEventKind
from sscc.findings.sla import BusinessCalendar, due_for
from sscc.models import (
    Application,
    Finding,
    FindingResponseCycle,
    FindingScanBinding,
    Observation,
    ObservationCorrection,
    ScanRun,
    ScanSeries,
    ScanSnapshot,
    StatusHistory,
)
from sscc.timeutil import utcnow

AUTOMATION_VERSION = "series-v1"

OrderKey = tuple[datetime, int, int]


def order_key(snapshot: ScanSnapshot) -> OrderKey:
    return (snapshot.completed_at, snapshot.github_run_id, snapshot.run_attempt)


def run_order_number(run: ScanRun) -> int:
    """Tie-break inside a Series: the GitHub run ID, or the manual upload number (``M-000123``, Spec 0016)."""
    if run.github_run_id is not None:
        return run.github_run_id
    return run.manual_number if run.manual_number is not None else run.id


@dataclass
class ProjectionStats:
    created_bindings: int = 0
    to_done: int = 0
    reappeared: int = 0
    corrected: int = 0
    late: bool = False
    transitions: list[tuple[int, str]] = field(default_factory=list)  # (finding_id, kind)


@dataclass(frozen=True)
class CycleSpan:
    started_at: datetime
    start_run_id: int | None
    done_at: datetime | None
    done_run_id: int | None


@dataclass
class _BindingState:
    first_present_at: datetime
    last_present_at: datetime
    last_present_run_id: int | None
    presence: str
    cleared_at: datetime | None
    cleared_run_id: int | None
    last_absent_at: datetime | None
    watermark: OrderKey


class Projector:
    def __init__(self, session: Session, calendar: BusinessCalendar):
        self.session = session
        self.calendar = calendar

    # ------------------------------------------------------------------ public

    def apply_snapshot(
        self,
        series: ScanSeries,
        run: ScanRun,
        completed_at: datetime,
        present_ids: set[int],
        lineage: list[str],
        new_ids: frozenset[int] = frozenset(),
    ) -> ProjectionStats:
        """``new_ids``: Findings created by this Run - their first projection is not a correction."""
        stats = ProjectionStats()
        existing = self.session.scalar(
            select(ScanSnapshot.id).where(
                ScanSnapshot.series_id == series.id, ScanSnapshot.scan_run_id == run.id
            )
        )
        if existing is not None:
            return stats  # replaying the same source snapshot changes nothing (Spec 0009 §4)
        snapshot = ScanSnapshot(
            series_id=series.id,
            scan_run_id=run.id,
            completed_at=completed_at,
            github_run_id=run_order_number(run),
            run_attempt=run.run_attempt,
            artifact_lineage=lineage,
            present_count=len(present_ids),
        )
        newest = self.session.execute(
            select(ScanSnapshot.completed_at, ScanSnapshot.github_run_id, ScanSnapshot.run_attempt)
            .where(ScanSnapshot.series_id == series.id, ScanSnapshot.voided_at.is_(None))
            .order_by(
                ScanSnapshot.completed_at.desc(),
                ScanSnapshot.github_run_id.desc(),
                ScanSnapshot.run_attempt.desc(),
            )
            .limit(1)
        ).first()
        self.session.add(snapshot)
        self.session.flush()

        bindings = {
            b.finding_id: b
            for b in self.session.scalars(
                select(FindingScanBinding).where(FindingScanBinding.series_id == series.id)
            )
        }
        late = newest is not None and order_key(snapshot) < (newest[0], newest[1], newest[2])
        stats.late = late
        key = order_key(snapshot)
        for finding_id in present_ids:
            if finding_id not in bindings:
                binding = FindingScanBinding(
                    finding_id=finding_id,
                    series_id=series.id,
                    presence="present",
                    first_present_at=completed_at,
                    last_present_at=completed_at,
                    last_present_run_id=run.id,
                    watermark_at=completed_at,
                    watermark_github_run_id=run_order_number(run),
                )
                self.session.add(binding)
                bindings[finding_id] = binding
                stats.created_bindings += 1
        self.session.flush()

        if late:
            for finding_id in sorted(bindings):
                self.rebuild(finding_id, run, stats, allow_extension=finding_id in new_ids)
            return stats

        for finding_id, binding in bindings.items():
            if finding_id in present_ids:
                binding.presence = "present"
                binding.last_present_at = completed_at
                binding.last_present_run_id = run.id
                binding.cleared_at = None
                binding.cleared_run_id = None
            else:
                if binding.presence == "present":
                    binding.cleared_at = completed_at
                    binding.cleared_run_id = run.id
                binding.presence = "absent"
                binding.last_absent_at = completed_at
            binding.watermark_at, binding.watermark_github_run_id = key[0], key[1]
        self.session.flush()
        for finding_id in sorted(bindings):
            self._evaluate(finding_id, run, completed_at, stats)
        return stats

    # ------------------------------------------------------------------ incremental

    def active_bindings(self, finding_id: int, at: datetime | None = None) -> list[FindingScanBinding]:
        rows = self.session.execute(
            select(FindingScanBinding, ScanSeries.retired_at)
            .join(ScanSeries, ScanSeries.id == FindingScanBinding.series_id)
            .where(FindingScanBinding.finding_id == finding_id)
        ).all()
        return [b for b, retired_at in rows if retired_at is None or (at is not None and retired_at > at)]

    def _evaluate(self, finding_id: int, run: ScanRun, at: datetime, stats: ProjectionStats) -> None:
        finding = self.session.get(Finding, finding_id)
        if finding is None:
            return
        bindings = self.active_bindings(finding_id, at)
        if not bindings:
            return
        if any(b.presence == "present" for b in bindings):
            if finding.state == FindingState.DONE:
                self._open_cycle(finding, at, run.id, StatusEventKind.REAPPEARED, run.id)
                stats.reappeared += 1
                stats.transitions.append((finding.id, StatusEventKind.REAPPEARED))
            finding.status_basis_run_id = run.id
            return
        if all(b.cleared_at is not None for b in bindings) and finding.state == FindingState.TO_DO:
            last = max(bindings, key=lambda b: b.cleared_at or at)
            assert last.cleared_at is not None
            self._close_cycle(finding, last.cleared_at, last.cleared_run_id, run.id)
            stats.to_done += 1
            stats.transitions.append((finding.id, StatusEventKind.DONE))

    def _current_cycle(self, finding: Finding) -> FindingResponseCycle | None:
        return self.session.scalars(
            select(FindingResponseCycle).where(
                FindingResponseCycle.finding_id == finding.id,
                FindingResponseCycle.projection_revision == finding.projection_revision,
                FindingResponseCycle.cycle_no == finding.cycle_no,
            )
        ).first()

    def _owner_oids(self, application_id: str) -> list[str]:
        app = self.session.get(Application, application_id)
        return [o.person_oid for o in app.owners] if app else []

    def _event(
        self,
        finding: Finding,
        kind: str,
        from_state: str | None,
        to_state: str,
        at: datetime,
        run_id: int | None,
        details: dict[str, object] | None = None,
    ) -> None:
        self.session.add(
            StatusHistory(
                finding_id=finding.id,
                kind=kind,
                from_state=from_state,
                to_state=to_state,
                cycle_no=finding.cycle_no,
                projection_revision=finding.projection_revision,
                scan_run_id=run_id,
                event_at=at,
                automation_version=AUTOMATION_VERSION,
                details=details or {},
                request_id=request_id_var.get(),
            )
        )

    def open_first_cycle(self, finding: Finding, at: datetime, run_id: int | None) -> None:
        """Called by the engine when a Finding is created by its first Observation."""
        app = self.session.get(Application, finding.application_id)
        finding.state = FindingState.TO_DO
        finding.cycle_no = 1
        finding.response_started_at = at
        finding.done_at = None
        finding.status_basis_run_id = run_id
        if app is not None:
            finding.due_date = due_for(finding, app, self.calendar)
        self.session.add(
            FindingResponseCycle(
                finding_id=finding.id,
                application_id=finding.application_id,
                cycle_no=1,
                projection_revision=finding.projection_revision,
                started_at=at,
                start_run_id=run_id,
            )
        )
        self._event(finding, StatusEventKind.APPEARED, None, FindingState.TO_DO, at, run_id)

    def _open_cycle(
        self, finding: Finding, at: datetime, start_run_id: int | None, kind: str, trigger_run_id: int | None
    ) -> None:
        app = self.session.get(Application, finding.application_id)
        finding.cycle_no += 1
        finding.state = FindingState.TO_DO
        finding.response_started_at = at
        finding.done_at = None
        finding.status_basis_run_id = trigger_run_id
        if app is not None:
            finding.due_date = due_for(finding, app, self.calendar)
        self.session.add(
            FindingResponseCycle(
                finding_id=finding.id,
                application_id=finding.application_id,
                cycle_no=finding.cycle_no,
                projection_revision=finding.projection_revision,
                started_at=at,
                start_run_id=start_run_id,
            )
        )
        self._event(finding, kind, FindingState.DONE, FindingState.TO_DO, at, trigger_run_id)

    def _close_cycle(
        self, finding: Finding, done_at: datetime, done_run_id: int | None, trigger_run_id: int | None
    ) -> None:
        cycle = self._current_cycle(finding)
        if cycle is not None:
            cycle.done_at = done_at
            cycle.done_run_id = done_run_id
            cycle.response_seconds = int((done_at - cycle.started_at).total_seconds())
            cycle.due_date = finding.due_date
            cycle.owner_oids = self._owner_oids(finding.application_id)
        finding.state = FindingState.DONE
        finding.done_at = done_at
        finding.status_basis_run_id = done_run_id
        self._event(
            finding, StatusEventKind.DONE, FindingState.TO_DO, FindingState.DONE, done_at, trigger_run_id
        )

    # ------------------------------------------------------------------ rebuild (late / out-of-order)

    def _series_history(self, series_id: int, finding_id: int) -> list[tuple[OrderKey, int, bool]]:
        snaps = self.session.execute(
            select(
                ScanSnapshot.completed_at,
                ScanSnapshot.github_run_id,
                ScanSnapshot.run_attempt,
                ScanSnapshot.scan_run_id,
            ).where(ScanSnapshot.series_id == series_id, ScanSnapshot.voided_at.is_(None))
        ).all()
        present_runs = set(
            self.session.scalars(
                select(Observation.scan_run_id).where(
                    Observation.series_id == series_id,
                    Observation.finding_id == finding_id,
                    active_observation_filter(),
                )
            ).all()
        )
        out = [((c, g, a), run_id, run_id in present_runs) for c, g, a, run_id in snaps]
        out.sort(key=lambda item: item[0])
        return out

    def replay_history(self, finding_id: int) -> tuple[list[CycleSpan], dict[int, _BindingState]]:
        """Recompute cycles and binding states for one Finding from every snapshot of its bound Series."""
        series_rows = self.session.execute(
            select(FindingScanBinding.series_id, ScanSeries.retired_at)
            .join(ScanSeries, ScanSeries.id == FindingScanBinding.series_id)
            .where(FindingScanBinding.finding_id == finding_id)
        ).all()
        retired = {sid: r for sid, r in series_rows}
        events: list[tuple[OrderKey, int, int, bool]] = []
        for sid, _ in series_rows:
            for key, run_id, present in self._series_history(sid, finding_id):
                events.append((key, sid, run_id, present))
        events.sort(key=lambda e: (e[0], e[1]))
        states: dict[int, _BindingState] = {}
        cycles: list[CycleSpan] = []
        open_start: tuple[datetime, int | None] | None = None
        for key, sid, run_id, present in events:
            at = key[0]
            st = states.get(sid)
            if present:
                if st is None:
                    st = _BindingState(at, at, run_id, "present", None, None, None, key)
                    states[sid] = st
                st.presence, st.last_present_at, st.last_present_run_id = "present", at, run_id
                st.cleared_at = st.cleared_run_id = None
            elif st is not None:
                if st.presence == "present":
                    st.cleared_at, st.cleared_run_id = at, run_id
                st.presence, st.last_absent_at = "absent", at
            else:
                continue  # this Series has not seen the Finding yet: it does not participate
            st.watermark = key
            active = [s for i, s in states.items() if _active_at(retired.get(i), at)]
            if not active:
                continue
            if any(s.presence == "present" for s in active):
                if open_start is None:
                    open_start = (at, run_id)
            elif open_start is not None and all(s.cleared_at is not None for s in active):
                last = max(active, key=lambda s: s.cleared_at or at)
                assert last.cleared_at is not None
                cycles.append(CycleSpan(open_start[0], open_start[1], last.cleared_at, last.cleared_run_id))
                open_start = None
        if open_start is not None:
            cycles.append(CycleSpan(open_start[0], open_start[1], None, None))
        return cycles, states

    def rebuild(
        self, finding_id: int, trigger: ScanRun, stats: ProjectionStats, *, allow_extension: bool = False
    ) -> None:
        """Late snapshot: any change of the stored history is a projection correction (Spec 0009 §6)."""
        finding = self.session.get(Finding, finding_id)
        if finding is None:
            return
        new_cycles, states = self.replay_history(finding_id)
        for binding in list(
            self.session.scalars(
                select(FindingScanBinding).where(FindingScanBinding.finding_id == finding_id)
            )
        ):
            st = states.get(binding.series_id)
            if st is None:
                # No valid presence left in that Series (its only snapshot was voided): it no longer binds.
                self.session.delete(binding)
                continue
            binding.presence = st.presence
            binding.first_present_at = st.first_present_at
            binding.last_present_at = st.last_present_at
            binding.last_present_run_id = st.last_present_run_id
            binding.cleared_at = st.cleared_at
            binding.cleared_run_id = st.cleared_run_id
            binding.last_absent_at = st.last_absent_at
            binding.watermark_at, binding.watermark_github_run_id = st.watermark[0], st.watermark[1]
        if not new_cycles:
            if not any(s.presence == "present" or s.cleared_at for s in states.values()):
                self._withdraw(finding, trigger, stats)
            return
        old_rows = list(
            self.session.scalars(
                select(FindingResponseCycle)
                .where(
                    FindingResponseCycle.finding_id == finding_id,
                    FindingResponseCycle.projection_revision == finding.projection_revision,
                )
                .order_by(FindingResponseCycle.cycle_no)
            )
        )
        old = [CycleSpan(c.started_at, c.start_run_id, c.done_at, c.done_run_id) for c in old_rows]
        if old == new_cycles:
            return
        if allow_extension and self._is_extension(old, new_cycles):
            self._extend(finding, old_rows, new_cycles, trigger, stats)
            return
        self._correct(finding, old_rows, new_cycles, trigger, stats)

    def _withdraw(self, finding: Finding, trigger: ScanRun, stats: ProjectionStats) -> None:
        """No valid presence left anywhere (its only source was voided, Spec 0016): withdraw it from lists and
        statistics; its rows and history stay."""
        if finding.withdrawn_at is not None:
            return
        previous = finding.state
        for row in self.session.scalars(
            select(FindingResponseCycle).where(
                FindingResponseCycle.finding_id == finding.id,
                FindingResponseCycle.projection_revision == finding.projection_revision,
            )
        ):
            row.superseded = True
        finding.projection_revision += 1
        finding.withdrawn_at = utcnow()
        self._event(
            finding,
            StatusEventKind.PROJECTION_CORRECTED,
            previous,
            finding.state,
            finding.withdrawn_at,
            trigger.id,
            details={"withdrawn": True, "trigger_run_id": trigger.id},
        )
        stats.corrected += 1
        stats.transitions.append((finding.id, StatusEventKind.PROJECTION_CORRECTED))

    @staticmethod
    def _is_extension(old: list[CycleSpan], new: list[CycleSpan]) -> bool:
        if not old or len(new) < len(old):
            return False
        for i, o in enumerate(old):
            n = new[i]
            if (o.started_at, o.start_run_id) != (n.started_at, n.start_run_id):
                return False
            last = i == len(old) - 1
            if o.done_at is not None and (o.done_at, o.done_run_id) != (n.done_at, n.done_run_id):
                return False
            if o.done_at is None and not last:
                return False
        return True

    def _extend(
        self,
        finding: Finding,
        old_rows: list[FindingResponseCycle],
        new: list[CycleSpan],
        trigger: ScanRun,
        stats: ProjectionStats,
    ) -> None:
        last_old = old_rows[-1]
        span = new[len(old_rows) - 1]
        if last_old.done_at is None and span.done_at is not None:
            self._close_cycle(finding, span.done_at, span.done_run_id, trigger.id)
            stats.to_done += 1
            stats.transitions.append((finding.id, StatusEventKind.DONE))
        for extra in new[len(old_rows) :]:
            self._open_cycle(
                finding, extra.started_at, extra.start_run_id, StatusEventKind.REAPPEARED, trigger.id
            )
            stats.reappeared += 1
            stats.transitions.append((finding.id, StatusEventKind.REAPPEARED))
            if extra.done_at is not None:
                self._close_cycle(finding, extra.done_at, extra.done_run_id, trigger.id)
                stats.to_done += 1
                stats.transitions.append((finding.id, StatusEventKind.DONE))

    def _correct(
        self,
        finding: Finding,
        old_rows: list[FindingResponseCycle],
        new: list[CycleSpan],
        trigger: ScanRun,
        stats: ProjectionStats,
    ) -> None:
        previous_state = finding.state
        previous = {
            "revision": finding.projection_revision,
            "state": previous_state,
            "cycles": [
                [c.started_at.isoformat(), c.done_at.isoformat() if c.done_at else None] for c in old_rows
            ],
        }
        for row in old_rows:
            row.superseded = True
        finding.projection_revision += 1
        app = self.session.get(Application, finding.application_id)
        for no, span in enumerate(new, start=1):
            finding.cycle_no = no
            finding.response_started_at = span.started_at
            kind = StatusEventKind.APPEARED if no == 1 else StatusEventKind.REAPPEARED
            self._event(
                finding,
                kind,
                None if no == 1 else FindingState.DONE,
                FindingState.TO_DO,
                span.started_at,
                span.start_run_id,
            )
            due = due_for(finding, app, self.calendar) if app else None
            cycle = FindingResponseCycle(
                finding_id=finding.id,
                application_id=finding.application_id,
                cycle_no=no,
                projection_revision=finding.projection_revision,
                started_at=span.started_at,
                start_run_id=span.start_run_id,
                done_at=span.done_at,
                done_run_id=span.done_run_id,
                response_seconds=int((span.done_at - span.started_at).total_seconds())
                if span.done_at
                else None,
                due_date=due if span.done_at else None,
                owner_oids=self._owner_oids(finding.application_id) if span.done_at else [],
            )
            self.session.add(cycle)
            if span.done_at is not None:
                self._event(
                    finding,
                    StatusEventKind.DONE,
                    FindingState.TO_DO,
                    FindingState.DONE,
                    span.done_at,
                    span.done_run_id,
                )
            finding.due_date = due
        last = new[-1]
        finding.state = FindingState.DONE if last.done_at else FindingState.TO_DO
        finding.done_at = last.done_at
        finding.status_basis_run_id = last.done_run_id or last.start_run_id
        self._event(
            finding,
            StatusEventKind.PROJECTION_CORRECTED,
            previous_state,
            finding.state,
            trigger.gh_completed_at or last.started_at,
            trigger.id,
            details={"previous": previous, "trigger_run_id": trigger.id},
        )
        stats.corrected += 1
        stats.transitions.append((finding.id, StatusEventKind.PROJECTION_CORRECTED))


def active_observation_filter() -> ColumnElement[bool]:
    """Observations that still count: not superseded by a newer parser and not invalidated."""
    return ~exists().where(
        and_(
            ObservationCorrection.observation_id == Observation.id,
            ObservationCorrection.kind.in_(("superseded", "invalidated")),
        )
    )


def present_finding_ids(session: Session, series_id: int, run_id: int) -> set[int]:
    return {
        fid
        for fid in session.scalars(
            select(Observation.finding_id).where(
                Observation.series_id == series_id,
                Observation.scan_run_id == run_id,
                Observation.finding_id.is_not(None),
                active_observation_filter(),
            )
        ).all()
        if fid is not None
    }


def bindings_by_finding(session: Session, finding_ids: list[int]) -> dict[int, list[FindingScanBinding]]:
    out: dict[int, list[FindingScanBinding]] = defaultdict(list)
    if not finding_ids:
        return out
    for b in session.scalars(
        select(FindingScanBinding).where(FindingScanBinding.finding_id.in_(finding_ids))
    ):
        out[b.finding_id].append(b)
    return out


def _active_at(retired_at: datetime | None, at: datetime) -> bool:
    return retired_at is None or retired_at > at
