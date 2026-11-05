# Runbook: Access request and leaver revocation

Global roles and scoped auditors are granted through **Entra group membership** (preferred) or explicit `user_roles`
grants (exceptions, recorded with `granted_by`). **Application Owners** (1–2 per Application) are set by a Security
Admin on the Applications page (`PUT /api/applications/{id}/owners`, audited) — not through Entra groups (ADR-0014).
The Assignee role is retired. SSCC never manages passwords. Owners are scoped to their Application(s) only.

## Access request

| Requested role | Approver | How granted |
|---|---|---|
| Security Admin | Security/IT Product Owner | Add to the `sscc-security-admin-<env>` group |
| Management / Auditor (global) | Security/IT Product Owner | Add to `sscc-auditor-<env>` |
| Management / Auditor (one Application) | Application business owner + Security/IT | Add to the Application's auditor group |
| Application Owner | Application business owner + Security/IT | Security Admin edits the Application's Owners (max 2; the person must have signed in once so they exist in `people`, or be listed in the Registry `owners`) |

Steps:

1. Ticket with requester, role, Application(s), business justification, approver.
2. Approver confirms in the ticket; Platform/IT (or the group owner) adds the user to the group.
3. User signs in to SSCC; verify `GET /api/me` / profile menu shows the expected role and Application scope.
4. Group membership changes appear on the next token (sign-out/in or within the token lifetime ≤ 1 h). Owner
   changes take effect on the next request.

Explicit grants (`user_roles`) are only for temporary or exceptional cases; they are audited and reviewed
monthly.

## Leaver / mover

1. HR/IT offboarding disables the Entra account → SSCC access ends at token expiry (≤ 1 h); sessions cannot
   refresh.
2. Within 1 business day: remove the user from all SSCC groups; revoke any explicit `user_roles` grants
   (`revoked_at`, audited).
3. If the leaver was an Application Owner: Applications → Owners cell → replace them (an Application must keep
   1–2 Owners; audited as `application.owners_changed`). Pending exception requests by the leaver: decide or withdraw.
4. If the leaver was an escalation contact or notification recipient, update the Application (Edit…).
5. Movers (change of team): same as leaver for the old Application, access request for the new one.

## Periodic review (monthly)

Export group memberships for all SSCC groups, `user_roles` grants and Application Owners (Applications →
Owner remediation workload); owners confirm; remove stale entries.
Record the review in the audit trail (Reports & Audit → attach export to the review ticket).
