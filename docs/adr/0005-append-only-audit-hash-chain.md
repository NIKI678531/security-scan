# ADR 0005 — Append-only audit with a hash chain

* Status: Accepted
* Related: plan §1 (auditors reconstruct every change), §8.3, §11.2, §15; code `backend/sscc/audit/service.py`

## Context

Status, approvals, evidence, exports and replays must be reconstructable for 7 years, and tampering
(including by privileged operators) must be detectable.

## Decision

1. Every write endpoint and worker action emits an `audit_events` row: actor (Entra OID + name), action,
   target, Application, SHA-256 digests of before/after state, details, request ID, client IP.
2. **Hash chain:** `hash = sha256(canonical({prev, ts, fields...}))`. The chain head is stored in
   `sync_state` (`audit_chain_head`) and updated in the same transaction under a row lock, so concurrent
   writers serialise and the chain never forks.
3. **Database enforcement (Azure SQL):** migrations install `INSTEAD OF UPDATE, DELETE` triggers on
   `audit_events`, `status_history`, `priority_changes`, `exception_decisions`, `observation_corrections`
   and on `observations` (all columns except the `finding_id` link). Post-deploy SQL adds `DENY UPDATE/DELETE`
   to the workload identities (`infra/README.md`).
4. `python -m sscc.worker verify-audit-chain` recomputes the chain and reports the first mismatch. It runs in
   the daily consistency check; a break raises a Sev-1 incident (runbook: data leak / abnormal export).
5. Read paths (evidence download, sensitive code expansion, exports) are audited too (plan §11.2).

## Alternatives considered

* **Azure SQL ledger tables** (`LEDGER = ON (APPEND_ONLY = ON)`) — stronger, Microsoft-attested digests.
  Not chosen for MVP because Alembic/SQLite portability and ledger DDL constraints complicate migrations.
  Revisit for production hardening; the hash chain remains useful as an application-level check.

## Consequences

* Audit writes are serialised (one row lock) — acceptable at SSCC's write volume.
* An attacker with DDL rights could drop triggers; DDL is limited to the migrate identity and SQL admin
  group, and SQL auditing (`SQLSecurityAuditEvents` → Log Analytics) records it.
