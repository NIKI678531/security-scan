# SSCC field dictionary

Source of truth: `backend/sscc/models.py` (SQLAlchemy). Regenerate the column list with
`cd backend && uv run python -c "from sscc.db import Base; import sscc.models; [print(t.name, [c.name for c in t.columns]) for t in Base.metadata.sorted_tables]"`
and keep this file in the same PR as any model change.

Planned changes from [ADR 0031](adr/0031-three-roles-configurable-permissions-and-scope.md) /
[Spec 0015](specs/0015-three-roles-configurable-permissions.md) (roles, permissions, data scope),
[ADR 0032](adr/0032-manual-scan-upload-and-pdf-parsing.md) / [Spec 0016](specs/0016-manual-scan-upload.md) (manual upload) and
[ADR 0034](adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md) (2026-11-25: Priority per Application, removed
Applications, Owners from the Admin console, no reporting line, simpler manual upload) are marked *(planned)*: they are not in `models.py` yet,
and the final column names are fixed by those specs.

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
| importance | varchar(20) | `critical` · `high` · `medium` · `low` (the UI offers 关键 / 高 / 中); maintained with `maintain_application` (ADR 0031) in Application Detail 配置应用 and Admin console › 应用 「负责人与重要程度」 (ADR 0035 D3, audited `application.importance_changed`). Orders the Overview Application list by default (critical → high → medium → low, then risk score); never changes SLA, due dates, Priority, KPIs or reminders |
| status | varchar(20) | `onboarding` · `active` · `retired` (retired = history kept, ingestion stopped) |
| onboarding_status / onboarded_at | varchar(20) / datetime | Scan onboarding status `not_onboarded` · `onboarded` (ADR 0025). Only Dashboard Admin sets it, atomically with `status=active`, `tracking_mode=official` and `onboarded_at`; run failures never change it. Not-onboarded Applications show `—`, never 0. Exception *(planned, ADR 0032 D10)*: a manual-only Application is set to `onboarded` by the system on its first confirmed manual upload (audited) |
| onboarding_source | varchar(10) | *(planned, ADR 0032)* `github` · `manual` — shown as 已接入 / 已接入（手动）; manual-only Applications have no Repository / Workflow and never become 长时间未运行 |
| tracking_mode | varchar(20) | `dry_run` (excluded from official numbers) · `official` |
| notify_emails | json[] | Extra e-mail recipients for Application-level notifications |
| teams_webhook_secret_name | varchar(127) | Key Vault secret *name* holding the Application's Teams webhook URL (never the URL) |
| sla_days | json nullable | Application SLA settings `{critical, high, medium, low}` in HK working days (1–365); null = company default 1 / 5 / 15 / 30 (ADR 0024 D13) |
| sla_clock_start | date nullable | Overdue clock start: due dates count from the later of first seen and this date; null = first seen |
| sla_reason / sla_changed_by / sla_changed_at | | Reason, actor and time of the last SLA change (also in `application.sla_policy_changed`) |
| priority_policy | json nullable | *(planned, ADR 0034 D3)* Priority setting `{critical, high, medium, low}` → `P0`–`P3`; null = default P0 / P1 / P2 / P3; Info has none. Changed with `set_priority` through `PUT /api/applications/priority-policy` (no reason; audited `application.priority_policy_changed` per Application). Drives the Finding Priority label and card sort only — never due dates, SLA, KPIs, statistics or reminders |
| removed_at / removed_by | datetime / varchar | *(planned, ADR 0034 D8)* 删除应用 (`maintain_application`, `POST /api/applications/{id}/remove`, audited `application.removed`). Not a deletion: the Application leaves every list, filter, statistic, reminder and collection while its Findings, Runs, uploads and audit are kept; cleared by restore (`manage_access`, `application.restored`). Null = not removed |
| retired_at | datetime | Retirement |
| created_at / updated_at / row_version | | Bookkeeping, concurrency. Changing Owners, SLA or Priority settings, removing or restoring also bumps `row_version` |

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

