# ADR 0003 — Finding vs Observation, and immutability

* Status: Accepted
* Related: plan §2 (tracking granularity), §7.1, §7.4, §8.3

## Context

The same problem is reported by many scan runs. Management needs one item with an owner and deadline;
auditors need every individual sighting exactly as the scanner reported it.

## Decision

* **Observation** = one record from one scanner output file in one Scan Run. Identified by
  `(artifact_id, parser_version, source_record_key)`. Its facts (raw severity, severity source, location,
  masked evidence, sanitised raw snapshot, tool version) are **immutable**.
* **Finding** = the managed problem, keyed by `(fingerprint_version, fingerprint)` (ADR 0004). It carries the
  current business state (status, Business Priority, assignee, SLA dates) and aggregates (first/last seen,
  latest scanner severity, observation count).
* The only mutable column on an Observation is its `finding_id` link; every change of that link (merge,
  split) appends an `observation_corrections` row (`relinked`). Parser replays with a new version append new
  Observations and mark the old ones `superseded` via corrections — never by editing them.
* Default-branch Observations create/update official Findings. PR/feature-branch Observations are stored
  with `is_preliminary = true` and **no** Finding; they are linked when the same fingerprint appears on the
  default branch (plan §7.4).
* DAST Findings include the environment in the fingerprint: UAT and Production are separate Findings,
  closed separately; a shared root cause is expressed as a `finding_links` `related` link.
* Nothing is hard-deleted: Findings end as `invalidated` (data errors, admin reason required), Applications
  as `retired`. Azure SQL triggers + `DENY DELETE` enforce this at the database layer.

## Consequences

* Counts on dashboards use Findings; data-quality checks compare raw records to Observations per run.
* Scanner Severity (per Observation, immutable) and Business Priority (per Finding, changed only with a
  recorded reason) are separate fields (plan §10.1).
* Storage grows with every run; indexes `(finding_id, observed_at)` and `scan_run_id` keep detail pages fast.
