# RBAC matrix

Implements [ADR 0031](adr/0031-three-roles-configurable-permissions-and-scope.md) / [Spec 0015](specs/0015-three-roles-configurable-permissions.md)
(three roles, configurable permissions and scope rules; 2026-11-24, replaces the four-role page bundles of ADR 0022 / Spec 0010),
[ADR 0030](adr/0030-overview-hosts-remediation-board.md) (Applications page removed), [ADR 0033](adr/0033-board-in-findings-and-per-person-permissions.md)
(board merged into the Findings list with packages there; per-person permission adjustments; Owner may upload by default),
[ADR 0034](adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md) (2026-11-25: Admin decides / Owner executes; Priority per
Application × severity; no bulk update and no reporting line; add / remove Applications; Owners editable in the Admin console),
[ADR 0035](adr/0035-drop-work-fields-and-audit-view-importance-sort-package-per-application.md) (2026-11-25: work fields and `view_audit` removed; Reports & Audit becomes Reports;
`maintain_application` / `maintain_owners` can never be granted to Owners, so Owners have no Admin console; importance edited with the Owners; one remediation package per Application),
[ADR 0032](adr/0032-manual-scan-upload-and-pdf-parsing.md) (manual upload) and [ADR 0014](adr/0014-application-ownership-replaces-assignment.md)
(Owners are the source of responsibility). **Every API checks server-side; hiding a button is never the control** (plan §11.2).

> Status: target model, specs 0014–0016 awaiting approval. Until Spec 0015 ticket 1 ships, the code still enforces the four-role model
> (`backend/sscc/authorization/policy.py` `ROLE_CAPS`, `backend/sscc/domain.py` `ROLE_PAGES`); this file describes the model to implement.

## 1. Roles and scope

| Role | Code | Position (ADR 0034 D1) | Source | Data scope |
|---|---|---|---|---|
| 平台管理员 Dashboard Admin | `dashboard_admin` | Runs the system: accounts, roles, permissions | `user_roles` (Admin console / CLI `sscc-auth set-password --grant-admin` / Entra mapping) | Always all Applications |
| 管理员 Admin | `admin` | Decides what is fixed first and by when (Priority, Application SLA); handles wrongly uploaded results; maintains Applications, their importance and Owners | `user_roles` (Admin console / Entra mapping; migrated from `it_head` and `security_admin`) | Set per person by a Dashboard Admin: `all` (default, includes Applications added later) or `selected` (fixed list) |
| 应用负责人 Application Owner | `application_owner` | Executes: downloads packages, uploads and voids scan results (progress comes only from scans, ADR 0035 D1) | Derived: `application_owners.person_oid` for a non-retired, non-removed Application (1–2 Owners each) | Always `owned` |

* `selected` is a fixed list, except that an Application added by an Admin whose scope is `selected` joins that Admin's list automatically (ADR 0034 D8).
* There is no reporting line and no `people.manager_oid` (ADR 0034 D5).
* Removed Applications (`applications.removed_at` set, ADR 0034 D8) leave every scope, list, filter, statistic, reminder and collection; their
  Findings, Runs, uploads and audit are kept, and only Admin console › 应用 › 已删除 (Dashboard Admin) lists them.
* Resolved on every request: adding / removing an Owner, narrowing a scope, removing an Application or editing a role's permissions takes effect on the next request.
* No custom roles, but **personal adjustments** (ADR 0033 D7): per person × role, a Dashboard Admin may grant or revoke single permissions on top of
  the role default (`person_permission_overrides`). Several roles combine **per (permission × Application)**: allowed on Application A iff some
  assignment's effective permissions (role default ± that person's adjustments for that role) include the permission and A is inside that assignment's scope. There is no active-role switch (`X-SSCC-Role` and `POST /api/me/active-role` are retired).
* Nobody with neither a role nor an owned Application can sign in (`access_not_granted`, Spec 0012).

**No longer grant anything**: `it_head`, `security_admin` (migrated to `admin`), `user_access.pages` (removed), the retired Assignee role,
`user_roles` rows with `role ∈ {assignee, app_owner, auditor}`, the dropped Entra `owner_group_id` / `member_group_id`, and any Finding assignee.

