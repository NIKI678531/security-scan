# UAT script — SSCC v2 confirmed functional scope

Authority: `docs/PRD.md`, [ADR 0030](../adr/0030-overview-hosts-remediation-board.md), [ADR 0031](../adr/0031-three-roles-configurable-permissions-and-scope.md),
[ADR 0032](../adr/0032-manual-scan-upload-and-pdf-parsing.md), [ADR 0033](../adr/0033-board-in-findings-and-per-person-permissions.md),
[ADR 0034](../adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md) and Specs [0014](../specs/0014-overview-remediation-board.md) /
[0015](../specs/0015-three-roles-configurable-permissions.md) / [0016](../specs/0016-manual-scan-upload.md); Findings, Scan Runs, SLA and
lifecycle steps still follow Spec 0009 / 0010 / 0011.
This script validates only the confirmed v2 scope. It does not validate retired workflow-state or exception features.

Revision 2026-11-24: rewritten for three roles (Dashboard Admin 平台管理员, Admin 管理员, Application Owner 应用负责人), the remediation board on
Overview (Applications page removed) and manual upload. These steps apply once Specs 0014–0016 are implemented; the four-role version
(IT Head / Security Admin / Applications page) is in git history before this revision.
Revision 2026-11-24 (round 2, ADR 0033): the remediation board moved from Overview into the Findings list as per-Application To do | Done
columns; Findings Application filter is multi-select; Overview Application-list counts drill into Findings; Application Owners may upload
by default; permissions can be adjusted per person.
Revision 2026-11-25 (round 3, ADR 0034): Admin scope is only All / Selected applications (no reporting line, no 本人负责 / 本人及下属负责);
Priority is set per Application × severity from 「批量调整 Priority」 and never moves a due date; the selection strip and bulk update are gone;
管理后台 has three tabs (人员 / 应用 / 角色与权限) and Owners are ticked there; Applications are added from Scan Runs or 管理后台 › 应用 and can be
removed and restored; uploads have no test scope or retest type, tool / vendor is optional, Word reports are accepted and the confirm step
lists 「确认后将转为已完成的问题（n）」; Owners may void uploads on their own Applications.
Revision 2026-11-25 (round 4, ADR 0035): no work fields (expected completion, work note, processing) — Finding Detail shows a read-only
「整改状态」 card; Application Owners never get 维护应用配置 / 修改应用负责人 and so have no 管理后台; 管理后台 › 应用 has 「负责人与重要程度」 and
importance orders the Overview Application list by default; Reports & Audit is now Reports with no audit view (audit is still written);
one remediation package per Application with all its To do Findings, no card checkboxes.
Steps that cite ADR 0024 / Spec 0011 layouts (Findings filter card, Bulk-edit SLA, multi-select and lane fold, Reports view) follow
review rounds 5–6 (2026-11-20).

## 0. Preparation

| Item | Done |
|---|---|
| Release tag and UAT URL recorded | ☐ |
| Test users: two Dashboard Admins; Admin A with scope 全部应用; Admin B with scope 指定应用 = Datafabric2 and Gold Bar management system; Application Owner C, sole Owner of Datafabric2; a person who is both Admin (指定应用: one Application) and Owner of another Application; a person with no role and no ownership | ☐ |
| Owners: Intelligence Hub has two Owners; Datafabric2 has only Owner C | ☐ |
| Datafabric2, Intelligence Hub, and Gold Bar management system test data available | ☐ |
| CI/CD/UAT scan-run samples include success, failure, and processing-in-progress cases | ☐ |
| Findings include each severity, overdue and due-soon examples, reopened findings, and GitHub links | ☐ |
| Manual-upload samples: one SARIF 2.1.0 file, one supported JSON (e.g. Trivy), one PDF and one Word (`.docx`) pentest report of a known template, one PDF of an unknown template, one legacy `.doc` file, a manual-entry list; for the same Application and test type a follow-up report that omits one earlier finding and one that re-tests only two of the earlier findings | ☐ |

