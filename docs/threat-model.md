# SSCC threat model

* Version: 1.2 (2026-11-25, ADR 0034: Word reports in §2.9; §2.10 drops the reporting line and covers Admins adding / removing Applications and
  changing Owners — decided, not implemented). 1.1 (2026-11-24: §2.9 manual upload and PDF parsing, ADR 0032; §2.10 configurable permissions, data scope and reporting line, ADR 0031 —
  both decided, not implemented). 1.0 initial, Phase 0/1. Review at Phase 8 (plan §18) and on every scope/permission change.
* Method: data-flow decomposition + STRIDE per trust boundary. Severity: H/M/L residual risk after mitigations.
* Assets: unremediated vulnerability details (attack roadmap for `datafabric2` and future Applications),
  masked secret findings, raw artifacts (may contain code snippets), role / scope changes and security-gate decisions (audit
  evidence), GitHub App private key, Entra tokens, export files, and — while `SSCC_AUTH_MODE=password` is in use (ADR 0029) —
  password hashes and session cookies; manually uploaded reports (PDF / Word / SARIF / JSON) and their 待确认草稿 (ADR 0032 / 0034); the role
  permission table, data-scope assignments, Owner registrations and the Application list (ADR 0031 / 0034).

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
| 7 | Browser → api (manual upload, ADR 0032 / 0034) | Uploaded files (SARIF / JSON / PDF / Word `.docx`, evidence attachments) and manually entered finding text — supplied by any holder of `upload_scan_results` |
| 8 | Worker → approved AI service (only if PRD §14.2 D8 is approved) | Outbound: content of uploaded PDF / Word reports (vulnerability details) |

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
| R | User denies a role / Scope change, Owner change, Application Priority / SLA setting, Application add / remove, security-gate decision or Replay | Append-only audit hash chain (ADR 0005) with request ID, actor and before / after values | L |
| I | **IDOR / cross-Application read** (Owner reading another Application's findings, runs, portfolio aggregates, exports, evidence) | Server-side scope check on every query (`visible_application_ids`) and object (`require_view` → **404** to avoid existence oracle); list endpoints filter in SQL; negative authorisation tests per role (plan Phase 2) | L |
| E | A user acting beyond their permissions (opening 管理后台, changing roles / scope / Owners, adding or removing Applications, replaying Runs, approving a security gate, uploading or voiding scan results, writing To do / Done) | Permission × data scope evaluated per request (ADR 0031 D6, `rbac-matrix.md`); `manage_access` belongs only to Dashboard Admin and cannot be granted to other roles; every other permission (including `maintain_owners` / `maintain_application`, held by Admins by default, ADR 0034 D2) is checked server-side per Application inside the holder's scope — see §2.10; To do / Done has no user write path; legacy `assignee` / `app_owner` / `it_head` / `security_admin` grants grant nothing beyond their migrated `admin` assignment | L |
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
| E | Unauthorised user triggering re-ingestion | `replay` permission: Dashboard Admin by default; a Dashboard Admin may grant it per role (ADR 0031 D2), checked per Application; reason required; audited | L |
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

### 2.8 Admin-managed password sign-in (`SSCC_AUTH_MODE=password`, ADR 0029 / Spec 0013, implemented 2026-11-23)

Transitional until Entra is ready. Applies to `POST /api/auth/login`, `POST /api/auth/password`, the Auth Gateway account
endpoints and the `sscc-auth set-password` / `purge-passwords` CLI.

| STRIDE | Threat | Mitigation | Residual |
|---|---|---|---|
| S | Credential stuffing / brute force | Same response for unknown account, no password set and wrong password (constant-cost argon2id check against a dummy hash); 5 failures per keyed account hash or source hash → 15-minute lock (an admin reset clears the account lock, and a locked source still lets through only an account whose initial password was set after that lock began — so a sprayer cannot use it, but the person who locked themselves out can sign in at once; this reveals to a locked source only that such an account was just reset); password policy 12–128 chars, no account name, not in the common-password list; access only through the internal gateway | M |
| S | **Single factor, no MFA** | Accepted risk (ADR 0029 D13) with compensating controls above, 8-hour absolute sessions and full audit. **安全负责人 sign-off required before enabling in Production**; removed by switching to Entra (D12) | M (accepted) |
| S | Admin impersonating a user with the user's password | No plaintext or reversible storage; a password is shown only once when set; after the user changes it nobody (admin, operator, DBA) can read it. An admin can still reset a password, but that is audited (`access.password_set`), kills the user's sessions and forces a new password — visible to the user | L |
| S | Initial password intercepted in transit to the user | Delivered out of band by the admin (Teams / in person), never sent by SSCC; must be changed at first sign-in; void after 7 days unused | M |
| S | Users reusing their corporate (domain) password in SSCC | Admin reminds the user when handing over the initial password (UAT step); SSCC never asks for the corporate password; hashes are argon2id. Removed by the Entra switch | M |
| T | Self-service e-mail change used to take over an account | Only Dashboard Admin can change an e-mail (no self-service); change is audited and revokes all sessions | L |
| T | Lost update on account edits | `people.row_version` / `local_credentials.row_version` → 409 | L |
| R | Admin denies resetting a password, changing an e-mail or disabling an account | `access.password_set`, `access.user_updated`, `access.user_disabled` / `access.user_enabled` in the audit hash chain (never with the password) | L |
| I | Plaintext password in logs, audit details, error bodies or the database | Request bodies are never logged; audit `details` hold only reason / timestamps; only argon2id hashes stored; a `RequestValidationError` handler drops the echoed `input` from 422 bodies (FastAPI's default echoes it — affects today's `/api/auth/login` too); tests inject a known password and scan logs, error bodies and `audit_events` | L |
| I | Password hash leakage (DB backup) | argon2id with per-hash salt; backups follow the SQL / Blob controls in §2.7; `purge-passwords` deletes every hash after the Entra switch; Gitleaks rule `sscc-argon2id-hash` blocks hashes in commits | L |
| E | Disabled or removed user keeps using an open session | Every request re-checks `people.disabled_at`; disable, reset and e-mail change revoke all of that person's sessions; roles are resolved per request | L |
| E | Locking everyone out (last admin disabled) | `cannot_disable_self`, `cannot_remove_own_admin_role` and `last_admin` guards (kept by ADR 0031 D9); break-glass via `sscc-auth set-password <email> --grant-admin` (CLI on the host, audited as `system:cli`) | L |
| E | CLI break-glass misused in Production | CLI requires host / container access under controlled operations; every use is audited | M |

### 2.9 Manual upload and PDF / Word parsing (ADR 0032 / 0034, Spec 0016, decided 2026-11-24 / 2026-11-25, not implemented)

Applies to 安全问题 › 扫描运行「上传扫描结果」, the draft / confirm / discard / void endpoints and the PDF / Word parsers. SARIF / JSON files also
become a pending draft before confirmation (ADR 0034 D9).

| STRIDE | Threat | Mitigation | Residual |
|---|---|---|---|
| S | Uploading results into an Application outside one's scope, or forging another Application's data | Application chosen first and re-checked server-side against the `upload_scan_results` data scope (out of scope → 404); the Application comes from the request, never from file content | L |
| T | **Malicious PDF** (embedded JavaScript, launch actions, external references, parser exploits) | PDF parsed in a separate process with no network and no script execution; time and memory limits; only text extraction; failures leave the upload as evidence-only with manual entry | M |
| T | **Malicious Word `.docx`** (macros, embedded OLE objects, external / remote-template references, field codes, ZIP bomb inside the OOXML container) | Same isolation as PDF: separate process, no network, macros and scripts never executed, no external resource fetched, time and memory limits, only text extraction; the container goes through the `archive.py` limits (member count, uncompressed size, compression ratio, path traversal); ≤ 50 MB; legacy `.doc` and macro-enabled formats rejected; failures leave the upload as evidence-only with manual entry | M |
| T | Zip bomb / path traversal / oversized upload | Single file ≤ 50 MB at nginx and API; ZIP members through the same `archive.py` limits as GitHub artifacts | L |
| T | Fabricated or careless results closing real Findings | Every upload is a draft until a person confirms it; a manual Series (Application + test type) can only close Findings it found itself (ADR 0021 / 0034 D9); before confirming, the uploader sees 「确认后将转为已完成的问题（n）」; To do / Done still has no manual write path; voiding requires a reason and is audited | M (with no partial retest, a report that re-tested only some Findings closes the rest of its Series — the confirm-step list is the only safeguard and UAT must cover it; a holder of `upload_scan_results` — every Application Owner by default, for owned Applications — can still confirm a false clean result; mitigated by audit, by voiding (every role by default, Owners on owned Applications) and by withdrawing the permission per person) |
| T | Back-dated report reordering the Series or making Findings overdue | Series order by 测试完成日期 + upload id; SLA / response clocks start at confirmation time, not the report date | L |
| R | Uploader denies an upload, confirmation or void | `scan.manual_uploaded`, `scan.manual_confirmed`, `scan.manual_discarded`, `scan.manual_voided` in the hash chain with `application_id`; originals content-addressed (SHA-256) and write-once | L |
| I | **Stored XSS** via report text, extracted titles or manually entered fields | Same as §2.4: rendered as plain text, no `dangerouslySetInnerHTML`; original files only downloadable as attachments (`Content-Disposition: attachment`, never inline) | L |
| I | Secrets or credentials inside third-party reports | Secret-type rows stored as masked value + keyed HMAC like scanner secrets; remediation packages carry the confirmed record and a page reference, not the raw report text | M |
| I | **Data egress to an AI service** (PDF / Word content sent for extraction) | Disabled until PRD §14.2 D8 names an approved service; the same approval covers PDF and Word; before enabling: update this section, 安全负责人 sign-off, contract / data-handling review; extraction output only becomes a draft and must be confirmed | H until decided (feature off) |
| D | Upload floods / pathological PDF or Word files exhausting the worker | Size cap, per-job timeout, attempts cap → dead-letter; per-principal rate limit | M |

### 2.10 Configurable permissions, data scope and Application maintenance (ADR 0031 / 0034 / 0035, Spec 0015, decided 2026-11-24 / 2026-11-25, not implemented)

| STRIDE | Threat | Mitigation | Residual |
|---|---|---|---|
| E | **Privilege drift**: a Dashboard Admin grants high-risk permissions (upload, void, SLA, replay, security gate, Owner maintenance) to a whole role or, since ADR 0033, to individual people (person × role adjustments that survive later role-default edits); saves take effect immediately with no reason | Every save audited with before / after (`access.role_permissions_changed`, `access.person_permissions_changed`, `access.changed`); a per-person grant applies only inside that role assignment's data scope; adjusted people are tagged 「个人调整」 in 管理后台 and counted per role; `manage_access` cannot be granted outside Dashboard Admin; the role matrix shows the current grant at all times; periodic access review in UAT / operations | M (accepted trade-off of ADR 0031 D9) |
| E | **Indirect access grant** (ADR 0034): Admins by default — and any Admin given `maintain_owners` / `maintain_application` (never the Owner role, ADR 0035 D2) — can change Owners or add Applications; becoming an Owner gives that Application's data, and an Application added by an Admin with `selected` scope joins that Admin's list | Only inside the actor's own data scope, checked per Application; 1–2 Owners enforced (`owners_full` / `owners_empty`); each change audited (`application.owners_changed` per Application, `application.created`); Admin console › 应用 shows each Application's Owners for after-the-fact review (a Dashboard Admin sees all Applications); roles, scopes, permissions and restoring removed Applications stay with `manage_access` (Dashboard Admin only); periodic access review | M (accepted by ADR 0034) |
| T | Removing an Application to hide its overdue Findings from pages, statistics, reports and reminders | Removal is not deletion: Findings, Runs, uploads and audit are kept; the confirm dialog shows the affected Finding count; audited `application.removed`; Dashboard Admin sees the 已删除 list and can restore (`application.restored`) | M |
| E | Locking everyone out of 管理后台 | `cannot_remove_own_admin_role`, `cannot_disable_self`, `last_admin`; break-glass CLI as in §2.8 | L |
| I | Stale access after a role, scope, ownership or Application removal | Effective permissions resolved on every request; no cached grants in the browser decide anything | L |
| R | Admin denies changing someone's role, scope, Owners or importance, or adding / removing an Application | Audit hash chain with actor, time and before / after values | L |
| R | **No in-product audit view** (ADR 0035 D4): misuse (Owner changes, SLA / Priority edits, removals) is not visible to anyone in the UI, so it is noticed late | Audit is still written append-only and hash-chained for every write; Admin console › 应用 shows current Owners and importance; Dashboard Admin pulls audit server-side for periodic access reviews and investigations (runbooks `access-request-leaver`, `data-leak-abnormal-export`) | M (accepted by ADR 0035) |
| E | Application Owner reaching the Admin console through a role default or personal adjustment | `maintain_application` / `maintain_owners` are rejected for the Owner role by role and per person (422 `permission_locked`); `admin_console` is empty for Owner-only people; `/gateway` is a 404 page | L |

## 3. Abuse cases covered by tests (plan §19.5)

IDOR and cross-Application access · export/evidence bypass · webhook forgery and replay · malicious
SARIF/JSON, zip bomb and path traversal · stored XSS, CSV injection, Markdown/HTML injection · secret leakage
and log redaction · privilege escalation (Owner → another page / App / admin capability; legacy assignee grant → any capability) · GitHub App permission check ·
(ADR 0031 / 0034) permission × scope pairs, ungrantable `manage_access`, Owner changes outside scope or breaking 1–2 Owners, removed Applications
absent from every list and reminder and restorable only with `manage_access` · (ADR 0032 / 0034) upload outside scope, malicious PDF and Word (macros, remote
templates, ZIP bomb), oversized upload, draft never counted before confirm, Done list shown before confirm, manual Series cannot close GitHub-found Findings, void excludes and audits.

## 4. Open items

* Confirm whether `Contents: Read` is needed at all (Phase 0); if not, keep it off.
* Decide on Front Door/WAF in front of the web ingress for production (see `infra/README.md`).
* Evaluate Azure SQL ledger tables for audit (ADR 0005).
* Pen-test SSCC itself before go-live (plan §15 last bullet, Phase 8).
* 安全负责人 sign-off for `SSCC_AUTH_MODE=password` in Production (§2.8, ADR 0029 D13): ☐ name / date.
* AI service for PDF / Word extraction (§2.9, PRD §14.2 D8): ☐ service chosen · ☐ data-handling review · ☐ 安全负责人 sign-off — feature stays off until all three are done.
