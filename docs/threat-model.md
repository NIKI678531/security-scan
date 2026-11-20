# SSCC threat model

* Version: 1.0 (initial, Phase 0/1) — review at Phase 8 (plan §18) and on every scope/permission change.
* Method: data-flow decomposition + STRIDE per trust boundary. Severity: H/M/L residual risk after mitigations.
* Assets: unremediated vulnerability details (attack roadmap for `datafabric2` and future Applications),
  masked secret findings, raw artifacts (may contain code snippets), role / scope changes and security-gate decisions (audit
  evidence), GitHub App private key, Entra tokens, export files.

## 1. Data flow and trust boundaries

```
 GitHub.com ──(1) webhook POST──▶ web (nginx, external ingress) ──(2)──▶ api (internal ingress)
     ▲                                                                   │
     └──(3) REST API + artifact zip (GitHub App installation token)── worker
                                                                         │
   Browser (Entra SSO, MSAL) ──(4) HTTPS + bearer token──▶ web ──▶ api   │
                                                                         ▼
                 (5) private endpoints: Azure SQL · Blob (artifacts/exports) · Queue · Key Vault
                 (6) outbound: Microsoft Graph (mail), Teams workflow webhook
```

| # | Boundary | Untrusted input |
|---|---|---|
| 1 | Internet → web/api | Webhook headers and body (anyone can POST) |
| 2 | web → api | Forwarded headers (X-Forwarded-For, X-Request-ID) |
| 3 | GitHub → worker | Run metadata, artifact archives, SARIF/JSON content written by CI jobs (and therefore by anyone who can change the workflow or the scanned code) |
| 4 | Browser → api | Every request parameter; the user may belong to a different Application |
| 5 | Workloads → Azure data plane | — (trusted, but credentials must not leak) |
| 6 | Worker → Graph / Teams | Notification content derived from scanner text (untrusted) |

## 2. STRIDE analysis

### 2.1 Webhook receiver (`POST /api/webhooks/github`, `backend/sscc/github/webhook.py`)

| STRIDE | Threat | Mitigation | Residual |
|---|---|---|---|
| S | Forged `workflow_run` events to inject runs or trigger downloads | HMAC-SHA256 `X-Hub-Signature-256` verified in constant time against Key Vault secret; unsigned/invalid → 401, logged, alert `webhook-signature-failures`. Payload only *identifies* a run — the worker re-fetches everything from the GitHub API with its own token, so even a valid-signature payload cannot inject data | L |
| T | Replay of a captured delivery | `X-GitHub-Delivery` stored in `webhook_deliveries` (PK) → duplicates ignored; job `dedupe_key` per run attempt | L |
| R | Denying a webhook was received | Delivery row with payload SHA-256 and outcome | L |
| I | Error messages leaking config | Generic 4xx bodies; no stack traces (production error handler) | L |
| D | Flood / large bodies | 5 MB limit at nginx (`client_max_body_size 6m`) and API; handler only verifies + inserts + enqueues; optional ingress IP allow-list (GitHub `hooks` ranges); reconciliation still covers missed events | M (public endpoint) |
| E | Webhook path reaching other API routes | Route has no user context and no capabilities; it cannot read data | L |

### 2.2 Worker: GitHub client, artifact download and parsing (`backend/sscc/github/client.py`, `backend/sscc/ingestion/*`)

