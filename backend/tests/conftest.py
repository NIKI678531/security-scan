"""Test harness: isolated SQLite DB + blob dir per test, dev-mode auth, a small v2 world.

World: ``datafabric2`` (onboarded, Owner Daniel Chan) and ``gold-bar`` (onboarded, Owner Priya Nair), each
with CI / UAT / CD workflows; ``research-flow`` (not onboarded, Owner Daniel Chan). Dev personas: Dashboard
Admin (Niki Li) and Admin over all Applications (Kelvin Ng) by role; Admin over selected Applications (Grace
Ho, scope ``gold-bar``) by an Admin console grant; Owners come from application_owners (Spec 0015).
"""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_TMP = Path(tempfile.mkdtemp(prefix="sscc-test-"))
os.environ.update(
    {
        "SSCC_ENVIRONMENT": "test",
        "SSCC_AUTH_MODE": "dev",
        "SSCC_DATABASE_URL": f"sqlite:///{(_TMP / 'test.db').as_posix()}",
        "SSCC_BLOB_LOCAL_DIR": str(_TMP / "blobs"),
        "SSCC_GITHUB_WEBHOOK_SECRET": "test-webhook-secret",
        "SSCC_RATE_LIMIT_PER_MINUTE": "100000",
        "SSCC_COOKIE_SECURE": "false",
    }
)

import pytest  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from httpx import Response  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from sscc import samples  # noqa: E402
from sscc.config import AuthMode, Settings, get_settings  # noqa: E402
from sscc.db import Base, get_engine, get_sessionmaker  # noqa: E402
from sscc.identity.credentials import set_password  # noqa: E402
from sscc.identity.dependencies import Identity, build_principal  # noqa: E402
from sscc.identity.dev import DEV_PERSONAS  # noqa: E402
from sscc.identity.principal import SYSTEM, Principal  # noqa: E402
from sscc.ingestion.blobstore import get_blob_store  # noqa: E402
from sscc.ingestion.pipeline import Pipeline, import_local_run  # noqa: E402
from sscc.models import Application, Environment, Person, Repository, ScanRun, UserRole, Workflow  # noqa: E402
from sscc.ownership.service import set_owners  # noqa: E402
from sscc.registry import ensure_holidays  # noqa: E402
from sscc.timeutil import frozen_time  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
INSTALLATION_ID = 51_234_567
DF2_REPO_ID = 812_345_678
GOLD_REPO_ID = 812_345_999
# github_workflow_id per (application, pipeline)
WF = {
    ("datafabric2", "ci"): 90_001,
    ("datafabric2", "uat"): 90_002,
    ("datafabric2", "cd"): 90_003,
    ("gold-bar", "ci"): 90_101,
    ("gold-bar", "uat"): 90_102,
    ("gold-bar", "cd"): 90_103,
}
ARTIFACT = {"ci": "scan-results", "uat": "dast-results", "cd": "release-results"}
DF2_OWNER = DEV_PERSONAS["df2-owner"].oid
GOLD_OWNER = DEV_PERSONAS["gold-owner"].oid
SELECTED_ADMIN = DEV_PERSONAS["admin-selected"].oid


@pytest.fixture(autouse=True)
def _fresh_db() -> Iterator[None]:
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    shutil.rmtree(_TMP / "blobs", ignore_errors=True)
    yield


@pytest.fixture
def session() -> Iterator[Session]:
    with get_sessionmaker()() as s:
        yield s


def _app(
    session: Session, app_id: str, name: str, repo_id: int | None, owners: list[str], onboarded: bool
) -> None:
    app = Application(id=app_id, name=name, importance="high", status="active")
    if onboarded:
        app.onboarding_status, app.tracking_mode = "onboarded", "official"
        app.onboarded_at = datetime(2026, 3, 1, tzinfo=UTC)
    session.add(app)
    session.flush()
    with frozen_time(datetime(2026, 3, 1, tzinfo=UTC)):
        set_owners(session, SYSTEM, app, owners, source="test")
    if repo_id is None:
        return
    repo = Repository(
        installation_id=INSTALLATION_ID,
        github_repo_id=repo_id,
        org="csop-ai",
        name=app_id,
        application_id=app_id,
    )
    env = Environment(
        application_id=app_id, name="UAT", type="uat", base_url=f"https://{app_id}-uat.example.internal"
    )
    session.add_all([repo, env])
    session.flush()
    for pipe in ("ci", "uat", "cd"):
        session.add(
            Workflow(
                repository_id=repo.id,
                github_workflow_id=WF[(app_id, pipe)],
                name=f"{name} {pipe.upper()}",
                pipeline=pipe,
                expected_cadence_hours=24 if pipe != "cd" else 168,
                environment_id=env.id if pipe != "ci" else None,
                expected_artifacts=[ARTIFACT[pipe]],
            )
        )
    session.flush()


@pytest.fixture
def world(session: Session) -> Session:
    for p in DEV_PERSONAS.values():
        session.add(Person(entra_oid=p.oid, display_name=p.name, email=p.email, source="registry"))
    session.flush()
    _app(session, "datafabric2", "Datafabric2", DF2_REPO_ID, [DF2_OWNER], True)
    _app(session, "gold-bar", "Gold Bar management system", GOLD_REPO_ID, [GOLD_OWNER], True)
    _app(session, "research-flow", "ResearchFlow", None, [DF2_OWNER], False)
    session.add(
        UserRole(
            person_oid=SELECTED_ADMIN,
            role="admin",
            scope_rule="selected",
            application_ids=["gold-bar"],
            granted_by="test",
        )
    )
    ensure_holidays(session)
    session.commit()
    return session


