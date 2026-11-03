// One user-assigned managed identity per workload so every role grant is least-privilege and auditable.

param location string
param baseName string
param tags object

var names = [
  'api'
  'worker'
  'web'
  'migrate'
]

resource ids 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = [
  for n in names: {
    name: 'id-${baseName}-${n}'
    location: location
    tags: tags
  }
]

output api object = {
  id: ids[0].id
  name: ids[0].name
  clientId: ids[0].properties.clientId
  principalId: ids[0].properties.principalId
}
output worker object = {
  id: ids[1].id
  name: ids[1].name
  clientId: ids[1].properties.clientId
  principalId: ids[1].properties.principalId
}
output web object = {
  id: ids[2].id
  name: ids[2].name
  clientId: ids[2].properties.clientId
  principalId: ids[2].properties.principalId
}
output migrate object = {
  id: ids[3].id
  name: ids[3].name
  clientId: ids[3].properties.clientId
  principalId: ids[3].properties.principalId
}
