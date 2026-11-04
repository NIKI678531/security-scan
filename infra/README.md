# SSCC infrastructure (Azure, Bicep)

One resource group per environment (`rg-sscc-dev`, `rg-sscc-uat`, `rg-sscc-prod`). Each gets its own database,
storage account, Key Vault, Entra app registrations and GitHub App webhook secret. Test data never goes to
production (plan §4.2).

```
infra/
├── main.bicep                    # composition root
├── modules/
│   ├── network.bicep             # VNet: delegated ACA subnet + private-endpoint subnet
│   ├── privateDns.bicep          # privatelink zones for SQL, Blob, Queue, Key Vault
│   ├── privateEndpoint.bicep     # generic PE + DNS zone group
│   ├── monitoring.bicep          # Log Analytics + workspace-based Application Insights
│   ├── identities.bicep          # user-assigned MIs: api, worker, web, migrate
│   ├── registry.bicep            # ACR (admin disabled) + AcrPull grants
│   ├── keyvault.bicep            # Key Vault (RBAC, purge protection, private) + Secrets User grants
│   ├── storage.bicep             # sscc-artifacts / sscc-exports / sscc-ingestion queue, lifecycle, PEs
│   ├── sql.bicep                 # Entra-only Azure SQL, PITR + LTR (7y yearly), auditing, Defender, PE
│   ├── containerApps.bicep       # environment, web (external), api (internal), worker, migrate job
│   └── alerts.bicep              # metric + log alerts (plan §17.3)
└── parameters/{dev,uat,prod}.bicepparam
```

## Topology decisions

| Decision | Choice | Why |
|---|---|---|
| Public entry point | **web** app only (external ingress). nginx serves the SPA and proxies `/api/*` and `/health/*` to the API | Same origin: no CORS surface, one TLS endpoint, one place for security headers and IP restrictions |
| API ingress | **internal** (`external: false`), called by nginx over TLS at its `*.internal.<env-domain>` FQDN | API is unreachable from the internet except through the proxy |
| GitHub webhook | `https://<web host>/api/webhooks/github` (through the proxy) | HMAC signature + delivery-ID dedupe in the API; IP-restrict the web ingress to corporate egress + GitHub `hooks` ranges if policy requires |
| Worker | no ingress, exactly **1** replica | It owns the 15-min reconciliation and daily schedulers; jobs table locking makes extra replicas safe for job processing but schedulers would duplicate |
| Data plane | SQL, Blob, Queue, Key Vault via **private endpoints**; public network access disabled | Plan §15 |
| Identity | One user-assigned managed identity per workload; no connection strings or account keys (`allowSharedKeyAccess: false`, SQL Entra-only) | Least privilege; key rotation not needed |
| Schema changes | `caj-sscc-<env>-migrate` Container Apps Job (`alembic upgrade head`) using a separate `migrate` identity with DDL rights | API/worker identities get DML only |

If corporate policy forbids any inbound internet path, set `environmentInternal = true` (internal load balancer +
corporate DNS) and either expose only `/api/webhooks/github` through Application Gateway/Front Door with WAF, or
disable the webhook entirely — the 15-minute reconciliation still ingests every run (latency target ≤ 15 min
+ processing, plan §19.4).

## Prerequisites (one-off, per environment)

1. **Resource group** in `eastasia` (Hong Kong): `az group create -n rg-sscc-<env> -l eastasia`.
2. **Entra groups** (object IDs go into the `.bicepparam`):
   `grp-sscc-sql-admins-<env>` (SQL Entra admin), `sscc-security-admin-<env>`, `sscc-auditor-<env>`,
   Platform/IT operators (Key Vault Secrets Officer, prod), plus per-Application owner/member groups
   (stored in the Application Registry, not in infra).
