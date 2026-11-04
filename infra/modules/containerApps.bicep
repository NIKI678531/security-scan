// Container Apps environment (VNet-integrated, workload profiles) with:
//   web     - nginx serving the React SPA; the ONLY external ingress. Proxies /api and /health to the API.
//   api     - FastAPI, internal ingress only (reachable from inside the environment over TLS).
//   worker  - ingestion / reconciliation / SLA / notifications; no ingress, single replica (owns schedulers).
//   migrate - manual Container Apps Job running `alembic upgrade head` before each rollout.

param location string
param baseName string
param tags object
param environmentName string
param infrastructureSubnetId string
param environmentInternal bool
param zoneRedundant bool
param logAnalyticsWorkspaceName string
param appInsightsName string

param acrLoginServer string
param apiImage string
param webImage string

param apiIdentity object
param workerIdentity object
param webIdentity object
param migrateIdentity object

param keyVaultUri string
param sqlServerFqdn string
param sqlDatabaseName string
param blobEndpoint string
param queueEndpoint string
param artifactsContainer string
param queueName string

@allowed([
  'database'
  'azure'
])
param queueBackend string

param tenantId string
param entraApiAudience string
param entraSpaClientId string
param groupSecurityAdmin string
param groupAuditor string
param githubAppId string
param githubOrg string
param securityTeamEmail string
param emailSender string

@allowed([
  'log'
  'live'
])
param notificationMode string

@description('Optional custom host name for the web app (certificate binding is done separately).')
param customDomain string = ''

@description('CIDR ranges allowed to reach the web ingress. Empty = no IP restriction (SSO + webhook HMAC still apply).')
param webAllowedIpRanges array = []

param apiMinReplicas int
param apiMaxReplicas int
param webMinReplicas int
param webMaxReplicas int

var ssccEnvironment = environmentName == 'prod' ? 'production' : environmentName
var apiAppName = 'ca-${baseName}-api'
var workerAppName = 'ca-${baseName}-worker'
var webAppName = 'ca-${baseName}-web'
var migrateJobName = 'caj-${baseName}-migrate'

resource law 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: logAnalyticsWorkspaceName
}

resource appi 'Microsoft.Insights/components@2020-02-02' existing = {
  name: appInsightsName
}

resource env 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'cae-${baseName}'
  location: location
  tags: tags
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: law.properties.customerId
        sharedKey: law.listKeys().primarySharedKey
      }
    }
    vnetConfiguration: {
      infrastructureSubnetId: infrastructureSubnetId
      internal: environmentInternal
    }
    workloadProfiles: [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
      }
    ]
    zoneRedundant: zoneRedundant
  }
}

var webFqdn = '${webAppName}.${env.properties.defaultDomain}'
var publicHost = empty(customDomain) ? webFqdn : customDomain

// ODBC Driver 18 + user-assigned managed identity (UID = identity client ID). odbc_connect avoids any
// ambiguity in how SQLAlchemy maps URL query keys onto ODBC keywords.
var odbcBase = 'Driver={ODBC Driver 18 for SQL Server};Server=tcp:${sqlServerFqdn},1433;Database=${sqlDatabaseName};Encrypt=yes;TrustServerCertificate=no;Connection Timeout=30;Authentication=ActiveDirectoryMsi'
var apiDbUrl = 'mssql+pyodbc:///?odbc_connect=${uriComponent('${odbcBase};UID=${apiIdentity.clientId}')}'
var workerDbUrl = 'mssql+pyodbc:///?odbc_connect=${uriComponent('${odbcBase};UID=${workerIdentity.clientId}')}'
var migrateDbUrl = 'mssql+pyodbc:///?odbc_connect=${uriComponent('${odbcBase};UID=${migrateIdentity.clientId}')}'

