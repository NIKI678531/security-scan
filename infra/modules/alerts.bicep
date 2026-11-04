// Azure Monitor alerts for plan section 17.3.
// Metric alerts use platform metrics; log alerts query Container Apps console logs. Log alerts rely on
// the structured log contract documented in docs/operations-model.md ("Log events relied on by alerts").

param baseName string
param tags object
param workspaceId string
param alertEmails array

param apiAppId string
param workerAppId string
param webAppId string
param webAppName string
param workerAppName string
param apiAppName string
param keyVaultId string
param storageAccountId string
param sqlDatabaseId string

@description('Pending-job threshold for the backlog alert.')
param jobBacklogThreshold int = 200

@description('GitHub API remaining-quota floor that triggers an alert.')
param githubRateLimitFloor int = 200

@description('Export requests per hour above which an "abnormal export volume" alert fires.')
param exportVolumeThreshold int = 50

resource actionGroup 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: 'ag-${baseName}'
  location: 'Global'
  tags: tags
  properties: {
    groupShortName: take('sscc${replace(baseName, '-', '')}', 12)
    enabled: true
    emailReceivers: [
      for (email, i) in alertEmails: {
        name: 'email-${i}'
        emailAddress: email
        useCommonAlertSchema: true
      }
    ]
  }
}

// ---------------------------------------------------------------- metric alerts

var metricAlerts = [
  {
    name: 'worker-restarts'
    description: 'Worker container restarted more than 3 times in 15 minutes.'
    scope: workerAppId
    metric: 'RestartCount'
    aggregation: 'Total'
    operator: 'GreaterThan'
    threshold: 3
    window: 'PT15M'
    severity: 2
    dimensions: []
  }
  {
    name: 'api-restarts'
    description: 'API container restarted more than 3 times in 15 minutes.'
    scope: apiAppId
    metric: 'RestartCount'
    aggregation: 'Total'
    operator: 'GreaterThan'
    threshold: 3
    window: 'PT15M'
    severity: 2
    dimensions: []
  }
  {
    name: 'web-restarts'
    description: 'Web (nginx) container restarted more than 3 times in 15 minutes.'
    scope: webAppId
    metric: 'RestartCount'
    aggregation: 'Total'
    operator: 'GreaterThan'
    threshold: 3
    window: 'PT15M'
    severity: 2
    dimensions: []
  }
  {
    name: 'api-5xx'
    description: 'API returned more than 10 HTTP 5xx responses in 5 minutes.'
    scope: apiAppId
    metric: 'Requests'
    aggregation: 'Total'
    operator: 'GreaterThan'
    threshold: 10
    window: 'PT5M'
    severity: 2
    dimensions: [
      {
        name: 'statusCodeCategory'
        operator: 'Include'
        values: ['5xx']
      }
    ]
  }
  {
    name: 'keyvault-availability'
    description: 'Key Vault availability below 99% (dependency outage).'
    scope: keyVaultId
    metric: 'Availability'
    aggregation: 'Average'
    operator: 'LessThan'
    threshold: 99
    window: 'PT15M'
    severity: 1
    dimensions: []
  }
  {
    name: 'storage-availability'
    description: 'Storage availability below 99% (artifact / queue dependency outage).'
    scope: storageAccountId
    metric: 'Availability'
    aggregation: 'Average'
    operator: 'LessThan'
    threshold: 99
    window: 'PT15M'
    severity: 1
    dimensions: []
  }
  {
    name: 'sql-connection-failures'
    description: 'More than 20 failed SQL connections in 15 minutes.'
    scope: sqlDatabaseId
    metric: 'connection_failed'
    aggregation: 'Total'
    operator: 'GreaterThan'
    threshold: 20
    window: 'PT15M'
    severity: 1
    dimensions: []
  }
]

resource metricAlertRules 'Microsoft.Insights/metricAlerts@2018-03-01' = [
  for a in metricAlerts: {
    name: 'ma-${baseName}-${a.name}'
    location: 'global'
    tags: tags
    properties: {
      description: a.description
      severity: a.severity
      enabled: true
      scopes: [a.scope]
      evaluationFrequency: 'PT5M'
      windowSize: a.window
      autoMitigate: true
      criteria: {
        'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
        allOf: [
          {
            criterionType: 'StaticThresholdCriterion'
            name: a.name
            metricName: a.metric
            timeAggregation: a.aggregation
            operator: a.operator
            threshold: a.threshold
            dimensions: a.dimensions
          }
        ]
      }
      actions: [
        {
          actionGroupId: actionGroup.id
        }
      ]
    }
  }
]

// ---------------------------------------------------------------- log alerts

var workerEvents = 'ContainerAppConsoleLogs_CL | where ContainerAppName_s == "${workerAppName}" | extend e = parse_json(Log_s) | where isnotnull(e.event)'
var webAccess = 'ContainerAppConsoleLogs_CL | where ContainerAppName_s == "${webAppName}" | extend e = parse_json(Log_s) | where isnotnull(e.status)'