3. **Entra app registrations** (manual, owned by Platform/IT):
   * **SSCC API** — *Expose an API*: Application ID URI `api://sscc-<env>` (prod: `api://sscc`), scope
     `access_as_user`. *Token configuration*: add the **groups** claim, "Security groups", emitted as
     **Group ID**, and restrict to *groups assigned to the application* (`groupMembershipClaims: ApplicationGroup`)
     to avoid the 200-group overage. Assign the SSCC groups to the enterprise app. Access token version 2
     (`accessTokenAcceptedVersion: 2`). No client secret — the API only validates tokens.
   * **SSCC Web (SPA)** — platform *Single-page application*, redirect URI `https://<web host>/` (and
     `http://localhost:5173/` for dev only), API permission on `api://…/access_as_user` with admin consent.
     Its client ID is `entraSpaClientId`.
   * Enterprise app: *Assignment required = Yes* so only assigned groups can sign in.
4. **GitHub App** (organisation `csop-ai`, owned by Platform/IT), installed **only** on the onboarded
   repositories (first: `datafabric2`). Permissions — read-only (plan §5.4):

   | Permission | Access |
   |---|---|
   | Metadata | Read |
   | Actions | Read |
   | Checks | Read |
   | Pull requests | Read |
   | Contents | Read — **only** if Phase 0 proves it is needed for location parsing; otherwise No access |

   Everything else: *No access*. Subscribe to the **Workflow run** event. Webhook URL = `webhookUrl` deployment
   output; webhook secret = a 32+ byte random value (stored in Key Vault, below). Generate a private key and
   note the App ID (`githubAppId`) and installation ID (registered per Repository in the Application Registry).
5. **Key Vault secrets** — created out of band, never in templates or pipelines:

   | Secret name | Env var | Used by |
   |---|---|---|
   | `github-private-key` | `SSCC_GITHUB_PRIVATE_KEY` | worker |
   | `github-webhook-secret` | `SSCC_GITHUB_WEBHOOK_SECRET` | api |
   | `secret-fingerprint-key` | `SSCC_SECRET_FINGERPRINT_KEY` | api, worker, migrate (config validation requires it) |
   | `security-teams-webhook-url` | `SSCC_SECURITY_TEAMS_WEBHOOK_URL` | worker |

   `secret-fingerprint-key` is the HMAC key for Secret-finding fingerprints. **Never rotate it casually**:
   a new key changes every secret fingerprint and would re-open/duplicate all Secret findings. Rotation requires
   a fingerprint-version bump (ADR 0004).

## Deploy

```bash
# 0. Variables
ENV=dev; RG=rg-sscc-$ENV

# 1. Foundation only (no apps yet): network, DNS, monitoring, identities, ACR, Key Vault, Storage, SQL
SSCC_DEPLOY_APPS=false az deployment group create -g $RG -f infra/main.bicep \
  -p infra/parameters/$ENV.bicepparam

# 2. Secrets (from a host inside the VNet, or temporarily add your egress IP to operatorIpRanges)
KV=$(az deployment group show -g $RG -n main --query properties.outputs.keyVaultName.value -o tsv)
az keyvault secret set --vault-name $KV -n github-private-key --file sscc-github-app.private-key.pem
az keyvault secret set --vault-name $KV -n github-webhook-secret --value "$(openssl rand -hex 32)"
az keyvault secret set --vault-name $KV -n secret-fingerprint-key --value "$(openssl rand -hex 32)"
az keyvault secret set --vault-name $KV -n security-teams-webhook-url --value '<teams workflow url>'

# 3. Images
ACR=$(az deployment group show -g $RG -n main --query properties.outputs.acrName.value -o tsv)
TAG=$(git rev-parse --short=12 HEAD)
az acr build -r $ACR -t sscc-api:$TAG -f backend/Dockerfile .
az acr build -r $ACR -t sscc-web:$TAG -f frontend/Dockerfile .

# 4. Apps + alerts
SSCC_IMAGE_TAG=$TAG az deployment group create -g $RG -f infra/main.bicep -p infra/parameters/$ENV.bicepparam

# 5. SQL contained users (below), then migrations
az containerapp job start -g $RG -n caj-sscc-$ENV-migrate
```

`deployApps`/`imageTag` are read from `SSCC_DEPLOY_APPS`/`SSCC_IMAGE_TAG` by the parameter files.
The pipeline in `.github/workflows/deploy.yml` automates steps 3–5 with OIDC (no stored Azure secrets).

Always run `az deployment group what-if` first in uat/prod and attach the output to the change record.

## Post-deploy SQL (run once as a member of the SQL admin group)