Rules: 1–2 rows per Application, no duplicates; written only through the ownership service — per Application with `PUT /api/applications/{id}/owners`
(`maintain_owners`: Dashboard Admin and Admin; never the Application Owner role, ADR 0035 D2), per person with `PUT /api/gateway/users/{oid}/access`
`owned_application_ids` in 管理后台 › 人员 *(planned, ADR 0034 D6)*, registry import, migration CLI, demo seed. Both paths edit the same rows;
a save that would give an Application a third Owner or none is rejected (422 `owners_full` / `owners_empty`). Updates replace the whole set; the full
before/after oid lists are recorded in `audit_events` (`application.owners_changed`, one per Application), which is the history of record. Owners grant the
Application Owner role (`application_owner`, data scope `owned`) for that Application on the next request.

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
| pipeline | varchar(10) | `ci` · `uat` · `cd` — the Pipeline column in Scan Runs, and part of the Scan Series key |
| expected_cadence_hours | int | A Pipeline's latest Run older than twice this is 长时间未运行 (stale); null = event-driven, never stale. Older Runs in a history list are never stale |
| required | bool | Counts toward Scan Runs summaries in Findings; never adds a Pipeline status table to Overview (Applications page removed, ADR 0030) |
| environment_id | FK environments | Default environment for runs (DAST binding) |
| expected_artifacts | json[] | Artifact contract (ADR 0008): globs (always required), `{pattern, required_when_jobs}` (required when a matching job ran) or `{pattern, role: "copy", source}` (archived, not parsed) |
| active | bool | |

## Ingestion

### `scan_runs` — one GitHub workflow run, or one manual upload *(planned, ADR 0032)*. Unique `(repository_id, github_run_id)` for GitHub runs

| Column | Type | Meaning |
|---|---|---|
| id | bigint PK | |
| source | varchar(20) | *(planned)* `github` (default) · `manual_upload`. Manual runs have no GitHub identifiers, no Jobs and no Artifact download; the Scan Runs list shows 来源「手动上传」 and the Application |
| application_id | FK applications | *(planned)* Required for `manual_upload` (a manual-only Application has no Repository) |
| manual_number | varchar(8) unique | *(planned)* `M-` + 6 digits, the display key of a manual run; upload metadata is in `manual_uploads` (`scan_run_id`) |
| repository_id / workflow_id | FK | Nullable for `manual_upload` runs |
| github_run_id / run_number / run_attempt | | GitHub identifiers (latest attempt kept); null for `manual_upload`. The `(repository_id, github_run_id)` uniqueness applies only to `source=github` *(planned)* |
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

### `manual_uploads` — metadata of one manual upload *(planned, ADR 0032 / 0034 / Spec 0016)*

| Column | Type | Meaning |
|---|---|---|
| id | bigint PK | Upload; the run it creates is displayed by `scan_runs.manual_number` |
| scan_run_id | FK scan_runs | The `manual_upload` Scan Run, linked on confirm |
| application_id | FK applications | Chosen first; must be inside the uploader's `upload_scan_results` data scope |
| method | varchar(20) | `file` (SARIF 2.1.0 / supported JSON) · `report` (PDF or Word `.docx`, ADR 0034 D11; legacy `.doc` not accepted) · `manual_entry` |
| test_type | varchar(20) | `pentest` · `sast` · `dast` · `sca` · `secret` · `other` (渗透测试 / SAST / DAST / SCA / Secret / 其他) |
| tool_vendor | varchar nullable | Optional tool or vendor (工具或厂商); display only, not part of the Series key (ADR 0034 D9) |
| test_completed_on | date | 测试完成日期 — fact field; orders snapshots inside the manual Series, never the SLA clock |
| version_ref / notes | | Optional version or commit; notes |
| status | varchar(20) | `draft` · `confirmed` · `discarded` · `voided`. Only `confirmed` uploads create Observations and snapshots |
| uploaded_by / uploaded_at | | Uploader (audited `scan.manual_uploaded`) |
| confirmed_by / confirmed_at | | Who confirmed and when; `confirmed_at` is the first-seen / SLA / response-clock time for Findings this upload creates (ADR 0032 D9) |
| voided_by / voided_at / void_reason | | `void_manual_upload` (every role by default; Owners on owned Applications); reason mandatory; the append-only record is `manual_upload_voids` |
| row_version | | Optimistic concurrency for draft edits, confirm, discard and void |

