# ADR 0009 — AI Review for `datafabric2` = Claude Code penetration review

* Status: Accepted (Phase 0, 2026-11-03); amends [ADR 0007](0007-ai-review-input-codex-security.md) for
  `datafabric2`
* Related: plan §6.1, §7.2, §10.2; [input contract](../input-contract.md) §4.6; code
  `backend/sscc/ingestion/parsers/claude_review.py`

## Context

ADR 0007 assumed the AI Review stage would publish Codex Security canonical scan artifacts. Phase 0 showed that
`datafabric2` runs a **Claude Code** advisory penetration review (`.github/scripts/run_claude_pentest_review.py`,
Claude Code CLI 2.1.280 with a JSON schema) in the CD (`target=PRD`) and Daily pipelines, publishing
`claude-pentest-review.json`.

## Decision

* New parser `claude-pentest-review` (finding type `ai_review`, scanner `ai-review`), registered before the
  Codex Security parser. Codex Security support stays for applications that use the `security-scan` skill.
* `status != "completed"` (`skipped` when no credential, `error` on CLI failure) → warning `ai.not_completed`;
  the run is *passed with warnings*, never "zero AI findings".
* `counts` must equal the severities of `findings`; otherwise `summary.mismatch` → Data Quality Failed.
* Severity from the schema enum (`critical…info`); anything else is unresolved → Data Quality Failed.
* Location from the first `affected_components` entry that looks like `path[:start[-end]]`.
* Identity ignores the per-run `id` (`CC-001` is renumbered every run): repository + category + component +
  file + normalised title (ADR 0004). LLM wording drift is handled with merge/split and measured in UAT.
* `confidence`, `validation_status` (incl. `likely-false-positive`), evidence lines and related scanner
  findings are kept as observation evidence for triage.
* As before, AI findings start the acknowledgement clock at discovery and the remediation clock when
  Security/IT confirms them (plan §10.2). The review is advisory: it never closes or downgrades anything.

## Consequences

* The two runs that produce a review (CD `target=PRD`, Daily after a release) feed the same AI findings;
  duplicates across runs become observations of one finding.
* ZAP and Claude samples must be captured from the next PRD release to complete the golden sample set — all
  earlier ones have expired.
