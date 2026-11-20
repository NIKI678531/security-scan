# SSCC documentation

Security Scan Control Center (SSCC) — internal remediation workbench for Dashboard Admin, IT Head, Security Admin and
Application Owners (ADR-0022 / ADR-0023; Application Owners replace per-Finding Assignees, ADR-0014). Precedence of sources of truth (see [`../requirements.md`](../requirements.md)): `PRD.md` first,
then [`plan/implementation-plan.md`](plan/implementation-plan.md) for anything the PRD does not cover. Any change
to scope, permissions, closure criteria, retention, GitHub access, deployment mode or the design system needs a
new ADR (plan §26).

| Area | Document |
|---|---|
| Product requirements (pages, data pipeline, local database) | [`PRD.md`](PRD.md) |
| Original implementation plan (v1.0, Azure target) | [`plan/implementation-plan.md`](plan/implementation-plan.md) |
| Architecture decisions | [`adr/`](adr/) — 0001–0014 existing platform/product decisions · 0015–0019 historical page/lifecycle proposals · 0020 two-state lifecycle · 0021 source-independent fingerprint and Scan Series state · 0022 v2 page boundaries and access · 0023 Applications remediation actions |
| Current state vs. target architecture | [`architecture.md`](architecture.md) |
| Implementation specs (one per requirement) | [`specs/`](specs/) |
| Design system | [`design/design-system.md`](design/design-system.md) |
| Threat model | [`threat-model.md`](threat-model.md) |
| GitHub input contract (Phase 0) | [`input-contract.md`](input-contract.md) |
| Fingerprint exact generation and review rules (approved v1 replacement) | [`fingerprint-generation-rules.md`](fingerprint-generation-rules.md) |
| Historical CI / CD scan classification and provenance proposal（Fingerprint / 状态已由 ADR 0021 取代） | [`scan-classification-and-fingerprint.md`](scan-classification-and-fingerprint.md) |
| Data model | [`field-dictionary.md`](field-dictionary.md) |
| Permissions | [`rbac-matrix.md`](rbac-matrix.md) |
| SLA | [`sla-policy.md`](sla-policy.md) |
| Operations | [`operations-model.md`](operations-model.md) · [`runbooks/`](runbooks/) · [`release-and-rollback.md`](release-and-rollback.md) |
| Onboarding a new Application | [`onboarding-template.md`](onboarding-template.md) |
| UAT | [`uat/uat-script.md`](uat/uat-script.md) |
| Infrastructure | [`../infra/README.md`](../infra/README.md) |

## Runbook index (plan §21)

| Situation | Runbook |
|---|---|
| GitHub sync failing (webhook / reconciliation) | [runbooks/github-sync-failure.md](runbooks/github-sync-failure.md) |
| Missing Artifact | [runbooks/missing-artifact.md](runbooks/missing-artifact.md) |
| Unsupported Schema | [runbooks/unsupported-schema.md](runbooks/unsupported-schema.md) |
| Data Quality Failed / Partial Import | [runbooks/data-quality-failed.md](runbooks/data-quality-failed.md) |
| GitHub rate limit | [runbooks/github-rate-limit.md](runbooks/github-rate-limit.md) |
| Database or Storage outage | [runbooks/database-storage-outage.md](runbooks/database-storage-outage.md) |
| Parser release and rollback | [runbooks/parser-release-rollback.md](runbooks/parser-release-rollback.md) |
| Finding merge / split | [runbooks/finding-merge-split.md](runbooks/finding-merge-split.md) |
| Access request and leaver revocation | [runbooks/access-request-leaver.md](runbooks/access-request-leaver.md) |
| Data leak or abnormal export | [runbooks/data-leak-abnormal-export.md](runbooks/data-leak-abnormal-export.md) |
| Backup restore drill | [runbooks/backup-restore-drill.md](runbooks/backup-restore-drill.md) |

## Worker CLI quick reference

All one-shot commands run inside the API/worker image (`az containerapp exec -n ca-sscc-<env>-worker -g rg-sscc-<env> --command "..."`, or locally `cd backend && uv run python -m sscc.worker ...`).

| Command | Purpose |
|---|---|
| `python -m sscc.worker run` | Long-running worker: job queue, 15-min reconciliation, 02:00 HKT consistency check, hourly SLA sweep and notifications |
| `python -m sscc.worker reconcile` | Pull recent runs for every registered workflow now (idempotent) |
| `python -m sscc.worker consistency-check` | Full GitHub ↔ SSCC comparison (daily job, on demand) |
| `python -m sscc.worker replay --scan-run-id N --reason "..."` | Idempotent re-parse of the run's stored Blob artifacts with the current parsers (audited; older parser versions are superseded, never duplicated) |
| `python -m sscc.worker import-local --repository-id N --workflow-id N --run-json FILE --artifact-dir DIR` | Offline import of golden samples / dry runs |
| `python -m sscc.worker verify-audit-chain` | Recompute the audit hash chain and report the first break |
| `python -m sscc.worker backup` | SQLite `VACUUM INTO` to `SSCC_BACKUP_DIR` (keeps `SSCC_BACKUP_KEEP`); also scheduled daily by `run`; no System page entry |
| `python -m sscc.worker sla-sweep` | Recompute due/overdue flags and queue SLA notifications |
| `python -m sscc.worker dispatch-notifications` | Deliver pending Teams/e-mail notifications now (daily digest after 09:00 HKT) |
| `sscc-seed --registry registry/<application>.json` | Load or update an Application Registry document (idempotent, audited) |
| `sscc-seed --demo` | Dev/test only: synthetic 9-week `datafabric2` history through the real pipeline |
