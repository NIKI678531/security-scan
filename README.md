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
cp .env.example .env                                      # local SQLite (sscc-v2.db) + password sign-in
uv run alembic upgrade head                               # creates / upgrades the local database
uv run sscc-seed --demo                                   # prototype demo: 13 Applications through the real pipeline
uv run sscc-auth set-password niki.li --grant-admin       # first Dashboard Admin (initial password, changed at first sign-in)
uv run sscc-api                                           # API on 127.0.0.1:8001 (+ /api/docs in dev)
uv run python -m sscc.worker run                          # worker, in a second terminal (optional)

# Frontend, in another terminal
cd frontend
npm install
npm run dev                                                # http://localhost:5173
# To use a different API port, run uvicorn with --port <port> and set SSCC_API_URL=http://localhost:<port>
```

As an alternative, `docker compose up --build` runs the API, worker and web (http://localhost:8080) with SQLite.

Open http://localhost:5173 and sign in with that account (`SSCC_AUTH_MODE=password`, ADR 0029); the first sign-in asks for a
new password. Other people get an account, an initial password (shown once) and access in the Auth Gateway (`/gateway`,
Dashboard Admin); forgotten passwords are reset there. With `SSCC_AUTH_MODE=dev` the API instead
trusts the `X-SSCC-Dev-User` persona header (dashboard-admin, it-head, sec-admin, df2-owner, gold-owner, no-role) for
role and scope checks. Application Owners (1–2 per Application) replace per-Finding assignment (ADR-0014).

The UI is Simplified Chinese by default with an English switch (ADR 0024). The online SQL database is configured later
by changing `SSCC_DATABASE_URL` (see `backend/.env.example`) and running `alembic upgrade head` against it.

The demo data follows the prototype (`docs/design/prototype/index.html`) and is produced by the real parsers,
data-quality gate, fingerprinting and Scan Series projection. It includes:

- 11 onboarded and 2 not-onboarded Applications with CI / UAT / CD workflows, Owners and work fields;
- To do and Done Findings across Semgrep, Trivy, Gitleaks, ZAP and Codex Security, including reappearances;
- a failed scan, a SARIF version the parser refuses, incomplete DAST results and two stale pipelines — all shown as
  run anomalies and never counted as zero;
- 14 days of audit history across the six audit categories.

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
| 2 Identity / RBAC / Registry | Four roles with page bundles and Application Scope, role switching and the Auth Gateway (Spec 0010); test-account sign-in with HttpOnly sessions and lockout (Spec 0012). Entra sign-in waits for the tenant app registration |
| 3 GitHub ingestion | Read-only App client, webhook (HMAC check and delivery dedupe), 15-minute reconciliation, daily consistency check, retries, dead-letter queue and replay |
| 4 Parsers / DQ / Findings | SARIF (Semgrep, Trivy, Gitleaks), Trivy JSON, Gitleaks JSON, ZAP JSON with marker cross-check, Claude Code review and Codex Security AI Review; data-quality gate; versioned fingerprints; branch and environment rules |
| 5 Workflow / SLA | Scan-driven To do / Done over Scan Series with out-of-order correction (Spec 0008 / 0009); work notes, Priority, expected completion and processing; HK working-day SLA with audited per-Application bulk settings |
| 6 UI | Spec 0010 / 0011 implemented: sign-in page, Overview (risk trend, AI summary, hotspots, run anomalies — no Run health), Findings (grouped list and Scan Runs), Applications (per-Application board and remediation packages), Reports & Audit (period comparison, audit view, Owners see their own Applications), Auth Gateway; zh-CN / en |
| 7 Notifications / reports | Teams and Graph e-mail delivery with dedupe, digest and escalation; period-comparison CSV / PDF export with RBAC filtering and audit |
| 8–9 Hardening / UAT | Threat model, runbooks and UAT script are written. Penetration testing, a restore drill and the two-week UAT need the deployed environment. |

Verification limits: nothing here has run against Azure, Entra or the real GitHub organisation yet. The
Azure SQL triggers were rendered as T-SQL but not executed, and container images were not built locally
because the Docker daemon wasn't running. Follow `infra/README.md` and `docs/release-and-rollback.md`
for the first deployment.