Manual Series key: `manual|{application}|{test_type}` (ADR 0034 D9). Every confirmed upload is a complete snapshot of its Series: Findings of the
Series it does not report get a valid absent snapshot (listed before confirmation); there is no test scope and no retest type. Snapshot order inside the
Series is `test_completed_on` + upload id. The Asset Scope of each row comes from its own location (ADR 0034 D10; see `findings.asset_scope_key`).

### `manual_upload_files` — original files of a manual upload *(planned)*

| Column | Meaning |
|---|---|
| upload_id | `manual_uploads.id` |
| purpose | `source` (parsed: SARIF / JSON / PDF / Word `.docx`) · `evidence` (attachment of a manual entry, never parsed) |
| filename / content_type / size | Original name and type; ≤ 50 MB per file |
| sha256 / blob_uri | Content-addressed, write-once storage; downloaded only as an attachment, never rendered inline |

### `manual_draft_items` — 待确认草稿 rows *(planned)*

| Column | Meaning |
|---|---|
| upload_id / seq | Upload and row order |
| extracted_by | `parser:<name>@<ver>` (file or known PDF / Word template) · `ai:<service>` (PDF / Word, only after PRD §14.2 D8 is decided) · `user` (typed in) |
| evidence_page | Page number in the source PDF / Word report (also used for the remediation package page reference) |
| title / severity / cve / cwe / vendor_issue_id / endpoint / method / parameter / file_path / symbol / line / description / recommendation | Editable values; `line` is evidence only, never Fingerprint material |
| edited / included / row_version | Whether the uploader changed the extracted values; whether the row is confirmed into the import; concurrency |

Draft rows never reach statistics, boards or reminders. On confirm, included rows become Observations of the upload's `manual_upload` Scan Run
(Observation records `manual_upload_id` and `evidence_page`).

### `manual_upload_voids` — append-only *(planned)*

| Column | Meaning |
|---|---|
| upload_id / reason / voided_by / voided_at | Void of a confirmed upload; reason mandatory |
| affected findings | Number of Findings affected. Exclusion is applied through `observation_corrections` and a projection correction; nothing is deleted (ADR 0032 D11) |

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
| observed_at | datetime | Run completion time; for `manual_upload` runs the confirmation time *(planned)* |
| manual_upload_id / evidence_page | | *(planned, Spec 0016)* Source upload and report page (PDF / Word) for Observations of `manual_upload` runs |
| is_preliminary | bool | From a PR/feature branch (excluded from official metrics) |
| environment_id | FK | DAST environment |

### `observation_corrections` — append-only

| Column | Meaning |
|---|---|
| observation_id | Corrected Observation |
| kind | `superseded` (newer parser version) · `relinked` (merge/split) · `invalidated` (data error; also written for every Observation of a voided manual upload, *planned* ADR 0032 D11) |
| from_finding_id / to_finding_id | Link before/after a re-link |
| reason / actor / created_at | Mandatory justification and who did it |

## Findings and workflow

### `findings` — one managed vulnerability location. Unique `(asset_scope_key, fingerprint)`

State is a projection of Scan Series presence (ADR 0020 / 0021, spec 0008 / 0009); no user can write it.

