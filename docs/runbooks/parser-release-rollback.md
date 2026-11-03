# Runbook: Parser release and rollback

**When:** any change to a parser adapter, severity mapping, location normalisation or fingerprint inputs.
**Owner:** Platform/IT (engineering) with Security/IT acceptance.

Principles: parsers are **versioned** (`parser_version` on every `artifact_parses` row and Observation);
Observations are immutable; a replay with a new parser version appends new Observations and supersedes the
old ones through `observation_corrections` — nothing is edited or deleted (ADR 0003). Fingerprint changes are
a separate, heavier procedure (ADR 0004).

## Release

1. **Version bump** in the adapter (semantic: patch = bug fix with identical output on existing samples;
   minor = new fields/tool versions; major = output changes on existing samples).
2. **Golden samples:** all fixtures under `backend/tests/fixtures/` pass; for each changed adapter add the
   triggering sample with `expected.json` (raw count, parsed count, severities).
3. **Mandatory regressions:** Semgrep 13-results-in-rule-defaults sample; secret masking (no plaintext);
   malformed/zip-bomb/path-traversal samples still rejected.
4. **Dry run in UAT:** replay the last 7 days of affected runs; compare old vs new Observation counts and
   severities per run. Differences must be explained in the release notes.
5. Release via [`../release-and-rollback.md`](../release-and-rollback.md).
6. **Backfill decision** (Security/IT): replay only quarantined runs (default), or also historical passed runs
   when the new version corrects severities/locations.

```bash
python -m sscc.worker replay --scan-run-id <id> --reason "parser sarif 1.2.0: <change>"
```

## Rollback

1. Redeploy the previous image tag (parser code reverts).
2. Runs replayed with the faulty version: replay them again — the previous (now current) parser version
   re-uses its existing Observations (unique key `artifact_id + parser_version + source_record_key`), and the
   faulty version's Observations are marked `superseded`.
3. If the faulty version created Findings that should not exist, Security/IT marks them **Invalidated** with
   reason "parser <version> defect" (admin, audited). Never delete.
4. Record the incident and add a regression sample.

## Verify

`artifact_parses` for affected runs show the intended version with `status = parsed`; raw = parsed counts;
Overview totals match the pre-incident baseline plus explained differences.
