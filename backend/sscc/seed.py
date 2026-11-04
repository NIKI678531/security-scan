"""Seed the database.

    sscc-seed --registry registry/datafabric2.json   # load an Application Registry document (real onboarding)
    sscc-seed --demo                                 # dev/test only: 9 weeks of synthetic datafabric2 history

The demo pushes synthetic artifacts through the real ingestion pipeline and the real workflow service
(with time pinned per step), so dashboards, SLA states, trends, retests, reopen and exceptions are all
produced by production code paths.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc import samples
from sscc.config import AuthMode, Environment, get_settings
from sscc.db import Base, get_engine, get_sessionmaker
from sscc.domain import FindingStatus
from sscc.findings.service import FindingService
from sscc.identity.dependencies import resolve_principal
from sscc.identity.dev import DEV_PERSONAS
from sscc.identity.entra import TokenIdentity
from sscc.identity.principal import Principal
from sscc.ingestion.blobstore import get_blob_store
from sscc.ingestion.pipeline import Pipeline, import_local_run
from sscc.models import ExceptionRequest, Finding, Person, Repository, Workflow
from sscc.registry import load_registry, load_registry_file
from sscc.schemas import (
    AssignRequest,
    EvidenceRequest,
    ExceptionCreateRequest,
    ExceptionDecisionRequest,
    PriorityRequest,
    RetestRequest,
    TransitionRequest,
)
from sscc.timeutil import HKT, frozen_time, utcnow

log = logging.getLogger("sscc.seed")

DF2_REPO_ID = 812_345_678
PAY_REPO_ID = 812_345_999
INSTALLATION_ID = 51_234_567
WF_CI, WF_CD, WF_UAT, WF_PAY = 90_001, 90_002, 90_003, 90_101

DEMO_REGISTRY: dict[str, Any] = {
    "applications": [
        {
            "id": "datafabric2",
            "name": "DataFabric 2",
            "status": "active",
            "tracking_mode": "official",
            "description": "Enterprise data platform: ingestion, curation and dataset APIs.",
            "business_owner": "Daniel Chan",
            "business_owner_email": "daniel.chan@example.invalid",
            "technical_owner": "Daniel Chan",
            "technical_owner_email": "daniel.chan@example.invalid",
            "escalation_contact": "Head of Data Platform",
            "escalation_contact_email": "dp-head@example.invalid",
            "sla_tier": "standard",
            "owner_group_id": "dev-grp-df2-owners",
            "member_group_id": "dev-grp-df2-engineers",
            "notify_emails": ["datafabric2-team@example.invalid"],
            "environments": [
                {"name": "UAT", "type": "uat", "base_url": "https://datafabric2-uat.example.internal"},
                {
                    "name": "Production",
                    "type": "production",
                    "base_url": "https://datafabric2.example.internal",
                },
            ],
            "repositories": [
                {
                    "installation_id": INSTALLATION_ID,
                    "github_repo_id": DF2_REPO_ID,
                    "org": "csop-ai",
                    "name": "datafabric2",
                    "default_branch": "main",
                    "workflows": [
                        {
                            "github_workflow_id": WF_CI,
                            "name": "CI Security Build Pipeline",
                            "path": ".github/workflows/ci-security-build.yml",
                            "expected_cadence_hours": 168,
                            "required": True,
                            "expected_artifacts": samples.CONTRACT_CI,
                        },
                        {
                            "github_workflow_id": WF_CD,
                            "name": "CD Security Scan Release Pipeline",
                            "path": ".github/workflows/cd-security-scan-release.yml",
                            "expected_cadence_hours": 336,
                            "required": True,
                            "environment": "UAT",
                            "expected_artifacts": samples.CONTRACT_CD,
                        },
                        {
                            "github_workflow_id": WF_UAT,
                            "name": "Daily UAT Security Scan and pentest pipeline",
                            "path": ".github/workflows/daily-uat-security-scan.yml",
                            "expected_cadence_hours": 24,
                            "required": True,
                            "environment": "UAT",
                            "expected_artifacts": samples.CONTRACT_DAILY,
                        },
                    ],
                }
            ],
        },
        {
            "id": "payments-portal",
            "name": "Payments Portal",
            "status": "onboarding",
            "tracking_mode": "dry_run",
            "description": "Second application in dry-run onboarding (not counted in portfolio KPIs).",
            "business_owner": "Sam Lee",
            "business_owner_email": "sam.lee@example.invalid",
            "technical_owner": "Sam Lee",
            "technical_owner_email": "sam.lee@example.invalid",
            "owner_group_id": "dev-grp-pay-owners",
            "member_group_id": "dev-grp-pay-engineers",
            "environments": [],
            "repositories": [
                {
                    "installation_id": INSTALLATION_ID,
                    "github_repo_id": PAY_REPO_ID,
                    "org": "csop-ai",
                    "name": "payments-portal",
                    "default_branch": "main",
                    "workflows": [
                        {
                            "github_workflow_id": WF_PAY,
                            "name": "CI Security Build Pipeline",
                            "path": ".github/workflows/ci-security-build.yml",
                            "expected_cadence_hours": 72,
                            "required": True,
                            "expected_artifacts": ["semgrep-sarif"],
                        }
                    ],
                }
            ],
        },
    ]
}


class Demo:
    def __init__(self, session: Session, today: date):
        self.session = session
        self.today = today
        self.settings = get_settings()
        self.pipeline = Pipeline(session, self.settings, get_blob_store(self.settings))
        self.run_counter = 0
        self.run_numbers: dict[int, int] = {}

    # ------------------------------------------------------------------ helpers

    def at(self, offset: int, hh: int, mm: int = 0) -> datetime:
        return datetime.combine(self.today + timedelta(days=offset), time(hh, mm), tzinfo=HKT)

    def persona(self, key: str) -> Principal:
        p = DEV_PERSONAS[key]
        # Demo history deliberately exercises the development personas' role
        # boundaries even when the running app uses anonymous local access.
        auth_settings = self.settings.model_copy(update={"auth_mode": AuthMode.DEV})
        return resolve_principal(
            self.session,
            TokenIdentity(p.oid, p.name, p.email, frozenset(p.groups), frozenset()),
            auth_settings,
        )

    def run(
        self,
        offset: int,
        hh: int,
        workflow_gh_id: int,
        artifacts: dict[str, bytes],
        *,
        repo_gh_id: int = DF2_REPO_ID,
        branch: str = "main",
        event: str = "schedule",
        conclusion: str = "success",
        title: str | None = None,
        jobs: list[dict[str, Any]] | None = None,
    ) -> None:
        repo = self.session.scalars(select(Repository).where(Repository.github_repo_id == repo_gh_id)).one()
        workflow = self.session.scalars(
            select(Workflow).where(Workflow.github_workflow_id == workflow_gh_id)
        ).one()
        self.run_counter += 1
        self.run_numbers[workflow_gh_id] = self.run_numbers.get(workflow_gh_id, 0) + 1
        moment = self.at(offset, hh)
        spec = samples.RunSpec(
            run_id=17_000_000_000 + self.run_counter,
            workflow_id=workflow_gh_id,
            run_number=self.run_numbers[workflow_gh_id],
            completed_at=moment,
            branch=branch,
            event=event,
            conclusion=conclusion,
            display_title=title,
            jobs=jobs,
        )
        with frozen_time(moment + timedelta(minutes=4)):
            import_local_run(self.pipeline, repo, workflow, spec.to_github(repo.full_name), artifacts)

    def act(self, offset: int, hh: int, who: str, fn: Callable[[FindingService], Any]) -> None:
        with frozen_time(self.at(offset, hh)):
            fn(FindingService(self.session, self.persona(who)))
            self.session.commit()

    def find(self, rule_fragment: str, location_fragment: str = "") -> Finding:
        for f in self.session.scalars(select(Finding).order_by(Finding.id)):
            if rule_fragment in (f.rule_id or "") + f.title and location_fragment in (f.location or ""):
                return f
        raise LookupError(f"demo finding not found: {rule_fragment} {location_fragment}")

    # ------------------------------------------------------------------ scanner timelines

    @staticmethod
    def semgrep_results(d: int) -> list[tuple[str, str, int, str]]:
        rows = list(samples.SEMGREP_RESULTS[:9] if d < -40 else samples.SEMGREP_RESULTS)
        drop = set()
        if d >= -20:
            drop.add(3)  # pickle in cache/store.py fixed
        if -31 <= d < -16:
            drop.add(10)  # md5 in util/ids.py fixed ... and regressed on D-16
        if d >= -4:
            drop.add(0)  # formatted SQL in loader.py fixed
        return [r for i, r in enumerate(rows) if i not in drop]

    @staticmethod
    def trivy_vulns(d: int) -> list[tuple[str, str, str, str, str, str, str]]:
        drop = set()
        if d >= -30:
            drop.add(0)
        if d >= -14:
            drop.add(1)
        return [v for i, v in enumerate(samples.TRIVY_VULNS) if i not in drop]

    @staticmethod
    def secrets(d: int) -> list[tuple[str, str, int, str]]:
        out = []
        if d < -45:
            out.append(samples.GITLEAKS_FINDINGS[0])
        if d >= -10:
            out.append(samples.GITLEAKS_FINDINGS[1])
        return out

    @staticmethod
    def zap_alerts(d: int) -> list[dict[str, Any]]:
        return [a for a in samples.ZAP_ALERTS if a["pluginid"] != "40018" or d >= -25]

    @staticmethod
    def ai_findings(d: int) -> list[dict[str, Any]]:
        if d < -50:
            return []
        return [f for f in samples.CLAUDE_FINDINGS if f["id"] != "CC-002" or d >= -30]

    def ci_artifacts(
        self,
        d: int,
        *,
        strip_defaults: bool = False,
        semgrep_extra: list[Any] | None = None,
        extra: dict[str, bytes] | None = None,
    ) -> dict[str, bytes]:
        """``ci-security-reports-package``: nested zip with Semgrep/Trivy/Gitleaks SARIF + an HTML summary."""
        semgrep = samples.semgrep_sarif(
            [*self.semgrep_results(d), *(semgrep_extra or [])],
            strip_rule_defaults=strip_defaults,
            suppressed=d >= -30
            and d % 4 == 0,  # some builds carry nosemgrep suppressions, as in the real repo
            notifications=3 if d >= -20 else 0,
        )
        package = samples.ci_security_package(
            semgrep, samples.trivy_sarif(self.trivy_vulns(d)), samples.gitleaks_sarif(self.secrets(d))
        )
        return {"ci-security-reports-package": package, **(extra or {})}

    def cd_artifacts(
        self, d: int, *, with_review: bool, review_status: str = "completed"
    ) -> dict[str, bytes]:
        out = {
            # Re-upload of the dispatched CI run's package: archived only (contract role "copy").
            "ci-static-security-reports": self.ci_artifacts(d)["ci-security-reports-package"],
            "dynamic-security-report": samples.zip_files(samples.dynamic_security_report(self.zap_alerts(d))),
        }
        if with_review:
            out["penetration-test-report"] = samples.zip_files(
                samples.penetration_report(samples.claude_review(self.ai_findings(d), status=review_status))
            )
        return out

    # ------------------------------------------------------------------ timeline

    def build(self) -> None:
        """Mirrors datafabric2: CI on every push; a CD release (target=PRD) most Mondays; the Daily pipeline
        runs every night but only does work (CD target=UAT + Claude review) after a PRD release."""
        releases = [d for d in range(-63, 0) if (self.today + timedelta(days=d)).weekday() == 0 and d <= -8]
        missing_daily = min(releases, key=lambda r: abs(r + 1 + 35)) + 1  # Claude ran, artifact not uploaded
        skipped_review = min(releases, key=lambda r: abs(r + 1 + 21)) + 1  # Claude review had no credential
        for d in range(-63, 1):
            if d - 1 in releases:
                # 00:00 HKT: Daily finds yesterday's PRD release, dispatches CD target=UAT, then reviews.
                self.run(
                    d,
                    0,
                    WF_CD,
                    self.cd_artifacts(d, with_review=False),
                    event="workflow_dispatch",
                    title="CD Security Scan Release Pipeline | target=UAT | actor=github-actions[bot]",
                    jobs=samples.CD_JOBS_UAT,
                )
                daily = {
                    "daily-uat-static-security-report": self.ci_artifacts(d)["ci-security-reports-package"],
                    "daily-uat-dynamic-security-report": samples.zip_files(
                        samples.dynamic_security_report(self.zap_alerts(d))
                    ),
                }
                if d != missing_daily:
                    status = "skipped" if d == skipped_review else "completed"
                    daily["daily-uat-penetration-test-report"] = samples.zip_files(
                        samples.penetration_report(samples.claude_review(self.ai_findings(d), status=status))
                    )
                self.run(
                    d,
                    1,
                    WF_UAT,
                    daily,
                    title="Daily UAT Security Scan and pentest | HK 00:00",
                    jobs=samples.DAILY_JOBS_RAN,
                )
            else:
                self.run(
                    d,
                    0,
                    WF_UAT,
                    {},
                    title="Daily UAT Security Scan and pentest | HK 00:00",
                    jobs=samples.DAILY_JOBS_SKIPPED,
                )  # no release in the last 24h: Not Applicable
            if d % 2 == 0:
                if d == -18:  # an unregistered artifact with an unknown format: Unsupported Schema
                    self.run(
                        d,
                        10,
                        WF_CI,
                        self.ci_artifacts(
                            d,
                            extra={
                                "custom-scan": samples.zip_files(
                                    {"custom-scan.json": {"tool": "inhouse", "items": [1, 2]}}
                                )
                            },
                        ),
                        event="push",
                    )
                elif d == -4:  # Semgrep without any severity: Data Quality Failed, never "0 findings"
                    self.run(
                        d,
                        10,
                        WF_CI,
                        self.ci_artifacts(d, strip_defaults=True),
                        event="push",
                        conclusion="failure",
                    )
                else:
                    self.run(d, 10, WF_CI, self.ci_artifacts(d), event="push")
            if d in releases:
                self.run(
                    d,
                    15,
                    WF_CD,
                    self.cd_artifacts(d, with_review=True),
                    event="workflow_dispatch",
                    title="CD Security Scan Release Pipeline | target=PRD | actor=release-manager",
                    jobs=samples.CD_JOBS_PRD,
                )
            if d == -3:  # pull request from a feature branch: preliminary observations only
                self.run(
                    d,
                    13,
                    WF_CI,
                    self.ci_artifacts(
                        d,
                        semgrep_extra=[
                            (
                                "python.lang.security.audit.subprocess-shell-true.subprocess-shell-true",
                                "src/datafabric/connectors/v2/runner.py",
                                51,
                                "subprocess.run(command, shell=True)",
                            )
                        ],
                    ),
                    branch="codex/connector-v2",
                    event="pull_request",
                )
            if d in (-5, -1):
                self.run(
                    d,
                    11,
                    WF_PAY,
                    {
                        "semgrep-sarif": samples.zip_files(
                            {"semgrep.sarif": samples.semgrep_sarif(samples.SEMGREP_RESULTS[5:8])}
                        )
                    },
                    repo_gh_id=PAY_REPO_ID,
                    event="push",
                )
            self.actions(d)

    def actions(self, d: int) -> None:  # noqa: C901 - a scripted story, read top to bottom
        admin, owner, priya, ken = "sec-admin", "df2-owner", "df2-dev", "df2-dev2"
        priya_p, ken_p = DEV_PERSONAS[priya], DEV_PERSONAS[ken]

        def assign(f: Finding, who: Any) -> Callable[[FindingService], Any]:
            return lambda s: s.assign(
                f.id, AssignRequest(row_version=f.row_version, assignee_oid=who.oid, assignee_name=who.name)
            )

        def prio(f: Finding, p: str, reason: str) -> Callable[[FindingService], Any]:
            return lambda s: s.set_priority(
                f.id, PriorityRequest(row_version=f.row_version, priority=p, reason=reason)
            )

        def fix(f: Finding, url: str) -> Callable[[FindingService], Any]:
            def go(s: FindingService) -> None:
                s.add_evidence(f.id, EvidenceRequest(type="pull_request", uri=url, description="Fix merged"))
                s.session.flush()
                s.session.refresh(f)
                s.request_retest(
                    f.id, RetestRequest(row_version=f.row_version, comment="Fix merged to main", confirm=True)
                )

            return go

        def close(f: Finding) -> Callable[[FindingService], Any]:
            return lambda s: s.transition(
                f.id,
                TransitionRequest(
                    row_version=f.row_version,
                    to_status="closed",
                    reason="Scanner retest passed on main; fix verified.",
                    confirm=True,
                ),
            )

        def exception(
            f: Finding, kind: str, reason: str, expires: date | None = None
        ) -> Callable[[FindingService], Any]:
            return lambda s: s.request_exception(
                f.id,
                ExceptionCreateRequest(
                    row_version=f.row_version, type=kind, reason=reason, expires_on=expires, confirm=True
                ),
            )

        def approve(f: Finding, comment: str) -> Callable[[FindingService], Any]:
            def go(s: FindingService) -> None:
                exc = s.session.scalars(
                    select(ExceptionRequest).where(
                        ExceptionRequest.finding_id == f.id, ExceptionRequest.status == "pending"
                    )
                ).one()
                s.decide_exception(
                    exc.id,
                    ExceptionDecisionRequest(
                        row_version=exc.row_version, decision="approve", comment=comment, confirm=True
                    ),
                )

            return go

        refresh = self.session.refresh
        if d == -62:
            for loc in ("loader.py:42", "loader.py:88", "reports.py:131"):
                f = self.find("formatted-sql-query", loc)
                self.act(
                    d, 16, admin, prio(f, "high", "Reachable from batch API with user-supplied table names")
                )
                refresh(f)
                self.act(d, 16, admin, assign(f, priya_p))
            pillow = self.find("CVE-2024-28219")
            self.act(d, 16, admin, assign(pillow, ken_p))
            secret = self.find("generic-api-key", "settings_uat.py")
            self.act(d, 16, admin, prio(secret, "critical", "UAT credential committed to repository"))
            refresh(secret)
            self.act(d, 16, admin, assign(secret, priya_p))
        elif d == -50:
            cookie = self.find("10011")
            self.act(
                d,
                17,
                owner,
                exception(
                    cookie,
                    "risk_accepted",
                    "Legacy login page retired in next release; "
                    "session cookie only used on internal network.",
                    self.today + timedelta(days=5),
                ),
            )
            self.act(
                d,
                17,
                admin,
                approve(cookie, "Accepted until release; compensating control: internal network only"),
            )
            self.act(d, 18, owner, approve(cookie, "Owner accepts residual risk"))
        elif d == -46:
            self.act(
                d,
                16,
                priya,
                fix(
                    self.find("generic-api-key", "settings_uat.py"),
                    "https://github.com/csop-ai/datafabric2/pull/512",
                ),
            )
        elif d == -43:
            self.act(d, 9, admin, close(self.find("generic-api-key", "settings_uat.py")))
        elif d == -40:
            jwt = self.find("unverified-jwt-decode")
            self.act(d, 16, admin, prio(jwt, "critical", "Authentication bypass on public API"))
            refresh(jwt)
            self.act(d, 16, admin, assign(jwt, ken_p))
        elif d == -38:
            self.act(d, 16, admin, assign(self.find("insecure-hash-algorithm-md5", "ids.py"), priya_p))
        elif d == -33:
            self.act(
                d,
                16,
                priya,
                fix(
                    self.find("insecure-hash-algorithm-md5", "ids.py"),
                    "https://github.com/csop-ai/datafabric2/pull/531",
                ),
            )
        elif d == -29:
            self.act(d, 9, admin, close(self.find("insecure-hash-algorithm-md5", "ids.py")))
        elif d == -28:
            flask = self.find("debug-enabled")
            self.act(
                d,
                16,
                owner,
                exception(
                    flask,
                    "risk_accepted",
                    "Debug entrypoint only used by local tooling "
                    "container; not deployed. Removal planned with API v3.",
                    self.today + timedelta(days=40),
                ),
            )
        elif d == -27:
            flask = self.find("debug-enabled")
            self.act(d, 10, admin, approve(flask, "Accepted with expiry; verify removal in API v3"))
            self.act(d, 11, owner, approve(flask, "Owner approval"))
        elif d == -24:
            self.act(d, 16, admin, assign(self.find("avoid-pickle", "store.py"), priya_p))
        elif d == -22:
            self.act(
                d,
                16,
                priya,
                fix(self.find("avoid-pickle", "store.py"), "https://github.com/csop-ai/datafabric2/pull/547"),
            )
        elif d == -19:
            self.act(d, 9, admin, close(self.find("avoid-pickle", "store.py")))
        elif d == -15:
            xcto = self.find("10021")
            self.act(
                d,
                16,
                owner,
                exception(
                    xcto,
                    "false_positive",
                    "Static assets are served by the CDN which sets "
                    "X-Content-Type-Options; ZAP probes the origin directly.",
                ),
            )
        elif d == -14:
            self.act(d, 10, admin, approve(self.find("10021"), "Verified CDN response headers"))
        elif d == -11:
            ssrf = self.find("Connector URL allows server-side request forgery")
            self.act(d, 16, admin, prio(ssrf, "critical", "Confirmed: reachable by any connector owner"))
            refresh(ssrf)
            self.act(d, 16, admin, assign(ssrf, priya_p))
            tenant = self.find("Dataset export endpoint lacks tenant ownership check")
            self.act(d, 16, admin, prio(tenant, "high", "Confirmed by Security/IT review"))
            refresh(tenant)
            self.act(d, 16, admin, assign(tenant, ken_p))
        elif d == -9:
            pillow = self.find("CVE-2024-28219")
            self.act(
                d,
                15,
                ken,
                lambda s: s.add_evidence(
                    pillow.id,
                    EvidenceRequest(
                        type="commit",
                        uri="https://github.com/csop-ai/datafabric2/commit/3f9c2e1a7b",
                        description="Bump pillow",
                    ),
                ),
            )
            refresh(pillow)
            self.act(
                d,
                15,
                ken,
                lambda s: s.transition(
                    pillow.id,
                    TransitionRequest(
                        row_version=pillow.row_version,
                        to_status="in_remediation",
                        reason="Upgrade in progress",
                    ),
                ),
            )
        elif d == -6:
            self.act(
                d,
                16,
                priya,
                fix(
                    self.find("formatted-sql-query", "loader.py:42"),
                    "https://github.com/csop-ai/datafabric2/pull/566",
                ),
            )
        elif d == -3:
            self.act(d, 16, admin, assign(self.find("subprocess-shell-true", "rebuild_index.py"), ken_p))
        elif d == -2:
            sub = self.find("subprocess-shell-true", "rebuild_index.py")
            self.act(
                d,
                16,
                ken,
                exception(
                    sub,
                    "false_positive",
                    "Command is a constant string defined in the script; no user input reaches it.",
                ),
            )


def seed_people(session: Session) -> None:
    for persona in DEV_PERSONAS.values():
        if session.get(Person, persona.oid) is None:
            session.add(Person(entra_oid=persona.oid, display_name=persona.name, email=persona.email))
    session.commit()


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(prog="sscc-seed")
    parser.add_argument("--registry", type=Path, help="Application Registry JSON document")
    parser.add_argument("--demo", action="store_true", help="generate synthetic demo history (dev/test only)")
    parser.add_argument(
        "--create-schema", action="store_true", help="create tables without Alembic (dev only)"
    )
    args = parser.parse_args(argv)
    settings = get_settings()
    if (args.demo or args.create_schema) and settings.environment not in (Environment.DEV, Environment.TEST):
        print("--demo/--create-schema are only allowed in dev/test environments", file=sys.stderr)
        return 2
    if args.create_schema:
        Base.metadata.create_all(get_engine())
    with get_sessionmaker()() as session:
        if args.registry:
            print("registered:", ", ".join(load_registry_file(session, args.registry)))
        if args.demo:
            if session.scalar(select(Finding.id).limit(1)) is not None:
                print("demo data already present - skipping", file=sys.stderr)
                return 0
            load_registry(session, DEMO_REGISTRY)
            seed_people(session)
            Demo(session, utcnow().astimezone(HKT).date()).build()
            counts = {
                s.value: session.query(Finding).filter(Finding.status == s.value).count()
                for s in FindingStatus
            }
            print("demo seeded:", {k: v for k, v in counts.items() if v})
    return 0


if __name__ == "__main__":
    sys.exit(main())
