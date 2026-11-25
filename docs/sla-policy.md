# SLA policy

Implements plan §10. Code: `backend/sscc/findings/sla.py` (deadlines, states), `backend/sscc/findings/holidays.py`
(seed calendar). All deadlines are stored in UTC and shown in **Asia/Hong_Kong (HKT)**.

## 1. Severity and Priority

| Field | Set by | Mutable? | Used for |
|---|---|---|---|
| Scanner Severity | parser, per Observation (`normalized_severity`) | Never (Observation is immutable); the Finding shows the latest (`findings.severity`) | Due date and SLA state (with the Application SLA settings, §2), KPIs, statistics, reminders |
| Priority (P0–P3) | Derived: the Application's Priority setting (`applications.priority_policy`) for the Finding's severity; default Critical P0, High P1, Medium P2, Low P3, Info none. Holders of `set_priority` (平台管理员 always, 管理员 by default) change it per Application through Findings → 批量调整 Priority | Only per Application × severity, never on a single Finding; no reason; each change audited per Application (`application.priority_policy_changed`, before / after) and applied to current To do and future Findings | Card label and card sort only |

Priority is the handling order the Admins set for an Application (ADR 0034 D3). It **never** changes a due date, SLA state, KPI, statistic or
reminder; Finding Detail shows it read-only. The former Business Priority — a triaged severity with per-Finding `priority_changes` that drove SLA,
KPIs and escalation — is retired; the migration drops per-Finding Priority edits and lists the affected Findings in its report.

## 2. Deadlines

Due dates come only from the Finding's severity and the Application SLA settings (`applications.sla_days` / `sla_clock_start`, changed by holders of
`set_application_sla` through Findings → 批量调整 SLA, ADR 0024 D13). Company default:

| Severity | Done within |
|---|---:|
| Critical | 1 HK business day |
| High | 5 HK business days |
| Medium | 15 HK business days |
| Low | 30 HK business days |
| Info | managed as backlog; no mandatory deadline |

**Resolution deadline** = 23:59:59 HKT on the *N*-th HK business day strictly after the clock-start date — the HKT date when the current
Response cycle starts, or the Application's overdue clock start if that is later. Example: first appeared Monday 10:00 HKT, Critical → due Tuesday 23:59:59 HKT; first appeared
Friday → due Monday (or the next business day if Monday is a holiday).

### Clock starts

| Event | Response clock |
|---|---|
| First aggregate presence | starts when any active Scan Series Binding first becomes present (`response_started_at`) |
| Repeated / additional Series presence while To do | keeps the existing start |
| All-clear | ends when every active, previously-present Binding has a newer valid absent snapshot; `done_at` is the last necessary snapshot `completed_at` |
| Appearance after Done | starts a new Response cycle at the reappearing Observation event time |
| Manual upload (ADR 0032 D9) | for presence and all-clear coming from a confirmed manual upload, the event time is the **confirmation time** (`confirmed_at`), not the 测试完成日期; the test date is kept as a fact and only orders snapshots inside the manual Series. A report confirmed weeks after the test therefore does not start overdue. Drafts never start or end a clock |

SAST、Dependency、Secret、DAST、AI Review 与手动上传使用同一口径。PR、Work Item、Priority、合并、部署、Evidence 与例外
都不启动、结束或暂停时钟。

## 3. What moves a due date

* **Severity raised** on a new Observation → the deadline is recomputed from the current clock start with the stricter days; the Finding can
  become overdue immediately and the Owners are re-notified.
* **Severity lowered** → nothing changes: the existing date is never extended.
* **Application SLA changed** → current To do Findings of that Application are re-dated; Done cycles keep the date they closed with.
* **Priority changed** → no effect on any due date, SLA state or reminder.

## 4. SLA states (shown on lists and detail)

| State | Meaning |
|---|---|
| `on_track` | To do, due date more than `SSCC_SLA_DUE_SOON_DAYS`（3 个香港工作日）away |
| `due_soon` | To do, due within 3 HK business days → daily Owner summary |
| `overdue` | To do and past the resolution deadline → same-day notification to the Owners; escalation per §4.1 |
| `met` / `missed` | Done on/before vs after the resolution deadline |
| `none` | Info severity or no active Response cycle |

**Response time** = all-clear `done_at − response_started_at`. An active To do cycle shows Age and never contributes a zero.

### 4.1 Notifications and escalation (ADR 0034 D5, replaces the reporting line of ADR 0031 D11)

| Event | Recipients |
|---|---|
| New Critical / High | The Application's Owners, immediately |
| `due_soon` | The Owners, daily digest |
| `overdue` (day it becomes overdue) | The Owners |
| Still To do `SSCC_ESCALATION_STEP_BUSINESS_DAYS` (default 3) HK business days after becoming overdue | The 管理员 whose data scope covers the Application |

There is no reporting line and no further level. The same Finding is never re-notified without limit: each event is deduplicated per recipient and
window (`notifications.dedupe_key`), and `dedupe_key` includes the level so each level is sent once. Opening a reminder or a page never ends the
Response clock. Priority never selects or suppresses a reminder. A removed Application (ADR 0034 D8) sends no reminders.

## 5. Legacy Risk Accepted data

Older databases may contain Risk Accepted records. They remain auditable and never change Finding State or pause the Response
clock. Spec 0010 does not expose a new Risk Accepted workflow; the v2 approval surface is the Dashboard Admin security gate defined there.

## 6. Hong Kong business-day calendar

* Business day = Monday–Friday, not a HK general holiday, not a company holiday.
* Seed data: HK general holidays for the current and next year from the GovHK gazette
  (`holidays.source = hk_public`). **Verify every year** against
  <https://www.gov.hk/en/about/abouthk/holiday/> — dates of lunar holidays and "day following" substitutions
  change yearly.
* There is no in-product calendar maintenance since ADR 0013 (`/api/admin/holidays` was removed). Existing
  company holidays (`source = company`) are kept; HK general holidays ship in `backend/sscc/findings/holidays.py`
  and are loaded idempotently by `sscc-seed --registry …`. A controlled CLI for company holidays is pending
  (PRD G14); until then a code/registry release is the only path. Changing the calendar does **not** retroactively move
  deadlines already computed. To re-date the To do Findings of an Application after a calendar change, a holder of
  `set_application_sla` re-saves its SLA policy through Findings → 批量调整 SLA (preview first; the save recomputes To do due dates and writes
  `application.sla_policy_changed`). Done Findings are never re-dated.
* `/health/ready` reports a warning when the next 60 days are not covered by any configured holiday year —
  add next year's holidays every **November** (owner: Security/IT; reminder in the operations calendar).
* Black-rainstorm / typhoon-signal-8 closures are **not** automatically excluded; Security/IT may add an
  ad-hoc company holiday on the day.
