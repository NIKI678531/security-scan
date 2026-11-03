using '../main.bicep'

// Dev: serverless SQL with auto-pause, LRS storage, single replicas, no IP restriction.
// Replace every <...> placeholder before deploying (values are not secrets; secrets live in Key Vault).

param environmentName = 'dev'
param location = 'eastasia'
param imageTag = readEnvironmentVariable('SSCC_IMAGE_TAG', 'latest')
param deployApps = bool(readEnvironmentVariable('SSCC_DEPLOY_APPS', 'true'))

param vnetAddressPrefix = '10.60.0.0/22'
param acaSubnetPrefix = '10.60.0.0/23'
param privateEndpointSubnetPrefix = '10.60.2.0/24'

param sqlAdminGroupName = 'grp-sscc-sql-admins-dev'
param sqlAdminGroupObjectId = '<entra-group-object-id>'
param sqlSku = {
  name: 'GP_S_Gen5'
  tier: 'GeneralPurpose'
  family: 'Gen5'
  capacity: 1
}
param sqlAutoPauseDelayMinutes = 60
param sqlBackupStorageRedundancy = 'Local'
param sqlPitrRetentionDays = 7
param storageSku = 'Standard_LRS'
param acrSku = 'Basic'
param logRetentionDays = 30
param exportRetentionDays = 7

param entraApiAudience = 'api://sscc-dev'
param entraSpaClientId = '<spa-app-registration-client-id>'
param groupSecurityAdmin = '<entra-group-object-id:sscc-security-admin-dev>'
param groupAuditor = '<entra-group-object-id:sscc-auditor-dev>'
param githubAppId = '<github-app-id>'
param githubOrg = 'csop-ai'
param securityTeamEmail = '<security-it-mailbox>'
param emailSender = ''
param notificationMode = 'log'
param queueBackend = 'database'

param apiMinReplicas = 1
param apiMaxReplicas = 2
param webMinReplicas = 1
param webMaxReplicas = 1

param alertEmails = []
