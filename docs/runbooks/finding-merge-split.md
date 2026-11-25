# Runbook: Finding merge and split

**When:** the fingerprint produced two Findings for one problem (merge) or one Finding for two problems
(split). Most common for AI Review findings (semantic signatures) and code moved across files.
**Who:** Security Admin only (`merge_split` capability). Application Owners request it via a comment.
Plan §7.3: the system only *suggests* duplicates; people decide; full history is kept on both sides.

## Merge (A is a duplicate of primary P)

Preconditions: same Application; P is not Duplicate/Invalidated; the problems share root cause **and**
remediation. For DAST, never merge across environments — use a `related` link instead (plan §7.4).

1. Finding A → *Merge into…* → choose P, reason (≥ 10 chars), confirm (`POST /api/findings/{A}/merge`).
2. Result: A → status `duplicate`, `duplicate_of = P`; A's Observations re-linked to P (each re-link recorded
   as an `observation_corrections` row `relinked`); `finding_links` `merge` A→P; audit event; future
   Observations with A's fingerprint attach to P.
3. P keeps its own due date, which comes only from its severity and the Application SLA settings; Priority follows the Application's
   Priority setting and cannot be set on P (ADR 0034 D3). If A had an earlier deadline, record it in the merge reason.

## Split (Finding F actually contains two problems)

1. Finding F → *Observations* → select the Observations that belong to the second problem → *Split* → new
   title + reason (`POST /api/findings/{F}/split`).
2. Result: new Finding N (status New → triage normally) with the selected Observations re-linked
   (`relinked` corrections), `finding_links` `split` F→N, audit event. F keeps its history.
3. Future Observations still match F's fingerprint; if they belong to N, repeat the split or raise a fingerprint
   improvement (ADR 0004) — record the case for the UAT duplicate/merge/split ratio.

## Undo

There is no delete. To reverse a merge, split the re-linked Observations from P back into a new Finding and
mark the obsolete one Invalidated with reason "merge reversed (<audit event id>)".

## Verify

Both Findings show the link in *History*; observation counts add up (`SELECT finding_id, COUNT(*) FROM
observations WHERE id IN (...) GROUP BY finding_id`); audit events present.
