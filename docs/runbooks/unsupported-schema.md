# Runbook: Unsupported Schema

**Trigger:** run `dq_status = unsupported_schema`; alert `ingestion-data-quality` (`ingest.unsupported_schema`).
**Meaning:** a result file exists but no parser version recognises its structure (new tool version, changed
output flags, an unknown JSON file in the artifact). The original artifact is stored, **no Findings are written
for that run** (quarantine) and statistics are not updated.
**Owner:** Platform/IT (parser) + Security/IT (acceptance).

## Diagnose

1. Scan Run → *Artifacts* → the file with status `unsupported_schema`: note path, detected tool/version and
   parser messages.
2. Retrieve the stored artifact (Security Admin; download is audited) or from GitHub if still retained.
3. Decide which case applies:
   * new **tool version** with changed fields → parser adapter update;
   * a new **auxiliary or human-readable file** (HTML, Markdown, logs) → add it to the parser's ignore list
     (human reports are never parsed — ADR 0006);
   * a new **scanner** → new parser adapter plus an `input-contract.md` update.

## Resolve

1. Add the sanitised sample to `backend/tests/fixtures/` with expected counts; implement the change as a
   **new parser version**; tests must assert raw count = parsed count.
2. Release per [parser-release-rollback.md](parser-release-rollback.md).
3. Replay quarantined runs (idempotent per artifact + parser version):
   `python -m sscc.worker replay --scan-run-id <id> --reason "parser <name> <version> supports <tool> <ver>"`.
   For many runs, list them with `GET /api/scan-runs?dq_status=unsupported_schema` (or Findings → Data quality → *Unsupported schema*, then expand each workflow) and replay each from the Run detail page (each replay is audited).

## Verify

Replayed runs are `passed`; Observation counts equal raw counts; replaying again changes nothing; new Findings
carry the run's completion time as First Seen (not the replay time).