Connect to `sqldb-sscc` with Entra auth (Azure Data Studio / sqlcmd `-G`) from inside the VNet. Identity
names are in the `identityNames` deployment output (`id-sscc-<env>-api`, …).

```sql
-- Workloads: DML only.
CREATE USER [id-sscc-prod-api]     FROM EXTERNAL PROVIDER;
CREATE USER [id-sscc-prod-worker]  FROM EXTERNAL PROVIDER;
ALTER ROLE db_datareader ADD MEMBER [id-sscc-prod-api];
ALTER ROLE db_datawriter ADD MEMBER [id-sscc-prod-api];
ALTER ROLE db_datareader ADD MEMBER [id-sscc-prod-worker];
ALTER ROLE db_datawriter ADD MEMBER [id-sscc-prod-worker];

-- Migrations: DDL + DML (alembic_version, triggers).
CREATE USER [id-sscc-prod-migrate] FROM EXTERNAL PROVIDER;
ALTER ROLE db_ddladmin   ADD MEMBER [id-sscc-prod-migrate];
ALTER ROLE db_datareader ADD MEMBER [id-sscc-prod-migrate];
ALTER ROLE db_datawriter ADD MEMBER [id-sscc-prod-migrate];
```

After the **first** migration has created the tables, add defence in depth on top of the append-only
triggers the migrations install (plan §8.3: no hard deletes of findings, observations, approvals, status or audit):

```sql
DECLARE @p sysname;
DECLARE principals CURSOR FOR SELECT name FROM sys.database_principals
  WHERE name IN ('id-sscc-prod-api', 'id-sscc-prod-worker');
OPEN principals; FETCH NEXT FROM principals INTO @p;
WHILE @@FETCH_STATUS = 0
BEGIN
  EXEC('DENY DELETE ON dbo.findings TO [' + @p + ']');
  EXEC('DENY DELETE ON dbo.observations TO [' + @p + ']');
  EXEC('DENY DELETE ON dbo.observation_corrections TO [' + @p + ']');
  EXEC('DENY DELETE ON dbo.finding_links TO [' + @p + ']');
  EXEC('DENY DELETE ON dbo.assignments TO [' + @p + ']');
  EXEC('DENY DELETE ON dbo.evidence TO [' + @p + ']');
  EXEC('DENY DELETE ON dbo.exception_requests TO [' + @p + ']');
  EXEC('DENY UPDATE, DELETE ON dbo.exception_decisions TO [' + @p + ']');
  EXEC('DENY UPDATE, DELETE ON dbo.status_history TO [' + @p + ']');
  EXEC('DENY UPDATE, DELETE ON dbo.priority_changes TO [' + @p + ']');
  EXEC('DENY UPDATE, DELETE ON dbo.audit_events TO [' + @p + ']');
  FETCH NEXT FROM principals INTO @p;
END
CLOSE principals; DEALLOCATE principals;
```

`observations` keeps `UPDATE` because merge/split re-links `finding_id` (every re-link is itself recorded in
`observation_corrections`); the migration trigger rejects updates to any other observation column.
Approved archive/destruction jobs (plan §8.3, §16) run under a separate break-glass identity and are audited.

## Verification status

`bicep build` and `bicep lint` (Bicep CLI 0.48.1) pass for `main.bicep` and all three parameter files with no
warnings. Nothing has been deployed: `az` is not available in the authoring environment, so `what-if` against a
real subscription, policy compliance (e.g. Azure Policy denying public IPs) and the alert queries against live
log tables are **unverified** and must be checked in Phase 1 (dev).

Known follow-ups:

* Log alerts parse JSON console logs; they depend on the worker/API log contract in
  [`docs/operations-model.md`](../docs/operations-model.md#log-events-relied-on-by-alerts).
* `sscc-artifacts` has version-level immutability *support* enabled; apply the actual WORM policy
  (e.g. 365 days, unlocked first, locked after UAT) with
  `az storage container immutability-policy create --period 365 ...` once retention is approved.
* ACR Premium (prod) can additionally be made private (`publicNetworkAccess: Disabled` + private endpoint).
* Custom domain + managed certificate for the web app are bound after DNS is delegated.
