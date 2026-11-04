# ADR 0008 — Job-aware artifact contract (copies and conditional artifacts)

* Status: Accepted (Phase 0, 2026-11-03)
* Related: plan §5.5, §6.2, §6.3; [input contract](../input-contract.md); code
  `backend/sscc/ingestion/contract.py`, `backend/sscc/ingestion/pipeline.py`

## Context

Phase 0 against `csop-ai/datafabric2` showed that "a completed run without the expected artifact" is not a
reliable definition of Missing Artifact:

* The Daily UAT pipeline runs every night but skips all its jobs when no PRD release happened in the previous
  24 hours — conclusion `success`, no artifacts. That is a correctly operating control, not a missing scan.
* The CD pipeline produces different artifacts depending on its target (UAT/PRD) and on whether the main or
  the fallback DAST path ran.
* CD and Daily re-upload other workflows' reports (`ci-static-security-reports`,
  `daily-uat-static-security-report`, `daily-uat-dynamic-security-report`, per-service fallback reports).
  Parsing them would count the same scan two or three times.
* GitHub keeps artifacts for 7 days only.

## Decision

`Workflow.expected_artifacts` is a list of rules:

| Rule | Meaning |
|---|---|
| `"glob"` | always required |
| `{"pattern", "required_when_jobs": [globs]}` | required only if a job matching one of the globs ran (`success`/`failure`) |
| `{"pattern", "role": "copy", "source"}` | stored as evidence, never parsed |

* Job outcomes come from `GET /actions/runs/{id}/jobs?filter=latest` and are stored on `scan_runs.jobs`.
* No rule applies and no data was produced → **Not Applicable** (`not_applicable`); it counts as "schedule
  fired" for freshness. An empty contract or unknown job outcomes never mean "nothing expected".
* A rule that applies with no matching artifact → **Missing Artifact**, naming the job that ran.
* Artifacts outside the contract are parsed anyway and flagged `artifact.unregistered` — data is never dropped.
* One level of nested zip is expanded (the CI package is a zip inside the artifact zip), within the same
  size/member limits.

## Consequences

* Gated runs no longer create false Missing Artifact alerts; real gaps name the producing job.
* The contract must be maintained when a workflow changes (registry document + `sscc-seed --registry`);
  `artifact.unregistered` warnings are the signal.
* Results older than 7 days cannot be backfilled; ingestion must keep up (webhook + 15-minute reconciliation).