## 2. Permission matrix (defaults)

Dashboard Admin's column is fixed. The Admin and Owner columns are the defaults stored in `role_permission_sets` (ADR 0034 D2); a Dashboard Admin may change
them in Admin console › 角色与权限, and adjust single people in Admin console › 人员 › 功能 (both saved immediately, no reason, audited; adjusted items
keep their value when the role default changes). `manage_access` is locked: it can never be granted to Admin or Owner, by role or by person.
`maintain_application` and `maintain_owners` are locked off for the Owner role (ADR 0035 D2): never granted to it by role or personally, so a person
who only owns Applications has no Admin console. Every other permission can be granted or withdrawn by role or per person and applies only inside
the holder's data scope.

| Permission | Dashboard Admin | Admin | Application Owner | Endpoints / surface |
|---|:---:|:---:|:---:|---|
| `view_overview` | ✔ | ✔ | ✔ | `GET /api/overview*`, `GET /api/applications/{id}` (Application Detail) |
| `view_findings` | ✔ | ✔ | ✔ | `GET /api/findings*` incl. the two-column groups and lanes |
| `view_scan_runs` | ✔ | ✔ | ✔ | `GET /api/scan-runs*`, manual upload file download |
| `view_reports` | ✔ | ✔ | ✔ | `GET /api/reports*`, CSV / PDF export |
| ~~`view_audit`~~ | | | | Removed (ADR 0035 D4): no audit page; `GET /api/audit-events` → 404. Audit is still written |
| ~~`update_work_fields`~~ | | | | Removed (ADR 0035 D1) with the work fields; `PATCH /api/findings/{id}` → 405 |
| `download_remediation_package` | ✔ | ✔ | ✔ | Findings list group header and Application Detail "下载整改包（n）" — one package per Application with all its To do Findings; `POST /api/applications/{id}/remediation-package` (no `finding_ids`) |
| `set_priority` | ✔ | ✔ | — | Findings filter card "批量调整 Priority"; `PUT /api/applications/priority-policy` (Application × severity → P0–P3) |
| `set_application_sla` | ✔ | ✔ | — | Findings filter card "批量调整 SLA"; `PUT /api/applications/sla-policy` |
| `upload_scan_results` | ✔ | ✔ | ✔ (ADR 0033) | Findings › 扫描运行 "上传扫描结果"; `/api/manual-uploads*` |
| `void_manual_upload` | ✔ | ✔ | ✔ (ADR 0034) | Manual Run Detail "作废"; `POST /api/scan-runs/{id}/void` |
| `replay` | ✔ | — | — | `POST /api/scan-runs/{id}/replay` |
| `decide_security_gate` | ✔ | — | — | `POST /api/security-gates/{id}/decision` |
| `maintain_application` | ✔ | ✔ | never (locked) | `POST /api/applications` (新增应用: Findings › 扫描运行 title row, Admin console › 应用), `PATCH /api/applications/{id}` (configuration incl. importance: Application Detail "配置应用", Admin console › 应用 "负责人与重要程度"), `POST /api/applications/{id}/remove` (删除应用: Scan Runs row "⋯", Admin console › 应用); setting a GitHub-sourced Application to onboarded stays Dashboard Admin only (ADR 0025 D1) |
| `maintain_owners` | ✔ | ✔ | never (locked) | `PUT /api/applications/{id}/owners` (Findings group header, Application Detail, Admin console › 应用 "负责人与重要程度"); per person in Admin console › 人员 (`manage_access`) |
| `manage_access` | ✔ (locked) | never | never | Admin console 人员 / 角色与权限: `/api/gateway/users*`, `/api/gateway/roles*`; restoring a removed Application (`POST /api/applications/{id}/restore`, Admin console › 应用 › 已删除) |
| change own password | ✔ | ✔ | ✔ | `POST /api/auth/password` (any signed-in person, `password` mode only; Spec 0013) |

