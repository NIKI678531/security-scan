"""Read-only GitHub App client (plan 5.4): Metadata/Actions/Checks/Pull requests read.

No write endpoints exist in this module by design - SSCC never re-runs workflows, creates issues or
modifies code.
"""

from __future__ import annotations

import hashlib
import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx
import jwt

from sscc import telemetry
from sscc.config import Settings

log = logging.getLogger(__name__)


class GitHubError(Exception):
    pass


class RateLimited(GitHubError):
    def __init__(self, reset_at: float):
        super().__init__(f"GitHub rate limit low; resets at {reset_at}")
        self.reset_at = reset_at


class ArtifactGone(GitHubError):
    pass


@dataclass
class _Token:
    value: str
    expires_at: float


class GitHubClient:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None):
        if not settings.github_app_id or not settings.github_private_key.get_secret_value():
            raise GitHubError("GitHub App is not configured (SSCC_GITHUB_APP_ID / SSCC_GITHUB_PRIVATE_KEY)")
        self.settings = settings
        self._tokens: dict[int, _Token] = {}
        self._http = httpx.Client(
            base_url=settings.github_api_url,
            transport=transport,
            timeout=httpx.Timeout(30.0, read=120.0),
            headers={
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "sscc-reader",
            },
        )
        # Separate client for signed artifact URLs: no base URL, no default headers, never the GitHub token.
        self._download = httpx.Client(transport=transport, timeout=httpx.Timeout(30.0, read=300.0))
        self.rate_remaining: int | None = None

    # ------------------------------------------------------------------ auth

    def _app_jwt(self) -> str:
        now = int(time.time())
        payload = {"iat": now - 60, "exp": now + 540, "iss": self.settings.github_app_id}
        return jwt.encode(payload, self.settings.github_private_key.get_secret_value(), algorithm="RS256")

    def _installation_token(self, installation_id: int) -> str:
        cached = self._tokens.get(installation_id)
        if cached and cached.expires_at - 300 > time.time():
            return cached.value
        resp = self._http.post(
            f"/app/installations/{installation_id}/access_tokens",
            headers={"Authorization": f"Bearer {self._app_jwt()}"},
        )
        self._check(resp)
        body = resp.json()
        expires = datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00")).timestamp()
        self._tokens[installation_id] = _Token(body["token"], expires)
        return body["token"]

    # ------------------------------------------------------------------ plumbing

    def _check(self, resp: httpx.Response) -> None:
        remaining = resp.headers.get("X-RateLimit-Remaining")
        if remaining is not None:
            self.rate_remaining = int(remaining)
            reset = float(resp.headers.get("X-RateLimit-Reset", time.time() + 900))
            if self.rate_remaining < 2 * self.settings.github_rate_limit_floor:
                telemetry.emit("github.rate_limit", remaining=self.rate_remaining, reset_at=reset)
            if self.rate_remaining < self.settings.github_rate_limit_floor:
                log.warning("GitHub rate limit low: %s remaining", remaining)
                raise RateLimited(reset)
        if resp.status_code in (403, 429) and (
            "rate limit" in resp.text.lower() or "Retry-After" in resp.headers
        ):
            reset = time.time() + float(resp.headers.get("Retry-After", 900))
            raise RateLimited(reset)
        if resp.status_code == 410:
            raise ArtifactGone(resp.text[:200])
        if resp.status_code >= 400:
            raise GitHubError(
                f"GitHub API {resp.request.method} {resp.request.url.path} -> {resp.status_code}"
            )

    def _get(self, installation_id: int, path: str, params: dict[str, Any] | None = None) -> httpx.Response:
        resp = self._http.get(
            path,
            params=params,
            headers={"Authorization": f"Bearer {self._installation_token(installation_id)}"},
        )
        self._check(resp)
        return resp

    def _paginate(
        self, installation_id: int, path: str, key: str, params: dict[str, Any]
    ) -> Iterator[dict[str, Any]]:
        page = 1
        while True:
            body = self._get(installation_id, path, {**params, "per_page": 100, "page": page}).json()
            items = body.get(key, [])
            yield from items
            if len(items) < 100:
                return
            page += 1

    # ------------------------------------------------------------------ read API

    def list_workflows(self, installation_id: int, owner: str, repo: str) -> list[dict[str, Any]]:
        return list(
            self._paginate(installation_id, f"/repos/{owner}/{repo}/actions/workflows", "workflows", {})
        )

    def get_run(self, installation_id: int, owner: str, repo: str, run_id: int) -> dict[str, Any]:
        return self._get(installation_id, f"/repos/{owner}/{repo}/actions/runs/{run_id}").json()

    def list_workflow_runs(
        self, installation_id: int, owner: str, repo: str, workflow_id: int, created_since: datetime
    ) -> Iterator[dict[str, Any]]:
        params = {
            "created": f">={created_since.strftime('%Y-%m-%dT%H:%M:%SZ')}",
            "exclude_pull_requests": "false",
        }
        yield from self._paginate(
            installation_id,
            f"/repos/{owner}/{repo}/actions/workflows/{workflow_id}/runs",
            "workflow_runs",
            params,
        )

    def list_run_artifacts(
        self, installation_id: int, owner: str, repo: str, run_id: int
    ) -> list[dict[str, Any]]:
        return list(
            self._paginate(
                installation_id, f"/repos/{owner}/{repo}/actions/runs/{run_id}/artifacts", "artifacts", {}
            )
        )

    def list_run_jobs(self, installation_id: int, owner: str, repo: str, run_id: int) -> list[dict[str, Any]]:
        """Job names and conclusions of the latest attempt (decides which artifacts are expected)."""
        jobs = self._paginate(
            installation_id, f"/repos/{owner}/{repo}/actions/runs/{run_id}/jobs", "jobs", {"filter": "latest"}
        )
        return [{"name": j.get("name"), "conclusion": j.get("conclusion")} for j in jobs]

    def download_artifact(
        self, installation_id: int, owner: str, repo: str, artifact_id: int, max_bytes: int
    ) -> tuple[bytes, str]:
        """Stream the artifact zip, enforcing a size cap. Returns (bytes, sha256)."""
        token = self._installation_token(installation_id)
        resp = self._http.get(
            f"/repos/{owner}/{repo}/actions/artifacts/{artifact_id}/zip",
            headers={"Authorization": f"Bearer {token}"},
            follow_redirects=False,
        )
        if resp.status_code not in (301, 302, 303, 307, 308):
            self._check(resp)
            raise GitHubError(f"unexpected status {resp.status_code} for artifact download")
        location = resp.headers["Location"]
        digest = hashlib.sha256()
        chunks: list[bytes] = []
        size = 0
        # The redirect target is a short-lived signed URL; the GitHub token must not be forwarded to it.
        with self._download.stream("GET", location) as download:
            if download.status_code >= 400:
                raise GitHubError(f"artifact download failed with {download.status_code}")
            for chunk in download.iter_bytes():
                size += len(chunk)
                if size > max_bytes:
                    raise GitHubError(f"artifact {artifact_id} exceeds {max_bytes} bytes")
                digest.update(chunk)
                chunks.append(chunk)
        return b"".join(chunks), digest.hexdigest()