| Column | Type | Meaning |
|---|---|---|
| id | bigint PK | Displayed as key `F-000123` |
| application_id / repository_id / environment_id | FK | Scope |
| asset_scope_key | varchar | `repo:<github_repo_id>`, or `app:<id>` + `env:<env_id>` for DAST; unique together with `fingerprint`. *(planned, ADR 0034 D10)* Manual uploads by each row's location: repo-relative file path → `repo:` of the Application's registered repository (`app:<id>` when it cannot be determined uniquely, never merged with GitHub Findings); URL → `app:` + `env:` of the registered environment matched by host, else `app:<id>` + normalised host; no location → `app:<id>` (exact encoding fixed in Spec 0016) |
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
| business_priority | varchar(10) | Priority `P0`–`P3` (Info none). Today set per Finding with `set_priority`; *(planned, ADR 0034 D3)* derived from `applications.priority_policy` and `severity`, read-only — `PATCH /api/findings/{id}` rejects it (422). Card label and sort only; never changes state, due date, SLA, KPIs, statistics or reminders |
| expected_completion / work_note / processing | date / text / bool | *(to be dropped, ADR 0035 D1)* Former Owner work fields. Migration `20261125_0002_drop_finding_work_fields` drops them (downgrade restores empty columns) and reports, per Application, how many Findings had any value; no API reads or writes them |
| created_at / updated_at / row_version | | Bookkeeping, concurrency (bumped by projection; `PATCH /api/findings/{id}` is removed by ADR 0035) |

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
| series_key | Stable unique key over the registered scope; manual Series *(planned, ADR 0034 D9)* use `manual\|{application}\|{test_type}` (tool or vendor not included) and have no expected cadence (never Stale) |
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
| from_priority / to_priority / reason / actor / created_at | Per-Finding Priority change (current code). *(planned, ADR 0034 D3)* Retired: no new rows once Priority is derived per Application; existing rows stay as history, the migration discards the per-Finding edits (Findings take the derived value) and lists the affected Findings in its report. Priority history is then `application.priority_policy_changed` |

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
| event_type | v2: new Critical/High, SLA due soon/overdue, reopened, workflow anomaly, missing artifact, DQ failed; *(planned, ADR 0034 D5)* overdue escalation: Owners on the overdue day, then — still To do after `SSCC_ESCALATION_STEP_BUSINESS_DAYS` (default 3) HK business days — the Admins whose data scope covers the Application, each level once. Older event values remain readable for migration compatibility only |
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
| role | `dashboard_admin` · `admin` *(planned, ADR 0031)*. `application_owner` is never granted: it is derived from `application_owners`. Retired: `it_head` · `security_admin` (migrated to `admin`, keeping their scope) |
| scope_rule | *(planned)* Data scope of this assignment: `all` · `selected` (ADR 0034 D5; no `owned` / `owned_and_reports` for Admins). `dashboard_admin` is always `all`; `admin` defaults to `all` and is set per person in 管理后台 › 人员. The derived Application Owner role is always `owned` and has no row here |
| application_ids | *(planned)* json[]; `selected` only. A fixed list: Applications added later are not included (unlike `all`), except those this Admin adds (ADR 0034 D8) |
| granted_by / created_at / revoked_at / revoked_by | Revocation instead of deletion |
| row_version | *(planned)* Optimistic concurrency; saves take effect at once, no reason field (ADR 0031 D9), audited `access.changed` with before / after |

### `role_permission_sets` — permission set of each adjustable role *(planned, ADR 0031 D2)*

| Column | Meaning |
|---|---|
| role | PK: `admin` · `application_owner`. `dashboard_admin` is not stored — it always has every permission |
| permissions | json[] from `view_overview` · `view_findings` · `view_scan_runs` · `view_reports` · `download_remediation_package` · `set_priority` · `set_application_sla` · `upload_scan_results` · `void_manual_upload` · `replay` · `decide_security_gate` · `maintain_application` · `maintain_owners`; never `manage_access` (Dashboard Admin only); the `application_owner` row never holds `maintain_application` / `maintain_owners` (ADR 0035 D2). `view_audit` and `update_work_fields` are removed (ADR 0035) and deleted by migration |
| updated_by / updated_at / row_version | Edited in 管理后台 › 角色与权限; takes effect for every holder on the next request; audited `access.role_permissions_changed` (before / after), no reason |

Seeded with the ADR 0034 D2 defaults less ADR 0035: `admin` has every permission except `replay`, `decide_security_gate` and `manage_access`;
`application_owner` has the four views, `download_remediation_package`, `upload_scan_results` and `void_manual_upload`. Pages are derived, not stored: 总览 ← `view_overview`; 安全问题 ← `view_findings` or `view_scan_runs`;
报告 ← `view_reports`. A role default change does not touch permissions a person has individually adjusted (`person_permission_overrides`).

### `person_permission_overrides` — per-person adjustments *(planned, ADR 0033)*