Pages derive from permissions: Overview ← `view_overview`; Findings ← `view_findings` or `view_scan_runs` (only the granted view is shown);
Reports (报告) ← `view_reports`. Home is Overview when visible, otherwise the first visible page. Admin console (Dashboard Admin and Admin only): 人员 and
角色与权限 ← `manage_access`; 应用 ← `maintain_application` or `maintain_owners`, listing only Applications inside that permission's scope.

No permission can write Finding `To do / Done`. Priority (P0–P3) is derived from the Application's Priority setting and the Finding's severity;
no permission sets it on a single Finding, and it never changes a due date, SLA, KPI, statistic or reminder (ADR 0034 D3).

## 3. Rules and errors

* **Object access**: an object whose Application is outside every view scope of the caller → 404 (existence is not revealed); visible but the
  required permission is missing on that Application → 403.
* **Audit**: every write is still audited (append-only, hash-chained); no page or API shows audit events (ADR 0035 D4, `GET /api/audit-events` → 404).
* **Reports**: options, numbers and exports limited to the `view_reports` scope; an explicit out-of-scope `application_id` → 404.
* **Remediation package**: one Application per request, containing all its current To do Findings regardless of page filters; `finding_ids` → 422,
  no To do → 422 `package_empty`; scope re-checked at generation; download audited with `application_id`, Finding list and checksums.
* **Manual upload**: the chosen Application must be inside the `upload_scan_results` scope (else 404); drafts are visible to the uploader and other
  holders of `upload_scan_results` on that Application; void requires `void_manual_upload` on that Application and a reason.
* **Admin console**: `PUT /api/gateway/users/{oid}/access` (roles; Admin scope rule `all` / `selected`; `owned_application_ids` for the
  Application Owner role, written to `application_owners`), `PUT /api/gateway/users/{oid}/permissions` (personal adjustments),
  `PUT /api/gateway/roles/{role}/permissions` — no reason, no confirmation, `row_version` required, audited before / after
  (`access.changed` plus one `application.owners_changed` per Application whose Owners changed, `access.person_permissions_changed`,
  `access.role_permissions_changed`). Errors: `cannot_remove_own_admin_role`, `cannot_disable_self`, `role_not_held`, `last_admin`,
  `role_locked` (dashboard_admin), `permission_locked` (`manage_access`; `maintain_application` / `maintain_owners` for the Owner role), `scope_rule_invalid` (Admin scope other than `all` / `selected`),
  `selected_requires_applications`, `owners_full` (an Application would get a third Owner), `owners_empty` (an Application would be left without
  an Owner) — the two Owner errors name the Application and its current Owners and nothing is saved; stale → 409.
* **Admin console › 应用**: lists only Applications inside the caller's `maintain_application` / `maintain_owners` scope; add, remove and importance
  need `maintain_application`, Owner edits need `maintain_owners`, both per Application; the row button "负责人与重要程度" shows each part read-only
  without its permission; the 已删除 list and restore need `manage_access`. Importance changes are audited `application.importance_changed`.
* `PUT /api/applications/{id}/owners`: Application or person not visible → 404; caller without `maintain_owners` on that Application → 403; empty, more than two,
  duplicate or unknown person → 422; stale `row_version` → 409. Audit `application.owners_changed`.
* `PUT /api/applications/priority-policy`: `{critical, high, medium, low}` → `P0`–`P3` for one or more Applications (Info has none);
  `set_priority` is required on every listed Application — invisible → 404, visible without the permission → 403, and nothing changes; a value
  outside P0–P3 or no Application → 422; any stale `row_version` → 409. No reason; one `application.priority_policy_changed` (before / after) per
  Application under one request ID. Applies to current To do and future Findings; never changes a due date.
* `PUT /api/applications/sla-policy`: any Application outside the caller's `set_application_sla` scope → 404 if invisible, 403 if visible without
  the permission; days outside 1–365, invalid clock-start date, empty reason or no Application → 422; any stale `row_version` → 409. All-or-nothing,
  one `application.sla_policy_changed` per Application under one request ID.
