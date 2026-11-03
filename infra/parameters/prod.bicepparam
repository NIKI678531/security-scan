using '../main.bicep'

// Production: availability target 99.5%, RPO 24h, RTO 8h (plan 16). Zone redundancy on, no auto-pause.

param environmentName = 'prod'
param location = 'eastasia'
param imageTag = readEnvironmentVariable('SSCC_IMAGE_TAG')
param deployApps = bool(readEnvironmentVariable('SSCC_DEPLOY_APPS', 'true'))

param vnetAddressPrefix = '10.62.0.0/22'
param acaSubnetPrefix = '10.62.0.0/23'
param privateEndpointSubnetPrefix = '10.62.2.0/24'
param webAllowedIpRanges = [
  // '<corporate-egress-cidr>'
  // GitHub webhook source ranges: `curl https://api.github.com/meta | jq .hooks`
]
param customDomain = ''

param sqlAdminGroupName = 'grp-sscc-sql-admins-prod'
param sqlAdminGroupObjectId = '<entra-group-object-id>'
param sqlSku = {
  name: 'GP_Gen5'
  tier: 'GeneralPurpose'
  family: 'Gen5'
  capacity: 2
}
param sqlZoneRedundant = true
param sqlBackupStorageRedundancy = 'Zone'
param sqlPitrRetentionDays = 35
param storageSku = 'Standard_ZRS'
param acrSku = 'Premium'
param logRetentionDays = 180
param exportRetentionDays = 30
param containerAppsZoneRedundant = true
param keyVaultOperatorsGroupObjectId = '<entra-group-object-id:platform-it>'

param entraApiAudience = 'api://sscc'
param entraSpaClientId = '<spa-app-registration-client-id>'
param groupSecurityAdmin = '<entra-group-object-id:sscc-security-admin>'
param groupAuditor = '<entra-group-object-id:sscc-auditor>'
param githubAppId = '<github-app-id>'
param githubOrg = 'csop-ai'
param securityTeamEmail = '<security-it-mailbox>'
param emailSender = '<sender-mailbox>'
param notificationMode = 'live'
param queueBackend = 'database'

param apiMinReplicas = 2
param apiMaxReplicas = 6
param webMinReplicas = 2
param webMaxReplicas = 4

param alertEmails = [
  '<platform-it-mailbox>'
  '<security-it-mailbox>'
]
