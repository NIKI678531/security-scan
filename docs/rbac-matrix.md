# RBAC matrix

Implements plan §11 as amended by [ADR 0014](adr/0014-application-ownership-replaces-assignment.md) and
[spec 0002](specs/0002-management-portfolio.md). Enforcement lives in `backend/sscc/authorization/policy.py` (`Cap`,
`can()`, `require()`, `visible_application_ids()`) and `backend/sscc/identity/dependencies.py` (`resolve_principal`);
the UI only mirrors it (`/api/me` capabilities and per-Finding `permissions`). **Every API checks server-side; hiding a
button is never the control** (plan §11.2).

## 1. Role sources

| Role | Source | Scope |
|---|---|---|
| Security Admin | Entra group(s) in `SSCC_GROUP_SECURITY_ADMIN`, app role `SSCC.SecurityAdmin`, or global `user_roles.role = security_admin` | All Applications |
| Management / Auditor (global) | Entra group(s) in `SSCC_GROUP_AUDITOR`, app role `SSCC.Auditor`, or global `user_roles.role = auditor` | All Applications, read-only |
| Management / Auditor (scoped) | Application `auditor_group_id`, or scoped `user_roles.role = auditor` | That Application, read-only |
| Application Owner | `application_owners.person_oid = principal.oid` for a non-retired Application (1–2 Owners per Application, set by a Security Admin) | That Application |

Resolved on every request, so adding an Owner takes effect immediately and removing one revokes access immediately.

**No longer grant anything** (ADR 0014): the retired Assignee role, `user_roles` rows with `role ∈ {assignee, app_owner}`
(revoked by the ownership migration), the dropped Entra `owner_group_id` / `member_group_id`, and any Finding assignee.

Owners **cannot see other Applications** — requests for out-of-scope objects return **404** (not 403) so existence is
not disclosed.

## 2. Capability matrix

| Capability (`Cap`) | Security Admin | Application Owner | Mgmt/Auditor | Endpoints |
|---|:---:|:---:|:---:|---|
| `view` — read Findings/Runs/Apps/portfolio | all | own app | authorised scope | `GET /api/overview`, `/api/run-health`, `/api/findings*` (incl. `/groups`), `/api/scan-runs*`, `/api/applications*` (incl. `/owner-workloads`), `/api/system/health` |
| `triage` — New→Triage, return to Triage, confirm AI findings, reopen | ✔ | — | — | `POST /api/findings/{id}/transition` |
| `set_priority` — Business Priority | ✔ | — | — | `POST /api/findings/{id}/priority`, bulk `set_priority` |
| `update_remediation` — Triage→In Remediation (Start remediation), retest failed (Ready for Retest→In Remediation) | ✔ | own app | — | `POST /api/findings/{id}/transition` |
| `submit_evidence` | ✔ | own app | — | `POST /api/findings/{id}/evidence` |
| `request_retest` — In Remediation→Ready for Retest | ✔ | own app | — | `POST /api/findings/{id}/retest`, bulk `request_retest` |
| `close` — Ready for Retest→Closed | ✔ | — | — | `POST /api/findings/{id}/transition` (confirm + reason) |
| `request_exception` | ✔ | own app | — | `POST /api/findings/{id}/exceptions` |
| `approve_false_positive` | ✔ | — | — | `POST /api/exceptions/{id}/decision` |
| `approve_risk_security` | ✔ | — | — | `POST /api/exceptions/{id}/decision` |
| `approve_risk_owner` — Owner co-approval of Risk Accepted | ✔ | own app | — | `POST /api/exceptions/{id}/decision` |
| `invalidate` — data errors only | ✔ | — | — | exception type `invalidated` |
| `merge_split` | ✔ | — | — | `POST /api/findings/{id}/merge`, `/split` |
| `maintain_app` — name, description, escalation contact, notification e-mails | ✔ | own app | — | `PATCH /api/applications/{id}` (non-admin fields) |
| `configure_policy` — status, tracking mode, SLA tier, **Application Owners**, people directory | ✔ | — | — | `PATCH /api/applications/{id}` (admin fields), `PUT /api/applications/{id}/owners`, `GET /api/people` |
| `export` | all | own app | authorised scope | `GET /api/reports/*` |
| `view_audit` | ✔ | own app | authorised scope | `GET /api/audit-events` |
| `replay` — idempotent re-ingestion | ✔ | — | — | `POST /api/scan-runs/{id}/replay` |

`assign` was removed with the Assignee role. `PUT /api/applications/{id}/owners` errors: Application or person not
visible → 404; caller not Security Admin → 403; empty, more than two, duplicate or unknown person → 422; stale
`row_version` → 409. Audit event `application.owners_changed`.

Removed endpoints (404, ADR 0013 / 0014): `POST /api/findings/{id}/assign`, `/api/admin/sync-status`,
`/api/admin/sync`, `/api/admin/jobs`, `/api/admin/jobs/{id}/retry`, `/api/admin/backup`, `/api/admin/audit-chain`,
`/api/admin/holidays`. Bulk `assign` is rejected by the bulk schema (422). Audit-chain verification runs in the Worker
and via CLI `verify-audit-chain`.

## 3. Interaction constraints (plan §12.7)

* Bulk actions: **set Business Priority and request retest only**. No bulk close, bulk False Positive or bulk Risk
  Accepted — the bulk endpoint's schema rejects other actions.
* Retest, exceptions, Invalidated and Closed require a form with explicit confirmation (`confirm: true`) and
  a reason; the API refuses them otherwise.
* Risk Accepted requires two distinct approvals: Security Admin **and** an Owner of the Finding's Application (a
  Security Admin who is also an Owner still needs the second approver). Expiry date mandatory.
* Four-eyes: the requester of an exception cannot give its Security/IT approval, and nobody can record two
  decisions on the same request.
* False Positive: Security Admin approval and reason mandatory.
* Duplicate: primary Finding mandatory (same Application).
* Owners: 1–2 per Application, only a Security Admin may change them; an Owner cannot edit Owners of their own Application.
* System (no user) may: create New, update First/Last Seen and Observations, Reopen, compute SLA, expire
  Risk Accepted → Triage. It may **not**: set False Positive, approve Risk Accepted, Close, lower Business
  Priority, delete audit history (plan §9.2).

## 4. Audit of reads

Exports, evidence downloads and sensitive code expansion are written to `audit_events` with filters and
row counts (plan §11.2).

## 5. Required negative tests

For each role × Application pair (in-scope / out-of-scope):

- [ ] Out-of-scope Finding, Scan Run, Application, audit event → 404; out-of-scope Application in `PUT owners` → 404
- [ ] Out-of-scope rows never appear in list endpoints, Overview aggregates, Findings groups, Owner workloads or exports
- [ ] Removing an Owner revokes their access on the next request (404); adding one grants it immediately
- [ ] Legacy `assignee` / `app_owner` grants, Entra member/owner groups and former assignment grant nothing
- [ ] Owner/Auditor cannot close, approve FP, invalidate, merge/split, replay, change policy or Owners, or list people → 403
- [ ] Owner cannot be the only approver of Risk Accepted
- [ ] Auditor cannot perform any write
- [ ] Removed Assign / System admin endpoints → 404
- [ ] Dev persona header ignored/refused when `SSCC_ENVIRONMENT` is `uat` or `production`
