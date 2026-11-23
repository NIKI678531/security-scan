# SSCC field dictionary

Source of truth: `backend/sscc/models.py` (SQLAlchemy). Regenerate the column list with
`cd backend && uv run python -c "from sscc.db import Base; import sscc.models; [print(t.name, [c.name for c in t.columns]) for t in Base.metadata.sorted_tables]"`
and keep this file in the same PR as any model change.

Conventions: all timestamps are stored in **UTC** (`DATETIMEOFFSET` on Azure SQL) and displayed in
Asia/Hong_Kong. `row_version` columns implement optimistic concurrency (HTTP 409 on mismatch). `gh_*`
columns are copied from the GitHub API. Nothing in the business tables is hard-deleted (ADR 0003).
"Append-only" tables reject UPDATE/DELETE on Azure SQL (ADR 0005).

## Registry

### `applications` — one row per registered Application (stable ID, e.g. `datafabric2`)

| Column | Type | Meaning |
|---|---|---|
| id | varchar(64) PK | Stable Application ID; never reused or renamed |
| name | varchar(200) | Display name |
| description | text | Free-text description |
| importance | varchar(20) | `critical` · `high` · `medium` · `low`; maintained by Dashboard Admin |
| status | varchar(20) | `onboarding` · `active` · `retired` (retired = history kept, ingestion stopped) |
| onboarding_status / onboarded_at | varchar(20) / datetime | Scan onboarding status `not_onboarded` · `onboarded` (ADR 0025). Only Dashboard Admin sets it, atomically with `status=active`, `tracking_mode=official` and `onboarded_at`; run failures never change it. Not-onboarded Applications show `—`, never 0 |
| tracking_mode | varchar(20) | `dry_run` (excluded from official numbers) · `official` |
| notify_emails | json[] | Extra e-mail recipients for Application-level notifications |
| teams_webhook_secret_name | varchar(127) | Key Vault secret *name* holding the Application's Teams webhook URL (never the URL) |
| sla_days | json nullable | Application SLA settings `{critical, high, medium, low}` in HK working days (1–365); null = company default 1 / 5 / 15 / 30 (ADR 0024 D13) |
| sla_clock_start | date nullable | Overdue clock start: due dates count from the later of first seen and this date; null = first seen |
| sla_reason / sla_changed_by / sla_changed_at | | Reason, actor and time of the last SLA change (also in `application.sla_policy_changed`) |
| retired_at | datetime | Retirement |
| created_at / updated_at / row_version | | Bookkeeping, concurrency. Changing Owners or SLA settings also bumps `row_version` |

Removed by the v2 baseline migration `20261120_0001` (pre-production cut-over): `owner_migration_required`,
`escalation_contact*`, `sla_tier`, `auditor_group_id` and the v1 owner columns.

### `application_owners` — the 1–2 accountable Owners of an Application. Unique `(application_id, person_oid)`

| Column | Type | Meaning |
|---|---|---|
| id | int PK | |
| application_id | FK applications | Owned Application |
| person_oid | FK people.entra_oid | Owner (must exist in `people`) |
| display_order | int | Position in the Owner list (0, 1) |
| created_at / added_by | | When and by whom the link was created |

Rules: 1–2 rows per Application, no duplicates; written only through the ownership service (API `PUT owners` by a
Security Admin, registry import, migration CLI, demo seed). Updates replace the whole set; the full before/after oid
lists are recorded in `audit_events` (`application.owners_changed`), which is the history of record. Owners grant the
Application Owner role for that Application on the next request.

### `repositories` — GitHub repositories mapped to an Application. Unique `(installation_id, github_repo_id)`

| Column | Type | Meaning |
|---|---|---|
| id | int PK | Internal ID |
| installation_id | bigint | GitHub App installation ID |
| github_repo_id | bigint | Immutable GitHub repository ID (survives renames) |
| org / name | varchar | `csop-ai` / `datafabric2` |
| default_branch | varchar(255) | Branch whose runs create official Findings |
| application_id | FK applications | Owning Application |
| active | bool | Ingestion enabled |

### `environments` — deployment environments per Application. Unique `(application_id, name)`

