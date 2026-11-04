# Runbook: GitHub API rate limit

**Trigger:** alert `github-rate-limit` (`github.rate_limit.remaining` below the floor, default 200); 403/429
responses with `X-RateLimit-Remaining: 0` or secondary-limit messages in worker logs.
**Impact:** reconciliation and downloads pause until the reset; ingestion latency grows. Webhook receipt is
unaffected (no GitHub calls on the request path).
**Owner:** Platform/IT.

## Diagnose

```kusto
ContainerAppConsoleLogs_CL
| where ContainerAppName_s == "ca-sscc-<env>-worker" and TimeGenerated > ago(6h)
| extend e = parse_json(Log_s)
| where tostring(e.event) == "github.rate_limit"
| project TimeGenerated, remaining = toint(e.remaining), reset_at = tostring(e.reset_at)
```

* Installation tokens share an hourly quota per installation. Confirm no other integration uses the SSCC
  GitHub App (it must not).
* Look for loops: the same run re-enqueued repeatedly (`jobs` rows with high `attempts`), a backfill with a
  large lookback, or many concurrent replays.

## Resolve

1. Let the worker back off — it honours `Retry-After` / the reset time. Do not restart it repeatedly.
2. Stop the source of excess calls: pause large backfills (restore `SSCC_RECONCILE_LOOKBACK_HOURS`), stop bulk
   replays.
3. Structural growth (many onboarded repositories): stagger reconciliation, lower the lookback, rely more on
   webhooks. Splitting the GitHub App per business unit requires an ADR (still a single organisation).
4. Raising `SSCC_GITHUB_RATE_LIMIT_FLOOR` only alerts earlier; it never allows more calls.

## Verify

`remaining` recovers after the reset; `jobs.backlog` drains; `consistency-check` reports zero differences.
