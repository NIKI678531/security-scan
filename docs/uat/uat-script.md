# UAT script — SSCC v2 confirmed functional scope

Authority: `docs/PRD.md`, `docs/specs/0010-v2-functional-scope-and-page-access.md`, and ADR-0022.
This script validates only the confirmed v2 scope. It does not validate retired workflow-state or exception features.
Steps that cite ADR 0024 / Spec 0011 layouts (Findings filter card, Bulk-edit SLA, Applications multi-select and lane fold, Reports & Audit views)
follow review rounds 5–6 (2026-11-20); Application Owner steps in Reports & Audit follow ADR 0027 .

## 0. Preparation

| Item | Done |
|---|---|
| Release tag and UAT URL recorded | ☐ |
| Test users prepared for Dashboard Admin, IT Head, Security Admin, and Application Owner | ☐ |
| A multi-role user prepared to validate view switching | ☐ |
| Datafabric2, Intelligence Hub, and Gold Bar management system test data available | ☐ |
| CI/CD/UAT scan-run samples include success, failure, and processing-in-progress cases | ☐ |
| Findings include each severity, overdue and due-soon examples, reopened findings, and GitHub links | ☐ |

Record screenshots, request IDs, and audit-event IDs in the result column.

## 1. Authentication and page access

| ID | Step | Expected | Result |
|---|---|---|---|
| AUTH-01 | Sign in as Dashboard Admin | Default page is Overview; Overview, Findings, Applications, Reports & Audit, and Auth Gateway are available | |
| AUTH-02 | Sign in as IT Head | Default page is Overview; Overview, Findings, and Reports & Audit are available; Applications and Auth Gateway are unavailable | |
| AUTH-03 | Sign in as Security Admin | Default page is Overview; Overview, Findings, and Reports & Audit are available; Applications and Auth Gateway are unavailable | |
| AUTH-04 | Sign in as Application Owner | Default page is Applications; navigation shows Applications and Reports & Audit (ADR 0027); only owned Applications and their Findings/details are visible; Overview, Findings, and Auth Gateway are unavailable | |
| AUTH-05 | Sign in as a multi-role user | User can switch among views granted by the assigned roles without receiving additional permissions | |
| AUTH-06 | Dashboard Admin changes a user's role/page bundle in Auth Gateway | Change is audited and takes effect according to session policy | |
| AUTH-07 | Non-Dashboard Admin calls Auth Gateway or configuration APIs directly | Request is denied and audited | |

Steps AUTH-08 to AUTH-15 cover Spec 0013 (ADR 0029, admin-managed passwords, `SSCC_AUTH_MODE=password`).

| ID | Step | Expected | Result |
|---|---|---|---|
| AUTH-08 | Dashboard Admin adds a user in Auth Gateway with the pre-generated initial password and copies it | Account and initial password are shown once; after closing, the password is not visible anywhere; Auth Gateway shows "Initial password · set by … · void after …"; admin reminds the user not to reuse the corporate password | |
| AUTH-09 | The new user signs in with the initial password | Login card asks for a new password before any page opens; a password that is too short, contains the account name or is common is refused with the matching message | |
| AUTH-10 | Dashboard Admin reopens the user in Auth Gateway | Shows "Changed by the user at …" and the last sign-in time; no password or hash is shown | |
| AUTH-11 | User changes their password from the sidebar | Wrong current password is refused; after success, the user's session in a second browser is signed out, the current one stays | |
| AUTH-12 | Dashboard Admin resets the user's password | User's open sessions end on the next action; the user must set a new password at next sign-in | |
| AUTH-13 | Dashboard Admin changes the user's e-mail | Old account can no longer sign in; new account signs in with the same password; change is audited | |
| AUTH-14 | Dashboard Admin disables, then enables the user | While disabled, sign-in shows "account disabled" and open sessions end; after enabling, roles, pages and Scope are unchanged | |
| AUTH-15 | Review the Sign-in & access audit events for AUTH-08–14 | Every step has an event with request ID; no event contains a password | |

## 2. Overview

| ID | Step | Expected | Result |
|---|---|---|---|
| OVR-01 | Open Overview | The page filter band offers time, Application, Owner, severity, and state | |
| OVR-01a | Change the Overview filter, then open Findings, Applications and Reports & Audit from the navigation | Each page keeps its own filter; none of them picked up the Overview change | |
| OVR-01b | Drill from an Overview KPI cell into Findings, then change the Findings filter | Findings starts from the Overview conditions; going back to Overview shows its filter unchanged | |
| OVR-02 | Change filters | All Overview modules use the same filter scope | |
| OVR-03 | Inspect KPI cards | Critical, High and Medium lead and are highlighted; Low, current To do, overdue count, period Done count, remediation rate, and remediation time per owner follow without highlight | |
| OVR-04 | Change period to month, 14 days, week, and custom | Period Done and trend results follow the selected period | |
| OVR-05 | Inspect trends | New, Done, open, and overdue trends are available by week/month | |
| OVR-06 | Inspect Application List | Applications are ordered by importance and risk with drill-down links | |
| OVR-07 | Inspect hotspots | Rule, CVE, component, and type hotspots are available with drill-down links | |
| OVR-08 | Inspect AI risk summary | Summary is based on filtered data and its links open the supporting records | |
| OVR-09 | Supply a run anomaly | Only the anomaly alert is shown on Overview; it links to Findings → Scan Runs | |
| OVR-10 | Inspect the complete Overview page | No Run Health table and no CI/CD/UAT pipeline status cards or table appear | |