Record screenshots, request IDs, and audit-event IDs in the result column.

## 1. Authentication, roles and 管理后台

| ID | Step | Expected | Result |
|---|---|---|---|
| AUTH-01 | Sign in as Dashboard Admin | Default page is Overview; navigation shows Overview, Findings, Reports (报告) and the 管理后台 entry with tabs 人员 / 应用 / 角色与权限; no Applications item; no 查看身份 switch | |
| AUTH-02 | Sign in as Admin A (全部应用) | Default page is Overview; Overview, Findings, Reports available with all three Applications; 管理后台 shows only the 应用 tab | |
| AUTH-03 | Sign in as Admin B (指定应用) | Same pages as AUTH-02, but every page, option, number and export contains exactly Datafabric2 and Gold Bar management system; 管理后台 › 应用 lists only those two | |
| AUTH-04 | Sign in as Application Owner C | Default page is Overview; Overview, Findings and Reports show only Datafabric2; no 管理后台 entry and `/gateway` is Not found | |
| AUTH-05 | Sign in as the Admin + Owner person | No view switch; on the Admin-scope Application the Admin permissions apply (listed in 批量调整 Priority / SLA, Owners and importance editable in 管理后台 › 应用), on the owned Application the Owner permissions apply (package and upload, not listed in 批量调整 Priority / SLA, not in 管理后台 › 应用) | |
| AUTH-06 | Sign in as the person with no role and no ownership | Sign-in refused with "account not yet granted"; no session is created | |
| AUTH-07 | IT Head / Security Admin users from before the migration sign in | They now hold Admin with their previous Application scope as 全部应用 or 指定应用; the words IT Head / Security Admin appear nowhere in the UI | |
| AUTH-08 | Admin or Owner calls the 人员 / 角色与权限 (access) APIs directly | Request is denied (403) and audited | |

Steps AUTH-09 to AUTH-16 cover Spec 0013 (ADR 0029, admin-managed passwords, `SSCC_AUTH_MODE=password`).

| ID | Step | Expected | Result |
|---|---|---|---|
| AUTH-09 | Dashboard Admin adds a user in 管理后台 › 人员 with the pre-generated initial password and copies it | Account and initial password are shown once; after closing, the password is not visible anywhere; the person shows "Initial password · set by … · void after …"; admin reminds the user not to reuse the corporate password | |
| AUTH-10 | The new user signs in with the initial password | Login card asks for a new password before any page opens; a password that is too short, contains the account name or is common is refused with the matching message | |
| AUTH-11 | Dashboard Admin reopens the user in 管理后台 | Shows "Changed by the user at …" and the last sign-in time; no password or hash is shown | |
| AUTH-12 | User changes their password from the sidebar | Wrong current password is refused; after success, the user's session in a second browser is signed out, the current one stays | |
| AUTH-13 | Dashboard Admin resets the user's password | User's open sessions end on the next action; the user must set a new password at next sign-in | |
| AUTH-14 | Dashboard Admin changes the user's e-mail | Old account can no longer sign in; new account signs in with the same password; change is audited | |
| AUTH-15 | Dashboard Admin disables, then enables the user | While disabled, sign-in shows "account disabled" and open sessions end; after enabling, roles, scope and ownership are unchanged | |
| AUTH-16 | Review the Sign-in & access audit events for AUTH-09–15 | Every step has an event with request ID; no event contains a password | |

Steps ACC-01 to ACC-15 cover Spec 0015 (ADR 0031 / 0033 / 0034 / 0035).

