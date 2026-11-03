# GitHub input contract — `csop-ai/datafabric2`

Status: **DRAFT — every item marked ☐ VERIFY must be confirmed with the GitHub App against the private
repository in Phase 0** (plan §5.5, §18 Phase 0 exit criterion: "the input contracts of the three workflows are
recorded and samples parse repeatably"). Nothing below has been observed directly yet except where stated.

Verification owner: ____________ Date: ____________ Evidence (link to sample set): ____________

## 1. Repository

| Field | Value | Status |
|---|---|---|
| Organisation | `csop-ai` | known |
| Repository | `datafabric2` | known |
| GitHub repository ID | | ☐ VERIFY (`GET /repos/csop-ai/datafabric2` → `id`) |
| GitHub App installation ID | | ☐ VERIFY |
| Default branch | | ☐ VERIFY (`default_branch`) |
| Application ID in SSCC | `datafabric2` | decided |
| Environments | `uat` (DAST target) — production DAST? | ☐ VERIFY |

## 2. Workflows

For each workflow record exactly what is observed; SSCC matches runs by **workflow ID**, not by name.

### 2.1 `CD Security Scan Release Pipeline`

| Field | Expected / assumed | Status |
|---|---|---|
| Workflow ID | | ☐ VERIFY (`GET /repos/{o}/{r}/actions/workflows`) |
| File path | `.github/workflows/<?>.yml` | ☐ VERIFY |
| Triggers | release / push to default branch / tag? | ☐ VERIFY |
| Branches producing official findings | default branch | ☐ VERIFY |
| Expected cadence (`expected_cadence_hours`) | per release — not time-based? | ☐ VERIFY (decide whether Stale applies) |
| Required for coverage | yes | decided |
| Environment mapping | none / production deploy? | ☐ VERIFY |
| Last deployment signal (Applications page "last deploy") | completion of this workflow on default branch | ☐ VERIFY |

### 2.2 `CI Security Build Pipeline`

| Field | Expected / assumed | Status |
|---|---|---|
| Workflow ID | | ☐ VERIFY |
| File path | | ☐ VERIFY |
| Triggers | `pull_request` + `push` to default branch? | ☐ VERIFY |
| PR runs | stored as preliminary observations (plan §7.4) | decided |
| Expected cadence | per push; Stale threshold e.g. 7 days on default branch | ☐ VERIFY |
| Required | yes | decided |

### 2.3 `Daily UAT Security Scan and pentest pipeline`

| Field | Expected / assumed | Status |
|---|---|---|
| Workflow ID | | ☐ VERIFY |
| File path | | ☐ VERIFY |
| Triggers | `schedule` (daily) + `workflow_dispatch` | ☐ VERIFY cron and timezone |
| Expected cadence | 24 h (Stale after e.g. 36 h) | ☐ VERIFY |
| Environment | `uat` → DAST findings bound to UAT (never merged with production) | ☐ VERIFY target URL(s) |
| Required | yes | decided |

## 3. Artifacts

Fill one row per artifact **name** produced by each workflow. `expected_artifacts` on the workflow is a list of
glob patterns derived from this table; a completed run missing any of them is **Missing Artifact**.

| Workflow | Artifact name (pattern) | Files inside (path → format) | Tool + version | Produced on failed gate? | Retention days | Status |
|---|---|---|---|---|---|---|
| CI | e.g. `semgrep-results` | `semgrep.sarif` → SARIF 2.1.0 | Semgrep x.y | ? | ? | ☐ VERIFY |
| CI | e.g. `trivy-results` | `trivy.sarif` / `trivy.json` | Trivy x.y | ? | ? | ☐ VERIFY |
| CI | e.g. `gitleaks-results` | `gitleaks.sarif` / `gitleaks.json` | Gitleaks x.y | ? | ? | ☐ VERIFY |
| CD | | | | ? | ? | ☐ VERIFY |
| Daily UAT | e.g. `zap-report` | `report_json.json` → ZAP JSON | ZAP x.y | ? | ? | ☐ VERIFY |
| Daily UAT / CI | AI Review scan directory | `scan-manifest.json`, `findings.json`, `coverage.json` (+ `report.md`, `threatmodel.md` human-only) | Codex Security standard scan | ? | ? | ☐ VERIFY (ADR 0007) |
| any | HTML summaries | `*.html` | — | ? | ? | store only (ADR 0006) |

Questions to answer per artifact:

1. ☐ Exact artifact name (stable across runs? includes run number/date?).
2. ☐ Folder structure inside the zip; one or many result files?
3. ☐ When is it uploaded — before or after the gate step? Does `if: always()` exist so failed gates still upload?
4. ☐ Retention days (repository/org setting or `retention-days`); SSCC must download before expiry.
5. ☐ Schema/tool versions; are SARIF `rules` embedded (needed for `defaultConfiguration.level`)?
6. ☐ For SARIF: are results' `level` present? Is `security-severity` present? (Known: Semgrep SARIF with 13
   results had severity only in rule defaults while HTML showed 0 — must reproduce with a real sample.)