* `POST /api/applications/{id}/remove`: invisible → 404, visible without `maintain_application` → 403; stale `row_version` → 409; no reason;
  sets `removed_at` / `removed_by`, deletes nothing; audit `application.removed`. `POST /api/applications/{id}/restore`: `manage_access` only
  (others → 404, a removed Application is visible nowhere else); audit `application.restored`.
* `PATCH /api/findings/{id}` is removed (405): no Finding field is human-editable (ADR 0035 D1).
* Application-related writes (package, Owners, importance, Priority, SLA, configuration, add / remove / restore, replay / gate, manual upload /
  confirm / void) must record `audit_events.application_id`.

Removed endpoints (404): `POST /api/me/active-role`, `GET /api/applications/remediation-dashboard` (ADR 0030 / 0031),
`POST /api/findings/bulk`, `PUT /api/gateway/users/{oid}/manager` (ADR 0034), `GET /api/audit-events` (ADR 0035), and from ADR 0013 / 0014:
`POST /api/findings/{id}/assign`, `/api/admin/sync-status`, `/api/admin/sync`, `/api/admin/jobs`, `/api/admin/jobs/{id}/retry`,
`/api/admin/backup`, `/api/admin/audit-chain`, `/api/admin/holidays`.

## 4. Interaction constraints (plan §12.7)

* There is no bulk Finding update (ADR 0034 D4) and no human-editable Finding field (ADR 0035 D1). To do cards have no checkboxes; the group header
  "下载整改包（n）" downloads all To do Findings of that Application and is hidden without `download_remediation_package` or without To do.
  Bulk changes exist only per Application: Priority and SLA from the Findings filter card.
* To do / Done comes only from Spec 0009 scan presence / absence, including manual scan series (ADR 0032). No page or role gets a manual transition control.
* Replay, security-gate decisions and voiding a manual upload require explicit confirmation and a reason. Removing an Application requires
  confirmation (showing the affected Finding count) but no reason.
* Owners: 1–2 per Application, changed by holders of `maintain_owners` (Dashboard Admin and Admin; never the Owner role) per Application, or per
  person in Admin console › 人员 — the same `application_owners` data. The Owner role cannot be removed except by changing ownership.
* Every role sees the read-only "SLA adjusted" marker and each card's Priority; only `set_application_sla` / `set_priority` holders see
  "批量调整 SLA" / "批量调整 Priority".
* The system may create observations, update scan-driven Finding State, compute SLA and send reminders (Owners on the overdue day, then the Admins
  whose scope covers the Application, ADR 0034 D5). It may not grant roles, change role permissions, approve a security gate, change an
  Application's Priority setting or importance, confirm a manual draft or delete audit history.
* Importance (关键 / 高 / 中) only orders the Overview Application list by default (ADR 0035 D3); it never changes SLA, due dates, Priority, KPIs or reminders.

## 5. Audit of reads

Exports, evidence downloads, manual upload file downloads and sensitive code expansion are written to `audit_events` with filters and row counts (plan §11.2).

## 6. Required negative tests

For each role × scope rule × Application pair (in-scope / out-of-scope):

