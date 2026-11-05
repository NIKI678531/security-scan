# UAT script — SSCC MVP with `datafabric2`

Plan Phase 9: two weeks (10 business days) in the **UAT** environment with Security/IT and the `datafabric2`
Application Owner. Exit = every scenario below passes, daily reconciliation shows no unexplained difference,
and the sign-off sheet (§5) is signed (plan §20).

## 0. Preparation

| Item | Done |
|---|---|
| UAT deployed at release tag `______`; alerts active; Teams/e-mail sandbox recipients configured | ☐ |
| Test personas (Entra accounts in the UAT groups): **SA** Security Admin, **SA2** second Security Admin, **OW** and **OW2** the two `datafabric2` Application Owners, **OWX** Owner of another test Application `uat-other`, **EX** engineer with no SSCC role (former Assignee; holds a revoked `assignee` grant), **AU** global Auditor. Owners are set by SA on the Applications page (ADR-0014) | ☐ |
| `datafabric2` registered (repos, three workflows, expected artifacts, `uat` environment) per `input-contract.md` | ☐ |
| Test Application `uat-other` with one repository and seeded findings (for isolation tests) | ☐ |
| Golden samples available (`input-contract.md` §5) for the offline scenarios | ☐ |

Record evidence (screenshots, request IDs, audit event IDs) for every step in the results column.

## 1. End-to-end scenarios (plan §19.3)

### E2E-01 New run creates new Findings
| # | Step | Expected | Result |
|---|---|---|---|
| 1 | Trigger (or wait for) a `CI Security Build Pipeline` run on the default branch | Run appears in Overview → Run health and Findings → `datafabric2` → `CI Security Build Pipeline` within 15 min of completion; Run progress Artifact = done | |
| 2 | Open the run | Every result file listed with parser version; raw count = parsed count per file; `dq_status = passed` | |
| 3 | Applications → filter by Application and status **New** | New Findings appear in the To do lane with scanner severity and ack/fix due dates in HKT | |
| 4 | Critical/High present? | `new_critical_high` notification delivered once to Teams/e-mail | |

### E2E-02 Same issue next day only adds an Observation
| # | Step | Expected | Result |
|---|---|---|---|
| 1 | Next daily/CI run with no code change | No new Finding for unchanged issues | |
| 2 | Open a Finding from E2E-01 | Observation count +1, Last Seen updated, First Seen unchanged | |
| 3 | Check notifications | No duplicate `new_critical_high` | |

### E2E-03 Fix → retest → close
| # | Step | Expected | Result |
|---|---|---|---|
| 1 | SA triages a Finding and sets Business Priority (reason) | Status New → Triage; priority change recorded with reason; no Assign action anywhere | |
| 2 | OW clicks *Start remediation*, adds PR evidence (https link) | Triage → In Remediation; evidence listed; audit events | |
| 3 | OW2 requests retest (form + confirmation) | Ready for Retest; `ready_for_retest` notification to Security/IT and the Owners' e-mails | |
| 4 | OW tries to close | Not offered in UI; direct API call → 403 | |
| 5 | Next scan run without the issue / SA adds manual verification | Retest evidence present | |
| 6 | SA closes with reason (confirmation dialog) | Closed; close blockers list empty beforehand; SLA `met` or `missed` shown | |

### E2E-04 Closed issue reappears and is reopened
| # | Step | Expected | Result |
|---|---|---|---|
| 1 | Reintroduce the issue (test branch merged to default, or golden sample import) | Finding auto-**Reopened** (actor `system`), reopen count +1, previous closure history intact | |
| 2 | Notifications | `finding_reopened` sent | |
| 3 | SLA | New deadlines from reopen time | |

### E2E-05 Risk Accepted expires back to Triage
| # | Step | Expected | Result |
|---|---|---|---|
| 1 | OW2 requests Risk Accepted with expiry = tomorrow | Pending exception; expiry mandatory (try without → rejected) | |
| 2 | OW approves only | Still pending (needs Security/IT) | |
| 3 | SA approves | Status Risk Accepted; SLA paused | |
| 4 | Requester-as-approver check: SA2 requests, SA2 tries Security approval | 403 (four-eyes) | |
| 5 | After expiry (or `python -m sscc.worker sla-sweep` after expiry time) | Status Triage (actor `system`); `risk_acceptance_expired` notification | |

### E2E-06 Missing artifact is never shown as zero findings
| # | Step | Expected | Result |
|---|---|---|---|
| 1 | Import the "missing artifact" golden sample (or a run whose artifact expired) | Run `dq_status = missing_artifact`; Overview → Run health shows DQ failed and Result `⊘ Not counted` (never 0) | |
| 2 | Application page | Freshness not "fresh"; no "0 findings" claim for that workflow | |
| 3 | Notifications / alerts | Platform/IT notified once; alert `ingestion-data-quality` fires | |

### E2E-07 Unsupported schema is quarantined and replayed
| # | Step | Expected | Result |
|---|---|---|---|
| 1 | Import the "abnormal schema" golden sample | `unsupported_schema`; original artifact stored (hash shown); **no** Observations/Findings written | |
| 2 | Deploy parser fix (or use corrected parser version in UAT) and SA replays with reason | Run re-processed; counts match; replay audited; repeated replay creates no duplicates | |

