// Storage: raw artifacts (immutable-friendly), exports (short-lived), ingestion wake-up queue.

param location string
param name string
param tags object
param workspaceId string
param privateEndpointSubnetId string
param blobPrivateDnsZoneId string
param queuePrivateDnsZoneId string

@allowed([
  'Standard_LRS'
  'Standard_ZRS'
  'Standard_GRS'
  'Standard_GZRS'
])
param skuName string

@description('Optional operator egress IPs allowed through the firewall. Empty = private endpoints only.')
param operatorIpRanges array = []

@description('Principal IDs granted Storage Blob Data Contributor.')
param blobContributorPrincipalIds array

@description('Principal IDs granted Storage Queue Data Contributor.')
param queueContributorPrincipalIds array

@description('Days after which generated exports are deleted (plan section 16: 7-30 days).')
@minValue(1)
@maxValue(30)
param exportRetentionDays int = 30

@description('Days after which raw artifacts move to the Cool tier (plan section 16: keep >= 1 year).')
param artifactCoolAfterDays int = 365

@description('Enable version-level immutability support on the artifacts container (WORM policies can then be applied).')
param enableArtifactImmutability bool = true

param blobSoftDeleteDays int = 30

var artifactsContainer = 'sscc-artifacts'
var exportsContainer = 'sscc-exports'
var queueName = 'sscc-ingestion'
var blobContributorRoleId = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
var queueContributorRoleId = '974c5e8b-45b9-4653-ba55-5f855dd0fb88'

resource sa 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: name
  location: location
  tags: tags
  kind: 'StorageV2'
  sku: {
    name: skuName
  }
  properties: {
    accessTier: 'Hot'
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    allowCrossTenantReplication: false
    defaultToOAuthAuthentication: true
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    publicNetworkAccess: empty(operatorIpRanges) ? 'Disabled' : 'Enabled'
    networkAcls: {
      defaultAction: 'Deny'
      bypass: 'AzureServices'
      ipRules: [for ip in operatorIpRanges: { value: ip, action: 'Allow' }]
    }
    encryption: {
      keySource: 'Microsoft.Storage'
      requireInfrastructureEncryption: true
      services: {
        blob: {
          enabled: true
        }
        queue: {
          enabled: true
          keyType: 'Account'
        }
      }
    }
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: sa
  name: 'default'
  properties: {
    isVersioningEnabled: true
    changeFeed: {
      enabled: true
      retentionInDays: 90
    }
    deleteRetentionPolicy: {
      enabled: true
      days: blobSoftDeleteDays
    }
    containerDeleteRetentionPolicy: {
      enabled: true
      days: blobSoftDeleteDays
    }
  }
}

resource artifacts 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: artifactsContainer
  properties: {
    publicAccess: 'None'
    immutableStorageWithVersioning: {
      enabled: enableArtifactImmutability
    }
  }
}

resource exports 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: exportsContainer
  properties: {
    publicAccess: 'None'
  }
}

resource queueService 'Microsoft.Storage/storageAccounts/queueServices@2023-05-01' = {
  parent: sa
  name: 'default'
}

resource queue 'Microsoft.Storage/storageAccounts/queueServices/queues@2023-05-01' = {
  parent: queueService
  name: queueName
}

resource lifecycle 'Microsoft.Storage/storageAccounts/managementPolicies@2023-05-01' = {
  parent: sa
  name: 'default'
  properties: {
    policy: {
      rules: [
        {
          name: 'exports-expiry'
          enabled: true
          type: 'Lifecycle'
          definition: {
            filters: {
              blobTypes: ['blockBlob']
              prefixMatch: ['${exportsContainer}/']
            }
            actions: {
              baseBlob: {
                delete: {
                  daysAfterModificationGreaterThan: exportRetentionDays
                }
              }
              version: {
                delete: {
                  daysAfterCreationGreaterThan: 1
                }
              }
            }
          }
        }
        {
          // No delete action: destruction of raw artifacts is an approved, audited job (plan 8.3).
          name: 'artifacts-cool-tier'
          enabled: true
          type: 'Lifecycle'
          definition: {
            filters: {
              blobTypes: ['blockBlob']
              prefixMatch: ['${artifactsContainer}/']
            }
            actions: {
              baseBlob: {
                tierToCool: {
                  daysAfterModificationGreaterThan: artifactCoolAfterDays
                }
              }
            }
          }
        }
      ]
    }
  }
  dependsOn: [
    artifacts
    exports
  ]
}

module blobPe 'privateEndpoint.bicep' = {
  name: '${name}-blob-pe'
  params: {
    location: location
    tags: tags
    name: 'pe-${name}-blob'
    subnetId: privateEndpointSubnetId
    targetResourceId: sa.id
    groupId: 'blob'
    privateDnsZoneId: blobPrivateDnsZoneId
  }
}

module queuePe 'privateEndpoint.bicep' = {
  name: '${name}-queue-pe'
  params: {
    location: location
    tags: tags
    name: 'pe-${name}-queue'
    subnetId: privateEndpointSubnetId
    targetResourceId: sa.id
    groupId: 'queue'
    privateDnsZoneId: queuePrivateDnsZoneId
  }
}

resource blobContributors 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for principalId in blobContributorPrincipalIds: {
    name: guid(sa.id, principalId, blobContributorRoleId)
    scope: sa
    properties: {
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', blobContributorRoleId)
      principalId: principalId
      principalType: 'ServicePrincipal'
    }
  }
]

resource queueContributors 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for principalId in queueContributorPrincipalIds: {
    name: guid(sa.id, principalId, queueContributorRoleId)
    scope: sa
    properties: {
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', queueContributorRoleId)
      principalId: principalId
      principalType: 'ServicePrincipal'
    }
  }
]

resource blobDiag 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-log-analytics'
  scope: blobService
  properties: {
    workspaceId: workspaceId
    logs: [
      {
        category: 'StorageRead'
        enabled: true
      }
      {
        category: 'StorageWrite'
        enabled: true
      }
      {
        category: 'StorageDelete'
        enabled: true
      }
    ]
    metrics: [
      {
        category: 'Transaction'
        enabled: true
      }
    ]
  }
}

output id string = sa.id
output name string = sa.name
output blobEndpoint string = sa.properties.primaryEndpoints.blob
output queueEndpoint string = sa.properties.primaryEndpoints.queue
output artifactsContainer string = artifactsContainer
output exportsContainer string = exportsContainer
output queueName string = queueName
