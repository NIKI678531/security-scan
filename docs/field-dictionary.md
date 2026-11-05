# SSCC field dictionary

Source of truth: `backend/sscc/models.py` (SQLAlchemy). Regenerate the column list with
`cd backend && uv run python -c "from sscc.db import Base; import sscc.models; [print(t.name, [c.name for c in t.columns]) for t in Base.metadata.sorted_tables]"`
and keep this file in the same PR as any model change.

Conventions: all timestamps are stored in **UTC** (`DATETIMEOFFSET` on Azure SQL) and displayed in
Asia/Hong_Kong. `row_version` columns implement optimistic concurrency (HTTP 409 on mismatch). `gh_*`
columns are copied from the GitHub API. Nothing in the business tables is hard-deleted (ADR 0003).
"Append-only" tables reject UPDATE/DELETE on Azure SQL (ADR 0005).

## Registry

### `applications` — one row per onboarded Application (stable ID, e.g. `datafabric2`)

| Column | Type | Meaning |
|---|---|---|
| id | varchar(64) PK | Stable Application ID; never reused or renamed |
| name | varchar(200) | Display name |
| description | text | Free-text description |
| status | varchar(20) | `onboarding` · `active` · `retired` (retired = history kept, ingestion stopped) |
| tracking_mode | varchar(20) | `dry_run` (findings visible but excluded from official KPIs, onboarding step 7) · `official` |
| owner_migration_required | bool | True when the Application's Owners could not be fully determined (ownership migration or a registry document without `owners`). Security Admin only; cleared by a successful `PUT /api/applications/{id}/owners`. Non-retired `active`/`official` rows with this flag block migration `0004` (ADR 0014) |
| escalation_contact / escalation_contact_email | varchar | Escalation for overdue Critical/High |
| sla_tier | varchar(20) | SLA tier (MVP: `standard` = plan §10.2 table) |
| auditor_group_id | varchar(64) | Entra group → scoped Management/Auditor read-only |
| notify_emails | json[] | Extra e-mail recipients for Application-level notifications |
| teams_webhook_secret_name | varchar(127) | Key Vault secret *name* holding the Application's Teams webhook URL (never the URL) |
| onboarded_at / retired_at | datetime | Official tracking start / retirement |
| created_at / updated_at / row_version | | Bookkeeping, concurrency. Changing Owners also bumps `row_version` |

Removed by migration `0004` (spec 0002, ADR 0014): `business_owner` / `business_owner_email`, `technical_owner` /
`technical_owner_email` (replaced by `application_owners`), `owner_group_id` and `member_group_id` (Entra groups no longer
grant the Owner / Assignee role). The ownership migration CLI preserves their last values in the audit event
`application.owner_migration_required` when an Application could not be mapped.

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
| expected_cadence_hours | int | Max hours between default-branch runs before **Stale** (null = event-driven, no staleness) |
| required | bool | Counts toward scan coverage on Overview / Applications |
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
| fingerprint / fingerprint_version | | ADR 0004 |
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

### `findings` — the managed problem. Unique `(fingerprint_version, fingerprint)`

| Column | Type | Meaning |
|---|---|---|
| id | bigint PK | Displayed as key `F-000123` |
| application_id / repository_id / environment_id | FK | Scope |
| finding_type / scanner / rule_id / cwe / category | | Classification |
| title / description / recommendation | | From the latest observation (scanner text, untrusted — rendered escaped) |
| location / component | | Display location (`file:line`, `pkg@ver (manifest)`, `METHOD endpoint param`) and component |
| fingerprint / fingerprint_version | | Identity (ADR 0004) |
| scanner_severity | varchar(10) | Latest normalised scanner severity |
| business_priority | varchar(10) | Set at triage by Security/IT; drives SLA. Null until triaged (scanner severity used meanwhile) |
| status | varchar(20) | `new` · `triage` · `in_remediation` · `ready_for_retest` · `closed` · `reopened` · `false_positive` · `risk_accepted` · `duplicate` · `invalidated`. Legacy `assigned` was converted to `in_remediation` by the ownership migration; it survives only in `status_history` (shown as "Assigned (legacy)") |
| first_seen_at / last_seen_at / last_observed_run_id / observation_count | | Aggregates over observations |
| triaged_at / triaged_by | | Triage confirmation |
| confirmed_at | datetime | Security/IT confirmation — starts the remediation clock for AI Review findings |
| ack_due_at / fix_due_at | datetime | SLA deadlines (see `sla-policy.md`) |
| fix_clock_started_at | datetime nullable | Current remediation SLA cycle start; first discovery, AI Review confirmation, reopen or Risk Acceptance expiry |
| ready_for_retest_at / ready_for_retest_by | | Close precondition (plan §9.3) |
| closed_at / closed_by / close_reason | | Closure by Security/IT |
| reopen_count | int | Times auto-reopened by a reappearing fingerprint |
| duplicate_of_id | FK findings | Primary Finding when status = `duplicate` |
| risk_accepted_until | datetime | Risk acceptance expiry; on expiry the Finding returns to `triage` |
| latest_pr_url / latest_commit_sha | | Latest remediation reference |

Removed by migration `0004`: `assignee_oid` / `assignee_name` and index `ix_finding_assignee_status_due`. A Finding's
accountable people are its Application's Owners (`application_owners`).

### `finding_links`

| Column | Meaning |
|---|---|
| kind | `merge` · `split` · `related` (shared root cause across environments) · `duplicate_suggestion` |
| source_finding_id / target_finding_id | Direction: source was merged into / split from / relates to target |
| reason / actor / created_at | Justification and operator |

### `assignments` — legacy assignment history (read-only, ADR 0014)

