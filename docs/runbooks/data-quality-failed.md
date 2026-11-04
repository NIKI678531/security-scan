# Runbook: Data Quality Failed / Partial Import

**Triggers:** run `dq_status = failed` or `partial_import`; alerts `ingestion-data-quality`,
`parser-count-mismatch`; notification `data_quality_failed`.
**Meaning:** the file parsed but a mandatory check failed (plan §6.2): raw vs parsed count mismatch, unresolved
severity, unresolvable location, observation not attributable to Application/Repository/Run, replay count
drift, or summary recount mismatch. The import is **quarantined** — nothing from the run updates official
Findings or KPIs. It is displayed as a data problem, never as zero risk.
**Owner:** Platform/IT; Security/IT for acceptance.

## Diagnose

1. Scan Run → DQ messages (`code`, `file`). Typical codes:

   | Code | Meaning | Typical cause |
   |---|---|---|
   | count mismatch | raw records ≠ parsed observations | parser skipped records (bug) or truncated file |
   | severity unresolved | no severity in result, rule or tool adapter | SARIF without rules/levels (cf. the Semgrep 13-vs-0 incident) |
   | location unresolved | no file / package / endpoint | new output shape |
   | mapping failed | repository/workflow/Application not registered or inactive | registry drift |
   | replay count drift | same artifact + parser version produced different counts | non-deterministic parsing (bug) |
   | AI coverage incomplete / scan not sealed | Codex Security scan partial or not finalised (ADR 0007) | AI review stage failed or timed out |
   | `ai.not_completed` (warning) | Claude Code review `status` skipped/error (ADR 0009) | missing Anthropic credential, CLI failure |
   | `summary.mismatch` | ZAP gate marker or Claude `counts` differ from the raw records | edited/partial report |
   | `artifact.missing` naming a job | that job ran but its artifact was not uploaded (ADR 0008) | upload step failed or renamed |

   Exact code strings are shown on the run; the table describes their families.
2. Reproduce in **dev** with the stored artifact:
   `python -m sscc.worker import-local --repository-id <r> --workflow-id <w> --run-json run.json --artifact-dir ./artifact`.
   Handle production artifacts as Internal Confidential; never copy them to unmanaged machines.

## Resolve

* Parser defect → fix as a new parser version ([parser-release-rollback.md](parser-release-rollback.md)) → replay.
* Genuine upstream problem (scanner emitted unusable data) → owner fixes the pipeline; Security/IT records an
  explanation (audited) and decides whether a manual review of that run's scope is required.
* Registry drift → correct the registry → replay.
* Never force a run to `passed` and never delete it.

## Verify

`dq_status = passed`, counts equal, no new `parser.count_mismatch` events, Overview "recent problems" clears.