| ID | Step | Expected | Result |
|---|---|---|---|
| ACC-01 | Open 管理后台 › 角色与权限 | Matrix of permissions × Dashboard Admin / Admin / Application Owner shows the ADR 0034 D2 / ADR 0035 defaults with four view rows (no 查看审计) and no 更新工作字段 row (Admin: ticked 调整 Priority, 调整应用 SLA, 作废一次手动上传, 维护应用配置, 修改应用负责人; Owner: ticked 下载整改包, 上传扫描结果, 作废一次手动上传); the Dashboard Admin column is all ticked and disabled; 权限管理 is locked for Admin and Owner, and 维护应用配置 / 修改应用负责人 are locked unticked in the Owner column | |
| ACC-02 | Untick 下载整改包 for Application Owner and press Save | Saved at once with no reason field and no confirmation dialog; Owner C's next request no longer offers package download and a direct package API call returns 403; the change is written to the audit trail with before / after (checked server-side) | |
| ACC-03 | Untick 上传扫描结果 for Application Owner (ticked by default, ADR 0033), save, then revert | Owner C loses 上传扫描结果 on the next request; after reverting it is back, for the owned Application only | |
| ACC-04 | Untick 查看安全问题 and 查看扫描运行 for Application Owner | The Findings navigation item disappears for Owner C; `/findings` returns Not found; Overview and Reports remain | |
| ACC-05 | In 管理后台 › 人员, change Admin A's scope from 全部应用 to 指定应用 (one Application), then back | The scope control offers only 全部应用 and 指定应用, and there is no 直属上级 field; each save applies at once without a reason; Admin A's pages, options and exports follow the new scope on the next request | |
| ACC-06 | In 管理后台 › 人员, open a person with no role, tick 应用负责人, tick Gold Bar management system in its Application checklist and save | The checklist shows each Application's other Owners; after saving, Gold Bar's group header and Application Detail show the person as Owner; one `application.owners_changed` audit for Gold Bar; the person gets the Owner permissions on Gold Bar on the next request | |
| ACC-07 | For the same person tick Intelligence Hub (already 2 Owners) and save; then open Owner C and untick Datafabric2 (C is its only Owner) and save | Both saves are refused in place, naming the Application and its current Owners (「Intelligence Hub 已有 2 位负责人（…），请先移除一位」 / 「Datafabric2 至少需要 1 位负责人」); nothing changes | |
| ACC-08 | Try to remove your own Dashboard Admin role, disable yourself, and remove the last active Dashboard Admin | All three are refused (`cannot_remove_own_admin_role`, `cannot_disable_self`, `last_admin`) | |
| ACC-09 | Change an Owner from Datafabric2's group header (pencil), then open that person in 管理后台 › 人员 | The 应用负责人 checklist shows the same change: both entries edit the same Owners record | |
| ACC-10 | In 管理后台 › 人员 › Owner C › 功能, look at 维护应用配置 / 修改应用负责人 in the 应用负责人 column, then tick 调整应用 SLA there and save | The two management cells are locked unticked and labelled 「不可授予应用负责人」; 调整应用 SLA is saved at once without a reason; the cell shows 「个人调整」; the person list shows 「个人调整」; Owner C sees 批量调整 SLA for Datafabric2 only and still has no 管理后台; another Owner still cannot; audit `access.person_permissions_changed` with before / after | |
| ACC-11 | For the person who is Admin (指定应用: Application A) and Owner of B, untick 调整 Priority in the 管理员 column only | 批量调整 Priority disappears for this person and the API returns 403 for A; B was never offered; nothing changes for other Admins | |
| ACC-12 | With ACC-10 in place, change the Application Owner role default for 调整应用 SLA on and off, and change 下载整改包 | Owner C keeps the individually adjusted item unchanged; the 下载整改包 change applies to Owner C like every other Owner; 角色与权限 shows 「1 人有个人调整」 | |
| ACC-13 | Press 「恢复角色默认」 for Owner C; also try to tick 权限管理 for any non-Dashboard-Admin person, and 维护应用配置 / 修改应用负责人 for the Application Owner role or an Owner column | The adjustment disappears and Owner C follows the role default again; none of those cells can be ticked and the API returns 422 `permission_locked` | |
| ACC-14 | Remove Owner C from the owned Application, then add them back | While not an Owner, C has no Owner permissions; after being added back the earlier 个人调整 applies again | |
| ACC-15 | As Admin A open 管理后台 › 应用 and press 「负责人与重要程度」 on Gold Bar management system; change importance from 中 to 关键 without touching the Owners and save; then open Gold Bar's group-header Owners pencil | The dialog shows importance (关键 / 高 / 中) above the Owners and has no reason field; after saving, Application Detail shows 关键, the Overview Application list (default sort 重要程度) moves Gold Bar into the 关键 block, and due dates, SLA, Priority and KPIs are unchanged; `application.importance_changed` is written with before / after and no `application.owners_changed`; the group-header Owners dialog has no importance | |