| Column | Type | Meaning |
|---|---|---|
| id | int PK | |
| application_id | FK | |
| name | varchar(50) | e.g. `uat`, `production` |
| type | varchar(20) | `dev` · `uat` · `production` · `other` |
| base_url | varchar(500) | DAST target base URL (informational) |
| active | bool | |

### `workflows` — required GitHub workflows. Unique `(repository_id, github_workflow_id)`

| Column | Type | Meaning |
|---|---|---|
| id | int PK | |
| repository_id | FK | |
| github_workflow_id | bigint | GitHub workflow ID (runs are matched on this, not the name) |
| name / path | varchar | Workflow name / `.github/workflows/*.yml` path |
| pipeline | varchar(10) | `ci` · `uat` · `cd` — the Pipeline column in Scan Runs and Applications, and part of the Scan Series key |
| expected_cadence_hours | int | A Pipeline's latest Run older than twice this is 长时间未运行 (stale); null = event-driven, never stale. Older Runs in a history list are never stale |
| required | bool | Counts toward Scan Runs summaries in Findings and Applications; never adds a Pipeline status table to Overview |
| environment_id | FK environments | Default environment for runs (DAST binding) |
| expected_artifacts | json[] | Artifact contract (ADR 0008): globs (always required), `{pattern, required_when_jobs}` (required when a matching job ran) or `{pattern, role: "copy", source}` (archived, not parsed) |
| active | bool | |

## Ingestion

### `scan_runs` — one GitHub workflow run. Unique `(repository_id, github_run_id)`

| Column | Type | Meaning |
|---|---|---|
| id | bigint PK | |
| repository_id / workflow_id | FK | |
| github_run_id / run_number / run_attempt | | GitHub identifiers (latest attempt kept) |
| event | varchar(50) | `push`, `pull_request`, `schedule`, `workflow_dispatch`, … |
| status / conclusion | varchar(30) | GitHub status (`completed`) and conclusion (`success`, `failure`, `cancelled`, …) |
| head_branch / head_sha | | Branch and commit scanned |
| pull_requests | json[] | Associated PRs (number, URL) |
| actor | varchar(100) | GitHub login that triggered the run |
| environment_id | FK | Environment (DAST) |
| is_default_branch | bool | Official (true) vs preliminary (false) observations |
| html_url | varchar(500) | Link to the run on GitHub |
| display_title | varchar(500) | GitHub run name, e.g. `CD … \| target=PRD \| …` (deployment target) |
| jobs | json[] | `[{name, conclusion}]` of the latest attempt; drives conditional artifact rules (ADR 0008) |
| gh_created_at / gh_started_at / gh_updated_at / gh_completed_at | datetime | GitHub timestamps |
| ingest_status | varchar(30) | `queued` · `waiting_artifacts` · `imported` · `quarantined` · `skipped` · `error` |
| artifact_status | varchar(30) | `pending` · `present` · `missing` · `expired` · `not_expected` |
| dq_status | varchar(30) | `pending` · `passed` · `passed_with_warnings` · `missing_artifact` · `unsupported_schema` · `partial_import` · `failed` · `not_applicable` |
| dq_messages | json[] | `{code, level, message, file}` explaining the DQ status |
| raw_record_count | int | Records counted directly in the raw files (independent of parsers) |
| imported_observation_count | int | Observations written for this run (must equal raw count when passed) |
| ingest_attempts / last_ingested_at | | Retry bookkeeping |

### `artifacts` — GitHub artifacts of a run. Unique `(scan_run_id, github_artifact_id)`

| Column | Type | Meaning |
|---|---|---|
| github_artifact_id / name / size_bytes | | From GitHub |
| gh_created_at / gh_expires_at / expired | | Retention tracking |
| sha256 | varchar(64) | Hash of the downloaded zip |
| blob_uri | varchar(1000) | Private blob location (`artifacts/{repo}/{run}/{artifact}/{sha256}.zip`) |
| download_status / download_error | | `pending` · `stored` · `failed` · `expired` · `skipped` |

### `artifact_parses` — one parser execution over one file in an artifact. Unique `(artifact_id, file_path, parser_version)`

