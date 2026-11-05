"""Ownership migration CLI and Alembic 0003/0004 (spec 0002 acceptance 4, 5, 11).

These tests build a real SQLite database with Alembic (in a subprocess, so the app's cached engine is not
touched), load legacy rows - Business / Technical Owner contacts, ``assigned`` findings, open assignments,
retired grants, saved views - and run the migration against it.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine, inspect, select, text
from sqlalchemy.orm import Session, sessionmaker

from sscc.audit import service as audit
from sscc.db import _enable_sqlite_foreign_keys
from sscc.identity.principal import Principal
from sscc.models import (
    Application,
    Assignment,
    AuditEvent,
    Person,
    SavedView,
    StatusHistory,
    UserRole,
)
from sscc.ownership.migration import migrate_ownership, migrate_saved_view_query
from sscc.ownership.service import set_owners
from sscc.timeutil import utcnow

BACKEND = Path(__file__).resolve().parents[1]
ADMIN = Principal(oid="admin-1", name="Grace Ho")


def alembic(db: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "SSCC_DATABASE_URL": f"sqlite:///{db.as_posix()}"}
    return subprocess.run(  # noqa: S603 - fixed argv: this interpreter running alembic
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _engine(db: Path) -> Engine:
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    _enable_sqlite_foreign_keys(engine)
    return engine


def test_alembic_upgrade_downgrade_roundtrip(tmp_path: Path) -> None:
    db = tmp_path / "roundtrip.db"
    for step in (("upgrade", "head"), ("downgrade", "base"), ("upgrade", "head"), ("check",)):
        result = alembic(db, *step)
        assert result.returncode == 0, result.stderr[-2000:]


@pytest.fixture
def legacy(tmp_path: Path) -> Iterator[tuple[Path, Session]]:
    """Database at 0003 holding pre-ADR-0014 data."""
    db = tmp_path / "legacy.db"
    result = alembic(db, "upgrade", "0003")
    assert result.returncode == 0, result.stderr[-2000:]
    engine = _engine(db)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    now = utcnow()
    session.add_all(
        [
            Person(entra_oid="p-daniel", display_name="Daniel Chan", email="DANIEL.CHAN@example.invalid"),
            Person(entra_oid="p-priya", display_name="Priya  Nair", email=None),
            Person(entra_oid="p-ken", display_name="Ken Wong", email="ken.wong@example.invalid"),
            Person(entra_oid="p-alex1", display_name="Alex Ho", email=None),
            Person(entra_oid="p-alex2", display_name="Alex Ho", email=None),
        ]
    )
    session.add_all(
        [
            Application(id="app-mapped", name="Mapped", status="active", tracking_mode="official"),
            Application(id="app-unmatched", name="Unmatched", status="active", tracking_mode="official"),
            Application(id="app-dry", name="Dry", status="onboarding", tracking_mode="dry_run"),
        ]
    )
    session.flush()
    legacy_owner = text(
        "UPDATE applications SET business_owner = :bn, business_owner_email = :be, technical_owner = :tn, "
        "technical_owner_email = :te WHERE id = :id"
    )
    session.execute(
        legacy_owner,
        {
            "id": "app-mapped",
            "bn": "Daniel",
            "be": "daniel.chan@example.invalid",
            "tn": "priya nair",
            "te": None,
        },
    )
    session.execute(
        legacy_owner,
        {"id": "app-unmatched", "bn": "Nobody", "be": "nobody@example.invalid", "tn": None, "te": None},
    )
    session.execute(legacy_owner, {"id": "app-dry", "bn": "Alex Ho", "be": None, "tn": None, "te": None})

    def finding(key: str, status: str) -> int:
        return session.execute(
            text(
                "INSERT INTO findings (application_id, finding_type, scanner, title, fingerprint, "
                "fingerprint_version, scanner_severity, status, first_seen_at, last_seen_at, "
                "observation_count, reopen_count, created_at, updated_at, row_version) "
                "VALUES ('app-mapped', 'sast', 'semgrep', :title, :fingerprint, 't', 'high', :status, "
                ":first_seen_at, :last_seen_at, 0, 0, :created_at, :updated_at, 1) RETURNING id"
            ),
            {
                "title": key,
                "fingerprint": key,
                "status": status,
                "first_seen_at": now,
                "last_seen_at": now,
                "created_at": now,
                "updated_at": now,
            },
        ).scalar_one()

    assigned, working = finding("assigned one", "new"), finding("in remediation", "in_remediation")
    finding("untouched", "new")
    session.execute(
        text(
            "UPDATE findings SET status = 'assigned', assignee_oid = 'p-ken', assignee_name = 'Ken Wong' "
            "WHERE id = :id"
        ),
        {"id": assigned},
    )
    session.add(
        StatusHistory(finding_id=assigned, from_status="triage", to_status="assigned", actor="Grace Ho")
    )
    session.add_all(
        [
            Assignment(
                finding_id=assigned, assignee_oid="p-ken", assignee_name="Ken Wong", assigned_by="Grace Ho"
            ),
            Assignment(
                finding_id=working, assignee_oid="p-ken", assignee_name="Ken Wong", assigned_by="Grace Ho"
            ),
            UserRole(entra_oid="p-ken", role="assignee", application_id="app-mapped", granted_by="t"),
            UserRole(entra_oid="p-daniel", role="app_owner", application_id="app-mapped", granted_by="t"),
            UserRole(entra_oid="p-ken", role="auditor", application_id="app-dry", granted_by="t"),
            SavedView(
                owner_oid="p-ken",
                name="mine",
                query="assignee=me&status=assigned,in_remediation&open_only=true",
            ),
        ]
    )
    session.commit()
    try:
        yield db, session
    finally:
        session.close()
        engine.dispose()


def test_saved_view_query_migration() -> None:
    assert migrate_saved_view_query("assignee=me&status=assigned,in_remediation&open_only=true") == (
        "status=in_remediation&open_only=true"
    )
    assert (
        migrate_saved_view_query("status=assigned&sort=-priority") == "status=in_remediation&sort=-priority"
    )
    assert migrate_saved_view_query("q=sql&open_only=true") == "q=sql&open_only=true"


def test_dry_run_changes_nothing(legacy: tuple[Path, Session]) -> None:
    _, session = legacy
    events_before = session.scalar(select(AuditEvent.id).order_by(AuditEvent.id.desc()).limit(1))
    report = migrate_ownership(session, apply=False)
    assert not report.applied and len(report.findings_migrated) == 1
    session.expire_all()
    assert session.scalar(text("SELECT status FROM findings WHERE title = 'assigned one'")) == "assigned"
    assert (
        session.scalars(select(Application).where(Application.owner_migration_required.is_(True))).all() == []
    )
    assert not session.get_one(Application, "app-mapped").owners
    assert session.scalar(select(AuditEvent.id).order_by(AuditEvent.id.desc()).limit(1)) == events_before


def test_apply_migrates_owners_statuses_assignments_roles_and_views(legacy: tuple[Path, Session]) -> None:
    db, session = legacy
    report = migrate_ownership(session, apply=True)
    session.expire_all()

    mapped = session.get_one(Application, "app-mapped")
    assert [o.person_oid for o in mapped.owners] == ["p-daniel", "p-priya"]
    assert {o["matched_by"] for o in report.owners_mapped[0]["owners"]} == {"email", "name"}
    assert mapped.owner_migration_required is False
    unresolved = {u["application_id"]: u for u in report.owners_unresolved}
    assert set(unresolved) == {"app-unmatched", "app-dry"}
    assert unresolved["app-dry"]["unmatched"][0]["reason"] == "ambiguous name"
    assert unresolved["app-unmatched"]["legacy"]["business_owner_email"] == "nobody@example.invalid"
    assert report.blocking == ["app-unmatched"]  # the dry-run app is flagged but does not block

    assigned = session.execute(
        text("SELECT id, status FROM findings WHERE title = 'assigned one'")
    ).one()
    assert assigned.status == "in_remediation"
    history = [
        h.to_status
        for h in session.scalars(select(StatusHistory).where(StatusHistory.finding_id == assigned.id))
    ]
    assert history == ["assigned", "in_remediation"]  # the legacy row is kept, the move is appended
    assert session.scalars(select(Assignment).where(Assignment.ended_at.is_(None))).all() == []
    assert len(session.scalars(select(Assignment)).all()) == 2
    retired = session.scalars(
        select(AuditEvent).where(AuditEvent.action == "finding.assignment_retired")
    ).all()
    assert len(retired) == 2
    grants = {g.role: g.revoked_at for g in session.scalars(select(UserRole))}
    assert grants["assignee"] is not None and grants["app_owner"] is not None and grants["auditor"] is None
    assert session.scalars(select(SavedView)).one().query == "status=in_remediation&open_only=true"
    assert audit.verify_chain(session).ok

    again = migrate_ownership(session, apply=True)
    assert (again.findings_migrated, again.assignments_ended, again.roles_revoked) == ([], 0, 0)
    assert again.saved_views_updated == [] and again.owners_mapped == []

    # 0004 refuses while an active/official application still needs Owners ...
    refused = alembic(db, "upgrade", "head")
    assert refused.returncode != 0 and "app-unmatched" in refused.stderr
    # ... and runs once a Security Admin has set them.
    session.add(Person(entra_oid="p-new", display_name="New Owner", email="new@example.invalid"))
    session.flush()
    set_owners(session, ADMIN, session.get_one(Application, "app-unmatched"), ["p-new"], source="api")
    session.commit()
    session.close()
    upgraded = alembic(db, "upgrade", "head")
    assert upgraded.returncode == 0, upgraded.stderr[-2000:]
    columns = {c["name"] for c in inspect(_engine(db)).get_columns("findings")}
    assert "assignee_oid" not in columns and "status" in columns


def test_0004_refuses_unmigrated_database(legacy: tuple[Path, Session]) -> None:
    db, session = legacy
    session.close()
    refused = alembic(db, "upgrade", "head")
    assert refused.returncode != 0
    assert "still in the retired 'assigned' status" in refused.stderr
    assert "never processed by the ownership migration" in refused.stderr


def test_cli_wiring(registry: Session) -> None:
    from sscc.worker import main

    assert main(["migrate-ownership"]) == 0  # demo registry already has owners: nothing to do, nothing blocks