var commonEnv = [
  { name: 'SSCC_ENVIRONMENT', value: ssccEnvironment }
  { name: 'SSCC_AUTH_MODE', value: 'entra' }
  { name: 'SSCC_ENTRA_TENANT_ID', value: tenantId }
  { name: 'SSCC_ENTRA_API_AUDIENCE', value: entraApiAudience }
  { name: 'SSCC_ENTRA_SPA_CLIENT_ID', value: entraSpaClientId }
  { name: 'SSCC_GROUP_SECURITY_ADMIN', value: groupSecurityAdmin }
  { name: 'SSCC_GROUP_AUDITOR', value: groupAuditor }
  { name: 'SSCC_CORS_ORIGINS', value: '["https://${publicHost}"]' }
  { name: 'SSCC_APP_BASE_URL', value: 'https://${publicHost}' }
  { name: 'SSCC_GITHUB_APP_ID', value: githubAppId }
  { name: 'SSCC_GITHUB_ORG', value: githubOrg }
  { name: 'SSCC_BLOB_BACKEND', value: 'azure' }
  { name: 'SSCC_BLOB_ACCOUNT_URL', value: blobEndpoint }
  { name: 'SSCC_BLOB_CONTAINER', value: artifactsContainer }
  { name: 'SSCC_QUEUE_BACKEND', value: queueBackend }
  { name: 'SSCC_QUEUE_ACCOUNT_URL', value: queueEndpoint }
  { name: 'SSCC_QUEUE_NAME', value: queueName }
  { name: 'SSCC_NOTIFICATION_MODE', value: notificationMode }
  { name: 'SSCC_SECURITY_TEAM_EMAIL', value: securityTeamEmail }
  { name: 'SSCC_EMAIL_SENDER', value: emailSender }
  { name: 'SSCC_SECRET_FINGERPRINT_KEY', secretRef: 'secret-fingerprint-key' }
  { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', secretRef: 'appinsights-connection-string' }
]

// Settings validation refuses to start in uat/production without the fingerprint key, so every
// Python workload references it. Only the worker gets the GitHub App private key.
func kvSecret(name string, kvUri string, identityId string) object => {
  name: name
  keyVaultUrl: '${kvUri}secrets/${name}'
  identity: identityId
}

var registries = [
  {
    server: acrLoginServer
    identity: apiIdentity.id
  }
]

resource api 'Microsoft.App/containerApps@2024-03-01' = {
  name: apiAppName
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${apiIdentity.id}': {}
    }
  }
  properties: {
    environmentId: env.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: false
        targetPort: 8000
        transport: 'auto'
        allowInsecure: false
      }
      registries: registries
      secrets: [
        { name: 'appinsights-connection-string', value: appi.properties.ConnectionString }
        kvSecret('secret-fingerprint-key', keyVaultUri, apiIdentity.id)
        kvSecret('github-webhook-secret', keyVaultUri, apiIdentity.id)
      ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: apiImage
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          env: concat(commonEnv, [
            { name: 'AZURE_CLIENT_ID', value: apiIdentity.clientId }
            { name: 'SSCC_DATABASE_URL', value: apiDbUrl }
            { name: 'SSCC_GITHUB_WEBHOOK_SECRET', secretRef: 'github-webhook-secret' }
          ])
          probes: [
            {
              type: 'Startup'
              httpGet: { path: '/health/live', port: 8000 }
              periodSeconds: 5
              failureThreshold: 24
            }
            {
              type: 'Liveness'
              httpGet: { path: '/health/live', port: 8000 }
              periodSeconds: 15
              failureThreshold: 3
            }
            {
              type: 'Readiness'
              httpGet: { path: '/health/ready', port: 8000 }
              periodSeconds: 15
              failureThreshold: 3
            }
          ]
        }
      ]
      scale: {
        minReplicas: apiMinReplicas
        maxReplicas: apiMaxReplicas
        rules: [
          {
            name: 'http'
            http: {
              metadata: {
                concurrentRequests: '50'
              }
            }
          }
        ]
      }
    }
  }
}