| Column | Type | Meaning |
|---|---|---|
| file_path / file_sha256 | | Member path inside the zip and its hash |
| parser_name / parser_version | | e.g. `sarif` / `1.0.0` — replay key |
| schema_id | varchar(100) | Detected schema, e.g. `sarif-2.1.0`, `zap-json`, `codex-security-findings` |
| tool_name / tool_version | | Scanner identity from the file |
| raw_count / parsed_count | int | Independent raw count vs Observations produced (mismatch → `partial`) |
| status | varchar(30) | `parsed` · `ignored` (human-readable/auxiliary) · `unsupported_schema` · `partial` · `failed` |
| messages | json[] | Parser diagnostics (no record content) |

### `observations` — immutable scanner sightings. Unique `(artifact_id, parser_version, source_record_key)`

| Column | Type | Meaning |
|---|---|---|
| finding_id | FK findings, nullable | Linked Finding; null for preliminary (non-default-branch) observations. Only mutable column — changes recorded in `observation_corrections` |
| scan_run_id / artifact_id / artifact_parse_id | FK | Provenance |
| source_record_key | varchar(500) | Deterministic key of the record inside the file, e.g. `semgrep.sarif#runs[0].results[12]` |
| parser_name / parser_version | | Producing parser |
| fingerprint / fingerprint_version | | Source-independent canonical triple identity（ADR 0021）；本次直接替换当前 v1 |
| canonical_rule / canonical_finding / canonical_location | varchar / protected | 审计用 identity material；Secret HMAC 等敏感值不得由普通 API 返回 |
| identity_quality / normalization_trace | varchar / json | `strong` · `fallback_review` · `identity_ambiguous` 及规范化步骤 |
| finding_type | varchar(20) | `sast` · `dependency` · `secret` · `dast` · `ai_review` |
| scanner / tool_version | | e.g. `semgrep` 1.97.0 |
| rule_id / cwe | | Scanner rule and CWE |
| raw_severity | varchar(30) | Severity exactly as found (`error`, `HIGH`, `3`, `8.1`) |
| severity_source | varchar(60) | Where it came from (`result.security-severity`, `rule.defaultConfiguration.level`, `tool:gitleaks`, …) |
| normalized_severity | varchar(10) | `critical` · `high` · `medium` · `low` · `info` (= **Scanner Severity**, immutable) |
| title / message | | Scanner title and message |
| file_path / start_line / end_line / symbol | | Code location (SAST, Secret, AI Review) |
| package_name / package_version / fixed_version / ecosystem / manifest_path | | Dependency location |
| endpoint / http_method / parameter | | DAST location (endpoint normalised, IDs templated) |
| evidence | json | Masked evidence (never plaintext secrets) |
| raw_snapshot | json | Sanitised copy of the original record fields |
| observed_at | datetime | Run completion time |
| is_preliminary | bool | From a PR/feature branch (excluded from official metrics) |
| environment_id | FK | DAST environment |

### `observation_corrections` — append-only

| Column | Meaning |
|---|---|
| observation_id | Corrected Observation |
| kind | `superseded` (newer parser version) · `relinked` (merge/split) · `invalidated` (data error) |
| from_finding_id / to_finding_id | Link before/after a re-link |
| reason / actor / created_at | Mandatory justification and who did it |

## Findings and workflow

### `findings` — one managed vulnerability location. Unique `(asset_scope_key, fingerprint)`

State is a projection of Scan Series presence (ADR 0020 / 0021, spec 0008 / 0009); no user can write it.

