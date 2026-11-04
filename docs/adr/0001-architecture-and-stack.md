# ADR 0001 — Architecture and technology stack

* Status: Accepted (plan v1.0, 2026-11-03)
* Deciders: Security/IT Product Owner, Platform/IT Owner, technical lead

## Context

SSCC must prove that scheduled scans ran, never lose findings through summarisation or parsing errors, give
every finding an owner/status/deadline/evidence, and let auditors reconstruct every scan and state change
(plan §1). It ingests from GitHub Actions only — it never scans, never writes to GitHub (plan §3.2).

## Decision

| Concern | Choice |
|---|---|
| Frontend | React + TypeScript (Vite), TanStack Query, React Router; MSAL for Entra sign-in |
| API | FastAPI (Python 3.12), SQLAlchemy 2, Pydantic 2 |
| Background work | Same Python package, `python -m sscc.worker` (separate container) |
| Database | Azure SQL Database (SQLite only for local dev/tests) with Alembic migrations |
| Raw evidence | Private Azure Blob Storage (`sscc-artifacts`, versioned, immutability-capable) |
| Secrets | Azure Key Vault, surfaced as Container Apps secret references |
| Hosting | Azure Container Apps: `web` (nginx + SPA, sole external ingress), `api` (internal), `worker`, `migrate` job |
| Identity | Microsoft Entra ID SSO; groups → global roles; Application Registry → application scope |
| GitHub access | Organisation GitHub App, read-only (Metadata, Actions, Checks, Pull requests; Contents only if proven necessary) |
| Observability | Application Insights + Log Analytics + Azure Monitor alerts |
| IaC | Bicep (`infra/`) |

The web container proxies `/api` to the API so the browser sees a single origin (no CORS, one CSP).

## Consequences

* One language for API, worker and parsers: parser code and its tests are shared, replay uses the same code path.
* Azure SQL brings PITR/LTR, Entra-only auth and DB-level append-only triggers (ADR 0005).
* SQLite in dev means SQL must stay portable (no vendor-only features outside migrations guarded by dialect).
* The GitHub App's read-only scope is a hard boundary: re-running workflows, creating issues/PRs/checks are
  impossible by construction, not just by policy.