| STRIDE | Threat | Mitigation | Residual |
|---|---|---|---|
| S | Artifact from a repository not registered / wrong Application | Only runs of registered `repositories`/`workflows` (installation + repo ID + workflow ID) are ingested; Application derived from the registry, never from artifact content | L |
| T | **Zip bomb** (huge expansion) | `archive.py`: limits on member count (`SSCC_ARCHIVE_MAX_MEMBERS`), total uncompressed size, per-member size and compression ratio; streaming download capped by `SSCC_ARTIFACT_MAX_BYTES` | L |
| T | **Path traversal / symlinks** in zip members | Members read into memory by name; absolute paths, `..`, drive letters and symlink entries rejected; nothing is extracted to disk by member name | L |
| T | **Malicious SARIF/JSON** (deep nesting, enormous strings, type confusion) | Size-bounded parse; schema detection by structure; every field type-checked; strings truncated before storage; unknown structure → `unsupported_schema` (fail closed); per-file raw vs parsed count check | M |
| T | Scanner output manipulated by a malicious PR to hide findings | PR/feature-branch observations are preliminary only; official KPIs come from default-branch runs; "0 results" with missing/unparseable artifacts is never shown as clean (Missing Artifact / DQ Failed) | M (a compromised default branch can still suppress scanner output — out of SSCC's control; Stale/coverage alerts help) |
| T | Artifact altered after ingestion | SHA-256 recorded; blob key includes the hash; versioning + soft delete + (planned) WORM policy on `sscc-artifacts` | L |
| I | **Plaintext secrets** from Gitleaks/Trivy secret results stored or logged | Parsers drop `Secret`/`Match`/snippet fields; only masked value + HMAC (Key Vault key) persisted; logging never includes record content | L |
| I | GitHub App private key / installation token leakage | Key only in Key Vault → worker env via MI reference; installation tokens in memory, ≤ 1 h; Authorization header never forwarded on the cross-origin artifact redirect | L |
| D | Pathological artifacts exhausting the single worker | Per-job timeouts, attempts cap → dead-letter; queue backlog alert | M |
| E | GitHub App permission creep | Read-only permissions (Metadata/Actions/Checks/PRs), reviewed in UAT checklist; SSCC code contains no write calls | L |

### 2.3 API and authorisation (`backend/sscc/authorization/policy.py`, routers)

| STRIDE | Threat | Mitigation | Residual |
|---|---|---|---|
| S | Token forgery / wrong tenant / wrong audience | Entra JWT validated: signature (JWKS, cached), `iss` = tenant, `aud` = API audience, `exp/nbf`; dev header auth impossible in uat/prod (settings validation) | L |
| S | Dev persona header (`X-SSCC-Dev-User`) abused in a deployed environment | `SSCC_AUTH_MODE=dev` rejected at start-up when `SSCC_ENVIRONMENT` is `uat`/`production`; image defaults to `production` so a misconfigured container fails closed | L |
| T | Lost updates / race on state changes | Optimistic concurrency (`row_version`) → 409 | L |
| R | User denies a role / Scope change, Priority update, security-gate decision or Replay | Append-only audit hash chain (ADR 0005) with request ID, actor and before / after values | L |
| I | **IDOR / cross-Application read** (Owner reading another Application's findings, runs, portfolio aggregates, exports, evidence) | Server-side scope check on every query (`visible_application_ids`) and object (`require_view` → **404** to avoid existence oracle); list endpoints filter in SQL; negative authorisation tests per role (plan Phase 2) | L |
| E | Owner opening admin pages, changing role / Scope / Owners, replaying Runs, approving a security gate or writing To do / Done | Page bundles and capabilities in `rbac-matrix.md`; only Dashboard Admin manages access, Application / Workflow / Owners, Replay and security gates; To do / Done has no user write path; legacy `assignee` / `app_owner` grants grant nothing | L |
| E | High-privilege admin endpoints (manual sync, job retry, backup, holidays) abused | Removed from the API (ADR-0013); the equivalent operations exist only as Worker schedules and local CLI | L |
| E | Mass assignment (e.g. Owner setting `status` / `tracking_mode` on Application) | Pydantic request models; admin-only fields checked server-side | L |
| D | API abuse | Per-principal rate limit (`SSCC_RATE_LIMIT_PER_MINUTE`), pagination caps, Container Apps scale limits | M |

### 2.4 Web UI and stored content

| STRIDE | Threat | Mitigation | Residual |
|---|---|---|---|
| T/E | **Stored XSS** via scanner text, finding titles, evidence descriptions, Markdown from AI review | React escapes by default; no `dangerouslySetInnerHTML` for untrusted content; Markdown rendered without raw HTML; evidence URIs restricted to `https://` (no `javascript:`); strict CSP `script-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'` | L |
| S | Clickjacking | `X-Frame-Options: DENY`, CSP `frame-ancestors 'none'` | L |
| I | Tokens in logs / URLs | MSAL keeps tokens in session storage; nginx logs `$uri` without query string; API logs exclude Authorization headers | L |
| I | Filters in shareable URLs revealing data | URLs contain filter values only; the receiving user still needs scope to see results | L |

### 2.5 Exports and reports (`backend/sscc/reports/*`)

| STRIDE | Threat | Mitigation | Residual |
|---|---|---|---|
| T | **CSV / formula injection** (`=HYPERLINK(...)` in a finding title) | Cells beginning with `= + - @ \t \r` are prefixed with `'` | L |
| I | Export bypassing scope; sensitive code in exports | Same scope filter as the UI; sensitive code/snippets excluded by default; `Internal Confidential` watermark, generator, time, filters and coverage on every export | L |
| R | Unrecorded bulk export | Every export audited (who, filters, row count); `abnormal-export-volume` alert | L |
| I | Exported files lingering | `sscc-exports` lifecycle deletion ≤ 30 days; downloads via short-lived authorisation only | L |

### 2.6 Administrative replay (`POST /api/scan-runs/{id}/replay`, `worker replay`)

| STRIDE | Threat | Mitigation | Residual |
|---|---|---|---|
| E | Non-admin triggering re-ingestion | `replay` capability = Dashboard Admin only; reason required; audited | L |
| T | Replay duplicating Observations / Findings | Unique `(artifact_id, parser_version, source_record_key)`; re-parse with the same parser version must reproduce identical counts or the run is flagged; new parser versions supersede via corrections | L |
| D | Replay storms | Job `dedupe_key`; one active replay per run | L |

### 2.7 Secrets and platform

| Threat | Mitigation |
|---|---|
| Secrets in source / images / pipeline logs | Key Vault references only; Gitleaks in CI; `.gitignore` excludes keys and `.env`; no secrets needed for PR builds |
| Over-privileged managed identities | One MI per workload; API/worker: Blob/Queue Data Contributor + KV Secrets User + DML only; migrations: DDL via separate identity |
| Public data-plane exposure | Private endpoints, public network access disabled on SQL/Storage/Key Vault, shared-key auth disabled |
| Audit tampering by DB operator | Append-only triggers + DENY grants + hash chain + SQL auditing to Log Analytics |
| Supply chain (dependencies, base images) | Locked dependencies (`uv.lock`, `package-lock.json`), pip-audit/npm audit/Trivy in CI, pinned scanner versions |

## 3. Abuse cases covered by tests (plan §19.5)

IDOR and cross-Application access · export/evidence bypass · webhook forgery and replay · malicious
SARIF/JSON, zip bomb and path traversal · stored XSS, CSV injection, Markdown/HTML injection · secret leakage
and log redaction · privilege escalation (Owner → another page / App / admin capability; legacy assignee grant → any capability) · GitHub App permission check.

## 4. Open items

* Confirm whether `Contents: Read` is needed at all (Phase 0); if not, keep it off.
* Decide on Front Door/WAF in front of the web ingress for production (see `infra/README.md`).
* Evaluate Azure SQL ledger tables for audit (ADR 0005).
* Pen-test SSCC itself before go-live (plan §15 last bullet, Phase 8).
