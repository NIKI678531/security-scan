# Operating model

Plan §16 (retention, backup, recovery), §17 (observability), §21 (responsibilities).

## 1. Responsibilities

Roles follow [ADR 0034](adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md) (2026-11-25): Admins decide, Owners execute.

| Party | Responsibilities | Primary tools |
|---|---|---|
| Dashboard Admin (平台管理员) | Accounts, roles, role and personal permissions, Admin data scopes; restoring removed Applications; Repository / Workflow configuration and onboarding; Replay Run, security-gate approval and permission audit | 管理后台, SSCC UI |
| Admin (管理员, within their data scope) | Decide what is fixed first and by when: Application Priority and SLA settings (Findings → 批量调整 Priority / 批量调整 SLA); add and remove Applications, change Owners and importance (管理后台 › 应用 「负责人与重要程度」); void wrongly uploaded scan results; follow up overdue escalations; portfolio reports | Overview, Findings, Reports, 管理后台 › 应用 |
| Platform/IT | Azure runtime, GitHub App and webhook, monitoring and alerts, backup/restore drills, incident handling, releases | Azure Portal, `az`, worker CLI, runbooks |
| Application Owner (1–2 per Application) | Remediate Findings for owned Applications (progress shows through later scans; no work fields, ADR 0035); download one remediation package per Application; upload and void scan results; coordinate engineers outside SSCC; no Admin console | Findings, GitHub |

Recurring duties:

| Cadence | Task | Owner |
|---|---|---|
| Daily | Review Overview run anomalies, then use Findings Scan Runs for CI / CD / UAT status, processing stage, DQ and history; check Worker logs for dead-lettered jobs and act per runbook | Platform/IT |
| Daily (UAT) | GitHub ↔ SSCC reconciliation sheet (`uat/uat-script.md`) | Security/IT + Owner |
| Weekly | Review Critical / High, Due soon and Overdue Findings; clear pending security-gate decisions | Admin + Dashboard Admin |
| Monthly | Export the period report; review overdue, remediation rate and response time; review roles, Admin data scopes, Owner changes and removed Applications (audit, 管理后台 › 应用) | Admin + Dashboard Admin |
| Quarterly | Backup restore drill (`runbooks/backup-restore-drill.md`); alert test; GitHub App permission review | Platform/IT |
| Every November | Load next year's HK holidays: update `sscc/findings/holidays.py`, release, run `sscc-seed --registry …` (`sla-policy.md` §6; no in-product entry, PRD G14) | Security/IT + Platform/IT |
| Yearly | Threat model review; retention/destruction job approval | Security/IT + Platform/IT |

## 2. Retention, backup and recovery (plan §16)

| Data | Retention | Mechanism |
|---|---|---|
| Findings, status history, approvals, audit events | 7 years | Azure SQL (never hard-deleted); LTR yearly backups `P7Y` |
| Raw artifacts | ≥ 1 year, then Cool tier | `sscc-artifacts` (versioning, soft delete 30 d, immutability-capable); lifecycle → Cool after 365 d; deletion only via approved, audited destruction job |
| Application logs | 90 days (dev 30, prod 180) | Log Analytics retention |
| Exports | 7–30 days | `sscc-exports` lifecycle delete (`exportRetentionDays`) |

| Objective | Target | How |
|---|---|---|
| Availability | 99.5% | Container Apps (prod: zone redundant, ≥ 2 API/web replicas), health probes, alerts |
| RPO | 24 h | Azure SQL PITR (prod 35 days, continuous); blob versioning/soft delete |
| RTO | 8 h | Restore to new DB from PITR + repoint `SSCC_DATABASE_URL`; redeploy from IaC |

Restore drills are recorded with date, restored point, duration, verification queries and audit-chain check
result (runbook `backup-restore-drill.md`).

## 3. Observability (plan §17)

### 3.1 Business metrics

| Metric | Definition | Where |
|---|---|---|
| Run acquisition latency | `scan_runs.created_at − gh_completed_at` | Log query / worker event `ingest.completed` |
| Artifact download latency | time from run registration to all artifacts `stored` | `ingest.completed.download_s` |
| Run → Finding visible | `last_ingested_at − gh_completed_at` (target < 15 min, plan §19.4) | `ingest.completed.end_to_end_s` |
| Parser success / failure rate | `artifact_parses.status` by `parser_name, parser_version` | SQL / `parser.result` |
| Raw vs parsed difference | Σ(raw_count − parsed_count) | `parser.count_mismatch` (must be 0) |
| Duplicate / merge / split ratio | `finding_links` by kind ÷ new Findings | SQL (UAT exit criterion) |
| Notification success rate | `notifications.status` | SQL |
| To do by severity, overdue, due soon, Done, remediation rate and response time | Overview KPIs / trends and Applications Owner work overview | UI / `GET /api/overview`, Applications APIs |
| MTTR | Monthly management report | `GET /api/reports/monthly-management` |

