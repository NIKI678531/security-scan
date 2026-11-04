using '../main.bicep'

// UAT: only test data or explicitly authorised real data (plan 4.2). Two-week UAT with Security/IT and
// the datafabric2 owner runs here (plan Phase 9).

param environmentName = 'uat'
param location = 'eastasia'
param imageTag = readEnvironmentVariable('SSCC_IMAGE_TAG', 'latest')
param deployApps = bool(readEnvironmentVariable('SSCC_DEPLOY_APPS', 'true'))

param vnetAddressPrefix = '10.61.0.0/22'
param acaSubnetPrefix = '10.61.0.0/23'
param privateEndpointSubnetPrefix = '10.61.2.0/24'
param webAllowedIpRanges = [
  // '<corporate-egress-cidr>'
  // GitHub webhook source ranges: `curl https://api.github.com/meta | jq .hooks`
]

param sqlAdminGroupName = 'grp-sscc-sql-admins-uat'
param sqlAdminGroupObjectId = '<entra-group-object-id>'
param sqlSku = {
  name: 'GP_S_Gen5'
  tier: 'GeneralPurpose'
  family: 'Gen5'
  capacity: 2
}
param sqlAutoPauseDelayMinutes = -1
param sqlBackupStorageRedundancy = 'Zone'
param sqlPitrRetentionDays = 14
param storageSku = 'Standard_ZRS'
param acrSku = 'Standard'
param logRetentionDays = 90
param exportRetentionDays = 30

param entraApiAudience = 'api://sscc-uat'
param entraSpaClientId = '<spa-app-registration-client-id>'
param groupSecurityAdmin = '<entra-group-object-id:sscc-security-admin-uat>'
param groupAuditor = '<entra-group-object-id:sscc-auditor-uat>'
param githubAppId = '<github-app-id>'
param githubOrg = 'csop-ai'
param securityTeamEmail = '<security-it-mailbox>'
param emailSender = '<sender-mailbox-uat>'
param notificationMode = 'live'
param queueBackend = 'database'

param apiMinReplicas = 1
param apiMaxReplicas = 3
param webMinReplicas = 1
param webMaxReplicas = 2

param alertEmails = [
  '<platform-it-mailbox>'
]