No code writes this table any more; the ownership migration CLI set `ended_at` once on every open row. Kept
permanently so Finding timelines and audits can show who was assigned in the past.

| Column | Meaning |
|---|---|
| finding_id / assignee_oid / assignee_name | Who was assigned |
| assigned_by | Operator |
| started_at / ended_at | Assignment period (ended when reassigned, or by the ownership migration) |

### `evidence`

| Column | Meaning |
|---|---|
| type | `pull_request` · `commit` · `deployment` · `configuration` (fix evidence) · `scanner_retest` · `manual_verification` (retest evidence) · `note` |
| uri | `https://` link only |
| sha256 | Hash of an uploaded/linked file when applicable |
| description | Free text (untrusted, rendered escaped) |
| result | Retest result `passed` / `failed` |
| visibility | `internal` · `restricted` (restricted excluded from exports) |
| submitted_by / submitted_by_oid / created_at | Submitter |

### `status_history` — append-only

| Column | Meaning |
|---|---|
| from_status / to_status | Transition. Historic rows may contain the retired `assigned` status; they are never rewritten |
| actor | User display name or `system` (auto New/Reopened/Risk-acceptance expiry) |
| reason | Mandatory for closure, reopen, exceptions, return-to-triage |
| request_id | Correlates with `audit_events` and logs |

### `priority_changes` — append-only (plan §10.1)

| Column | Meaning |
|---|---|
| from_priority / to_priority / reason / actor / created_at | Every Business Priority change |

### `exception_requests`

| Column | Meaning |
|---|---|
| type | `false_positive` · `risk_accepted` · `duplicate` · `invalidated` |
| status | `pending` · `approved` · `rejected` · `expired` · `withdrawn` |
| reason | Mandatory justification |
| requested_by / requested_by_oid | Requester |
| expires_at | Mandatory for `risk_accepted` |
| duplicate_of_id | Mandatory for `duplicate` |
| security_approved_by / owner_approved_by | Risk Accepted needs both; False Positive needs Security only |
| decided_at / row_version | |

### `exception_decisions` — append-only

| Column | Meaning |
|---|---|
| exception_id | Request decided |
| approver / approver_oid / approver_role | `security_admin` or `app_owner` (an Owner of the Finding's Application) |
| decision | `approve` · `reject` |
| comment / created_at | |

## Notifications, identity, audit

### `notifications`

| Column | Meaning |
|---|---|
| event_type | See `NotificationEvent` (new Critical/High, priority raised, SLA due soon/overdue, ready for retest, reopened, risk acceptance expiring/expired, workflow stale, missing artifact, DQ failed, GitHub sync failing, exception decision needed) |
| finding_id / scan_run_id / application_id | Subject |
| recipient / channel | E-mail address or Teams target; `teams` · `email` |
| immediate | Sent at once (Critical) vs daily digest |
| dedupe_key | SHA-256 of event + subject + recipient + window (+ state) — unique |
| subject / body | Rendered content (no secrets, no code) |
| status | `pending` · `sent` · `failed` · `abandoned` |
| attempts / last_error / next_attempt_at / sent_at | Delivery tracking |

### `user_roles` — explicit grants in addition to Entra group mappings. Unique `(entra_oid, role, application_id)`

| Column | Meaning |
|---|---|
| entra_oid / display_name / email | Person |
| role | `security_admin` · `auditor` (effective). Legacy `assignee` and `app_owner` rows were revoked by the ownership migration and are ignored by authorization; Application Owners come only from `application_owners` |
| application_id | Null = global role |
| granted_by / created_at / revoked_at | Revocation instead of deletion |

### `people` — directory cache

| Column | Meaning |
|---|---|
| entra_oid / display_name / email / last_seen_at | Populated on sign-in and by registry `owners`; used by the Owner picker (`GET /api/people`, Security Admin only), `application_owners` and notification recipients (Owners with an e-mail) |

### `audit_events` — append-only, hash-chained (ADR 0005)

| Column | Meaning |
|---|---|
| created_at | Event time (UTC) |
| actor_oid / actor_name | Entra identity or `system` |
| action | e.g. `finding.transition`, `finding.status_changed`, `exception.decide`, `export.csv`, `evidence.download`, `scan_run.replay`, `application.update`, `application.owners_changed` (before/after Owner oid lists), `application.owner_migration_required`, `finding.assignment_retired` (ownership migration). Historic `finding.assigned` events remain |
| target_type / target_id / application_id | Subject and scope |
| before_digest / after_digest | SHA-256 of canonical state before/after |
| details | Structured context (filters, reason, row counts) |
| request_id / client_ip | Correlation |
| prev_hash / hash | Chain links |

## Platform

| Table | Columns | Meaning |
|---|---|---|
| `holidays` | day PK, name, source (`hk_public` · `company`), created_by, created_at | HK business-day calendar (see `sla-policy.md`). No in-product maintenance since ADR 0013; existing company holidays are kept |
| `webhook_deliveries` | delivery_id PK, event, action, payload_sha256, outcome (`enqueued` · `ignored`), received_at | Webhook replay protection |
| `jobs` | id, kind, payload, dedupe_key, status (`pending` · `running` · `done` · `dead`), attempts, available_at, locked_until, last_error, created_at, finished_at | Durable queue (ADR 0002) |
| `saved_views` | id, owner_oid, page (`scan_runs`; legacy `findings` rows retained as incompatible), name, query, created_at | Personal saved filters. Run monitoring Views omit pagination and disclosure state; legacy Finding Views are not applied on the new page |
| `sync_state` | key PK, value, updated_at | Scheduler watermarks (`reconcile:last_run`, …) and the audit chain head |