### 3.2 Technical metrics

API latency p50/p95/p99 and error rate (Application Insights requests + Container Apps `Requests` metric);
worker queue depth and retries (`jobs.backlog`); SQL connections, blocking, slow queries (Azure SQL insights);
Blob / GitHub API / Entra dependency errors; container restarts, CPU, memory; webhook signature failures and
403 bursts (nginx JSON access log).

### 3.3 Alerts (deployed by `infra/modules/alerts.bicep`)

| Alert | Signal | Severity | Runbook |
|---|---|---|---|
| Worker / API / web restarts | metric `RestartCount` > 3 / 15 min | 2 | database-storage-outage / github-sync-failure |
| API 5xx | metric `Requests{statusCodeCategory=5xx}` > 10 / 5 min | 2 | database-storage-outage |
| Key Vault / Storage availability < 99% | platform metric | 1 | database-storage-outage |
| SQL connection failures > 20 / 15 min | platform metric | 1 | database-storage-outage |
| API readiness failing | system log `probe failed` | 1 | database-storage-outage |
| Webhook signature failures > 5 / 15 min | nginx log, path `/api/webhooks/github`, 401/403 | 2 | github-sync-failure |
| Reconciliation failing (≥ 2 in 45 min) | worker `reconcile.failed`, `webhook.processing_failed` | 2 | github-sync-failure |
| Job backlog > 200 or any dead job | worker `jobs.backlog` | 2 | github-sync-failure |
| Ingestion data quality | worker `workflow.stale`, `ingest.missing_artifact`, `ingest.unsupported_schema`, `ingest.dq_failed`, `ingest.partial_import` | 3 | missing-artifact / unsupported-schema / data-quality-failed |
| Parser count mismatch | worker `parser.count_mismatch` | 2 | data-quality-failed |
| GitHub rate limit below floor | worker `github.rate_limit.remaining < 200` | 3 | github-rate-limit |
| 403 burst > 50 / 15 min | nginx log `/api/*` 403 | 2 | data-leak-abnormal-export |
| Abnormal export volume > 50 / h | nginx log `/api/reports/*` 200 | 2 | data-leak-abnormal-export |

### Log events relied on by alerts

Container Apps ships stdout to `ContainerAppConsoleLogs_CL` (`Log_s` column). Alerts parse JSON lines, so the
worker and API **must** emit these events as single-line JSON objects with an `event` field (other fields as
listed). Never include tokens, secrets, finding content or code in log lines.

| Event | Emitted by | Fields | When |
|---|---|---|---|
| `jobs.backlog` | worker | `pending`, `running`, `dead`, `oldest_pending_age_s` | every scheduler tick (≤ 5 min) |
| `reconcile.completed` / `reconcile.failed` | worker | `workflows`, `runs_seen`, `runs_enqueued` / `error` | each 15-min reconciliation |
| `consistency.completed` / `consistency.failed` | worker | `runs_compared`, `differences` | daily 02:00 HKT |
| `webhook.processing_failed` | worker | `delivery_id`, `error` | job for a webhook delivery dead-lettered |
| `ingest.completed` | worker | `scan_run_id`, `dq_status`, `raw`, `imported`, `download_s`, `end_to_end_s` | each run ingestion |
| `ingest.missing_artifact` · `ingest.unsupported_schema` · `ingest.partial_import` · `ingest.dq_failed` | worker | `scan_run_id`, `application_id`, `workflow`, `code` | DQ status set |
| `workflow.stale` | worker | `application_id`, `workflow`, `last_import_at` | SLA/freshness sweep |
| `parser.result` / `parser.count_mismatch` | worker | `parser`, `version`, `file`, `raw`, `parsed` | per parsed file |
| `github.rate_limit` | worker | `remaining`, `reset_at` | after GitHub calls when `remaining` < 2 × floor |
| `audit.chain_broken` | worker | `first_bad_id` | `verify-audit-chain` failure (raise Sev-1 manually as well) |
| `export.generated` | api | `kind`, `format`, `rows`, `actor_oid` | each export (in addition to the audit event) |

The web container's nginx writes one JSON access-log line per request (`path`, `status`, `request_id`, …;
query strings excluded), which the webhook/403/export alerts use.
