# Security Scan Control Center (SSCC)

Internal security remediation workbench for IT, Security and Application Owners. It **does not scan**:
it imports the results of existing GitHub Actions security workflows, then turns them into managed,
auditable Findings. The work runs in three stages:

1. **Scan**: collect the workflow runs and their raw artifacts (SARIF and JSON).
2. **Identify**: parse them with versioned parsers, check data quality, and deduplicate into Findings, each with an Observation history.
3. **Track**: manage Application ownership, Priority, SLA, work notes, remediation packages, scan-driven To do / Done, notifications, exports and the audit trail.

Start with [CLAUDE.md](CLAUDE.md) (working rules), [requirements.md](requirements.md) (where requirements live) and
[design.md](design.md) (where design decisions live). The original implementation plan is in
[docs/plan/implementation-plan.md](docs/plan/implementation-plan.md); operational documentation is in [docs/](docs/README.md).

## Repository layout

| Path | Contents |
|---|---|
| `backend/` | FastAPI API, ingestion worker and CLI (`sscc` package), Alembic migrations, tests and golden fixtures |
| `backend/registry/` | Application Registry documents (`datafabric2.json` is the Phase 0 template) |
| `frontend/` | React + TypeScript web app (Vite) with four business pages, role-specific navigation and drill-down detail pages |
| `infra/` | Azure Bicep: Container Apps, Azure SQL, Blob/Queue, Key Vault, monitoring and alerts |
| `docs/` | PRD, implementation plan, ADRs, specs, design system, architecture, threat model, input contract, field dictionary, RBAC, SLA policy, runbooks, UAT script |
| `CLAUDE.md` / `AGENTS.md` / `CONTEXT.md` | Agent entry point, cross-tool pointer, domain vocabulary |
| `.github/workflows/` | CI (lint, type check, tests, build, SAST, dependency and secret scans) and deploy |
| `security-scan/` | The Codex Security `security-scan` skill (AI Review input for applications that use it, ADR-0007). `datafabric2` uses a Claude Code review instead (ADR-0009) |

## Run it locally

Prerequisites: Python 3.12+ with [uv](https://docs.astral.sh/uv/), and Node 20+.

```bash
# Backend. On a OneDrive-synced folder, keep the virtualenv outside it.
cd backend
export UV_PROJECT_ENVIRONMENT=~/.venvs/sscc-backend UV_LINK_MODE=copy
uv sync --extra dev
export SSCC_ENVIRONMENT=dev SSCC_DATABASE_URL=sqlite:///./sscc-dev.db
uv run alembic upgrade head
uv run sscc-seed --demo                                   # 9 weeks of synthetic datafabric2 history
uv run sscc-api                                           # API on 127.0.0.1:8001 (+ /api/docs in dev)
uv run python -m sscc.worker run                          # worker, in a second terminal (optional)

# Frontend, in another terminal
cd frontend
npm install
npm run dev                                                # http://localhost:5173
# To use a different API port, run uvicorn with --port <port> and set SSCC_API_URL=http://localhost:<port>
```

As an alternative, `docker compose up --build` runs the API, worker and web (http://localhost:8080) with SQLite.

In dev mode the top-bar persona switcher selects the signed-in user. Use it to check the v2 roles:
Dashboard Admin, IT Head, Security Admin and Application Owner, including a user with multiple roles and an Owner of a second Application for scope isolation.
Application Owners (1–2 per Application) replace per-Finding assignment (ADR-0014).

The demo data is produced by the real parsers, data-quality gate and workflow services. It includes:

- the Semgrep run whose 13 results carry severity only in rule defaults (the "HTML shows 0" defect);
- a Missing Artifact run, an Unsupported Schema run and a Data Quality Failed run, all quarantined and never counted as zero;
- a pull-request run whose observations are preliminary;
- scanner retests that pass and fail, a Done finding that reappears and returns to To do, and a stale CD workflow. The seed may retain old exception fixtures for migration tests; they are not v2 product features.

## Tests and quality gates

```bash
cd backend && uv run ruff check sscc tests migrations && uv run mypy sscc && uv run pytest
cd frontend && npm run typecheck && npm run lint && npm run test && npm run build
```

The backend suite covers plan §19:

- parser contracts and the Semgrep regression;
- severity fallback order, and fail-closed handling when severity can't be resolved;
- secret masking and keyed hashing, and ZAP endpoint normalisation;
- Claude Code and Codex Security AI Review inputs, nested artifact packages, and zip-bomb, path-traversal and symlink rejection;
- the job-aware artifact contract (copies, gated runs that are Not Applicable, missing artifacts naming the job);
- fingerprint stability;
- the Hong Kong business-day calendar and SLA rules;
- the ten end-to-end scenarios of §19.3;
- RBAC (out-of-scope records return 404), optimistic concurrency and bulk-action limits; legacy four-eyes tests cover migration compatibility only;
- webhook signature checks and deduplication;
- audit hash-chain tamper detection and CSV-injection escaping.

## Status against the plan

| Phase | State in this repository |
|---|---|
| 0 Input contract | **Verified against `csop-ai/datafabric2` on 2026-11-03** (`docs/input-contract.md`, ADR-0008/0009): real workflow IDs and artifact contracts are in `backend/registry/datafabric2.json`, and real CI packages import 20 raw = 20 imported. **Open:** install the GitHub App (installation ID), fill in owners and Entra groups, and capture ZAP/Claude samples from the next PRD release. In-source suppressions remain scan facts and do not create a separate v2 exception workflow. |
| 1 Foundations / infra | Project structure, CI, Bicep (compiles and lints), Dockerfiles, Alembic, and append-only triggers on Azure SQL. **Not yet deployed.** |
| 2 Identity / RBAC / Registry | Current Entra and Application scope foundation exists; Spec 0010 adds Dashboard Admin, IT Head, page bundles, role switching and Auth Gateway administration |
| 3 GitHub ingestion | Read-only App client, webhook (HMAC check and delivery dedupe), 15-minute reconciliation, daily consistency check, retries, dead-letter queue and replay |
| 4 Parsers / DQ / Findings | SARIF (Semgrep, Trivy, Gitleaks), Trivy JSON, Gitleaks JSON, ZAP JSON with marker cross-check, Claude Code review and Codex Security AI Review; data-quality gate; versioned fingerprints; branch and environment rules |
| 5 Workflow / SLA | v2 target is scan-driven To do / Done with recurrence, work notes, Priority, expected completion, HK calendar and SLA. Older exception and multi-step workflow code is compatibility-only and must not surface as v2 functionality. |
| 6 UI | Target is Spec 0010 / ADR-0022 / ADR-0023: Overview without Run health or Pipeline status, Findings with Finding management and Scan Runs, Applications with remediation packages/completion feedback for Owners and Dashboard Admin, Reports & Audit for Dashboard Admin / IT Head / Security Admin |
| 7 Notifications / reports | Teams and Graph e-mail delivery with dedupe, digest and escalation; seven CSV/PDF reports with watermark, RBAC filtering and audit |
| 8–9 Hardening / UAT | Threat model, runbooks and UAT script are written. Penetration testing, a restore drill and the two-week UAT need the deployed environment. |

Verification limits: nothing here has run against Azure, Entra or the real GitHub organisation yet. The
Azure SQL triggers were rendered as T-SQL but not executed, and container images were not built locally
because the Docker daemon wasn't running. Follow `infra/README.md` and `docs/release-and-rollback.md`
for the first deployment.
