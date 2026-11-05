"""Test harness: isolated SQLite DB + blob dir per test, dev-mode auth, registry for datafabric2."""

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
    }
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from sscc import samples  # noqa: E402
from sscc.config import get_settings  # noqa: E402
from sscc.db import Base, get_engine, get_sessionmaker  # noqa: E402
from sscc.identity.dependencies import resolve_principal  # noqa: E402
from sscc.identity.dev import DEV_PERSONAS  # noqa: E402
from sscc.identity.entra import TokenIdentity  # noqa: E402
from sscc.identity.principal import Principal  # noqa: E402
from sscc.ingestion.blobstore import get_blob_store  # noqa: E402
from sscc.ingestion.pipeline import Pipeline, import_local_run  # noqa: E402
from sscc.models import Person, Repository, ScanRun, Workflow  # noqa: E402
from sscc.registry import load_registry  # noqa: E402
from sscc.seed import DEMO_REGISTRY, DF2_REPO_ID, WF_CD, WF_CI, WF_UAT  # noqa: E402
from sscc.timeutil import frozen_time  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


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


@pytest.fixture
def registry(session: Session) -> Session:
    """Demo registry: datafabric2 (owners df2-owner + df2-coowner) and payments-portal (owner pay-owner)."""
    for persona in DEV_PERSONAS.values():
        session.add(Person(entra_oid=persona.oid, display_name=persona.name, email=persona.email))
    session.flush()
    load_registry(session, DEMO_REGISTRY)
    return session


def persona(session: Session, key: str) -> Principal:
    p = DEV_PERSONAS[key]
    return resolve_principal(
        session, TokenIdentity(p.oid, p.name, p.email, frozenset(p.groups), frozenset()), get_settings()
    )


class Importer:
    """Imports synthetic runs through the real pipeline."""

    def __init__(self, session: Session):
        self.session = session
        self.pipeline = Pipeline(session, get_settings(), get_blob_store(get_settings()))
        self.counter = 0

    def run(
        self,
        workflow_gh_id: int,
        artifacts: dict[str, bytes],
        when: datetime,
        *,
        branch: str = "main",
        event: str = "push",
        run_id: int | None = None,
        jobs: list[dict[str, Any]] | None = None,
        title: str | None = None,
    ) -> ScanRun:
        self.counter += 1
        repo = self.session.scalars(select(Repository).where(Repository.github_repo_id == DF2_REPO_ID)).one()
        wf = self.session.scalars(select(Workflow).where(Workflow.github_workflow_id == workflow_gh_id)).one()
        spec = samples.RunSpec(
            run_id=run_id or 5_000 + self.counter,
            workflow_id=workflow_gh_id,
            run_number=self.counter,
            completed_at=when,
            branch=branch,
            event=event,
            jobs=jobs,
            display_title=title,
        )
        with frozen_time(when):
            return import_local_run(self.pipeline, repo, wf, spec.to_github(repo.full_name), artifacts)

    @staticmethod
    def ci_package(semgrep: list[Any] | None = None, **semgrep_kw: Any) -> bytes:
        return samples.ci_security_package(
            samples.semgrep_sarif(semgrep, **semgrep_kw), samples.trivy_sarif(), samples.gitleaks_sarif([])
        )

    def ci(self, when: datetime, semgrep: list[Any] | None = None, **kw: Any) -> ScanRun:
        """CI Security Build Pipeline: one nested ``ci-security-reports-package`` artifact."""
        return self.run(WF_CI, {"ci-security-reports-package": self.ci_package(semgrep)}, when, **kw)

    def cd(
        self,
        when: datetime,
        alerts: list[Any] | None = None,
        ai: list[Any] | None = None,
        *,
        review_status: str = "completed",
        tamper_marker: bool = False,
    ) -> ScanRun:
        """CD release (target=PRD): static copy + ZAP report with marker + Claude Code review."""
        artifacts = {
            "ci-static-security-reports": self.ci_package(),
            "dynamic-security-report": samples.zip_files(
                samples.dynamic_security_report(alerts, tamper_marker=tamper_marker)
            ),
            "penetration-test-report": samples.zip_files(
                samples.penetration_report(samples.claude_review(ai, status=review_status))
            ),
        }
        return self.run(
            WF_CD,
            artifacts,
            when,
            event="workflow_dispatch",
            jobs=samples.CD_JOBS_PRD,
            title="CD Security Scan Release Pipeline | target=PRD",
        )

    def daily(self, when: datetime, artifacts: dict[str, bytes], *, ran: bool = True) -> ScanRun:
        return self.run(
            WF_UAT,
            artifacts,
            when,
            event="schedule",
            jobs=samples.DAILY_JOBS_RAN if ran else samples.DAILY_JOBS_SKIPPED,
        )


@pytest.fixture
def importer(registry: Session) -> Importer:
    return Importer(registry)


@pytest.fixture
def client(registry: Session) -> Iterator[TestClient]:
    from sscc.main import create_app

    with TestClient(create_app()) as c:
        yield c


def as_user(key: str) -> dict[str, str]:
    return {"X-SSCC-Dev-User": key}


def utc(y: int, m: int, d: int, hh: int = 2) -> datetime:
    return datetime(y, m, d, hh, tzinfo=UTC)
