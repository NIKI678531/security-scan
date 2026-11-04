# Runbook: Backup restore drill

**Cadence:** quarterly in UAT, at least yearly in production (into an isolated database), and before go-live
(plan §20: "backup restore drill succeeded"). **Owner:** Platform/IT; Security/IT witnesses the verification.
**Targets:** RPO 24 h, RTO 8 h (plan §16).

## Prepare

* Pick a restore point (e.g. now − 2 h) and record the expected state: counts from production/UAT SQL
  ```sql
  SELECT (SELECT COUNT(*) FROM findings) findings, (SELECT COUNT(*) FROM observations) observations,
         (SELECT COUNT(*) FROM audit_events) audit_events, (SELECT MAX(id) FROM audit_events) max_audit_id,
         (SELECT MAX(gh_completed_at) FROM scan_runs) last_run;
  ```
* Start timer (RTO measurement).

## Restore database (PITR → new database)

```bash
az sql db restore -g rg-sscc-<env> -s sql-sscc-<env>-<suffix> -n sqldb-sscc \
  --dest-name sqldb-sscc-restore-$(date +%Y%m%d) --time "<UTC restore point, e.g. 2026-11-03T02:00:00Z>"
```

Never restore over the live database. For a real recovery, after validation repoint the apps by setting the
database name in `infra/modules/sql.bicep` / parameters (or update `SSCC_DATABASE_URL`) and redeploy; then
recreate the contained users if the restore target is a new server.

## Restore blobs (sample)

* Pick 3 random artifacts from the restored DB (`SELECT TOP 3 blob_uri, sha256 FROM artifacts ORDER BY NEWID()`).
* Download each and verify `sha256sum` equals the stored hash.
* Soft-delete test: delete a test blob in a scratch container, `az storage blob undelete`, verify content.

## Verify

- [ ] Restored counts match expectations for the restore point (allow for activity after it)
- [ ] `python -m sscc.worker verify-audit-chain` against the restored DB → OK
      (run a one-off worker container with `SSCC_DATABASE_URL` pointing at the restore)
- [ ] Sample Finding detail (observations, history, evidence links) consistent
- [ ] Artifact hashes verified (3/3)
- [ ] Elapsed time ≤ 8 h; data-loss window ≤ 24 h

## Clean up and record

Delete the restored database after the drill (`az sql db delete ... --yes`) unless retained for forensics.
Record: date, environment, restore point, duration, verification results, issues, participants — attach to
the operations log and the UAT sign-off (plan §20).