## 2. Overview

| ID | Step | Expected | Result |
|---|---|---|---|
| OVR-01 | Open Overview | The page filter band offers time, Application (multi-select), Owner, severity, and state | |
| OVR-01a | Change the Overview filter, then open Findings and Reports from the navigation | Each page keeps its own filter; none of them picked up the Overview change | |
| OVR-01b | Drill from an Overview KPI cell into Findings, then change the Findings filter | Findings starts from the Overview conditions; going back to Overview shows its filter unchanged | |
| OVR-01c | Open the Application filter, tick and untick items, use Select all / Clear all, then press Cancel, Esc and click outside; reopen and press Apply | Ticks change nothing until Apply; Cancel, Esc and clicking outside discard the draft; with nothing ticked Apply is disabled; after Apply every Overview module (KPI band, risk trend, Application list, AI summary, hotspots, anomalies) contains only the applied Applications; applying all equals no filter; the URL repeats `application_id` | |
| OVR-01d | Drill from Overview into Findings with one Application applied, then with several | Findings opens with exactly the applied Application set in its multi-select (ADR 0033) | |
| OVR-02 | Inspect the page order | Page head → filter → KPI band → Application risk trend · Application list → AI risk summary · Hotspots · Run anomalies; there is no remediation board on Overview (ADR 0033) | |
| OVR-03 | Inspect KPI cards | Nine cells: Critical, High and Medium lead and are highlighted; Low, current To do, overdue count, period Done count, remediation rate, and remediation time per owner follow; there is no Due soon cell | |
| OVR-04 | Change period to month, 14 days, week, and custom | Period Done and trend results follow the selected period | |
| OVR-05 | Inspect trends | New, Done, open, and overdue trends are available by week/month | |
| OVR-06 | Inspect Application List | The default sort is 重要程度: 关键, then 高, then 中, each block by risk score, not-onboarded Applications last; hovering an Application name shows its importance; the other sorts (风险优先 / 待整改最多 / 整改率最低 / 名称) still work; remediation rate and remediation time per owner columns are present; there is no CI/CD/UAT status and no 新增应用 button (ADR 0034 D8) | |
| OVR-06a | Click a severity count (e.g. High) of one Application, then its To do count, its Overdue count and its name | Findings opens filtered to that Application + that severity + To do with the group expanded; To do drills without severity; Overdue adds SLA state Overdue; the name drills to that Application only | |
| OVR-07 | Inspect hotspots | Rule, CVE, component, and type hotspots are available with drill-down links | |
| OVR-08 | Inspect AI risk summary | Summary is based on filtered data and its links open the supporting records | |
| OVR-09 | Supply a run anomaly | Only the anomaly alert is shown on Overview; it links to Findings → Scan Runs | |
| OVR-10 | Inspect the complete Overview page | No Run Health table and no CI/CD/UAT pipeline status cards or table appear | |
| OVR-11 | Open `/applications` | Redirects to Overview; an `application_id` in the old URL becomes the Overview Application filter | |

### 2.1 Remediation board in the Findings list (Spec 0014, ADR 0033)

