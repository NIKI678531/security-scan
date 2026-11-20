# Runbook: GitHub sync failure (webhook or reconciliation)

**Triggers:** alerts `reconciliation-failing`, `webhook-signature-failures`, `job-backlog`; Overview shows a
run anomaly and Findings Scan Runs shows stale / failed workflows; notification `github_sync_failing`.
**Impact:** new scan runs are not ingested; dashboards age. No data is lost while GitHub still retains the
runs/artifacts (check artifact retention in `../input-contract.md`).
**Owner:** Platform/IT. Inform Security/IT if the outage exceeds 4 h.

## Diagnose

1. Worker alive? `az containerapp revision list -g rg-sscc-<env> -n ca-sscc-<env>-worker -o table`; check
   the `worker-restarts` alert.
2. Recent worker events:
   ```kusto
   ContainerAppConsoleLogs_CL
   | where ContainerAppName_s == "ca-sscc-<env>-worker" and TimeGenerated > ago(2h)
   | extend e = parse_json(Log_s)
   | where tostring(e.event) startswith "reconcile" or tostring(e.event) == "webhook.processing_failed"
   | project TimeGenerated, event = tostring(e.event), error = tostring(e.error)
   ```
3. Classify the error:

   | Symptom | Likely cause | Fix |
   |---|---|---|
   | `401 Bad credentials` / JWT errors | GitHub App private key wrong or rotated, clock skew, wrong App ID | A |
   | `404` on repository/workflow | App not installed on the repo, repo renamed/moved, workflow ID changed | B |
   | `403` with rate-limit headers | quota exhausted | [github-rate-limit.md](github-rate-limit.md) |
   | Webhook 401s in the web access log | webhook secret differs between GitHub App and Key Vault | C |
   | Network / DNS / TLS errors | egress blocked, proxy or firewall change | D |
   | Jobs `dead` with parser errors | not a sync problem | [data-quality-failed.md](data-quality-failed.md) |

4. Queue state (read-only SQL): `SELECT kind, status, COUNT(*) FROM jobs GROUP BY kind, status;`

## Fix

* **A — credentials:** generate a new GitHub App private key,
  `az keyvault secret set --vault-name <kv> -n github-private-key --file key.pem`, restart the worker revision
  (`az containerapp revision restart`). Delete the old key in GitHub once the worker is healthy.
* **B — installation / workflow:** reinstall the App on the repository (read-only permissions only). If the
  workflow file was replaced, update the workflow's `github_workflow_id` in the Application Registry (audited).
* **C — webhook secret:** set the same value in the GitHub App settings and Key Vault `github-webhook-secret`,
  restart the API revision, then redeliver failed deliveries from the GitHub App *Advanced* page.
* **D — network:** verify outbound HTTPS to `api.github.com` and to the artifact download redirect hosts
  from inside the Container Apps environment.

## Recover missed runs

```bash
python -m sscc.worker reconcile            # recent window (SSCC_RECONCILE_LOOKBACK_HOURS)
python -m sscc.worker consistency-check    # full comparison, reports differences
```

Both are idempotent. For an outage longer than the lookback window, temporarily raise
`SSCC_RECONCILE_LOOKBACK_HOURS` on the worker, run `reconcile`, then restore the setting.

## Verify

* `reconcile.completed` events every 15 minutes; `jobs.backlog.pending` trending to 0; no `dead` jobs.
* Each required workflow's latest GitHub run is visible in Findings → Scan Runs with DQ `Passed`.
* The Overview anomaly clears; Applications scan summaries show the recovered status for authorised Owners.