## 3. Findings and Scan Runs

| ID | Step | Expected | Result |
|---|---|---|---|
| FND-01 | Filter and sort the Findings list | One filter card at the top: row 1 is time, Application, Owner, severity, state and SLA state; row 2 is search, quick views, Clear filters (shown only when a filter is set), More filters and Bulk-edit SLA; More filters adds scan type, workflow and first seen. Sort, Expand all and Export sit in the "Finding list" heading row; there is no separate list card between the summary and the groups | |
| FND-01a | Inspect concentrated issues | Each Rule/CVE card shows name, Rule/CVE, Application count, To do and overdue counts and the Applications on one line, with no fix line; hovering or keyboard-focusing a card shows the fix and every affected Application; clicking a card filters the list | |
| FND-01b | As Dashboard Admin, IT Head and Security Admin, open Bulk-edit SLA from the filter card; change one Application (select only it), then several | Due dates, overdue and due-soon counts update for every selected Application; one audit event per Application; no Application group header offers an SLA button, and a changed Application shows the read-only "SLA adjusted" marker to every role | |
| FND-01c | Open Findings at 1280 and 1680 px wide | The first Application group is visible without scrolling; selecting Findings shows the bulk bar directly under the "Finding list" heading | |
| FND-02 | Open a Finding | Detail shows source, location, evidence, lifecycle, SLA, work notes, GitHub links, and related runs | |
| FND-03 | Change business priority or add a work note | Change is saved with actor/time and appears in the audit trail | |
| FND-04 | Try to set To do or Done manually | No manual lifecycle control is offered; direct mutation is rejected | |
| FND-05 | Ingest the same fingerprint again | Existing Finding remains To do and occurrence/last-seen information updates | |
| FND-06 | Inspect Findings and Finding Detail actions | No remediation-package action is present | |
| RUN-01 | Open Findings → Scan Runs | Each Application's latest CI/CD/UAT run time, status, result count, and failure reason are shown | |
| RUN-02 | Open a processing run | Four stages are shown: receive report, parse, rule process, and write | |
| RUN-03 | Open a run detail | Run metadata, stage result, failure reason, and finding-result trace are available | |
| RUN-04 | Dashboard Admin replays an eligible failed run | Replay is confirmed, audited, and does not duplicate findings | |
| RUN-05 | Non-Dashboard Admin attempts replay | Request is denied and audited | |
| RUN-06 | Dashboard Admin records a security-gate decision | Decision and rationale are audited and visible in the relevant run detail | |

## 4. Applications

| ID | Step | Expected | Result |
|---|---|---|---|
| APP-01 | Sign in as an Application Owner | Current-work overview is scoped to owned Applications only | |
| APP-01a | Apply one Application, then several, then all in the page filter | The KPI band sums exactly the applied Applications (the same set the board lists); its label reads "Remediation overview · App" for one, "· n applications" for several and has no suffix for all; with only not-onboarded Applications applied it shows `—` | |
| APP-01b | Open the Application filter, tick and untick items, use the tri-state Select all / Clear all, then press Cancel, Esc and click outside; reopen and press Apply | Ticks change nothing on the page until Apply; Cancel, Esc and clicking outside discard the draft; with nothing ticked Apply is disabled with "Select at least one application"; after Apply the button reads "All applications", one or two names, or "n applications", and the KPI band, board, Application list and remediation opportunities contain only the applied Applications; applying all equals no filter; the URL repeats `application_id` | |
| APP-01c | Drill from Applications into Findings with one Application applied, then with several | With one, Findings opens filtered to that Application; with several, Findings opens with all Applications | |
| APP-01d | With two or three Applications applied, then with more than three, inspect the remediation board; use Expand all / Collapse all and each section toggle | There is no Application picker on the board; one section per applied Application, onboarded sections by risk and not-onboarded sections last with "Not onboarded" and Owner chips; with ≤ 3 applied every section opens, otherwise only the first; each section shows To do / Overdue / Done counts and its own Download package, and a package only contains that section's Findings | |
| APP-01e | Expand and collapse lanes in one section, use the severity chips and Overdue only, click a severity KPI cell, then click an Application list row | Each lane first shows one card (most urgent To do, latest Done) and expands per section; severity chips and Overdue only apply to every section; the severity drill opens every section's To do lane; the row click opens and scrolls to that Application's section; Application Detail shows the same board as one always-open section | |
| APP-02 | Inspect the Application list | Latest scan and CI/CD/UAT status are shown for owned Applications | |
| APP-03 | Use the To do/Done board | Findings are grouped by scan-derived two-state lifecycle | |
| APP-04 | Open a Finding from Applications | Same detail content is available within ownership scope | |
| APP-05 | Generate a remediation package for one or more Findings in one owned Application | ZIP contains the confirmed Finding data, location/evidence, remediation guidance, AI prompt, manifest and checksums; generation and download are audited | |
| APP-06 | As IT Head or Security Admin, call the Application-scoped package endpoint directly | Request is denied; no package action is available in Findings | |
| APP-07 | Ingest a valid follow-up scan that still contains the Finding | Applications board keeps the Finding in To do | |
| APP-08 | Complete valid follow-up scans for all active bindings without the Finding | Applications board moves the Finding to Done from scan evidence | |
| APP-09 | Supply missing data, a failed scan, parse failure or DQ failure instead of a valid result | The Finding does not move to Done; the blocker/status is shown rather than a zero or completion | |
| APP-10 | Reintroduce a Done fingerprint in a later valid scan | Finding returns to To do and the recurrence is auditable | |
| APP-11 | Inspect remediation opportunities | Centralized opportunities are derived from the Owner's scoped findings | |
| APP-12 | Open another Owner's Application or package endpoint by URL/API | Access is denied and audited | |
| APP-13 | Dashboard Admin edits Application ownership/configuration | Change is saved and audited | |
| APP-08 | Application Owner attempts configuration change | Request is denied and audited | |