| Column | Meaning |
|---|---|
| person_oid | FK `people.entra_oid` |
| role | `admin` · `application_owner` (never `dashboard_admin`) — the adjustment belongs to this person × role and applies only inside that role assignment's data scope |
| permission | One of the `role_permission_sets` values; never `manage_access`, and never `maintain_application` / `maintain_owners` when `role` is `application_owner` (→ 422 `permission_locked`, ADR 0035 D2; existing rows deleted by migration) |
| granted | bool: `true` opens a permission the role default lacks, `false` withdraws one the role default has. Unique (person_oid, role, permission); a row equal to the role default is deleted (「恢复角色默认」) |
| updated_by / updated_at / row_version | Edited in 管理后台 › 人员 › 功能; saved at once without a reason; audited `access.person_permissions_changed` (before / after, category `access`). Rows for `application_owner` are kept when the person stops owning any Application and apply again when they become an Owner |

Effective permission on Application A = for some role assignment covering A: (role default ∪ granted overrides) − withdrawn overrides.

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

### `user_access` — page bundle and Application Scope per person (Auth Gateway) — *retired by ADR 0031 (planned)*

| Column | Meaning |
|---|---|
| person_oid | PK, `people.entra_oid` |
| pages | json nullable: subset of `overview` · `findings` · `applications` · `reports`; null = everything the roles allow. Effective pages = role pages ∩ this. **Retired**: pages now derive from `role_permission_sets`; the migration report lists people whose pages had been narrowed |
| scope_all / application_ids | Application Scope for Dashboard Admin / IT Head / Security Admin; Owners are always limited to owned Applications. **Retired**: migrated to `user_roles.scope_rule` (`all` / `selected`) of the person's `admin` assignment |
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
| actor_oid / actor_name / actor_role | Identity, display name and the active role at the time; `system` / reminder service for automation; failed sign-ins use `account:<hash16>`. *(planned, ADR 0031 D6)* With no active-role switching, `actor_role` records the roles held at the time |
| action | e.g. `auth.signed_in`, `auth.sign_in_failed`, `auth.locked`, `me.role_switched`, `access.changed`, `finding.state_changed`, `finding.priority_changed`, `finding.work_updated` (history only after ADR 0035), `application.sla_policy_changed`, `application.owners_changed`, `application.onboarding_completed`, `access.identity_linked`, `package.generated`, `package.downloaded`, `export.findings`, `export.report`, `notification.sent`, `scan_run.replay_requested`, `security_gate.decided`; *(planned)* ADR 0031 adds `access.role_permissions_changed`, ADR 0033 adds `access.person_permissions_changed`, ADR 0032 adds `scan.manual_uploaded`, `scan.manual_draft_edited`, `scan.manual_confirmed`, `scan.manual_discarded`, `scan.manual_voided`, `application.created`, `application.onboarded_manual`, ADR 0034 adds `application.priority_policy_changed`, `application.removed`, `application.restored`, ADR 0035 adds `application.importance_changed`; `me.role_switched` and `finding.priority_changed` stay readable history only; Spec 0013 adds `access.password_set`, `access.user_updated`, `access.user_disabled`, `access.user_enabled`, `access.passwords_purged`, `auth.password_changed` (never with a password or hash) |
| category | Audit event type (kept for server-side retrieval; no page shows it since ADR 0035 D4): `access` · `work` · `package` · `export` · `notify` · `replay`; *(planned)* a seventh type 扫描上传 (Uploads) for `scan.manual_*`, `application.created`, `application.onboarded_manual`, `application.removed` and `application.restored` (ADR 0032 / 0034; code value fixed in Spec 0016); `application.priority_policy_changed` is `work` like `application.sla_policy_changed`; `application.importance_changed` is `access` like `application.owners_changed`; `access.role_permissions_changed` / `access.person_permissions_changed` are `access`. Ingestion and projection events are `system` and stay out of the audit view (`domain.audit_category`) |
| target_type / target_id / application_id | Subject and scope. No UI reads audit events since ADR 0035 D4 (`view_audit` and `GET /api/audit-events` removed); `application_id` is still required on Application-related writes for server-side retrieval |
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
