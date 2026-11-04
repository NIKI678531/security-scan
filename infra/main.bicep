// Security Scan Control Center (SSCC) - one resource group per environment (dev / uat / prod).
//
//   az deployment group create -g rg-sscc-<env> -f infra/main.bicep -p infra/parameters/<env>.bicepparam
//
// First deployment: set deployApps=false, create Key Vault secrets and push images, then redeploy with
// deployApps=true (Container Apps refuse to start when an image or Key Vault reference is missing).

targetScope = 'resourceGroup'

@allowed([
  'dev'
  'uat'
  'prod'
])
param environmentName string

@description('Azure region. East Asia = Hong Kong.')
param location string = resourceGroup().location

param namePrefix string = 'sscc'
param tags object = {}
param tenantId string = subscription().tenantId

@description('Deploy the Container Apps workloads (requires images in ACR and Key Vault secrets).')
param deployApps bool = true

@description('Image tag (git SHA) for sscc-api and sscc-web.')
param imageTag string = 'latest'

// ---------------------------------------------------------------- network
param vnetAddressPrefix string = '10.60.0.0/22'
param acaSubnetPrefix string = '10.60.0.0/23'
param privateEndpointSubnetPrefix string = '10.60.2.0/24'

@description('true = environment gets an internal load balancer only (needs corporate DNS + a WAF/App Gateway for GitHub webhooks).')
param environmentInternal bool = false

@description('CIDR ranges allowed to reach the web ingress (corporate egress + GitHub hook ranges). Empty = unrestricted.')
param webAllowedIpRanges array = []

@description('Operator egress IPs temporarily allowed on Key Vault / Storage firewalls. Keep empty in steady state.')
param operatorIpRanges array = []

param customDomain string = ''

// ---------------------------------------------------------------- data
param sqlAdminGroupName string
param sqlAdminGroupObjectId string
param sqlSku object = {
  name: 'GP_S_Gen5'
  tier: 'GeneralPurpose'
  family: 'Gen5'
  capacity: 2
}
param sqlAutoPauseDelayMinutes int = -1
param sqlZoneRedundant bool = false

@allowed([
  'Local'
  'Zone'
  'Geo'
  'GeoZone'
])
param sqlBackupStorageRedundancy string = 'Zone'
param sqlPitrRetentionDays int = 14

@allowed([
  'Standard_LRS'
  'Standard_ZRS'
  'Standard_GRS'
  'Standard_GZRS'
])
param storageSku string = 'Standard_ZRS'
param exportRetentionDays int = 30
param logRetentionDays int = 90

@allowed([
  'Basic'
  'Standard'
  'Premium'
])
param acrSku string = 'Standard'

@description('Entra group (Platform/IT) allowed to manage Key Vault secrets. Optional.')
param keyVaultOperatorsGroupObjectId string = ''

// ---------------------------------------------------------------- application settings
@description('Audience of the SSCC API app registration, e.g. api://sscc-prod.')
param entraApiAudience string
param entraSpaClientId string
@description('Entra group object IDs (comma separated) mapped to Security Admin.')
param groupSecurityAdmin string
@description('Entra group object IDs (comma separated) mapped to Management/Auditor.')
param groupAuditor string
param githubAppId string
param githubOrg string = 'csop-ai'
param securityTeamEmail string
param emailSender string = ''

@allowed([
  'log'
  'live'
])
param notificationMode string = 'live'

@allowed([
  'database'
  'azure'
])
param queueBackend string = 'database'

param apiMinReplicas int = 1
param apiMaxReplicas int = 4
param webMinReplicas int = 1
param webMaxReplicas int = 3
param containerAppsZoneRedundant bool = false

// ---------------------------------------------------------------- alerts
param alertEmails array = []

var baseName = '${namePrefix}-${environmentName}'
var suffix = take(uniqueString(resourceGroup().id, environmentName), 6)
var allTags = union(tags, {
  application: 'sscc'
  environment: environmentName
  dataClassification: 'internal-confidential'
})

module network 'modules/network.bicep' = {
  name: 'network'
  params: {
    location: location
    baseName: baseName
    tags: allTags
    addressPrefix: vnetAddressPrefix
    acaSubnetPrefix: acaSubnetPrefix
    privateEndpointSubnetPrefix: privateEndpointSubnetPrefix
  }
}

module dns 'modules/privateDns.bicep' = {
  name: 'private-dns'
  params: {
    baseName: baseName
    tags: allTags
    vnetId: network.outputs.vnetId
  }
}

module monitoring 'modules/monitoring.bicep' = {
  name: 'monitoring'
  params: {
    location: location
    baseName: baseName
    tags: allTags
    retentionInDays: logRetentionDays
  }
}

module identities 'modules/identities.bicep' = {
  name: 'identities'
  params: {
    location: location
    baseName: baseName
    tags: allTags
  }
}

module registry 'modules/registry.bicep' = {
  name: 'registry'
  params: {
    location: location
    name: 'cr${namePrefix}${environmentName}${suffix}'
    tags: allTags
    sku: acrSku
    pullPrincipalIds: [
      identities.outputs.api.principalId
      identities.outputs.worker.principalId
      identities.outputs.web.principalId
      identities.outputs.migrate.principalId
    ]
  }
}

