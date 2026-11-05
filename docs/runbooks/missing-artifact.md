# Runbook: Missing Artifact

**Trigger:** run `dq_status = missing_artifact`; alert `ingestion-data-quality`; notification `missing_artifact`.
**Meaning:** a completed run of a registered workflow has no artifact matching the workflow's
`expected_artifacts` after waiting `SSCC_ARTIFACT_WAIT_MINUTES` and retrying. SSCC deliberately shows this as a
problem — **never as "0 findings"**.
**Owner:** Platform/IT with the Application's technical owner.

## Diagnose

1. Findings → expand the Application and workflow → open the run (`/findings/runs/:id`) → *Artifacts*: which expected pattern is unmatched? Follow the GitHub link.
2. On GitHub check the run's artifact list and the upload step's log:

   | Observation | Cause | Action |
   |---|---|---|
   | Upload step skipped because an earlier step failed | upload lacks `if: always()` | Owner fixes the workflow; record the gap |
   | Artifact name changed (e.g. now contains a date) | input-contract drift | Update the `expected_artifacts` pattern (Security/IT approval, audited) |
   | Artifact present on GitHub now | uploaded late / GitHub lag | Replay (below) |
   | Artifact expired | retention too short or SSCC outage | Accept the loss for that run, raise retention, investigate why SSCC did not download in time |
   | Scanner step did not run | pipeline change | Owner restores the scanner; Security/IT decides on interim risk |

3. Check whether other runs of the same workflow are affected (Findings → expand the Application and workflow, with Result / Imported / Data quality filters as needed; or `GET /api/scan-runs?workflow_id=…&problem_only=true`).

## Resolve

* Artifact now present: `python -m sscc.worker replay --scan-run-id <id> --reason "artifact uploaded late"`
  (or the Replay action on the run, Security Admin only).
* Contract change: update the workflow's expected artifacts in the registry, then replay the affected runs.
* Pipeline defect: track with the Application owner; the workflow stays "not fresh" until a healthy run arrives.

## Verify

The run shows `dq_status = passed` (after replay) or the next healthy run restores freshness; the
notification is not repeated unless the state changes (dedupe).