resource worker 'Microsoft.App/containerApps@2024-03-01' = {
  name: workerAppName
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${workerIdentity.id}': {}
    }
  }
  properties: {
    environmentId: env.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      registries: [
        {
          server: acrLoginServer
          identity: workerIdentity.id
        }
      ]
      secrets: [
        { name: 'appinsights-connection-string', value: appi.properties.ConnectionString }
        kvSecret('secret-fingerprint-key', keyVaultUri, workerIdentity.id)
        kvSecret('github-private-key', keyVaultUri, workerIdentity.id)
        kvSecret('security-teams-webhook-url', keyVaultUri, workerIdentity.id)
      ]
    }
    template: {
      containers: [
        {
          name: 'worker'
          image: apiImage
          command: ['python', '-m', 'sscc.worker', 'run']
          resources: {
            cpu: json('1.0')
            memory: '2Gi'
          }
          env: concat(commonEnv, [
            { name: 'AZURE_CLIENT_ID', value: workerIdentity.clientId }
            { name: 'SSCC_DATABASE_URL', value: workerDbUrl }
            { name: 'SSCC_GITHUB_PRIVATE_KEY', secretRef: 'github-private-key' }
            { name: 'SSCC_SECURITY_TEAMS_WEBHOOK_URL', secretRef: 'security-teams-webhook-url' }
          ])
        }
      ]
      // Exactly one replica: the worker owns the 15-minute reconciliation and daily schedulers.
      scale: {
        minReplicas: 1
        maxReplicas: 1
      }
    }
  }
}

resource web 'Microsoft.App/containerApps@2024-03-01' = {
  name: webAppName
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${webIdentity.id}': {}
    }
  }
  properties: {
    environmentId: env.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8080
        transport: 'auto'
        allowInsecure: false
        ipSecurityRestrictions: [
          for (cidr, i) in webAllowedIpRanges: {
            name: 'allow-${i}'
            ipAddressRange: cidr
            action: 'Allow'
          }
        ]
      }
      registries: [
        {
          server: acrLoginServer
          identity: webIdentity.id
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'web'
          image: webImage
          resources: {
            cpu: json('0.25')
            memory: '0.5Gi'
          }
          env: [
            // nginx proxies same-origin /api and /health to the API's internal FQDN over TLS.
            { name: 'SSCC_API_UPSTREAM', value: 'https://${api.properties.configuration.ingress.fqdn}' }
          ]
          probes: [
            {
              type: 'Liveness'
              httpGet: { path: '/healthz', port: 8080 }
              periodSeconds: 15
              failureThreshold: 3
            }
          ]
        }
      ]
      scale: {
        minReplicas: webMinReplicas
        maxReplicas: webMaxReplicas
      }
    }
  }
}

resource migrate 'Microsoft.App/jobs@2024-03-01' = {
  name: migrateJobName
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${migrateIdentity.id}': {}
    }
  }
  properties: {
    environmentId: env.id
    workloadProfileName: 'Consumption'
    configuration: {
      triggerType: 'Manual'
      replicaTimeout: 1800
      replicaRetryLimit: 0
      manualTriggerConfig: {
        parallelism: 1
        replicaCompletionCount: 1
      }
      registries: [
        {
          server: acrLoginServer
          identity: migrateIdentity.id
        }
      ]
      secrets: [
        { name: 'appinsights-connection-string', value: appi.properties.ConnectionString }
        kvSecret('secret-fingerprint-key', keyVaultUri, migrateIdentity.id)
      ]
    }
    template: {
      containers: [
        {
          name: 'migrate'
          image: apiImage
          command: ['alembic']
          args: ['upgrade', 'head']
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          env: concat(commonEnv, [
            { name: 'AZURE_CLIENT_ID', value: migrateIdentity.clientId }
            { name: 'SSCC_DATABASE_URL', value: migrateDbUrl }
          ])
        }
      ]
    }
  }
}

output environmentId string = env.id
output environmentDefaultDomain string = env.properties.defaultDomain
output environmentStaticIp string = env.properties.staticIp
output apiAppId string = api.id
output apiAppName string = api.name
output apiInternalFqdn string = api.properties.configuration.ingress.fqdn
output workerAppId string = worker.id
output workerAppName string = worker.name
output webAppId string = web.id
output webAppName string = web.name
output webFqdn string = web.properties.configuration.ingress.fqdn
output publicHost string = publicHost
output migrateJobName string = migrate.name