| ID | Step | Expected | Result |
|---|---|---|---|
| BRD-01 | As Dashboard Admin / Admin A, then Admin B, then Owner C, open Findings with no Application filter | One Application group per Application in scope: three, two and one respectively; each group header still shows Owners (pencil only for holders of 修改应用负责人 — Dashboard Admin and Admins by default, not Owner C), SLA adjusted marker, anomaly tags, severity counts and To do / Done rings | |
| BRD-02 | Inspect an expanded group with the default filter, then set Finding State to To do, then Done | Default shows the To do and Done columns side by side; To do or Done alone shows one full-width column; with ≤ 3 Applications applied every group opens, otherwise only the first | |
| BRD-03 | Use quick views 全部, 严重和高危, 已逾期, 即将到期, 最近完成 | 全部 and 严重和高危 show both columns; 已逾期 and 即将到期 show only To do; 最近完成 shows only Done | |
| BRD-04 | Inspect the To do column, change 卡片排序 (including Priority), expand the column | Compact cards (severity, P0–P3 Priority tag, CVE/Rule, SLA, due or remaining work days, name, 2-line explanation, location, 修复建议 toggle, ID · scanner · run, Detail; no checkbox, no 处理中 tag and no Package button); default order is urgency with severity sub-headings; first five cards then 「展开其余 n 条」; Done shows completions in the selected period, latest first | |
| BRD-05 | Set the severity filter to High, then press 下载整改包（n） in Datafabric2's group header without ticking anything; repeat on Application Detail; call the package API with `finding_ids`; call `POST /api/findings/bulk` | The button is enabled at once and n equals all of Datafabric2's To do Findings; the dialog and the package list every To do Finding of Datafabric2, not only High; Application Detail offers the same package; an Application with no To do shows no package button; generation and download are audited; `finding_ids` → 422; the bulk endpoint does not exist | |
| BRD-06 | Call the package endpoint for an Application outside your scope; untick 下载整改包 for a person and reload | 404 for the outside Application; the person sees no package buttons | |
| BRD-07 | Inspect Finding Detail and Run Detail actions | No remediation-package action is present | |
| BRD-08 | Ingest a valid follow-up scan that still contains the Finding | The card stays in To do | |
| BRD-09 | Complete valid follow-up scans for all active bindings without the Finding | The card moves to Done from scan evidence | |
| BRD-10 | Supply missing data, a failed scan, parse failure or DQ failure instead of a valid result | The Finding does not move to Done; the blocker/status is shown rather than a zero or completion | |
| BRD-11 | Reintroduce a Done fingerprint in a later valid scan | Finding returns to To do and the recurrence is auditable | |
| BRD-12 | Click a group's Application name | Application Detail opens with crumbs 安全问题 › Application: four KPIs, application facts, Owners / 配置应用 (only for holders), run history and the same two columns always open | |
| BRD-13 | Open the Findings Application filter; tick, Cancel, Esc, Apply | Same multi-select behaviour as Overview; only applied Applications have groups; the URL repeats `application_id` | |

## 3. Findings and Scan Runs

