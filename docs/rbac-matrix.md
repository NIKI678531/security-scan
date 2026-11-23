# RBAC matrix

Implements [ADR 0022](adr/0022-v2-page-boundaries-and-access.md)、[ADR 0023](adr/0023-application-remediation-actions.md)、[Spec 0010](specs/0010-v2-functional-scope-and-page-access.md)
and [ADR 0014](adr/0014-application-ownership-replaces-assignment.md); Owner access to Reports & Audit follows [ADR 0027](adr/0027-owner-access-to-reports-and-audit.md)
(Accepted 2026-11-20). Enforcement lives in `backend/sscc/authorization/policy.py` (`Cap`,
`can()`, `require()`, `visible_application_ids()`) and `backend/sscc/identity/dependencies.py` (`resolve_principal`);
the UI only mirrors it (`/api/me` capabilities and per-Finding `permissions`). **Every API checks server-side; hiding a
button is never the control** (plan §11.2).

## 1. Role sources

| Role | Source | Scope |
|---|---|---|
| Dashboard Admin | Auth Gateway mapping / Entra app role / `user_roles.role = dashboard_admin` | Four business pages, Auth Gateway management and all Applications |
| IT Head | Auth Gateway mapping / Entra app role / `user_roles.role = it_head` | Overview, Findings, Reports & Audit; authorised Applications |
| Security Admin | Auth Gateway mapping / Entra app role / `user_roles.role = security_admin` | Overview, Findings, Reports & Audit; authorised Applications |
| Application Owner | `application_owners.person_oid = principal.oid` for a non-retired Application (1–2 Owners per Application, set by Dashboard Admin) | Applications, plus Reports & Audit (ADR 0027); owned Applications only |

Resolved on every request, so adding an Owner takes effect immediately and removing one revokes access immediately.

**No longer grant anything** (ADR 0014): the retired Assignee role, `user_roles` rows with `role ∈ {assignee, app_owner}`
(revoked by the ownership migration), the dropped Entra `owner_group_id` / `member_group_id`, and any Finding assignee.

The active role also decides which pages exist in navigation. Owners **cannot see other Applications**; out-of-scope
objects return no business data. Dashboard Admin, IT Head and Security Admin default to Overview; Owner defaults to Applications.
Owner navigation is Applications and Reports & Audit (ADR 0027); Overview, Findings and Auth Gateway stay hidden.

## 2. Capability matrix

| Capability (`Cap`) | Dashboard Admin | IT Head | Security Admin | Application Owner | Endpoints / surface |
|---|:---:|:---:|:---:|:---:|---|
| `view_overview` | ✔ | ✔ | ✔ | — | `GET /api/overview` |
| `view_findings` | ✔ | ✔ | ✔ | own app detail only | `GET /api/findings*`, `/api/scan-runs*` |
| `view_applications` | ✔ all | — | — | own apps | `GET /api/applications*` |
| `view_reports` | ✔ | ✔ | ✔ | own apps (ADR 0027) | `GET /api/reports*` and CSV / PDF export; for Owners every option, number and export is limited to owned Applications |
| `view_audit` | ✔ | ✔ | ✔ | own apps + own actions (ADR 0027) | `GET /api/audit-events`; Owners see only events whose `application_id` is an owned Application plus events they performed themselves; never other Applications' events or other people's sign-in / access events without an Application |
| `set_priority` | ✔ | ✔ | ✔ | — | Finding single / bulk Priority |
| `update_work_fields` | ✔ | ✔ | ✔ | own app | expected completion, work note, processing signal |
| `download_remediation_package` | ✔ all apps | — | — | own app | Applications / Application Detail; `POST /api/applications/{id}/remediation-package` |
| `replay` | ✔ | — | — | — | `POST /api/scan-runs/{id}/replay` |
| `decide_security_gate` | ✔ | — | — | — | Findings security-gate decision |
| `maintain_application` | ✔ | — | — | — | Application name, importance, Owners, Repository, Workflow, notification and cadence; Owners also editable from the Findings Application group header (ADR 0024) |
| `set_application_sla` | ✔ | ✔ | ✔ | — | Per-Application SLA days per severity and overdue clock-start date. Only entry point: "Bulk-edit SLA" in the Findings filter card — one or several Applications (changing one = selecting one); bulk `PUT /api/applications/sla-policy`. The group header has no SLA control, only a read-only "SLA adjusted" marker (ADR 0024 D13; roles set in review round 4, 2026-11-19; entry point set in review round 5, 2026-11-20). `PUT /api/applications/{id}/sla-policy` has no UI entry; whether it stays is open in Spec 0011 |
| `manage_access` | ✔ | — | — | — | Auth Gateway role, page bundle and Application Scope management; with ADR 0029 / Spec 0013 also add user with initial password, set / reset password (never on oneself), edit e-mail / name, disable / enable (`PUT /api/gateway/users/{oid}/password`, `PATCH /api/gateway/users/{oid}`, `PUT /api/gateway/users/{oid}/status`). Nobody, including Dashboard Admin, can read a password |
| change own password | ✔ | ✔ | ✔ | ✔ | Any signed-in person in `password` mode, current password required: `POST /api/auth/password` (Spec 0013). No capability check beyond a valid session; 404 in other auth modes |

No role can manually write Finding `To do / Done`. `assign` was removed with the Assignee role. `PUT /api/applications/{id}/owners` errors: Application or person not
visible → 404; caller not Dashboard Admin → 403; empty, more than two, duplicate or unknown person → 422; stale
`row_version` → 409. Audit event `application.owners_changed`.