| Column | Type | Meaning |
|---|---|---|
| id | bigint PK | Displayed as key `F-000123` |
| application_id / repository_id / environment_id | FK | Scope |
| asset_scope_key | varchar | `repo:<github_repo_id>`, or `app:<id>` + `env:<env_id>` for DAST; unique together with `fingerprint` |
| fingerprint | varchar(64) | `sha256(["v1", canonical_rule, canonical_finding, canonical_location])`; Source does not take part (ADR 0021) |
| canonical_rule / canonical_finding / canonical_location | varchar | The three identity components, kept for explanation and replay |
| identity_quality | varchar(20) | `strong` · `fallback_review` (Run passes with warnings) · `identity_ambiguous` (whole Run quarantined) |
| finding_type / scanner / rule_id / cwe / cve / category | | Classification; `cve` drives the knowledge-base match and the NVD link |
| title / description / recommendation | | From the latest observation (scanner text, untrusted — rendered as plain text) |
| location / file_path / component / package_name / package_version / fixed_version / ecosystem / endpoint | | Display location and component facts |
| pipeline | varchar(10) | Pipeline of the first Series that reported it |
| severity | varchar(10) | Normalised scanner severity `critical` · `high` · `medium` · `low` · `info` |
| state | varchar(10) | `to_do` (any active Binding present) · `done` (all active Bindings cleared) |
| cycle_no / response_started_at / done_at | int / datetime | Current response cycle: first presence of this cycle; all-clear time (latest `cleared_at`) |
| projection_revision | int | Bumped when a late Run rebuilds the history (`projection_corrected`) |
| first_seen_at / last_seen_at / last_observed_run_id / status_basis_run_id / observation_count | | Aggregates; `status_basis_run_id` is the Run whose snapshot decided the current state |
| due_date | date nullable | HK working-day SLA due date of the current To do cycle; null when Done |
| business_priority | varchar(10) | `P0`–`P3`, set by the Application's Owner; never changes state and never extends the due date |
| expected_completion / work_note / processing | date / text / bool | Owner work fields; `processing` is a work signal only (never Done) |
| created_at / updated_at / row_version | | Bookkeeping, concurrency (`PATCH /api/findings/{id}`) |

Removed by the v2 baseline migration: the single-axis `status`, triage / retest / closure / exception columns,
`ack_due_at` / `fix_due_at`, `assignee_*` and `fingerprint_version`. The `assignments`, `evidence`,
`exception_requests` and `exception_decisions` tables are gone with them.

### `finding_links`

| Column | Meaning |
|---|---|
| kind | `merge` · `split` · `related` (shared root cause across environments) · `duplicate_suggestion` |
| source_finding_id / target_finding_id | Direction: source was merged into / split from / relates to target |
| reason / actor / created_at | Justification and operator |

### `scan_series` — registered presence stream

| Column | Meaning |
|---|---|
| asset_scope_key / workflow_id / job_key | Series ownership and Registry source |
| scanner_coverage / target_scope / environment_id | Declared coverage; provenance only, never Fingerprint material |
| series_key | Stable unique key over the registered scope |
| retired_at / replaced_by_id | Explicit exit from state aggregation; Stale / Missing never sets this automatically |

### `scan_snapshots` — accepted complete source snapshots

| Column | Meaning |
|---|---|
| scan_series_id / scan_run_id | Provenance and unique business snapshot |
| completed_at / run_identity | Event-time ordering and tie-breaker |
| source_artifact_lineage | Original source identity; copy / reference does not create a snapshot |
| accepted_at | Import time, never business ordering |

### `finding_scan_bindings` — Finding × Scan Series presence

| Column | Meaning |
|---|---|
| finding_id / scan_series_id | Created only after this Series has observed the Fingerprint |
| latest_presence | `present` · `absent` |
| first_present_at / last_present_at / last_absent_at | Series-local event times |
| watermark_completed_at / watermark_run_identity | Latest accepted Series snapshot used by the projection |
| latest_snapshot_id | Status basis Run for this binding |

### `finding_response_cycles` — append-only projection revisions

| Column | Meaning |
|---|---|
| finding_id / cycle_no | Stable Finding cycle identity |
| started_at / done_at / response_seconds | First aggregate present to all-active-Series all-clear |
| start_snapshot_id / done_snapshot_id | Snapshot basis; done snapshot is the last necessary all-clear snapshot |
| projection_revision | Event-time projection revision |
| superseded_by_event_id | Later Projection Correction; row remains immutable |

### `status_history` — append-only. Unique `(finding_id, projection_revision, cycle_no, kind)`

