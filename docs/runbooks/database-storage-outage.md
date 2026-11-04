# Runbook: Database or Storage outage

**Triggers:** alerts `api-readiness-failing`, `sql-connection-failures`, `storage-availability`,
`keyvault-availability`, `api-5xx`, container restarts; users see errors.
**Impact:** UI/API unavailable (SQL) or ingestion paused (Blob/Queue). Webhooks received during an SQL outage
fail with 5xx; GitHub redelivery and reconciliation recover them — no permanent loss.
**Owner:** Platform/IT. Targets: RTO 8 h, RPO 24 h (plan §16).

## Diagnose

1. Azure Service Health / Resource Health for SQL, Storage, Key Vault and Container Apps in East Asia.
2. `curl https://<web host>/health/ready` → which dependency fails.
3. Private endpoint / DNS: from a VNet host, `nslookup <server>.database.windows.net` must return a private IP.
4. Identity: `Login failed for user '<token-identified principal>'` → contained user missing (re-run the
   post-deploy SQL in `infra/README.md`) or a role assignment was removed.
5. Recent changes: deployments, firewall/policy changes, Key Vault secret rotation.

## Resolve

| Case | Action |
|---|---|
| Regional / platform incident | Escalate via Azure support; communicate status to Security/IT and Application owners |
| DNS / private endpoint broken | Restore the zone link / private endpoint by redeploying `infra/main.bicep` |
| Missing SQL user or role | Re-run the post-deploy SQL from `infra/README.md` |
| Data corruption / bad migration | Point-in-time restore to a **new** database ([backup-restore-drill.md](backup-restore-drill.md)), validate, repoint `SSCC_DATABASE_URL` by redeploying |
| Blob deleted or overwritten | Restore from soft delete or a previous version (`az storage blob undelete`, version promotion) |
| Key Vault secret deleted | `az keyvault secret recover` (soft delete, purge protection on) |

Keep the worker running if only the UI is affected. Stop it (`az containerapp update --min-replicas 0
--max-replicas 0`) if writes could interfere with a restore.

## After recovery

* `python -m sscc.worker reconcile`, then `python -m sscc.worker consistency-check` to backfill missed runs.
* `python -m sscc.worker verify-audit-chain` after any restore.
* Incident report: timeline, data-loss window (if any), corrective actions.
