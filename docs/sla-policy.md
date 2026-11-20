# SLA policy

Implements plan §10. Code: `backend/sscc/findings/sla.py` (deadlines, states), `backend/sscc/findings/holidays.py`
(seed calendar). All deadlines are stored in UTC and shown in **Asia/Hong_Kong (HKT)**.

## 1. Two severity tracks

| Field | Set by | Mutable? | Used for |
|---|---|---|---|
| Scanner Severity | parser, per Observation (`normalized_severity`) | Never (Observation is immutable); the Finding shows the latest | Default ordering before triage |
| Business Priority | Dashboard Admin、IT Head or Security Admin through Findings (`set_priority`) | Yes — every change records old value, new value, reason, actor, time (`priority_changes`) | SLA, KPIs, escalation |

Until a Finding is triaged its **effective priority** is the scanner severity, so the single response clock
can be assigned a deadline immediately when the problem first appears.

## 2. Deadlines

| Priority | Done within |
|---|---:|
| Critical | 1 HK business day |
| High | 5 HK business days |
| Medium | 15 HK business days |
| Low | 30 HK business days |
| Info | managed as backlog; no mandatory deadline |

**Resolution deadline** = 23:59:59 HKT on the *N*-th HK business day strictly after the HKT date when the current
Response cycle starts. Example: first appeared Monday 10:00 HKT, Critical → due Tuesday 23:59:59 HKT; first appeared
Friday → due Monday (or the next business day if Monday is a holiday).

### Clock starts

| Event | Response clock |
|---|---|
| First aggregate presence | starts when any active Scan Series Binding first becomes present (`response_started_at`) |
| Repeated / additional Series presence while To do | keeps the existing start |
| All-clear | ends when every active, previously-present Binding has a newer valid absent snapshot; `done_at` is the last necessary snapshot `completed_at` |
| Appearance after Done | starts a new Response cycle at the reappearing Observation event time |

SAST、Dependency、Secret、DAST 与 AI Review 使用同一口径。PR、Work Item、Triage、合并、部署、Evidence 与例外
都不启动、结束或暂停时钟。

## 3. Priority changes

* **Raised** → deadlines are recomputed from the current Response cycle start with the stricter policy. The
  Finding can become overdue immediately; a `priority_raised` notification is sent.
* **Lowered** → deadlines are recomputed but the earlier of old/new is kept: lowering never extends an SLA.
* The system never lowers Business Priority automatically.
* A higher Scanner Severity on a new Observation raises the effective priority of an untriaged Finding and
  triggers re-notification; a lower one changes nothing.

## 4. SLA states (shown on lists and detail)

| State | Meaning |
|---|---|
| `on_track` | To do, due date more than `SSCC_SLA_DUE_SOON_DAYS`（3 个香港工作日）away |
| `due_soon` | To do, due within 3 HK business days → daily Owner summary |
| `overdue` | To do and past the resolution deadline → same-day Owner + Security Admin notification; configured escalation may include the Owner's manager and IT Head |
| `met` / `missed` | Done on/before vs after the resolution deadline |
| `none` | Info priority or no active Response cycle |

**Response time** = all-clear `done_at − response_started_at`. An active To do cycle shows Age and never contributes a zero.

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
  deadlines already computed. To re-date the To do Findings of an Application after a calendar change, Security/IT
  re-saves its SLA policy through Findings → 批量调整 SLA (preview first; the save recomputes To do due dates and writes
  `application.sla_policy_changed`). Done Findings are never re-dated.
* `/health/ready` reports a warning when the next 60 days are not covered by any configured holiday year —
  add next year's holidays every **November** (owner: Security/IT; reminder in the operations calendar).
* Black-rainstorm / typhoon-signal-8 closures are **not** automatically excluded; Security/IT may add an
  ad-hoc company holiday on the day.
