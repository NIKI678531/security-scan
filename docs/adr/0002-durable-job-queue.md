# ADR 0002 — Durable job queue in the database (transactional outbox)

* Status: Accepted
* Related: plan §4 (Ingestion Queue), §5.2 (idempotent, replayable), §4.1 (Service Bus *or* Storage Queue)

## Context

Webhook handling must only verify, record and enqueue (plan §5.2.2). Downloads and parsing run asynchronously,
must be retried, dead-lettered and replayed by administrators, and every step must be idempotent. Scale is
modest (target ≥ 1,000 runs/day, plan §19.4).

## Decision

* The `jobs` table is the **source of truth** for work: `kind`, `payload`, `dedupe_key`, `status`
  (`pending|running|done|dead`), `attempts`, `available_at`, `locked_until`, `last_error`.
* Enqueueing happens in the **same transaction** as the state change that causes it (webhook delivery
  record, replay audit event, run registration) — no lost or phantom jobs.
* Workers claim jobs with a lease (`locked_until`); expired leases are re-claimed. Exponential back-off up to
  `SSCC_JOB_MAX_ATTEMPTS`, then `dead` (dead-letter), surfaced on the Scan Runs page and in alerts.
* `dedupe_key` (e.g. `ingest_run:<repo>:<run>:<attempt>`) makes duplicate webhooks / reconciliation hits no-ops.
* `SSCC_QUEUE_BACKEND=azure` adds an Azure Storage Queue message per job as a **wake-up signal only**; the
  worker still claims from the table. Losing a queue message only delays work until the next poll.

## Consequences

* No dual-write problem between DB and broker; replay = insert a job.
* Throughput bounded by SQL row locking — ample for the target scale; revisit (Service Bus sessions) if
  sustained load exceeds ~50 jobs/s.
* Operational visibility via SQL (`SELECT status, count(*) FROM jobs GROUP BY status`) and the `jobs.backlog`
  log event (alerts).
