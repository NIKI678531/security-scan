"""Spec 0008 / 0009: scan presence drives To do / Done through Scan Series bindings (real pipeline)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.models import (
    Finding,
    FindingResponseCycle,
    FindingScanBinding,
    Observation,
    ObservationCorrection,
    StatusHistory,
)
from tests.conftest import RULE_PICKLE, RULE_SQL, Importer, semgrep

T0 = datetime(2026, 11, 2, 2, 0, tzinfo=UTC)  # Monday 10:00 HKT
SQL = (RULE_SQL, "src/df/api/reports.py", 131, "cursor.execute(f'SELECT {x}')")
PICKLE = (RULE_PICKLE, "src/df/jobs/checkpoint.py", 57, "pickle.loads(blob)")


def ci(*results: tuple[str, str, int, str]) -> dict[str, object]:
    return {"semgrep.sarif": semgrep(*results)}


def only(session: Session) -> Finding:
    rows = session.scalars(select(Finding)).all()
    assert len(rows) == 1
    return rows[0]


def events(session: Session, finding: Finding) -> list[tuple[str, int, int]]:
    rows = session.scalars(
        select(StatusHistory).where(StatusHistory.finding_id == finding.id).order_by(StatusHistory.id)
    ).all()
    return [(e.kind, e.cycle_no, e.projection_revision) for e in rows]


def cycles(session: Session, finding: Finding) -> list[tuple[datetime, datetime | None]]:
    rows = session.scalars(
        select(FindingResponseCycle)
        .where(FindingResponseCycle.finding_id == finding.id, FindingResponseCycle.superseded.is_(False))
        .order_by(FindingResponseCycle.cycle_no)
    ).all()
    return [(c.started_at, c.done_at) for c in rows]


def test_appear_persist_clear_reappear(importer: Importer, world: Session) -> None:
    importer.run("datafabric2", "ci", ci(SQL), T0)
    f = only(world)
    assert (f.state, f.cycle_no, f.response_started_at) == ("to_do", 1, T0)
    importer.run("datafabric2", "ci", ci(SQL), T0 + timedelta(days=1))
    world.refresh(f)
    assert (f.state, f.response_started_at) == ("to_do", T0)
    importer.run("datafabric2", "ci", ci(), T0 + timedelta(days=2))
    world.refresh(f)
    assert (f.state, f.done_at) == ("done", T0 + timedelta(days=2))
    importer.run("datafabric2", "ci", ci(SQL), T0 + timedelta(days=5))
    world.refresh(f)
    assert (f.state, f.cycle_no, f.response_started_at, f.done_at) == (
        "to_do",
        2,
        T0 + timedelta(days=5),
        None,
    )
    assert events(world, f) == [("appeared", 1, 1), ("done", 1, 1), ("reappeared", 2, 1)]
    assert cycles(world, f) == [(T0, T0 + timedelta(days=2)), (T0 + timedelta(days=5), None)]


def test_high_due_date_is_five_hk_working_days(importer: Importer, world: Session) -> None:
    importer.run("datafabric2", "ci", ci(SQL), T0)  # Monday 2026-11-02 (HKT)
    f = only(world)
    assert f.severity == "high"
    assert f.due_date is not None and f.due_date.isoformat() == "2026-11-09"


def test_one_series_absent_while_another_present_keeps_to_do(importer: Importer, world: Session) -> None:
    importer.run("datafabric2", "ci", ci(SQL), T0)
    importer.run("datafabric2", "cd", ci(SQL), T0 + timedelta(hours=1))
    f = only(world)
    bindings = world.scalars(select(FindingScanBinding).where(FindingScanBinding.finding_id == f.id)).all()
    assert len(bindings) == 2  # same triple from two pipelines = one Finding, two bindings
    importer.run("datafabric2", "ci", ci(), T0 + timedelta(days=1))
    world.refresh(f)
    assert f.state == "to_do"
    importer.run("datafabric2", "cd", ci(), T0 + timedelta(days=2))
    world.refresh(f)
    assert (f.state, f.done_at) == ("done", T0 + timedelta(days=2))  # all-clear = last binding to clear


def test_series_that_never_saw_the_finding_does_not_block(importer: Importer, world: Session) -> None:
    importer.run("datafabric2", "ci", ci(SQL), T0)
    importer.run("datafabric2", "cd", ci(), T0 + timedelta(hours=1))
    importer.run("datafabric2", "ci", ci(), T0 + timedelta(days=1))
    assert only(world).state == "done"


def test_dq_problems_never_close_a_finding(importer: Importer, world: Session) -> None:
    importer.run("datafabric2", "ci", ci(SQL), T0)
    bad = semgrep()
    bad["version"] = "2.0.0"  # deliberately unsupported schema
    run = importer.run("datafabric2", "ci", {"semgrep.sarif": bad}, T0 + timedelta(days=1))
    assert run.dq_status == "unsupported_schema"
    missing = importer.run("datafabric2", "ci", None, T0 + timedelta(days=2))
    assert missing.dq_status == "missing_artifact"
    assert only(world).state == "to_do"


def test_other_application_empty_scan_does_not_close(importer: Importer, world: Session) -> None:
    importer.run("datafabric2", "ci", ci(SQL), T0)
    importer.run("gold-bar", "ci", ci(), T0 + timedelta(days=1))
    assert only(world).state == "to_do"


def test_replay_is_idempotent(importer: Importer, world: Session) -> None:
    run = importer.run("datafabric2", "ci", ci(SQL, PICKLE), T0)
    importer.run("datafabric2", "ci", ci(SQL), T0 + timedelta(days=1))
    importer.pipeline.process_run(run, replay_reason="test replay")
    importer.pipeline.process_run(run, replay_reason="test replay")
    states = {(f.location or "").split(":")[0]: f.state for f in world.scalars(select(Finding))}
    assert states == {"src/df/api/reports.py": "to_do", "src/df/jobs/checkpoint.py": "done"}
    assert world.scalar(select(StatusHistory.id).where(StatusHistory.kind == "projection_corrected")) is None


def test_late_snapshot_corrects_the_projection(importer: Importer, world: Session) -> None:
    importer.run("datafabric2", "ci", ci(SQL), T0, run_id=101)
    importer.run("datafabric2", "ci", ci(SQL), T0 + timedelta(days=3), run_id=103)
    f = only(world)
    assert cycles(world, f) == [(T0, None)]
    importer.run(
        "datafabric2", "ci", ci(), T0 + timedelta(days=1), run_id=102
    )  # arrives last, happened second
    world.refresh(f)
    assert cycles(world, f) == [(T0, T0 + timedelta(days=1)), (T0 + timedelta(days=3), None)]
    assert (f.state, f.cycle_no, f.projection_revision) == ("to_do", 2, 2)
    assert ("projection_corrected", 2, 2) in events(world, f)
    superseded = world.scalars(select(FindingResponseCycle).where(FindingResponseCycle.superseded)).all()
    assert len(superseded) == 1  # the old revision is kept, never deleted


def test_rebuild_ignores_invalidated_observations(importer: Importer, world: Session) -> None:
    importer.run("datafabric2", "ci", ci(SQL), T0, run_id=101)
    late = importer.run("datafabric2", "ci", ci(SQL), T0 + timedelta(days=3), run_id=103)
    for obs in world.scalars(select(Observation).where(Observation.scan_run_id == late.id)):
        world.add(
            ObservationCorrection(observation_id=obs.id, kind="invalidated", reason="test", actor="test")
        )
    world.commit()
    importer.run("datafabric2", "ci", ci(), T0 + timedelta(days=1), run_id=102)
    f = only(world)
    world.refresh(f)
    assert cycles(world, f) == [(T0, T0 + timedelta(days=1))]
    assert f.state == "done"


def test_preliminary_branch_runs_do_not_create_or_close(importer: Importer, world: Session) -> None:
    importer.run("datafabric2", "ci", ci(SQL), T0, branch="feature/x")
    assert world.scalars(select(Finding)).all() == []
    importer.run("datafabric2", "ci", ci(SQL), T0 + timedelta(days=1))
    importer.run("datafabric2", "ci", ci(), T0 + timedelta(days=2), branch="feature/x")
    assert only(world).state == "to_do"