## 5. Reports & Audit

| ID | Step | Expected | Result |
|---|---|---|---|
| RPT-01 | Dashboard Admin, IT Head, and Security Admin open Reports & Audit | Reports and audit records are available; the page head has the Reports / Audit switch and, on Reports, CSV and PDF | |
| RPT-02 | Application Owner opens Reports & Audit from the navigation (ADR 0027) | The page opens; Application and Owner options list only owned Applications; Period comparison and Remediation pace count only owned Applications | |
| RPT-03 | Export a report and compare it with the page | Export uses the Reports page filters, timezone, and lifecycle definitions; the Reports view shows no KPI band; the toast reads "Export matches the current filters and is audited"; an export event appears in the Audit view; no snapshot is created | |
| RPT-04 | Look for a snapshot library, snapshot comparison or periods-covered strip in the Reports view | None is present (removed in review round 6); there is no way to re-download a saved report snapshot | |
| RPT-05 | Query audit history | Role/page changes, configuration, priority, replay, gate, and other privileged actions are attributable | |
| RPT-06 | Inspect the Reports view layout at 1440 and 1280 px | Period comparison (8) and Remediation pace (4) form the only row under the filter band; the Audit view rows are also split 8 : 4; card edges line up and cards in a row have equal height | |
| RPT-07 | Check Period comparison and Remediation pace against a manual count; switch the state filter to Done, then To do | Stacked bars, severity cells, dumbbell rows, remediation rate and days per owner match; Done hides the composition and the To do / Overdue rows; To do hides the Done row; no onboarded Application shows `—` | |
| RPT-08 | As Application Owner, export CSV and PDF, then request another Owner's Application by URL/API (report, export and audit `application_id`) | Exports contain only owned Applications and are audited; every out-of-scope request returns 404 and no business data | |
| RPT-09 | Open the Audit view and filter by 7 / 14 / 30 days, actor, event type and text | No page filter band; event types are only Sign-in & access, Finding work, Packages, Exports, Reminders, Gate & replay; no scan-import rows; 12 rows with "Show 12 more" and "n events · append-only"; Audit activity columns and type bars follow the same filters and offer a data table | |
| RPT-10 | As Application Owner, open the Audit view | Only events on owned Applications and events the Owner performed appear; other Applications' events and other people's sign-in / access events without an Application do not; the actor filter lists only actors from those events | |

## 6. SLA, data quality, and time

| ID | Step | Expected | Result |
|---|---|---|---|
| POL-01 | Validate Critical/High/Medium/Low findings | Due dates use 1/5/15/30 Hong Kong business days | |
| POL-02 | Validate a finding three Hong Kong business days before due | It is marked due soon | |
| POL-03 | Validate notifications | Critical/High notify immediately; due soon notifies Owner daily; overdue notifies Owner and Security Admin | |
| POL-04 | Ingest a report that fails the data-quality gate | Processing fails closed and no partial lifecycle change occurs | |
| POL-05 | Inspect displayed and exported timestamps | HKT is used consistently | |
| POL-06 | Inspect GitHub data | Links/status are read-only; SSCC does not write to GitHub | |

## 7. Sign-off

| Role | Name | Decision | Date | Notes |
|---|---|---|---|---|
| Dashboard Admin representative |  | Pass / Fail |  |  |
| IT Head representative |  | Pass / Fail |  |  |
| Security Admin representative |  | Pass / Fail |  |  |
| Application Owner representative |  | Pass / Fail |  |  |

Exit criteria: all mandatory scenarios pass; no unexplained reconciliation difference remains; Overview contains neither Run Health nor CI/CD/UAT pipeline status; all sign-offs are recorded.
