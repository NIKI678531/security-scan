# ADR 0007 — AI Review input = Codex Security canonical scan artifacts

* Status: Accepted for applications using the `security-scan` skill. **Amended by [ADR 0009](0009-ai-review-claude-code.md): `datafabric2` uses a Claude Code review.**
* Related: plan §5.1, §6.1 (AI Review JSON), §7.2, §10.2 (AI clocks); producer: [`security-scan/SKILL.md`](../../security-scan/SKILL.md);
  code `backend/sscc/ingestion/parsers/codex_security.py`

## Context

The AI Review stage of the `datafabric2` pipelines runs the Codex Security **standard scan** skill. Per the
skill, a completed scan directory contains three canonical JSON files and generated human reports:

| File | Role for SSCC |
|---|---|
| `scan-manifest.json` | Scan identity, target, scope, completion/seal state, artifact list |
| `findings.json` | Validated findings: title, calibrated severity (`critical`/`high`/`medium`/`low`), confidence, root cause, source evidence, validation, attack path, location (root control), workbench-derived identity and fingerprint |
| `coverage.json` | Honest coverage: mode (`repository` / `scoped_path`), inventory strategy, reviewed surfaces, `deferred` / `resolvedDeferred` work |
| `report.md`, `threatmodel.md` | Human-readable — stored, never parsed (ADR 0006) |

The skill's review directives map `critical/high/medium/low` to priorities `P0–P3`.

## Decision

* The AI Review parser reads `findings.json` as the record source and uses `scan-manifest.json` /
  `coverage.json` as auxiliary inputs (they are expected, not "unknown JSON").
* Severity comes only from the finding's calibrated severity (or an explicit `P0–P3` priority mapped back);
  anything else is unresolved → Data Quality Failed.
* Location = the finding's root-control location, else the first affected source location.
* Fingerprint (ADR 0004): repo, CWE/category, component (directory of the root-control file), file,
  semantic signature = Codex Security's own fingerprint when present, else normalised title.
* Completion rules:
  * Manifest not complete / not sealed (draft checkpoint) → `partial_import` (quarantined).
  * `coverage.deferred` items not resolved, or partial scope → `passed_with_warnings`, shown on the run
    ("AI review coverage incomplete") — the run must never read as "no AI findings" for unreviewed areas.
* AI findings start the acknowledgement clock at discovery; the remediation clock starts when Security/IT
  confirms the finding (`confirmed_at`) (plan §10.2).

## Phase 0 verification (blocking for production)

Confirm against real `datafabric2` artifacts: artifact name and folder layout of the scan directory; exact
JSON field names for severity, location, fingerprint, completion/seal state and deferred coverage; whether
a failed gate still uploads the scan directory; token usage fields (ignored). Until confirmed, the adapter
accepts the documented semantic fields under common spellings and fails closed on anything else.

## Consequences

* AI Review results become first-class Findings with the same lifecycle and SLA as other scanners.
* Instability of semantic signatures is handled through merge/split and measured during UAT (ADR 0004).