| ID | Step | Expected | Result |
|---|---|---|---|
| FND-01 | Filter and sort the Findings list | One filter card at the top: row 1 is time, Application, Owner, severity, state and SLA state; row 2 is search, quick views, Clear filters (shown only when a filter is set), More filters, 批量调整 Priority and Bulk-edit SLA; More filters adds scan type, workflow and first seen. Sort, Expand all and Export sit in the "Finding list" heading row | |
| FND-01a | Inspect concentrated issues | Each Rule/CVE card shows name, Rule/CVE, Application count, To do and overdue counts and the Applications on one line; hovering or keyboard-focusing a card shows the fix and every affected Application; clicking a card filters the list | |
| FND-01b | As Dashboard Admin and Admin, open Bulk-edit SLA; change one Application, then several. As Owner C, look for the control and call the API | Due dates and counts update for every selected Application; one audit event per Application; Owner C sees no Bulk-edit SLA and the API returns 403 | |
| FND-01c | Open Findings at 1280 and 1680 px wide | The first Application group is visible without scrolling | |
| FND-01d | As Admin A open 批量调整 Priority, tick only Datafabric2, change Medium from P2 to P1 and save | The dialog has the Application checklist with quick picks and a severity × P0–P3 table, no reason field; after saving Datafabric2's Medium To do cards show P1 while other Applications' Medium cards stay P2; due dates, SLA states, overdue counts, KPIs and reports are unchanged; one audit event for Datafabric2 with before / after; a Medium Finding first seen on Datafabric2 afterwards also shows P1 | |
| FND-01e | Sort the To do column by Priority; open a Finding Detail as Admin A and as Owner C; as Owner C look for 批量调整 Priority and call the API | Cards order P0 → P3; Finding Detail shows Priority read-only with no edit control for anyone; Owner C has no 批量调整 Priority and the API returns 403 | |
| FND-02 | Open a Finding | Detail shows source (GitHub run or manual upload), location, evidence, lifecycle, SLA and related runs | |
| FND-03 | As Owner C and as Admin A open the same Finding Detail; call `PATCH /api/findings/{id}` | The side card 「整改状态」 shows only the scan-decides note and the read-only Priority: no expected completion, work note, 处理中 or Save; the PATCH call returns 405 | |
| FND-04 | Try to set To do or Done manually | No manual lifecycle control is offered; direct mutation is rejected | |
| FND-05 | Ingest the same fingerprint again | Existing Finding remains To do and occurrence/last-seen information updates | |
| RUN-01 | Open Findings → Scan Runs as Dashboard Admin, then as Owner C | Each Application's latest CI/CD/UAT run time, status, result count, and failure reason are shown; Owner C sees only the owned Application | |
| RUN-02 | Open a processing run | Four stages are shown: receive report, parse, rule process, and write | |
| RUN-03 | Open a run detail | Run metadata, stage result, failure reason, and finding-result trace are available | |
| RUN-04 | Dashboard Admin replays an eligible failed run | Replay is confirmed, audited, and does not duplicate findings | |
| RUN-05 | Admin or Owner attempts replay | Request is denied and audited | |
| RUN-06 | Dashboard Admin records a security-gate decision | Decision and rationale are audited and visible in the relevant run detail | |

### 3.1 Manual upload (Spec 0016)