var logAlerts = [
  {
    name: 'webhook-signature-failures'
    description: 'GitHub webhook requests rejected (401/403) - forged or mis-configured webhook secret.'
    query: '${webAccess} | where tostring(e.path) == "/api/webhooks/github" and toint(e.status) in (401, 403)'
    aggregation: 'Count'
    measure: ''
    threshold: 5
    window: 'PT15M'
    severity: 2
  }
  {
    name: 'reconciliation-failing'
    description: 'Two or more consecutive reconciliation / webhook-processing failures.'
    query: '${workerEvents} | where tostring(e.event) in ("reconcile.failed", "webhook.processing_failed")'
    aggregation: 'Count'
    measure: ''
    threshold: 1
    window: 'PT45M'
    severity: 2
  }
  {
    name: 'job-backlog'
    description: 'Ingestion job queue backlog above threshold or dead-lettered jobs present.'
    query: '${workerEvents} | where tostring(e.event) == "jobs.backlog" | extend pending = toint(e.pending), dead = toint(e.dead) | extend score = iff(dead > 0, ${jobBacklogThreshold} + 1, pending) | project TimeGenerated, score'
    aggregation: 'Maximum'
    measure: 'score'
    threshold: jobBacklogThreshold
    window: 'PT15M'
    severity: 2
  }
  {
    name: 'ingestion-data-quality'
    description: 'Required workflow stale, Missing Artifact, Unsupported Schema or Data Quality Failed run.'
    query: '${workerEvents} | where tostring(e.event) in ("workflow.stale", "ingest.missing_artifact", "ingest.unsupported_schema", "ingest.dq_failed", "ingest.partial_import")'
    aggregation: 'Count'
    measure: ''
    threshold: 0
    window: 'PT1H'
    severity: 3
  }
  {
    name: 'parser-count-mismatch'
    description: 'Parser raw/parsed record count mismatch (risk of silently dropped findings).'
    query: '${workerEvents} | where tostring(e.event) == "parser.count_mismatch"'
    aggregation: 'Count'
    measure: ''
    threshold: 0
    window: 'PT1H'
    severity: 2
  }
  {
    name: 'github-rate-limit'
    description: 'GitHub API remaining quota below floor.'
    query: '${workerEvents} | where tostring(e.event) == "github.rate_limit" | extend remaining = toint(e.remaining) | where remaining < ${githubRateLimitFloor}'
    aggregation: 'Count'
    measure: ''
    threshold: 0
    window: 'PT15M'
    severity: 3
  }
  {
    name: 'api-readiness-failing'
    description: 'API readiness probe failing (database, storage or Key Vault dependency unavailable).'
    query: 'ContainerAppSystemLogs_CL | where ContainerAppName_s == "${apiAppName}" | where Log_s has "probe failed"'
    aggregation: 'Count'
    measure: ''
    threshold: 5
    window: 'PT15M'
    severity: 1
  }
  {
    name: 'access-denied-spike'
    description: 'Burst of 403 responses - possible IDOR / cross-application probing.'
    query: '${webAccess} | where tostring(e.path) startswith "/api/" and toint(e.status) == 403'
    aggregation: 'Count'
    measure: ''
    threshold: 50
    window: 'PT15M'
    severity: 2
  }
  {
    name: 'abnormal-export-volume'
    description: 'Unusually high number of report / export downloads.'
    query: '${webAccess} | where tostring(e.path) startswith "/api/reports/" and toint(e.status) == 200'
    aggregation: 'Count'
    measure: ''
    threshold: exportVolumeThreshold
    window: 'PT1H'
    severity: 2
  }
]

resource logAlertRules 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = [
  for a in logAlerts: {
    name: 'la-${baseName}-${a.name}'
    location: resourceGroup().location
    tags: tags
    kind: 'LogAlert'
    properties: {
      displayName: 'SSCC ${a.name}'
      description: a.description
      severity: a.severity
      enabled: true
      scopes: [workspaceId]
      evaluationFrequency: 'PT5M'
      windowSize: a.window
      // Console/system log tables only exist after the first log line; skip validation on first deploy.
      skipQueryValidation: true
      autoMitigate: true
      criteria: {
        allOf: [
          {
            query: a.query
            timeAggregation: a.aggregation
            metricMeasureColumn: empty(a.measure) ? null : a.measure
            operator: 'GreaterThan'
            threshold: a.threshold
            failingPeriods: {
              numberOfEvaluationPeriods: 1
              minFailingPeriodsToAlert: 1
            }
          }
        ]
      }
      actions: {
        actionGroups: [actionGroup.id]
      }
    }
  }
]

output actionGroupId string = actionGroup.id
