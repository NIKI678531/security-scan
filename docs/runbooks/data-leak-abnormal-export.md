# Runbook: Data leak or abnormal export

**Triggers:** alerts `abnormal-export-volume`, `access-denied-spike`; `audit.chain_broken`; report of SSCC
data (vulnerability details, exports) found outside approved locations; suspected compromised account.
**Severity:** treat as a **security incident** (Sev-1 if unremediated Critical/High details or secrets are
involved). Follow the corporate incident-response process; this runbook covers the SSCC-specific steps.
**Owner:** Security/IT (incident lead) with Platform/IT.

## Contain (first 30 minutes)

1. Identify the actor and scope from the audit trail:
   * SQL on `audit_events` (there is no audit page since ADR 0035), action `export.*`, `evidence.download`, time window:
     `SELECT created_at, actor_name, action, application_id, details FROM audit_events WHERE action LIKE 'export%' AND created_at > DATEADD(hour,-24,SYSUTCDATETIME()) ORDER BY created_at;`
   * Web access log by request ID:
     ```kusto
     ContainerAppConsoleLogs_CL
     | where ContainerAppName_s == "ca-sscc-<env>-web" and TimeGenerated > ago(24h)
     | extend e = parse_json(Log_s)
     | where tostring(e.path) startswith "/api/reports/" or toint(e.status) == 403
     | project TimeGenerated, path = tostring(e.path), status = toint(e.status), request_id = tostring(e.request_id), ip = tostring(e.forwarded_for)
     ```
2. Suspected compromised account: disable the Entra account / revoke sessions (`Revoke-MgUserSignInSession`),
   remove from SSCC groups.
3. Broad exposure or unknown vector: cut user access by scaling the web app to zero
   (`az containerapp update -g rg-sscc-<env> -n ca-sscc-<env>-web --min-replicas 0 --max-replicas 0`);
   ingestion may continue.
4. Delete exported files that should not exist from `sscc-exports` (they expire anyway ≤ 30 days; versioning
   keeps evidence for investigation — preserve a copy for the incident record first).

## Investigate

* Which Applications, Findings and fields were exposed (exports record filters and row counts).
* Whether exposure crossed Application boundaries (authorisation defect → Sev-1 bug, add negative test).
* Whether Secret findings were included (only masked values should exist — verify).
* `python -m sscc.worker verify-audit-chain` — a broken chain means possible tampering: snapshot the
  database (PITR copy) for forensics before any change.

## Recover

* Notify affected Application owners; Security/IT re-prioritises exposed unremediated Critical/High findings.
* If secrets were exposed in any form: rotate them (the source system's secret, not just SSCC data).
* Restore access after root cause is fixed and verified; document in the incident record.

## Afterwards

Post-incident review; tune `exportVolumeThreshold`; add/adjust tests (RBAC negative tests, export filters);
update the threat model.
