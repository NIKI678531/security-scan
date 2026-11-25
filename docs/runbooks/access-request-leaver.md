# Runbook: Access request and leaver revocation

Dashboard Admin、IT Head and Security Admin roles are granted through Auth Gateway / Entra mapping or explicit audited
`user_roles` grants. **Application Owners** (1–2 per Application) are set by Dashboard Admin on the Applications page
(`PUT /api/applications/{id}/owners`, audited), not through Entra groups. The Assignee role is retired. SSCC never manages
passwords. Owners are scoped to their Application(s) and Applications page only.

## Access request

| Requested role | Approver | How granted |
|---|---|---|
| Dashboard Admin | Security/IT Product Owner | Assign Dashboard Admin in Auth Gateway |
| IT Head | Dashboard Admin + Security/IT Product Owner | Assign IT Head page bundle and Application Scope in Auth Gateway |
| Security Admin | Dashboard Admin + Security/IT Product Owner | Assign Security Admin page bundle and Application Scope in Auth Gateway |
| Application Owner | Application business owner + Dashboard Admin | Dashboard Admin edits the Application's Owners (max 2; person exists in `people` or Registry `owners`) |

Steps:

1. Ticket with requester, role, Application(s), business justification, approver.
2. Approver confirms in the ticket; Dashboard Admin applies the role, page bundle and Application Scope in Auth Gateway, or updates Owners in Applications.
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

Export Auth Gateway role / page / Scope mappings, `user_roles` grants and Application Owners; owners confirm and stale entries are removed.
Record the review in the review ticket with the export attached. There is no audit page since ADR 0035; pull `audit_events` server-side
(Dashboard Admin, read-only SQL) for Owner, importance and permission changes in the period.