- [ ] Out-of-scope Finding, Scan Run, manual upload, Application or report returns no business data (404); `GET /api/audit-events` → 404 for everyone
- [ ] Out-of-scope rows never appear in Overview, Findings groups and lanes, Scan Runs, Reports or exports
- [ ] Removing an Owner or narrowing a scope revokes access on the next request; adding grants it immediately
- [ ] Admin scope rule other than `all` / `selected` → 422 `scope_rule_invalid`; `PUT /api/gateway/users/{oid}/manager` → 404
- [ ] An Admin with `selected` scope who adds an Application sees it at once (added to the list); an Admin with `all` sees Applications added later
- [ ] Admin (`selected` = A) + Owner of B: `set_priority` allowed on A, 403 on B; both visible; no active-role switch exists
- [ ] Removing `view_findings` and `view_scan_runs` from Owner hides Findings in navigation and `/api/findings` is refused
- [ ] Owner uploads and voids by default only for owned Applications; others → 404; an Owner whose `void_manual_upload` is withdrawn personally → 403
- [ ] `update_work_fields` / `view_audit` are unknown permissions (422 `unknown_permission`); `PATCH /api/findings/{id}` → 405 for everyone
- [ ] A personal adjustment applies only within that role assignment's scope and only to that person; it survives a later change of the role default
- [ ] Personal adjustment of `manage_access` → 422 `permission_locked`; adjusting a role the person never held → 422 `role_not_held`; granting `maintain_application` or `maintain_owners` to the Owner role or personally to an Owner → 422 `permission_locked`
- [ ] `PUT /api/gateway/roles/dashboard_admin/permissions` → 422 `role_locked`; adding `manage_access` to Admin or Owner → 422 `permission_locked`
- [ ] Revoking the last active Dashboard Admin → 422 `last_admin`; revoking one's own Dashboard Admin role → 422 `cannot_remove_own_admin_role`
- [ ] A person who only owns Applications has no Admin console entry, `/gateway` is a 404 page and `GET /api/applications?manage=true` → 403
- [ ] Finding Detail, Run Detail and To do cards expose no remediation-package action; Findings group headers and Application Detail do for holders of `download_remediation_package`; a package contains all To do Findings of that one Application whatever the page filters; `finding_ids` → 422
- [ ] Only `maintain_owners` holders see the Owner edit control (Application Detail, Findings group header, Admin console › 应用); others calling `PUT owners` → 403
- [ ] Owners via Admin console › 人员: non-`manage_access` caller → 403; a third Owner → 422 `owners_full`, leaving an Application without Owner → 422 `owners_empty`, nothing saved; a valid save writes `application_owners` and one `application.owners_changed` per changed Application, visible at once in the Findings group header
- [ ] Only `set_priority` holders see "批量调整 Priority"; others calling `PUT /api/applications/priority-policy` → 403 (404 if invisible); a request with any out-of-scope or stale Application changes nothing; a saved change re-labels current To do and new Findings of that Application and moves no due date, SLA state, KPI or reminder
- [ ] `PATCH /api/findings/{id}` → 405; `POST /api/findings/bulk` → 404; Finding Detail shows Priority read-only and no work fields
- [ ] Importance change without `maintain_application` on that Application → 403 (404 if invisible); a saved change writes `application.importance_changed` and reorders only the Overview Application list
- [ ] Only `set_application_sla` holders see "批量调整 SLA"; others calling `PUT sla-policy` → 403; a bulk request with any out-of-scope or stale item changes nothing
- [ ] `POST /api/applications/{id}/remove` without `maintain_application` → 403 (404 if invisible); after removal the Application and its Findings appear in no page, filter, statistic, export or reminder and ingestion skips it; Findings, Runs, uploads and audit remain
- [ ] `POST /api/applications/{id}/restore` by anyone without `manage_access` → 404; a restore brings the Application back with its history; both actions audited (`application.removed` / `application.restored`)
- [ ] Admin console › 应用 is reachable with `maintain_application` or `maintain_owners` only (Dashboard Admin / Admin), and lists only Applications inside that scope; 人员 / 角色与权限 stay `manage_access` only
- [ ] Manual drafts never affect KPIs, board, lists or reminders before confirmation; void without `void_manual_upload` → 403
- [ ] No role can manually set To do / Done
- [ ] An overdue Finding notifies its Owners on the overdue day and, after `SSCC_ESCALATION_STEP_BUSINESS_DAYS` HK business days still To do, only the Admins whose scope covers its Application; neither level is sent twice
- [ ] Legacy `it_head` / `security_admin` / `assignee` / `app_owner` grants and Entra member/owner groups grant nothing after migration
- [ ] Removed endpoints → 404
- [ ] Dev persona header ignored/refused when `SSCC_ENVIRONMENT` is `uat` or `production`
- [ ] (Spec 0013) non-`manage_access` callers on `/api/gateway/*` → 403; no endpoint returns a password or hash
- [ ] (Spec 0013) Dashboard Admin resetting their own password → 422 `use_change_password`; disabling themselves → 422 `cannot_disable_self`
- [ ] (Spec 0013) A disabled person's existing session → 401 on the next request; sign-in with the correct password → 403 `account_disabled`
