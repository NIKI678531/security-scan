# Release and rollback

Applies to every SSCC release (code, parser, schema, infrastructure). Production releases need a change
record and approval by the Security/IT Product Owner and Platform/IT Owner (GitHub `prod` environment
reviewers). Scope, permission, closure-criteria, retention or GitHub-write-access changes additionally need
an ADR (plan §26).

## 1. Release checklist

- [ ] CI green on `main`: backend lint/types/tests, frontend typecheck/lint/tests/build, Semgrep, Trivy,
      pip-audit, npm audit, Gitleaks, image scan — **no unaccepted Critical/High** (plan §20)
- [ ] Release notes: features, parser versions changed, migrations, config/secret changes, risks
- [ ] Migrations are **expand-only** for this release (additive columns/tables/indexes; no drops/renames of
      columns the previous version reads). Contract (drop) steps ship one release later.
- [ ] Parser changes: golden samples re-imported in dev/UAT with identical or explained counts
      (`runbooks/parser-release-rollback.md`)
- [ ] Fingerprint algorithm unchanged, or ADR 0004 version-bump procedure followed
- [ ] `az deployment group what-if` output reviewed and attached
- [ ] UAT sign-off for user-visible changes
- [ ] Rollback plan below confirmed for this release (image tag of the current production revision noted)

## 2. Deployment sequence (`.github/workflows/deploy.yml`)

1. Build images tagged with the git SHA; push to the environment's ACR.
2. Run `caj-sscc-<env>-migrate` with the **new** image (expand migrations; old app keeps working).
3. `az deployment group create` with `SSCC_IMAGE_TAG=<sha>` → new revisions of web, api, worker
   (single-revision mode; Container Apps waits for readiness before switching traffic).
4. Re-run the migration job (idempotent; creates schema on first deployment).
5. Smoke test: `/healthz`, `/health/ready`, sign-in, Overview loads, one Finding detail opens, latest Scan Run
   for each `datafabric2` workflow visible.
6. Watch alerts and `ingest.completed` events for 30 minutes; verify the next reconciliation cycle.

## 3. Rollback

| Situation | Action |
|---|---|
| App defect, schema unchanged or expand-only | Redeploy previous image tag: re-run the deploy workflow with `image_tag=<previous sha>` (or `az containerapp update -n ca-sscc-<env>-{api,worker,web} --image <acr>/sscc-*:<previous>`). Expand-only migrations stay in place. |
| Parser defect producing wrong observations | Roll back image as above, then follow `runbooks/parser-release-rollback.md` (supersede bad parser-version observations via replay; never delete). |
| Migration failed mid-way | Job fails → deploy stops before rollout. Fix forward with a corrective migration; if data damaged, PITR restore to a new DB (`runbooks/backup-restore-drill.md`) and repoint. |
| Infrastructure change broke connectivity | Redeploy the previous commit's Bicep (`git checkout <prev> -- infra && az deployment group create ...`). |
| Security incident in the release | Scale web to 0 replicas (`az containerapp update --min-replicas 0 --max-replicas 0`) to cut access while investigating; worker may keep ingesting. |

Every rollback is recorded in the change record and reviewed in the post-release retrospective.

## 4. Go-live (plan Phase 9)

1. Production infrastructure deployed, secrets set, SQL users created, alerts tested (fire one test alert).
2. Production backfill: register `datafabric2`, `tracking_mode = dry_run`; run `python -m sscc.worker reconcile`
   with the agreed backfill start date; verify counts against GitHub for the backfill window.
3. Owner confirms Finding mapping and de-duplication → switch `tracking_mode = official`, record onboarding date.
4. Hypercare: daily reconciliation check for 2 weeks; then hand over to operations (`operations-model.md`).
