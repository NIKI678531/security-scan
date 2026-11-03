# RBAC matrix

Implements plan §11. Enforcement lives in `backend/sscc/authorization/policy.py` (`Cap`, `can()`,
`require()`, `visible_application_ids()`); the UI only mirrors it (`/api/me` capabilities and per-Finding
`permissions`). **Every API checks server-side; hiding a button is never the control** (plan §11.2).

## 1. Role sources

| Role | Source | Scope |
|---|---|---|
| Security Admin | Entra group(s) in `SSCC_GROUP_SECURITY_ADMIN`, or `user_roles.role = security_admin` (global) | All Applications |
| Management / Auditor (global) | Entra group(s) in `SSCC_GROUP_AUDITOR`, or global `user_roles` grant | All Applications, read-only |
| Management / Auditor (scoped) | Application `auditor_group_id`, or scoped `user_roles` grant | That Application, read-only |
| Application Owner | Application `owner_group_id`, or scoped `user_roles` grant | That Application |
| Assignee | Application `member_group_id`, or scoped `user_roles` grant | That Application; write actions only on Findings assigned to them |

Owners and Assignees **cannot see other Applications** — requests for out-of-scope objects return **404**
(not 403) so existence is not disclosed.

## 2. Capability matrix (plan §11.1)

| Capability (`Cap`) | Security Admin | Application Owner | Assignee | Mgmt/Auditor | Endpoints |
|---|:---:|:---:|:---:|:---:|---|
| `view` — read Findings/Runs/Apps | all | own app | own app | authorised scope | `GET /api/overview`, `/api/findings*`, `/api/scan-runs*`, `/api/applications*` |
| `triage` — New→Triage, return to Triage, confirm AI findings, reopen | ✔ | — (suggest via comment) | — | — | `POST /api/findings/{id}/transition` |
| `set_priority` — Business Priority | ✔ | — (suggest) | — | — | `POST /api/findings/{id}/priority`, bulk `set_priority` |
| `assign` | ✔ | own app | — (accept / request transfer via comment) | — | `POST /api/findings/{id}/assign`, bulk `assign` |
| `update_remediation` — Assigned→In Remediation, retest failed | ✔ | own app | own findings | — | `POST /api/findings/{id}/transition` |
| `submit_evidence` | ✔ | own app | own findings | — | `POST /api/findings/{id}/evidence` |
| `request_retest` — In Remediation→Ready for Retest | ✔ | own app | own findings | — | `POST /api/findings/{id}/retest`, bulk `request_retest` |
| `close` — Ready for Retest→Closed | ✔ | — | — | — | `POST /api/findings/{id}/transition` (confirm + reason) |
| `request_exception` | ✔ | own app | own findings | — | `POST /api/findings/{id}/exceptions` |
| `approve_false_positive` | ✔ | — | — | — | `POST /api/exceptions/{id}/decision` |
| `approve_risk_security` | ✔ | — | — | — | `POST /api/exceptions/{id}/decision` |
| `approve_risk_owner` — co-approval of Risk Accepted | ✔ | own app | — | — | `POST /api/exceptions/{id}/decision` |
| `invalidate` — data errors only | ✔ | — | — | — | exception type `invalidated` |
| `merge_split` | ✔ | — | — | — | `POST /api/findings/{id}/merge`, `/split` |
| `maintain_app` — contacts, notification settings | ✔ | own app | — | — | `PATCH /api/applications/{id}` (non-admin fields) |
| `configure_policy` — status, tracking mode, SLA tier, groups, holidays, repos/workflows | ✔ | — | — | — | `PATCH /api/applications/{id}` (admin fields), `/api/admin/*` |
| `export` | all | own app | own findings only | authorised scope | `GET /api/reports/*` |
| `view_audit` | ✔ | own app | — | authorised scope | `GET /api/audit-events` |
| `replay` — idempotent re-ingestion | ✔ | — | — | — | `POST /api/scan-runs/{id}/replay` |

## 3. Interaction constraints (plan §12.7)

* Bulk actions: **assign, set Business Priority, request retest only**. No bulk close, bulk False Positive or
  bulk Risk Accepted — the bulk endpoint's schema rejects other actions.
* Retest, exceptions, Invalidated and Closed require a form with explicit confirmation (`confirm: true`) and
  a reason; the API refuses them otherwise.
* Risk Accepted requires two distinct approvals: Security Admin **and** the Application Owner (a Security
  Admin who is also the owner still needs the second approver). Expiry date mandatory.
* Four-eyes: the requester of an exception cannot give its Security/IT approval, and nobody can record two
  decisions on the same request.
* False Positive: Security Admin approval and reason mandatory.
* Duplicate: primary Finding mandatory (same Application).
* System (no user) may: create New, update First/Last Seen and Observations, Reopen, compute SLA, expire
  Risk Accepted → Triage. It may **not**: set False Positive, approve Risk Accepted, Close, lower Business
  Priority, delete audit history (plan §9.2).

## 4. Audit of reads

Exports, evidence downloads and sensitive code expansion are written to `audit_events` with filters and
row counts (plan §11.2).

## 5. Required negative tests (Phase 2 exit)

For each role × Application pair (in-scope / out-of-scope):

- [ ] Out-of-scope Finding, Scan Run, Application, audit event → 404
- [ ] Out-of-scope rows never appear in list endpoints, Overview aggregates or exports
- [ ] Assignee cannot update/evidence/retest a Finding assigned to someone else → 403
- [ ] Owner/Assignee/Auditor cannot close, approve FP, invalidate, merge/split, replay, change policy → 403
- [ ] Owner cannot be the only approver of Risk Accepted
- [ ] Auditor cannot perform any write
- [ ] Dev persona header ignored/refused when `SSCC_ENVIRONMENT` is `uat` or `production`