### E2E-08 Owner cannot read another Application
| # | Step | Expected | Result |
|---|---|---|---|
| 1 | OWX (uat-other) opens Overview / Findings / Applications | Only `uat-other` data; Findings groups, Run health, Owner workload and KPIs exclude `datafabric2` | |
| 2 | OWX opens a `datafabric2` Finding or Run URL / API ID directly | 404 | |
| 3 | OWX exports CSV/PDF | Only `uat-other` rows | |
| 4 | EX (revoked `assignee` grant) opens SSCC | No Application in scope; every Finding URL → 404 | |
| 5 | AU (global auditor) | Read everything; every write action → 403 | |

### E2E-09 Sensitive evidence stays out of unauthorised exports
| # | Step | Expected | Result |
|---|---|---|---|
| 1 | Add `restricted` evidence and a Secret finding to `datafabric2` | Secret shown masked only | |
| 2 | OW, OWX, AU export Findings and closure-evidence report | No restricted evidence, no code snippets, no plaintext secrets; watermark `Internal Confidential`, generator, time, filters, coverage present | |
| 3 | Open a CSV containing a title starting with `=` | Cell neutralised (`'=`) | |
| 4 | Audit | Each export recorded with filters and row count | |

### E2E-10 Duplicate webhooks do not duplicate data
| # | Step | Expected | Result |
|---|---|---|---|
| 1 | GitHub App → Advanced → **Redeliver** a `workflow_run` delivery twice | Second/third delivery ignored (same delivery ID) | |
| 2 | Send a webhook with a wrong signature (curl) | 401; alert counter increments | |
| 3 | Run `python -m sscc.worker reconcile` after the webhook was processed | No duplicate run, artifact, observation or finding | |

## 2. Additional checks

| Check | Expected | Result |
|---|---|---|
| Semgrep regression: SARIF with 13 results whose severity is only in rule defaults | 13 Observations, all with severity (`severity_source = rule.defaultConfiguration.level`) | |
| Preliminary PR results | PR run observations visible on the run, no official Finding, KPIs unchanged | |
| DAST environment separation | Same ZAP alert in UAT and production → two Findings | |
| Bulk actions | Only priority / retest offered; bulk assign and bulk close impossible via API | |
| Application Owners | SA sets 1–2 Owners (Applications → Owners → Save); 3rd Owner blocked (`Max 2 owners`); stale page → 409 message; removed Owner loses access on next request; `application.owners_changed` audited | |
| Owner workload | Two-Owner Application appears once as an Owner-group row; 30 d progress = Σcompleted / Σtotal | |
| Navigation | Only Overview, Findings, Applications, Reports & Audit; `/scan-runs` and `/scan-runs/:id` redirect; `/system` → Not found | |
| SLA / holidays | Finding discovered the day before a HK holiday gets the correct business-day deadline | |
| Saved views and shareable URLs | URL filters reproduce the same list for another authorised user | |
| Audit chain | `python -m sscc.worker verify-audit-chain` → OK | |
| Tablet view | Overview and Finding detail readable; simple actions work | |

## 3. Daily GitHub ↔ SSCC reconciliation (every UAT day)

For each of the three workflows, compare the previous 24 h:

| Date | Workflow | GitHub runs (completed) | SSCC runs | Artifacts GitHub / SSCC | Raw results (from SARIF/JSON) | SSCC observations | DQ issues | Difference explained? | Checked by |
|---|---|---|---|---|---|---|---|---|---|
| | CD Security Scan Release Pipeline | | | | | | | | |
| | CI Security Build Pipeline | | | | | | | | |
| | Daily UAT Security Scan and pentest pipeline | | | | | | | | |

GitHub numbers: Actions tab / `gh run list -R csop-ai/datafabric2 --workflow <file> --created ">=YYYY-MM-DD"`;
raw result counts: `jq '[.runs[].results | length] | add' file.sarif`, ZAP: `jq '[.site[].alerts[].instances | length] | add'`.
Any unexplained difference is a UAT defect (Sev-1 if a finding was lost).

## 4. Defect log

| ID | Scenario | Description | Severity | Owner | Fixed in | Retested |
|---|---|---|---|---|---|---|
| | | | | | | |

Exit requires: no open Sev-1/Sev-2 defects; Sev-3 accepted in writing.

## 5. Sign-off

| Acceptance criterion (plan §20) | Pass |
|---|---|
| Three `datafabric2` workflows' runs and artifacts import reliably | ☐ |
| Successful, failed and gate-failed runs handled per rules | ☐ |
| SARIF/JSON raw counts equal Observation counts | ☐ |
| Severity resolved from the correct field or rule default | ☐ |
| Data problems never shown as zero vulnerabilities | ☐ |
| Duplicate runs/artifacts/webhooks not re-imported | ☐ |
| Repeated findings form multiple Observations | ☐ |
| Five top-level pages and detail drill-downs usable | ☐ |
| SLA, RBAC, approvals, evidence, retest, close, reopen work | ☐ |
| Teams/e-mail notifications and CSV/PDF exports work | ☐ |
| Unauthorised users cannot read/export other Applications | ☐ |
| Audit reconstructs all status, approval and export activity | ☐ |
| Backup restore drill succeeded (date: ______) | ☐ |
| No unaccepted Critical/High issues in SSCC itself | ☐ |

| Role | Name | Signature | Date |
|---|---|---|---|
| Security/IT Product Owner | | | |
| `datafabric2` Application Owner | | | |
| Platform/IT Owner | | | |
| UAT lead | | | |
