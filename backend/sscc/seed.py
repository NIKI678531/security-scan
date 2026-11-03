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
from sscc.config import Environment, get_settings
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
                            "expected_cadence_hours": 72,
                            "required": True,
                            "expected_artifacts": ["semgrep-sarif", "trivy-sarif", "gitleaks-sarif"],
                        },
                        {
                            "github_workflow_id": WF_CD,
                            "name": "CD Security Scan Release Pipeline",
                            "path": ".github/workflows/cd-security-release.yml",
                            "expected_cadence_hours": 168,
                            "required": True,
                            "expected_artifacts": ["cd-semgrep", "cd-trivy"],
                        },
                        {
                            "github_workflow_id": WF_UAT,
                            "name": "Daily UAT Security Scan and pentest pipeline",
                            "path": ".github/workflows/daily-uat-security.yml",
                            "expected_cadence_hours": 24,
                            "required": True,
                            "environment": "UAT",
                            "expected_artifacts": ["zap-report", "ai-review"],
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
        return resolve_principal(
            self.session,
            TokenIdentity(p.oid, p.name, p.email, frozenset(p.groups), frozenset()),
            self.settings,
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
            completed_at=moment.astimezone(),
            branch=branch,
            event=event,
            conclusion=conclusion,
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
        return [f for f in samples.AI_FINDINGS if f["id"] != "csf-002" or d >= -12]

    def ci_artifacts(
        self, d: int, *, strip_defaults: bool = False, extra: dict[str, bytes] | None = None
    ) -> dict[str, bytes]:
        semgrep = self.semgrep_results(d)
        artifacts = {
            "semgrep-sarif": samples.zip_files(
                {"semgrep.sarif": samples.semgrep_sarif(semgrep, strip_rule_defaults=strip_defaults)}
            ),
            "trivy-sarif": samples.zip_files({"trivy-fs.sarif": samples.trivy_sarif(self.trivy_vulns(d))}),
            "gitleaks-sarif": samples.zip_files({"gitleaks.sarif": samples.gitleaks_sarif(self.secrets(d))}),
            # Human-readable summary that (wrongly) shows zero - stored, never counted.
            "security-summary-html": samples.zip_files(
                {"report.html": "<html><body>Semgrep: 0 findings</body></html>"}
            ),
        }
        return {**artifacts, **(extra or {})}

    # ------------------------------------------------------------------ timeline

    def build(self) -> None:
        for d in range(-63, 1):
            day = self.today + timedelta(days=d)
            if d != -35:
                self.run(
                    d,
                    2,
                    WF_UAT,
                    {
                        "zap-report": samples.zip_files(
                            {
                                "zap.json": samples.zap_json(self.zap_alerts(d)),
                                "zap.html": "<html>ZAP report</html>",
                            }
                        ),
                        "ai-review": samples.zip_files(
                            samples.codex_bundle(self.ai_findings(d), deferred=2 if d == -7 else 0)
                        ),
                    },
                )
            else:
                self.run(d, 2, WF_UAT, {}, conclusion="failure")  # Missing Artifact
            if d % 2 == 0:
                if d == -18:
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
                        conclusion="failure",
                    )  # Unsupported Schema
                elif d == -4:
                    self.run(
                        d,
                        10,
                        WF_CI,
                        self.ci_artifacts(d, strip_defaults=True),
                        event="push",
                        conclusion="failure",
                    )  # Data Quality Failed: unresolved severity
                else:
                    self.run(
                        d,
                        10,
                        WF_CI,
                        self.ci_artifacts(d),
                        event="push",
                        conclusion="failure" if d > -40 else "success",
                    )
            if day.weekday() == 0 and d <= -9:
                self.run(
                    d,
                    15,
                    WF_CD,
                    {
                        "cd-semgrep": samples.zip_files(
                            {"semgrep.sarif": samples.semgrep_sarif(self.semgrep_results(d))}
                        ),
                        "cd-trivy": samples.zip_files(
                            {"trivy-image.sarif": samples.trivy_sarif(self.trivy_vulns(d))}
                        ),
                    },
                    event="workflow_dispatch",
                )
            if d == -3:
                extra = [
                    *self.semgrep_results(d),
                    (
                        "python.lang.security.audit.subprocess-shell-true.subprocess-shell-true",
                        "src/datafabric/connectors/v2/runner.py",
                        51,
                        "subprocess.run(command, shell=True)",
                    ),
                ]
                self.run(
                    d,
                    13,
                    WF_CI,
                    {
                        "semgrep-sarif": samples.zip_files({"semgrep.sarif": samples.semgrep_sarif(extra)}),
                        "trivy-sarif": samples.zip_files(
                            {"trivy-fs.sarif": samples.trivy_sarif(self.trivy_vulns(d))}
                        ),
                        "gitleaks-sarif": samples.zip_files(
                            {"gitleaks.sarif": samples.gitleaks_sarif(self.secrets(d))}
                        ),
                    },
                    branch="feature/connector-v2",
                    event="pull_request",
                    conclusion="failure",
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