def principal(session: Session, key: str) -> Principal:
    p = DEV_PERSONAS[key]
    return build_principal(session, Identity(p.oid, p.name, p.email, frozenset(p.roles), "dev"))


def semgrep(*results: tuple[str, str, int, str]) -> dict[str, Any]:
    """Semgrep SARIF with stable matchBasedId fingerprints (rule ids from ``samples.SEMGREP_RULES``)."""
    return samples.semgrep_sarif(list(results))


RULE_SQL = "python.lang.security.audit.formatted-sql-query.formatted-sql-query"
RULE_PICKLE = "python.lang.security.deserialization.pickle.avoid-pickle"


class Importer:
    """Imports synthetic runs through the real pipeline (same DQ path as live ingestion)."""

    def __init__(self, session: Session):
        self.session = session
        self.pipeline = Pipeline(session, get_settings(), get_blob_store(get_settings()))
        self.counter = 0

    def run(
        self,
        app_id: str,
        pipe: str,
        files: dict[str, Any] | None,
        when: datetime,
        *,
        run_id: int | None = None,
        conclusion: str = "success",
        branch: str = "main",
    ) -> ScanRun:
        self.counter += 1
        repo_gh = DF2_REPO_ID if app_id == "datafabric2" else GOLD_REPO_ID
        repo = self.session.scalars(select(Repository).where(Repository.github_repo_id == repo_gh)).one()
        wf = self.session.scalars(
            select(Workflow).where(Workflow.github_workflow_id == WF[(app_id, pipe)])
        ).one()
        gh_id = run_id or 5_000 + self.counter
        stamp = when.isoformat().replace("+00:00", "Z")
        data = {
            "id": gh_id,
            "run_number": self.counter,
            "run_attempt": 1,
            "event": "push",
            "status": "completed",
            "conclusion": conclusion,
            "head_branch": branch,
            "head_sha": f"{gh_id:040d}",
            "created_at": stamp,
            "run_started_at": stamp,
            "updated_at": stamp,
            "html_url": f"https://github.com/csop-ai/{app_id}/actions/runs/{gh_id}",
            "jobs": [{"name": "scan", "conclusion": conclusion}],
        }
        artifacts = {ARTIFACT[pipe]: samples.zip_files(files)} if files is not None else {}
        with frozen_time(when):
            return import_local_run(self.pipeline, repo, wf, data, artifacts)


@pytest.fixture
def importer(world: Session) -> Importer:
    return Importer(world)


@pytest.fixture
def client(world: Session) -> Iterator[TestClient]:
    from sscc.main import create_app

    with TestClient(create_app()) as c:
        yield c


def as_user(key: str) -> dict[str, str]:
    return {"X-SSCC-Dev-User": key, "X-SSCC-Request": "1"}


# ---------------------------------------------------------------- password sign-in (ADR 0029 / Spec 0013)

PASSWORD = "correct horse battery"  # test-only credential
CSRF = {"X-SSCC-Request": "1"}


def password_settings(**overrides: Any) -> Settings:
    base = get_settings()
    values: dict[str, Any] = {
        "environment": base.environment,
        "database_url": base.database_url,
        "blob_local_dir": base.blob_local_dir,
        "auth_mode": AuthMode.PASSWORD,
        "cookie_secure": False,
        "rate_limit_per_minute": 100000,
        **overrides,
    }
    return Settings(**values)


def with_password(
    session: Session,
    settings: Settings,
    email: str,
    *,
    roles: tuple[str, ...] = (),
    password: str | None = PASSWORD,
    kind: str = "user_set",
) -> Person:
    """Give ``email`` (an existing person, else a new Auth Gateway person) role grants and a password."""
    person = session.scalars(select(Person).where(Person.email == email)).first()
    if person is None:
        person = Person(
            entra_oid=f"gateway:{email}", display_name=email.split("@")[0], email=email, source="gateway"
        )
        session.add(person)
        session.flush()
    for role in roles:
        session.add(UserRole(person_oid=person.entra_oid, role=role, granted_by="test"))
    if password is not None:
        set_password(session, settings, person.entra_oid, password, kind=kind, set_by="test")
    session.commit()
    return person


@pytest.fixture
def pw_settings() -> Settings:
    return password_settings()


@pytest.fixture
def pw_app(world: Session, pw_settings: Settings) -> FastAPI:
    """``SSCC_AUTH_MODE=password`` app; Niki Li is a Dashboard Admin with a password she chose herself."""
    from sscc.main import create_app

    with_password(world, pw_settings, "niki.li@csopasset.com", roles=("dashboard_admin",))
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: pw_settings
    return app


def sign_in(
    c: TestClient, account: str, password: str = PASSWORD, new_password: str | None = None
) -> Response:
    body: dict[str, str] = {"account": account, "password": password}
    if new_password is not None:
        body["new_password"] = new_password
    return c.post("/api/auth/login", json=body, headers=CSRF)