| ID | Step | Expected | Result |
|---|---|---|---|
| MAN-01 | As Admin A open Findings → Scan Runs → 上传扫描结果; open it again from an Application group | Fields are 应用*, 方式* (PDF / Word 报告, SARIF / JSON 文件, 手工录入), 测试类型*, 工具或厂商（选填）, 测试完成日期*, 版本或 commit（选填）, 备注（选填）; there is no test scope or retest type; the Application list holds only Applications in scope; from a group it is pre-filled | |
| MAN-02 | Upload the SARIF file with Application, test type and test completion date, leaving tool / vendor empty | Accepted; a draft shows parsed rows and counts; nothing appears on Overview, boards, KPIs or reminders before 确认入库 | |
| MAN-03 | Confirm the draft | A Scan Run with source "手动上传" (M-number) appears for that Application; Findings appear with first seen and SLA start = confirmation time; the test date is shown as a fact | |
| MAN-04 | Upload the known-template PDF, edit one extracted row, exclude another, then confirm | Draft rows show the PDF page; the edited value is used; the excluded row is not imported; the original PDF downloads as an attachment with its SHA-256 | |
| MAN-04a | Upload the Word (`.docx`) report and confirm one row; then try the legacy `.doc` file | The `.docx` becomes a draft like a PDF, imports after confirmation and keeps the original with its SHA-256; the `.doc` file is refused | |
| MAN-05 | Upload the unknown-template PDF | While PRD §14.2 D8 is undecided, the PDF is stored as evidence only and the dialog offers manual entry beside it; no AI service is called | |
| MAN-06 | Enter two findings manually (one with a CVE, one with only a title) and confirm | Both import; the one matching an existing GitHub Finding exactly (same asset scope and Rule + Finding + Location) merges into it, the other becomes a new Finding | |
| MAN-07 | Upload the follow-up report for the same Application and test type with a different (or empty) tool / vendor, omitting one earlier finding | Before confirming, 「确认后将转为已完成的问题（1）」 lists that finding; after confirmation it is Done only if no other active Series still reports it; a Finding also reported by a GitHub Series stays To do | |
| MAN-08 | Upload the report that re-tests only two of the earlier findings | 「确认后将转为已完成的问题（n）」 lists every earlier To do finding of that Application + test type that the report does not contain; the uploader can go back or discard; if confirmed, all listed findings turn Done (there is no partial-retest option) | |
| MAN-08a | Confirm a manual entry with no rows, first for an Application + test type that has To do findings, then for one that has none | The first is accepted as 「本次未发现问题」 and its list shows every To do finding of that series; the second cannot be confirmed | |
| MAN-09 | Upload an older report (earlier test completion date) after a newer one for the same Series | It does not overturn the newer result | |
| MAN-10 | Void a confirmed upload without a reason, then with a reason | Without a reason it is refused; with a reason the upload shows "已作废", Findings found only by it leave lists and statistics marked "来源已作废", originals and audit remain; nothing is deleted | |
| MAN-11 | Discard a draft | No data is written; a discard event is audited | |
| MAN-12 | As Owner C (default permissions) open Findings → Scan Runs → 上传扫描结果; call the upload API for another Application; as Admin B upload to an Application outside B's scope | Owner C can upload and confirm for the owned Application only (other Application → 404); Admin B gets 404 | |
| MAN-12a | As Owner C void an upload on Datafabric2 that Admin A made, with a reason; then call void for an upload on another Application | The action is labelled 作废 (not 删除); the Datafabric2 upload shows "已作废" with records, originals and audit kept; the other Application returns 404 | |
| MAN-13 | Upload a file > 50 MB, a ZIP with path traversal, and a PDF with embedded JavaScript | Oversized and traversal uploads are refused; the PDF is parsed without executing scripts or reaching the network | |
| MAN-14 | Dashboard Admin uses 新增应用 in the Findings → Scan Runs card head for an Application with no repository; upload and confirm a pentest report for it | The Application shows "未接入" until the first confirmation, then "已接入（手动）"; it never shows 长时间未运行; it appears in the Findings groups, KPIs and lists for people whose scope covers it | |
| MAN-15 | Generate a remediation package for a manual-source Finding | The package carries the confirmed record and the PDF / Word page reference instead of a SARIF snippet | |

### 3.2 Add, remove and restore Applications (ADR 0034 D8)

| ID | Step | Expected | Result |
|---|---|---|---|
| APP-01 | As Admin A add an Application from 管理后台 › 应用 | It is listed with name, importance, Owners and 未接入; repository and workflows may be empty; audited under Uploads | |
| APP-02 | As Admin B (指定应用) add an Application from Findings → Scan Runs | It appears in Admin B's pages at once and is added to B's 指定应用 list (visible to a Dashboard Admin in 管理后台 › 人员 › Admin B) | |
| APP-03 | As Admin A open the `⋯` menu of Gold Bar management system in Scan Runs and choose 删除应用; confirm | The confirmation shows the number of affected Findings (To do n) and has no reason field; afterwards Gold Bar is gone from every page, filter, KPI, report, export and reminder for every user and collection stops; its Findings, runs, uploads and audit are kept; the removal is audited | |
| APP-04 | As Admin A look for a removed list; as Dashboard Admin open 管理后台 › 应用 › 已删除 and press 恢复 for Gold Bar | Admin A has no 已删除 list; after restoring, Gold Bar returns with its Findings, runs, Owners and statistics; the restore is audited | |
| APP-05 | As Owner C look for 新增应用 and the `⋯` menu; call the add and remove APIs | Neither control is shown; both APIs return 403 | |