`PUT /api/applications/sla-policy` errors: any Application not visible → 404; caller without `set_application_sla` (Application Owner) → 403; days outside 1–365,
invalid clock-start date, empty reason or no Application selected → 422; any stale `row_version` → 409. The request (`items: [{application_id, row_version}]`) is
all-or-nothing and writes one `application.sla_policy_changed` per Application (before / after days, clock start, reason) under one request ID.
`GET /api/applications/sla-policy/preview` follows the same visibility and role rules and writes nothing. There is no single-Application
SLA endpoint (Spec 0011 implementation record): selecting one Application in the bulk dialog edits one Application.

`GET /api/reports`, report export and `GET /api/audit-events` for an Application Owner (ADR 0027): results are filtered by the Owner's
Application Scope; an explicit out-of-scope `application_id` → 404 (never 403, so existence is not revealed); historical events without
`application_id` are hidden from Owners unless the Owner performed them. Application-related writes (package download, Owner change, SLA setting,
planning fields, application configuration, replay / gate) must record `audit_events.application_id`.

Removed endpoints (404, ADR 0013 / 0014): `POST /api/findings/{id}/assign`, `/api/admin/sync-status`,
`/api/admin/sync`, `/api/admin/jobs`, `/api/admin/jobs/{id}/retry`, `/api/admin/backup`, `/api/admin/audit-chain`,
`/api/admin/holidays`. Bulk `assign` is rejected by the bulk schema (422). Audit-chain verification runs in the Worker
and via CLI `verify-audit-chain`.

## 3. Interaction constraints (plan §12.7)

* Bulk actions may update Owner / responsible display, Business Priority, expected completion, work note and non-lifecycle processing signals. The schema rejects To do / Done writes.
* To do / Done comes only from Spec 0009 scan presence / absence. No page or role gets a manual transition control.
* Replay and security-gate decisions require explicit confirmation and a reason; only Dashboard Admin may submit them.
* Owners: 1–2 per Application, only Dashboard Admin may change them; an Owner cannot edit Owners of their own Application. Entry points: Application configuration and the Findings Application group header (Dashboard Admin only); IT Head and Security Admin see the Owner chips read-only.
* Application SLA settings: Dashboard Admin, IT Head and Security Admin may change per-severity days and the overdue clock-start date, always with a reason, only from "Bulk-edit SLA" in the Findings filter card; they apply to the selected Applications' current To do and future Findings and never rewrite the met / missed outcome of Done Findings. Every role, including Owners, sees the "SLA adjusted" marker read-only (ADR 0024 D13; review rounds 4–5).
* Dashboard Admin and Application Owner may download remediation packages only from Applications / Application Detail. Owners are limited to owned Applications; IT Head and Security Admin do not receive the capability through Findings.
* Application Owner may edit allowed work fields for an owned Application, but cannot access Overview or Findings navigation. Reports & Audit is open to Owners for owned Applications only (ADR 0027): they may filter, view and export there, and gain no write capability (replay, security gate, Owner maintenance, SLA settings and access management stay as above).
* The system may create observations, update scan-driven Finding State, compute SLA and send reminders. It may not grant roles, approve a security gate, change Business Priority or delete audit history.

## 4. Audit of reads

Exports, evidence downloads and sensitive code expansion are written to `audit_events` with filters and
row counts (plan §11.2).

## 5. Required negative tests

For each role × Application pair (in-scope / out-of-scope):

- [ ] Out-of-scope Finding, Scan Run, Application, report or audit event returns no business data; out-of-scope Application in `PUT owners` → 404
- [ ] Out-of-scope rows never appear in lists, Overview, Applications, Reports or exports
- [ ] Removing an Owner revokes their access on the next request (404); adding one grants it immediately
- [ ] Legacy `assignee` / `app_owner` grants, Entra member/owner groups and former assignment grant nothing
- [ ] Application Owner cannot open Overview or Findings; IT Head / Security Admin cannot open Applications
- [ ] Application Owner opens Reports & Audit (ADR 0027): report options, numbers and CSV / PDF contain only owned Applications; requesting another Application's report, export or audit events by `application_id` → 404
- [ ] Application Owner's audit view lists only events on owned Applications and events the Owner performed; other people's sign-in / access events without an Application never appear, and the actor filter offers only actors from that set
- [ ] Only Dashboard Admin can replay, decide a security gate, change Application / Workflow / Owners or manage Auth Gateway
- [ ] Findings Application group header shows the Owner edit control only to Dashboard Admin; IT Head / Security Admin calling `PUT owners` → 403
- [ ] Dashboard Admin, IT Head and Security Admin see "Bulk-edit SLA" in the Findings filter card; no role sees an SLA control in the group header; Application Owner calling `PUT sla-policy` → 403; out-of-scope Application → 404; a bulk request with any out-of-scope or stale item changes nothing
- [ ] Findings and Finding Detail expose no remediation-package action; IT Head / Security Admin cannot call the Application-scoped package endpoint
- [ ] Dashboard Admin can package any Application; Application Owner can package only an owned Application and out-of-scope ids return 404
- [ ] No role can manually set To do / Done
- [ ] Removed Assign / System admin endpoints → 404
- [ ] Dev persona header ignored/refused when `SSCC_ENVIRONMENT` is `uat` or `production`
- [ ] (Spec 0013) IT Head / Security Admin / Application Owner calling any `/api/gateway/users*` account endpoint → 403; no endpoint returns a password or hash
- [ ] (Spec 0013) Dashboard Admin resetting their own password → 422 `use_change_password`; disabling themselves → 422 `cannot_disable_self`; disabling or demoting the last active Dashboard Admin → 422 `last_admin`
- [ ] (Spec 0013) A disabled person's existing session → 401 on the next request; sign-in with the correct password → 403 `account_disabled`