| Column | Meaning |
|---|---|
| kind | `appeared` · `reappeared` · `done` · `projection_corrected` |
| from_state / to_state | `to_do` / `done` (`from_state` null on first appearance) |
| cycle_no / projection_revision | Response cycle and projection revision the event belongs to |
| scan_run_id / event_at | Run whose snapshot caused it; event time (the Run's completion, not the import time) |
| automation_version / details | Projection algorithm version; structured context (Series, superseded revision) |
| request_id / created_at | Correlation with `audit_events`; insert time |

### `priority_changes` — append-only (plan §10.1)

| Column | Meaning |
|---|---|
| from_priority / to_priority / reason / actor / created_at | Every Business Priority change |

### `security_gate_decisions` — append-only

| Column | Meaning |
|---|---|
| scan_run_id | Run the decision is about (Run Detail 安全门禁) |
| decision | `approve` · `reject` |
| reason | Mandatory (at least 3 characters) |
| actor_oid / actor_name / request_id / created_at | Dashboard Admin who decided; also audited as `security_gate.decided`. Never changes Finding state |

### `remediation_packages`

| Column | Meaning |
|---|---|
| application_id / finding_ids | One Application per package (ADR 0023); the selected To do Findings |
| language / filters | Package language (`zh-CN` · `en`) and the page filter in force |
| file_name / blob_uri / size_bytes / sha256 / manifest | The ZIP in the blob store and its per-file SHA-256 manifest |
| generated_by_oid / generated_by_name / generated_at | Generator; generation and each download are audited (`package.generated` / `package.downloaded`) |

## Notifications, identity, audit

### `notifications`

| Column | Meaning |
|---|---|
| event_type | v2: new Critical/High, SLA due soon/overdue, reopened, workflow anomaly, missing artifact, DQ failed. Older event values remain readable for migration compatibility only |
| finding_id / scan_run_id / application_id | Subject |
| recipient / channel | E-mail address or Teams target; `teams` · `email` |
| immediate | Sent at once (Critical) vs daily digest |
| dedupe_key | SHA-256 of event + subject + recipient + window (+ state) — unique |
| subject / body | Rendered content (no secrets, no code) |
| status | `pending` · `sent` · `failed` · `abandoned` |
| attempts / last_error / next_attempt_at / sent_at | Delivery tracking |

### `user_roles` — explicit role grants

| Column | Meaning |
|---|---|
| person_oid | `people.entra_oid` (opaque; early test accounts use `local:<email>`) |
| role | `dashboard_admin` · `it_head` · `security_admin`. `application_owner` is never granted: it is derived from `application_owners` |
| granted_by / created_at / revoked_at / revoked_by | Revocation instead of deletion |

### `people` — directory cache

| Column | Meaning |
|---|---|
| entra_oid / display_name / email | Person; populated on sign-in, by registry `owners` and by 添加用户 in the Auth Gateway. A person added in the Auth Gateway or by `sscc-auth set-password` has the opaque placeholder `gateway:<random id>` (older rows: `gateway:<email>`) until the first Entra sign-in with that e-mail (matched on `people.email`) takes over its grants, access, ownership and status (`access.identity_linked`) |
| source | `entra` · `local` (test-account sign-in) · `registry` · `gateway` (added in the Auth Gateway) |
| added_by / added_at | Who added the person in the Auth Gateway |
| last_seen_at | Last sign-in or directory refresh |
| disabled_at / disabled_by | *(Spec 0013)* Set when a Dashboard Admin disables the account (ADR 0029 D7): sign-in refused and sessions revoked, while roles, pages, Scope and ownership are kept. Null = active |
| row_version | *(Spec 0013)* Optimistic lock for Auth Gateway account edits (e-mail, name, status); bumped only by those edits, not by `last_seen_at` refreshes |

After an e-mail change (Spec 0013) `entra_oid` values such as `gateway:<email>` / `local:<email>` no longer match the e-mail; treat
`entra_oid` as opaque and look people up by `email`.

### `local_credentials` — passwords for `SSCC_AUTH_MODE=password` *(Spec 0013; ADR 0029)*

| Column | Meaning |
|---|---|
| person_oid | PK, `people.entra_oid` |
| password_hash | argon2id hash; plaintext is never stored, logged or audited and cannot be read back |
| kind | `initial` (set by an admin or `sscc-auth set-password`; must be changed at first sign-in) · `user_set` (chosen by the person) |
| set_at / set_by | When and by whom (admin name, `system:cli`, or the person) |
| expires_at | `initial` only: `set_at + 7 days`; afterwards sign-in returns `password_expired` until an admin resets it |
| row_version | Optimistic concurrency for set / reset |

Password status shown in the Auth Gateway is derived: `none` · `initial` · `initial_expired` · `user_set`. All rows are deleted by
`sscc-auth purge-passwords` after the switch to Entra.

### `user_access` — page bundle and Application Scope per person (Auth Gateway)

| Column | Meaning |
|---|---|
| person_oid | PK, `people.entra_oid` |
| pages | json nullable: subset of `overview` · `findings` · `applications` · `reports`; null = everything the roles allow. Effective pages = role pages ∩ this |
| scope_all / application_ids | Application Scope for Dashboard Admin / IT Head / Security Admin; Owners are always limited to owned Applications |
| updated_by / updated_at / row_version | Audited as `access.changed`; optimistic concurrency |

### `auth_sessions` — sign-in sessions (`password` mode, ADR 0026 / 0029)

| Column | Meaning |
|---|---|
| id | Keyed hash of the session token (the token itself lives only in the HttpOnly cookie) |
| person_oid / email / auth_mode | Who signed in and how |
| created_at / expires_at / last_seen_at | 8-hour absolute lifetime |
| revoked_at / revoke_reason | Sign-out or expiry; Spec 0013 adds `password_changed` · `password_reset` · `email_changed` · `disabled` |

### `auth_attempts` — failed sign-in counters. Unique `(kind, key_hash)`

| Column | Meaning |
|---|---|
| kind / key_hash | `account` or `source`, with a keyed hash of the account / client address (never the value) |
| failures / locked_until / updated_at | 5 failures lock for 15 minutes; a successful sign-in clears the account counter |

### `audit_events` — append-only, hash-chained (ADR 0005)

| Column | Meaning |
|---|---|
| created_at | Event time (UTC) |
| actor_oid / actor_name / actor_role | Identity, display name and the active role at the time; `system` / reminder service for automation; failed sign-ins use `account:<hash16>` |
| action | e.g. `auth.signed_in`, `auth.sign_in_failed`, `auth.locked`, `me.role_switched`, `access.changed`, `finding.state_changed`, `finding.priority_changed`, `finding.work_updated`, `application.sla_policy_changed`, `application.owners_changed`, `application.onboarding_completed`, `access.identity_linked`, `package.generated`, `package.downloaded`, `export.findings`, `export.report`, `notification.sent`, `scan_run.replay_requested`, `security_gate.decided`; Spec 0013 adds `access.password_set`, `access.user_updated`, `access.user_disabled`, `access.user_enabled`, `access.passwords_purged`, `auth.password_changed` (never with a password or hash) |
| category | Audit event type for the audit view: `access` · `work` · `package` · `export` · `notify` · `replay`; ingestion and projection events are `system` and stay out of the audit view (`domain.audit_category`) |
| target_type / target_id / application_id | Subject and scope; Owners see events of owned Applications plus their own (ADR 0027) |
| before_digest / after_digest | SHA-256 of canonical state before/after |
| details | Structured context (filters, reason, row counts) |
| request_id / client_ip | Correlation |
| prev_hash / hash | Chain links; `actor_role` and `category` are part of the hash |

## Platform

| Table | Columns | Meaning |
|---|---|---|
| `holidays` | day PK, name, source (`hk_public` · `company`), created_by, created_at | HK business-day calendar (see `sla-policy.md`). No in-product maintenance since ADR 0013; existing company holidays are kept |
| `webhook_deliveries` | delivery_id PK, event, action, payload_sha256, outcome (`enqueued` · `ignored`), received_at | Webhook replay protection |
| `jobs` | id, kind, payload, dedupe_key, status (`pending` · `running` · `done` · `dead`), attempts, available_at, locked_until, last_error, created_at, finished_at | Durable queue (ADR 0002) |
| `saved_views` | id, owner_oid, page (`findings` or `scan_runs`), name, query, created_at | Personal saved filters. Findings and Scan Runs filters coexist on the Findings page; pagination and disclosure state are not saved |
| `sync_state` | key PK, value, updated_at | Scheduler watermarks (`reconcile:last_run`, …) and the audit chain head |
