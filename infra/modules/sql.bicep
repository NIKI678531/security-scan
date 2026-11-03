// Azure SQL logical server (Entra-only auth, private) + SSCC database with PITR and LTR.

param location string
param serverName string
param databaseName string
param tags object
param tenantId string
param workspaceId string
param privateEndpointSubnetId string
param privateDnsZoneId string

@description('Display name of the Entra group that administers the SQL server.')
param adminGroupName string

@description('Object ID of the Entra group that administers the SQL server.')
param adminGroupObjectId string

@description('Database SKU, e.g. {name: "GP_S_Gen5", tier: "GeneralPurpose", family: "Gen5", capacity: 2}.')
param sku object

@description('Serverless only: minimum vCores and auto-pause delay (-1 disables auto-pause).')
param serverlessMinCapacity string = '0.5'
param autoPauseDelayMinutes int = -1

param zoneRedundant bool = false

@allowed([
  'Local'
  'Zone'
  'Geo'
  'GeoZone'
])
param backupStorageRedundancy string = 'Zone'

@description('Point-in-time restore window (days).')
@minValue(1)
@maxValue(35)
param pitrRetentionDays int = 14

@description('Long-term retention (plan section 16: business records kept 7 years).')
param ltrWeekly string = 'P12W'
param ltrMonthly string = 'P12M'
param ltrYearly string = 'P7Y'

param enableDefenderForSql bool = true

var isServerless = startsWith(sku.name, 'GP_S_')

resource server 'Microsoft.Sql/servers@2021-11-01' = {
  name: serverName
  location: location
  tags: tags
  properties: {
    minimalTlsVersion: '1.2'
    publicNetworkAccess: 'Disabled'
    restrictOutboundNetworkAccess: 'Enabled'
    administrators: {
      administratorType: 'ActiveDirectory'
      azureADOnlyAuthentication: true
      login: adminGroupName
      sid: adminGroupObjectId
      tenantId: tenantId
      principalType: 'Group'
    }
  }
}

resource db 'Microsoft.Sql/servers/databases@2021-11-01' = {
  parent: server
  name: databaseName
  location: location
  tags: tags
  sku: sku
  properties: {
    collation: 'SQL_Latin1_General_CP1_CI_AS'
    zoneRedundant: zoneRedundant
    requestedBackupStorageRedundancy: backupStorageRedundancy
    minCapacity: isServerless ? json(serverlessMinCapacity) : null
    autoPauseDelay: isServerless ? autoPauseDelayMinutes : null
  }
}

resource pitr 'Microsoft.Sql/servers/databases/backupShortTermRetentionPolicies@2021-11-01' = {
  parent: db
  name: 'default'
  properties: {
    retentionDays: pitrRetentionDays
    diffBackupIntervalInHours: 12
  }
}

resource ltr 'Microsoft.Sql/servers/databases/backupLongTermRetentionPolicies@2021-11-01' = {
  parent: db
  name: 'default'
  properties: {
    weeklyRetention: ltrWeekly
    monthlyRetention: ltrMonthly
    yearlyRetention: ltrYearly
    weekOfYear: 1
  }
  dependsOn: [
    pitr
  ]
}

// Server auditing -> Log Analytics (diagnostic setting on master is how Azure Monitor targets are wired).
resource masterDb 'Microsoft.Sql/servers/databases@2021-11-01' existing = {
  parent: server
  name: 'master'
}

resource auditDiag 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'sql-audit-to-log-analytics'
  scope: masterDb
  properties: {
    workspaceId: workspaceId
    logs: [
      {
        category: 'SQLSecurityAuditEvents'
        enabled: true
      }
    ]
  }
}

resource auditing 'Microsoft.Sql/servers/auditingSettings@2021-11-01' = {
  parent: server
  name: 'default'
  properties: {
    state: 'Enabled'
    isAzureMonitorTargetEnabled: true
  }
  dependsOn: [
    auditDiag
  ]
}

resource defender 'Microsoft.Sql/servers/securityAlertPolicies@2021-11-01' = if (enableDefenderForSql) {
  parent: server
  name: 'Default'
  properties: {
    state: 'Enabled'
  }
}

module pe 'privateEndpoint.bicep' = {
  name: '${serverName}-pe'
  params: {
    location: location
    tags: tags
    name: 'pe-${serverName}'
    subnetId: privateEndpointSubnetId
    targetResourceId: server.id
    groupId: 'sqlServer'
    privateDnsZoneId: privateDnsZoneId
  }
}

output serverId string = server.id
output serverName string = server.name
output serverFqdn string = server.properties.fullyQualifiedDomainName
output databaseId string = db.id
output databaseName string = db.name
