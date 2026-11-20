"""Live ingestion path against a mocked GitHub API: run -> jobs -> artifacts -> redirect download -> DQ."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import SecretStr
from sqlalchemy import select

from sscc import samples
from sscc.config import Settings, get_settings
from sscc.domain import DQStatus
from sscc.github.client import GitHubClient
from sscc.ingestion.blobstore import get_blob_store
from sscc.ingestion.pipeline import Pipeline
from sscc.models import Finding, Repository, ScanRun, Workflow
from tests.conftest import DF2_REPO_ID, INSTALLATION_ID, WF, Importer

WF_CI, WF_UAT = WF[("datafabric2", "ci")], WF[("datafabric2", "uat")]

RUN_ID, ARTIFACT_ID = 41041834745, 12970133239
BLOB_URL = "https://pipelinesghubeus.blob.core.windows.net/artifact.zip?sig=signed"


@pytest.fixture(autouse=True)
def datafabric2_contract(importer: Importer) -> None:
    """The verified datafabric2 artifact contract (docs/input-contract.md) instead of the test defaults."""
    for wf in importer.session.scalars(select(Workflow)):
        if wf.github_workflow_id == WF_CI:
            wf.expected_artifacts = samples.CONTRACT_CI
        elif wf.github_workflow_id == WF_UAT:
            wf.expected_artifacts = samples.CONTRACT_DAILY
    importer.session.commit()


@pytest.fixture
def app_settings() -> Settings:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    return get_settings().model_copy(update={"github_app_id": "12345", "github_private_key": SecretStr(pem)})


def github(handler_runs: dict[str, Any], package: bytes, seen: list[httpx.Request]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        path = request.url.path
        if request.url.host != "api.github.com":
            return httpx.Response(200, content=package)
        if path == f"/app/installations/{INSTALLATION_ID}/access_tokens":
            return httpx.Response(201, json={"token": "ghs_test", "expires_at": "2099-01-01T00:00:00Z"})
        if path.endswith(f"/actions/runs/{RUN_ID}"):
            return httpx.Response(200, json=handler_runs["run"])
        if path.endswith(f"/actions/runs/{RUN_ID}/jobs"):
            return httpx.Response(200, json={"total_count": 1, "jobs": handler_runs["jobs"]})
        if path.endswith(f"/actions/runs/{RUN_ID}/artifacts"):
            return httpx.Response(
                200,
                json={"total_count": len(handler_runs["artifacts"]), "artifacts": handler_runs["artifacts"]},
            )
        if path.endswith(f"/actions/artifacts/{ARTIFACT_ID}/zip"):
            return httpx.Response(302, headers={"Location": BLOB_URL})
        return httpx.Response(404, json={"message": "Not Found"})

    return httpx.MockTransport(handler)


def _run(workflow_id: int, title: str = "") -> dict[str, Any]:
    run = samples.RunSpec(
        run_id=RUN_ID,
        workflow_id=workflow_id,
        run_number=180,
        completed_at=datetime(2026, 10, 30, 10, 36, tzinfo=UTC),
        event="push",
        display_title=title,
    ).to_github("csop-ai/datafabric2")
    run["name"] = title
    return run


def test_live_ci_ingestion_downloads_without_leaking_token(
    importer: Importer, app_settings: Settings
) -> None:
    s = importer.session
    package = samples.ci_security_package(
        samples.semgrep_sarif(samples.SEMGREP_RESULTS), samples.trivy_sarif(), samples.gitleaks_sarif([])
    )
    seen: list[httpx.Request] = []
    data = {
        "run": _run(WF_CI, "Fix connector retry handling (#42)"),
        "jobs": [{"name": "Code Scan (SAST + Secrets + Dependency)", "conclusion": "success"}],
        "artifacts": [
            {
                "id": ARTIFACT_ID,
                "name": "ci-security-reports-package",
                "size_in_bytes": len(package),
                "expired": False,
                "created_at": "2026-10-30T10:35:17Z",
                "expires_at": "2026-11-06T10:35:17Z",
            }
        ],
    }
    client = GitHubClient(app_settings, transport=github(data, package, seen))
    repo = s.scalars(select(Repository).where(Repository.github_repo_id == DF2_REPO_ID)).one()
    result = Pipeline(s, app_settings, get_blob_store(app_settings), client).ingest(repo.id, RUN_ID)

    assert result.state == "done"
    run = s.scalars(select(ScanRun)).one()
    assert run.dq_status == DQStatus.PASSED
    assert run.jobs == data["jobs"]
    assert run.display_title == "Fix connector retry handling (#42)"
    assert run.imported_observation_count == 13 + len(samples.TRIVY_VULNS)
    assert run.artifacts[0].sha256 and run.artifacts[0].download_status == "stored"
    blob_requests = [r for r in seen if r.url.host != "api.github.com"]
    assert blob_requests and all("authorization" not in r.headers for r in blob_requests)
    assert all(r.method == "GET" or r.url.path.endswith("access_tokens") for r in seen)  # read-only API use
    assert s.query(Finding).count() == 13 + len(samples.TRIVY_VULNS)


def test_live_gated_daily_run_is_not_applicable(importer: Importer, app_settings: Settings) -> None:
    seen: list[httpx.Request] = []
    data = {
        "run": _run(WF_UAT, "Daily UAT Security Scan and pentest | HK 00:00"),
        "jobs": samples.DAILY_JOBS_SKIPPED,
        "artifacts": [],
    }
    client = GitHubClient(app_settings, transport=github(data, b"", seen))
    repo = importer.session.scalars(select(Repository).where(Repository.github_repo_id == DF2_REPO_ID)).one()
    Pipeline(importer.session, app_settings, get_blob_store(app_settings), client).ingest(repo.id, RUN_ID)
    run = importer.session.scalars(select(ScanRun)).one()
    assert run.dq_status == DQStatus.NOT_APPLICABLE
    assert json.dumps(run.dq_messages).count("producing jobs skipped") == 1
