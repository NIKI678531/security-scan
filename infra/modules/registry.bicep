// Azure Container Registry. Admin user disabled; workloads pull with their managed identity.

param location string
param name string
param tags object

@allowed([
  'Basic'
  'Standard'
  'Premium'
])
param sku string

@description('Principal IDs granted AcrPull.')
param pullPrincipalIds array

var acrPullRoleId = '7f951dda-4ed3-4680-a7ca-43fe172d538d'

resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: name
  location: location
  tags: tags
  sku: {
    name: sku
  }
  properties: {
    adminUserEnabled: false
    // Premium allows disabling public access + private endpoint; Basic/Standard stay public but require Entra auth.
    publicNetworkAccess: 'Enabled'
  }
}

resource pullAssignments 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for principalId in pullPrincipalIds: {
    name: guid(acr.id, principalId, acrPullRoleId)
    scope: acr
    properties: {
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRoleId)
      principalId: principalId
      principalType: 'ServicePrincipal'
    }
  }
]

output id string = acr.id
output name string = acr.name
output loginServer string = acr.properties.loginServer
