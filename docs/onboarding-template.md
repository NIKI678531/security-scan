# Application onboarding template

Copy this file to `docs/onboarding/<application-id>.md` and complete it. Plan §22: nine steps, in order.
Official KPIs include the Application only after step 9.

| Item | Value |
|---|---|
| Application | |
| Requested by | |
| Security/IT reviewer | |
| Platform/IT engineer | |
| Target official-tracking date | |

## Step 1 — Stable Application ID

- [ ] ID chosen (lowercase, `[a-z0-9-]`, never reused/renamed): `________________`
- [ ] Display name: `________________`
- [ ] Created in SSCC (Applications → New, `status = onboarding`, `tracking_mode = dry_run`)

## Step 2 — Application Owners and contacts

Every Application has **1–2 Application Owners** (ADR-0014). They are accountable for remediation and get the
Application Owner role in SSCC; there is no per-Finding assignment.

| Role | Name | E-mail | Entra object ID |
|---|---|---|---|
| Owner 1 | | | |
| Owner 2 (optional) | | | |
| Escalation contact | | | — |

- [ ] Recorded in the Application Registry (`backend/registry/<application>.json`) as
      `"owners": [{"oid": "<Entra object ID>", "name": "...", "email": "..."}]` (1–2 entries), loaded with
      `sscc-seed --registry ...` (idempotent and audited). Without `owners` the Application is flagged
      `owner_migration_required` until a Security Admin sets Owners on the Applications page.

## Step 3 — Repositories, default branch, environments

| Repository (`org/name`) | GitHub repo ID | Installation ID | Default branch |
|---|---|---|---|
| | | | |

| Environment | Type (dev/uat/production) | Base URL (DAST) |
|---|---|---|
| | | |

- [ ] GitHub App installed on each repository (read-only permissions unchanged — see `infra/README.md`)
- [ ] Branch → environment mapping agreed (PR/feature branches = preliminary only)

## Step 4 — Required workflows and expected cadence

| Workflow name | Workflow ID | File | Required? | Expected cadence (h) | Environment | Expected artifact patterns |
|---|---|---|---|---|---|---|
| | | | | | | |

- [ ] Input contract recorded (copy the structure of `input-contract.md`)
- [ ] Failed security gates still upload artifacts (`if: always()`), or the gap is accepted in writing

## Step 5 — SLA tier, notifications, Entra groups

- [ ] SLA tier: `standard` (plan §10.2) / other: ______ (requires ADR)
- [ ] Scoped auditor group (optional): `________________`
- [ ] Teams channel webhook stored in Key Vault as secret `________________`; extra e-mail recipients: ______
- [ ] Owners and auditor group can sign in to the SSCC enterprise application

## Step 6 — Historical samples and parser validation

- [ ] Samples collected per workflow: success · failure · gate failure · missing artifact · abnormal schema
- [ ] Every result file maps to an existing parser adapter (else: parser work item ______)
- [ ] `python -m sscc.worker import-local ...` run twice per sample — identical counts, raw = parsed

## Step 7 — Dry run (no official KPIs)

- [ ] `tracking_mode = dry_run`; reconciliation enabled; ≥ 5 business days of runs ingested
- [ ] No unresolved `missing_artifact` / `unsupported_schema` / `failed` runs (or each explained)
- [ ] Backfill start date: `__________`; backfilled runs: `____`

## Step 8 — Owner confirmation of mapping and de-duplication

- [ ] Owner reviewed a sample of ≥ 20 Findings (or all, if fewer) across scanner types
- [ ] Duplicates/merges/splits performed by Security/IT and recorded
- [ ] Fingerprint behaviour accepted (no excessive duplicates for AI Review)

Owner signature / date: ______________________

## Step 9 — Official tracking

- [ ] `tracking_mode = official`, `status = active`, `onboarded_at` recorded (audited)
- [ ] Initial triage plan for existing backlog agreed (SLA clocks start from discovery — agree how legacy
      backlog is prioritised before switching)
- [ ] Announcement sent to the Application Owners and engineering team

Security/IT approval / date: ______________________