module keyVault 'modules/keyvault.bicep' = {
  name: 'key-vault'
  params: {
    location: location
    name: 'kv-${baseName}-${suffix}'
    tags: allTags
    tenantId: tenantId
    workspaceId: monitoring.outputs.workspaceId
    privateEndpointSubnetId: network.outputs.privateEndpointSubnetId
    privateDnsZoneId: dns.outputs.keyVaultZoneId
    operatorIpRanges: operatorIpRanges
    secretReaderPrincipalIds: [
      identities.outputs.api.principalId
      identities.outputs.worker.principalId
      identities.outputs.migrate.principalId
    ]
    operatorsGroupObjectId: keyVaultOperatorsGroupObjectId
  }
}

module storage 'modules/storage.bicep' = {
  name: 'storage'
  params: {
    location: location
    name: 'st${namePrefix}${environmentName}${suffix}'
    tags: allTags
    skuName: storageSku
    workspaceId: monitoring.outputs.workspaceId
    privateEndpointSubnetId: network.outputs.privateEndpointSubnetId
    blobPrivateDnsZoneId: dns.outputs.blobZoneId
    queuePrivateDnsZoneId: dns.outputs.queueZoneId
    operatorIpRanges: operatorIpRanges
    exportRetentionDays: exportRetentionDays
    blobContributorPrincipalIds: [
      identities.outputs.api.principalId
      identities.outputs.worker.principalId
    ]
    queueContributorPrincipalIds: [
      identities.outputs.api.principalId
      identities.outputs.worker.principalId
    ]
  }
}

module sql 'modules/sql.bicep' = {
  name: 'sql'
  params: {
    location: location
    serverName: 'sql-${baseName}-${suffix}'
    databaseName: 'sqldb-sscc'
    tags: allTags
    tenantId: tenantId
    workspaceId: monitoring.outputs.workspaceId
    privateEndpointSubnetId: network.outputs.privateEndpointSubnetId
    privateDnsZoneId: dns.outputs.sqlZoneId
    adminGroupName: sqlAdminGroupName
    adminGroupObjectId: sqlAdminGroupObjectId
    sku: sqlSku
    autoPauseDelayMinutes: sqlAutoPauseDelayMinutes
    zoneRedundant: sqlZoneRedundant
    backupStorageRedundancy: sqlBackupStorageRedundancy
    pitrRetentionDays: sqlPitrRetentionDays
  }
}

module apps 'modules/containerApps.bicep' = if (deployApps) {
  name: 'container-apps'
  params: {
    location: location
    baseName: baseName
    tags: allTags
    environmentName: environmentName
    infrastructureSubnetId: network.outputs.acaSubnetId
    environmentInternal: environmentInternal
    zoneRedundant: containerAppsZoneRedundant
    logAnalyticsWorkspaceName: monitoring.outputs.workspaceName
    appInsightsName: monitoring.outputs.appInsightsName
    acrLoginServer: registry.outputs.loginServer
    apiImage: '${registry.outputs.loginServer}/sscc-api:${imageTag}'
    webImage: '${registry.outputs.loginServer}/sscc-web:${imageTag}'
    apiIdentity: identities.outputs.api
    workerIdentity: identities.outputs.worker
    webIdentity: identities.outputs.web
    migrateIdentity: identities.outputs.migrate
    keyVaultUri: keyVault.outputs.uri
    sqlServerFqdn: sql.outputs.serverFqdn
    sqlDatabaseName: sql.outputs.databaseName
    blobEndpoint: storage.outputs.blobEndpoint
    queueEndpoint: storage.outputs.queueEndpoint
    artifactsContainer: storage.outputs.artifactsContainer
    queueName: storage.outputs.queueName
    queueBackend: queueBackend
    tenantId: tenantId
    entraApiAudience: entraApiAudience
    entraSpaClientId: entraSpaClientId
    groupSecurityAdmin: groupSecurityAdmin
    groupAuditor: groupAuditor
    githubAppId: githubAppId
    githubOrg: githubOrg
    securityTeamEmail: securityTeamEmail
    emailSender: emailSender
    notificationMode: notificationMode
    customDomain: customDomain
    webAllowedIpRanges: webAllowedIpRanges
    apiMinReplicas: apiMinReplicas
    apiMaxReplicas: apiMaxReplicas
    webMinReplicas: webMinReplicas
    webMaxReplicas: webMaxReplicas
  }
}

module alerts 'modules/alerts.bicep' = if (deployApps) {
  name: 'alerts'
  params: {
    baseName: baseName
    tags: allTags
    workspaceId: monitoring.outputs.workspaceId
    alertEmails: alertEmails
    apiAppId: apps!.outputs.apiAppId
    workerAppId: apps!.outputs.workerAppId
    webAppId: apps!.outputs.webAppId
    apiAppName: apps!.outputs.apiAppName
    workerAppName: apps!.outputs.workerAppName
    webAppName: apps!.outputs.webAppName
    keyVaultId: keyVault.outputs.id
    storageAccountId: storage.outputs.id
    sqlDatabaseId: sql.outputs.databaseId
  }
}

output acrLoginServer string = registry.outputs.loginServer
output acrName string = registry.outputs.name
output keyVaultName string = keyVault.outputs.name
output storageAccountName string = storage.outputs.name
output sqlServerFqdn string = sql.outputs.serverFqdn
output sqlDatabaseName string = sql.outputs.databaseName
output identityNames object = {
  api: identities.outputs.api.name
  worker: identities.outputs.worker.name
  web: identities.outputs.web.name
  migrate: identities.outputs.migrate.name
}
output webUrl string = deployApps ? 'https://${apps!.outputs.publicHost}' : ''
output webhookUrl string = deployApps ? 'https://${apps!.outputs.publicHost}/api/webhooks/github' : ''
output migrateJobName string = deployApps ? apps!.outputs.migrateJobName : ''
