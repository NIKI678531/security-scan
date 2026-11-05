# SLA policy

Implements plan §10. Code: `backend/sscc/findings/sla.py` (deadlines, states), `backend/sscc/findings/holidays.py`
(seed calendar). All deadlines are stored in UTC and shown in **Asia/Hong_Kong (HKT)**.

## 1. Two severity tracks

| Field | Set by | Mutable? | Used for |
|---|---|---|---|
| Scanner Severity | parser, per Observation (`normalized_severity`) | Never (Observation is immutable); the Finding shows the latest | Default ordering before triage |
| Business Priority | Security/IT at triage (`set_priority`) | Yes — every change records old value, new value, reason, actor, time (`priority_changes`) | SLA, KPIs, escalation |

Until a Finding is triaged its **effective priority** is the scanner severity, so the acknowledgement clock
runs from discovery for every Finding.

## 2. Deadlines

| Priority | Acknowledge (triage) within | Remediate within |
|---|---:|---:|
| Critical | 1 HK business day | 1 HK business day |
| High | 3 HK business days | 5 HK business days |
| Medium | 7 HK business days | 15 HK business days |
| Low | 14 HK business days | 30 HK business days |
| Info | managed as backlog | no mandatory deadline |

* **Acknowledgement deadline** = 23:59:59 HKT on the *N*-th HK business day strictly after the HKT date of
  discovery. Example: discovered Monday 10:00 HKT, Critical → due Tuesday 23:59:59 HKT; discovered Friday →
  due Monday (or the next business day if Monday is a holiday).
* **Remediation deadline** = 23:59:59 HKT on the *N*-th HK business day strictly after the remediation clock start date.
  The current remediation-cycle start is persisted in `fix_clock_started_at` so a policy recompute keeps reopened and
  Risk Acceptance-expiry cycles anchored correctly.

### Clock starts

| Finding type | Acknowledgement clock | Remediation clock |
|---|---|---|
| SAST, Dependency, Secret, DAST | first discovery (`first_seen_at`) | first discovery |
| AI Review | first discovery | **Security/IT confirmation** (`confirmed_at`) — plan §10.2 |
| Reopened (any type) | reopen time | reopen time |

## 3. Priority changes

* **Raised** → deadlines are recomputed from the original clock start with the stricter policy. The
  Finding can become overdue immediately; a `priority_raised` notification is sent.
* **Lowered** → deadlines are recomputed but the earlier of old/new is kept: lowering never extends an SLA.
* The system never lowers Business Priority automatically.
* A higher Scanner Severity on a new Observation raises the effective priority of an untriaged Finding and
  triggers re-notification; a lower one changes nothing.

## 4. SLA states (shown on lists and detail)

| State | Meaning |
|---|---|
| `on_track` | Open, due date more than `SSCC_SLA_DUE_SOON_DAYS` (default 3) days away |
| `due_soon` | Open, due within 3 days → `sla_due_soon` notification |
| `overdue` | Open and past the acknowledgement deadline (while untriaged) or the remediation deadline → `sla_overdue` notification, escalation contact copied immediately for Critical/High and after 7 days overdue for Medium/Low |
| `paused` | False Positive, Risk Accepted, Duplicate, Invalidated |
| `met` / `missed` | Closed on/before vs after the remediation deadline |
| `none` | Info priority or no clock started yet (AI Review awaiting confirmation) |

**SLA met rate** = closed Findings with `met` ÷ closed Findings with a remediation deadline, over the trailing
window shown on the page (default 90 days). **MTTR** = mean(closed_at − first_seen_at) for the same set.

## 5. Risk Accepted

Expiry date mandatory. While accepted the SLA is paused. On expiry the system returns the Finding to
**Triage** (status history actor `system`) and recomputes deadlines from that moment; owners are notified
`risk_acceptance_expiring` 14 and 3 days before and `risk_acceptance_expired` on the day.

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
  deadlines already computed; first run `python -m sscc.worker recompute-sla-policy` to review the dry-run,
  then `python -m sscc.worker recompute-sla-policy --apply` only if Security/IT approves the audited recompute.
* `/health/ready` reports a warning when the next 60 days are not covered by any configured holiday year —
  add next year's holidays every **November** (owner: Security/IT; reminder in the operations calendar).
* Black-rainstorm / typhoon-signal-8 closures are **not** automatically excluded; Security/IT may add an
  ad-hoc company holiday on the day.