## 4. Reports

| ID | Step | Expected | Result |
|---|---|---|---|
| RPT-01 | Dashboard Admin, Admin and Owner open Reports (报告) | The page is named 报告; there is no Reports / Audit switch and no audit view; the page head has CSV and PDF | |
| RPT-02 | Admin B and Owner C open Reports | Application and Owner options list only Applications in their scope; Period comparison and Remediation pace count only those | |
| RPT-03 | Export a report and compare it with the page | Export uses the Reports page filters, timezone, and lifecycle definitions; no KPI band; the toast reads "Export matches the current filters and is audited"; an export event is written to `audit_events` (checked server-side); no snapshot is created | |
| RPT-04 | Look for a snapshot library, snapshot comparison or periods-covered strip | None is present; there is no way to re-download a saved report snapshot | |
| RPT-05 | Query `audit_events` server-side as Dashboard Admin (no audit page) | Role, permission, scope and Owner changes, Application add / remove / restore, configuration, Priority settings per Application, replay, gate, manual upload / confirm / void and other privileged actions are attributable with before / after | |
| RPT-06 | Inspect the Reports view layout at 1440 and 1280 px | Period comparison (8) and Remediation pace (4) form the only row under the filter band | |
| RPT-07 | Check Period comparison and Remediation pace against a manual count; switch the state filter to Done, then To do | Figures match; Done hides the composition and the To do / Overdue rows; To do hides the Done row | |
| RPT-08 | As Owner C, export CSV and PDF, then request another Application by URL/API (report and export `application_id`) | Exports contain only owned Applications and are audited; every out-of-scope request returns 404 | |
| RPT-09 | Look for any audit page, tab or link as Dashboard Admin, Admin A and Owner C; call `GET /api/audit-events` | None exists for anyone (ADR 0035 D4); the API returns 404; meanwhile the actions from earlier steps (Owner, importance, SLA, Priority, package, upload, export) are all present in `audit_events` with an unbroken hash chain | |

## 5. SLA, notifications, data quality, and time

| ID | Step | Expected | Result |
|---|---|---|---|
| POL-01 | Validate Critical/High/Medium/Low findings | Due dates use 1/5/15/30 Hong Kong business days regardless of the Application's Priority setting | |
| POL-02 | Validate a finding three Hong Kong business days before due | It is marked due soon | |
| POL-03 | Validate notifications | Critical/High notify the Owners immediately; due soon goes to the Owners as a daily digest; overdue notifies the Owners on the day | |
| POL-03a | Leave a finding overdue for `SSCC_ESCALATION_STEP_BUSINESS_DAYS` (default 3) Hong Kong business days | The Admins whose scope covers the Application are reminded once; no manager or reporting line is involved; the same level is not re-notified | |
| POL-04 | Ingest a report that fails the data-quality gate | Processing fails closed and no partial lifecycle change occurs | |
| POL-05 | Inspect displayed and exported timestamps | HKT is used consistently | |
| POL-06 | Inspect GitHub data | Links/status are read-only; SSCC does not write to GitHub | |

## 6. Sign-off

| Role | Name | Decision | Date | Notes |
|---|---|---|---|---|
| Dashboard Admin representative |  | Pass / Fail |  |  |
| Admin representative |  | Pass / Fail |  |  |
| Application Owner representative |  | Pass / Fail |  |  |
| 安全负责人 (manual upload and PDF / Word parsing, threat model §2.9) |  | Pass / Fail |  |  |

Exit criteria: all mandatory scenarios pass; no unexplained reconciliation difference remains; Overview contains neither Run Health nor CI/CD/UAT
pipeline status; no draft or voided manual data is counted anywhere; every confirmed upload's 「确认后将转为已完成的问题」 list matched the
Findings that turned Done; a removed Application appears nowhere; all sign-offs are recorded.