7. ☐ For Gitleaks/Trivy secret results: is the plaintext secret present in JSON (`Secret`, `Match`)? Parser
   must drop it — confirm the redaction setting used in CI.
8. ☐ For ZAP: does the report truncate instances (`count` > number of `instances`)?
9. ☐ For AI Review: is the scan sealed (manifest completion state) before upload? Field names for severity,
   location, fingerprint, deferred coverage.

## 4. Run semantics

| Question | Answer | Status |
|---|---|---|
| Conclusions observed (`success`, `failure`, `cancelled`, `skipped`, `timed_out`) | | ☐ VERIFY |
| Does a security-gate failure still upload all artifacts? | | ☐ VERIFY per workflow |
| Re-runs (`run_attempt` > 1): new artifacts per attempt? | | ☐ VERIFY |
| Earliest run still retrievable (history backfill start) | | ☐ VERIFY (`created<` pagination) |
| Earliest run whose artifacts are not expired | | ☐ VERIFY |
| Typical delay between `workflow_run.completed` and artifacts being listable | | ☐ VERIFY (sets `SSCC_ARTIFACT_WAIT_MINUTES`) |
| Branch → environment mapping rules | | ☐ VERIFY |

## 5. Golden sample set (Phase 0 deliverable)

Store sanitised samples under `backend/tests/fixtures/datafabric2/<workflow>/<case>/` with the run JSON
(`GET /repos/{o}/{r}/actions/runs/{id}`) and the downloaded artifact zips. Required cases per workflow:

- [ ] successful run
- [ ] failed run (non-gate failure)
- [ ] security-gate failure with artifacts
- [ ] run with a missing/expired artifact
- [ ] abnormal schema (hand-modified) → must yield `unsupported_schema`
- [ ] Semgrep SARIF with severities only in rule defaults (13 results) → 13 Observations, none severity-less

Each case is imported with `python -m sscc.worker import-local ...`; expected counts per file are recorded in
`expected.json` next to the sample and asserted in tests. Re-importing must not change any count.

## 6. Verification checklist (sign-off)

- [ ] Workflow IDs, file names, triggers recorded for all three workflows
- [ ] Artifact table complete, retention known, download-before-expiry margin ≥ 7 days
- [ ] Schema/tool versions recorded; parser adapters exist for each
- [ ] Failed-gate behaviour known for each workflow
- [ ] Branch/environment/Application mapping agreed with the `datafabric2` owner
- [ ] Earliest backfill date agreed
- [ ] Golden samples parse repeatably (two consecutive imports, identical counts)
- [ ] GitHub App permissions confirmed minimal (Contents access decision recorded)

Signed: Security/IT ____________ Platform/IT ____________ `datafabric2` Owner ____________
