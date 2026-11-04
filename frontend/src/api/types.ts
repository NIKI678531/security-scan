// Mirrors backend/sscc/schemas.py - keep the two files in lockstep.
// Datetimes are UTC ISO-8601 strings; dates are "YYYY-MM-DD".

export type ISODateTime = string;
export type ISODate = string;

export type Priority = "critical" | "high" | "medium" | "low" | "info";
export type SlaState = "on_track" | "due_soon" | "overdue" | "paused" | "met" | "missed" | "none";
export type Freshness = "fresh" | "stale" | "missing" | "dq_failed";

export type FindingStatus =
  | "new"
  | "triage"
  | "assigned"
  | "in_remediation"
  | "ready_for_retest"
  | "closed"
  | "reopened"
  | "false_positive"
  | "risk_accepted"
  | "duplicate"
  | "invalidated";

export type DQStatus =
  | "pending"
  | "passed"
  | "passed_with_warnings"
  | "missing_artifact"
  | "unsupported_schema"
  | "partial_import"
  | "failed"
  | "not_applicable";

export type FindingType = "sast" | "dependency" | "secret" | "dast" | "ai_review";

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

// --------------------------------------------------------------------------- identity

export interface MeOut {
  oid: string;
  name: string;
  email: string | null;
  global_role: string; // security_admin | auditor | none
  app_roles: Record<string, string[]>;
  capabilities: string[];
  auth_mode: string;
}

export interface PersonOut {
  oid: string;
  name: string;
  email: string | null;
}

export interface DevPersonaOut {
  key: string;
  name: string;
  description: string;
}

export interface ClientConfigOut {
  auth_mode: string; // "none" | "dev" | "entra"
  environment: string;
  entra_tenant_id: string | null;
  entra_client_id: string | null;
  entra_api_scope: string | null;
  dev_personas: DevPersonaOut[];
}

// --------------------------------------------------------------------------- scan runs

export interface DQMessage {
  code: string;
  level: "error" | "warning" | "info";
  message: string;
  file: string | null;
}

export interface ParseOut {
  id: number;
  file_path: string;
  parser_name: string;
  parser_version: string;
  schema_id: string | null;
  tool_name: string | null;
  tool_version: string | null;
  raw_count: number | null;
  parsed_count: number | null;
  status: string;
  messages: Record<string, unknown>[];
  parsed_at: ISODateTime;
}

export interface ArtifactOut {
  id: number;
  github_artifact_id: number;
  name: string;
  size_bytes: number | null;
  sha256: string | null;
  download_status: string;
  download_error: string | null;
  expired: boolean;
  gh_created_at: ISODateTime | null;
  gh_expires_at: ISODateTime | null;
  parses: ParseOut[];
}

export interface ScanRunOut {
  id: number;
  application_id: string;
  application_name: string;
  repository: string;
  workflow_id: number;
  workflow_name: string;
  github_run_id: number;
  run_number: number | null;
  run_attempt: number;
  html_url: string | null;
  display_title: string | null;
  event: string | null;
  head_branch: string | null;
  head_sha: string | null;
  is_default_branch: boolean;
  environment: string | null;
  started_at: ISODateTime | null;
  completed_at: ISODateTime | null;
  status: string | null;
  conclusion: string | null;
  ingest_status: string;
  artifact_status: string;
  artifact_count: number;
  raw_record_count: number | null;
  imported_observation_count: number | null;
  dq_status: DQStatus;
  dq_summary: string | null;
}

export interface ScanRunDetailOut extends ScanRunOut {
  actor: string | null;
  pull_requests: Record<string, unknown>[];
  dq_messages: DQMessage[];
  artifacts: ArtifactOut[];
  severity_counts: Record<string, number>;
  new_finding_count: number;
  can_replay: boolean;
}

export interface ReplayRequest {
  reason: string;
}

export interface JobOut {
  id: number;
  kind: string;
  status: string;
}

// --------------------------------------------------------------------------- findings

export interface FindingOut {
  id: number;
  key: string;
  title: string;
  finding_type: FindingType;
  scanner: string;
  rule_id: string | null;
  application_id: string;
  application_name: string;
  environment: string | null;
  status: FindingStatus;
  business_priority: Priority | null;
  scanner_severity: Priority;
  effective_priority: Priority;
  assignee_oid: string | null;
  assignee_name: string | null;
  first_seen_at: ISODateTime;
  last_seen_at: ISODateTime;
  ack_due_at: ISODateTime | null;
  fix_due_at: ISODateTime | null;
  sla_state: SlaState;
  overdue_days: number | null;
  location: string | null;
  latest_pr_url: string | null;
  latest_commit_sha: string | null;
  observation_count: number;
  row_version: number;
}

export interface ObservationOut {
  id: number;
  scan_run_id: number;
  github_run_id: number;
  run_url: string | null;
  workflow_name: string;
  head_branch: string | null;
  head_sha: string | null;
  observed_at: ISODateTime;
  scanner: string;
  tool_version: string | null;
  parser_name: string;
  parser_version: string;
  source_record_key: string;
  rule_id: string | null;
  raw_severity: string | null;
  severity_source: string;
  normalized_severity: string;
  title: string;
  message: string | null;
  file_path: string | null;
  start_line: number | null;
  end_line: number | null;
  package_name: string | null;
  package_version: string | null;
  fixed_version: string | null;
  endpoint: string | null;
  http_method: string | null;
  parameter: string | null;
  evidence: Record<string, unknown>;
  is_preliminary: boolean;
  corrections: string[];
}

export interface StatusHistoryOut {
  id: number;
  from_status: string | null;
  to_status: string;
  actor: string;
  reason: string | null;
  created_at: ISODateTime;
}

export interface PriorityChangeOut {
  id: number;
  from_priority: string | null;
  to_priority: string;
  reason: string;
  actor: string;
  created_at: ISODateTime;
}

export interface AssignmentOut {
  id: number;
  assignee_oid: string;
  assignee_name: string;
  assigned_by: string;
  started_at: ISODateTime;
  ended_at: ISODateTime | null;
}

export interface EvidenceOut {
  id: number;
  type: string;
  uri: string | null;
  sha256: string | null;
  description: string | null;
  result: string | null;
  visibility: string;
  submitted_by: string;
  created_at: ISODateTime;
}

export interface ExceptionDecisionOut {
  approver: string;
  approver_role: string;
  decision: string;
  comment: string | null;
  created_at: ISODateTime;
}

export interface ExceptionOut {
  id: number;
  finding_id: number;
  finding_key: string;
  finding_title: string;
  application_id: string;
  type: string;
  status: string;
  reason: string;
  requested_by: string;
  expires_at: ISODateTime | null;
  duplicate_of_key: string | null;
  security_approved_by: string | null;
  owner_approved_by: string | null;
  decided_at: ISODateTime | null;
  created_at: ISODateTime;
  decisions: ExceptionDecisionOut[];
  can_decide: boolean;
  row_version: number;
}

export interface FindingLinkOut {
  kind: string;
  other_finding_id: number;
  other_finding_key: string;
  direction: "outgoing" | "incoming";
  reason: string | null;
  actor: string;
  created_at: ISODateTime;
}

export interface FindingPermissions {
  triage: boolean;
  set_priority: boolean;
  assign: boolean;
  update_remediation: boolean;
  submit_evidence: boolean;
  request_retest: boolean;
  close: boolean;
  request_exception: boolean;
  invalidate: boolean;
  merge_split: boolean;
}

export interface FindingDetailOut extends FindingOut {
  description: string | null;
  recommendation: string | null;
  cwe: string | null;
  category: string | null;
  component: string | null;
  repository: string | null;
  fingerprint: string;
  fingerprint_version: string;
  triaged_at: ISODateTime | null;
  triaged_by: string | null;
  confirmed_at: ISODateTime | null;
  ready_for_retest_at: ISODateTime | null;
  ready_for_retest_by: string | null;
  closed_at: ISODateTime | null;
  closed_by: string | null;
  close_reason: string | null;
  reopen_count: number;
  duplicate_of_key: string | null;
  risk_accepted_until: ISODateTime | null;
  observations: ObservationOut[];
  history: StatusHistoryOut[];
  priority_changes: PriorityChangeOut[];
  assignments: AssignmentOut[];
  evidence: EvidenceOut[];
  exceptions: ExceptionOut[];
  links: FindingLinkOut[];
  allowed_transitions: string[];
  close_blockers: string[];
  permissions: FindingPermissions;
}

export interface VersionedRequest {
  row_version: number;
}

export interface AssignRequest extends VersionedRequest {
  assignee_oid: string;
  assignee_name: string;
  comment?: string | null;
}

export interface TransitionRequest extends VersionedRequest {
  to_status: string;
  reason?: string | null;
  confirm?: boolean;
}

export interface PriorityRequest extends VersionedRequest {
  priority: Priority;
  reason: string;
}

export type EvidenceType =
  | "pull_request"
  | "commit"
  | "deployment"
  | "configuration"
  | "manual_verification"
  | "note";

export interface EvidenceRequest {
  type: EvidenceType;
  uri?: string | null;
  description?: string | null;
  result?: "passed" | "failed" | null;
  visibility?: "internal" | "restricted";
}

export interface RetestRequest extends VersionedRequest {
  comment: string;
  confirm?: boolean;
}

export type ExceptionType = "false_positive" | "risk_accepted" | "duplicate" | "invalidated";

export interface ExceptionCreateRequest extends VersionedRequest {
  type: ExceptionType;
  reason: string;
  expires_on?: ISODate | null;
  duplicate_of_id?: number | null;
  confirm?: boolean;
}

export interface ExceptionDecisionRequest extends VersionedRequest {
  decision: "approve" | "reject";
  comment: string;
  confirm?: boolean;
}

export interface MergeRequest extends VersionedRequest {
  primary_finding_id: number;
  reason: string;
}

export interface SplitRequest extends VersionedRequest {
  observation_ids: number[];
  title: string;
  reason: string;
}

export interface BulkRequest {
  action: "assign" | "set_priority" | "request_retest";
  finding_ids: number[];
  assignee_oid?: string | null;
  assignee_name?: string | null;
  priority?: Priority | null;
  reason: string;
}

export interface BulkResultItem {
  finding_id: number;
  ok: boolean;
  error: string | null;
}

export interface BulkResult {
  results: BulkResultItem[];
}

export interface SavedViewIn {
  name: string;
  page?: "findings" | "scan_runs";
  query: string;
}

export interface SavedViewOut {
  id: number;
  name: string;
  page: string;
  query: string;
  created_at: ISODateTime;
}

// --------------------------------------------------------------------------- applications

export interface WorkflowCoverageOut {
  workflow_id: number;
  name: string;
  repository: string;
  required: boolean;
  expected_cadence_hours: number | null;
  last_run_at: ISODateTime | null;
  last_run_conclusion: string | null;
  last_import_at: ISODateTime | null;
  last_dq_status: string | null;
  freshness: Freshness;
  environment: string | null;
}

export interface ApplicationOut {
  id: string;
  name: string;
  status: string;
  tracking_mode: string;
  business_owner: string | null;
  technical_owner: string | null;
  freshness: Freshness;
  last_scan_at: ISODateTime | null;
  open_critical: number;
  open_high: number;
  backlog: number;
  overdue: number;
  sla_met_rate: number | null;
  new_30d: number;
  closed_30d: number;
  last_deploy_at: ISODateTime | null;
}

export interface RepositoryOut {
  id: number;
  full_name: string;
  default_branch: string;
  github_repo_id: number;
  active: boolean;
}

export interface EnvironmentOut {
  id: number;
  name: string;
  type: string;
  base_url: string | null;
  active: boolean;
}

export interface TrendPoint {
  period_start: ISODate;
  new: number;
  closed: number;
  reopened: number;
  open_total?: number | null;
}

export interface MatrixCell {
  priority: string;
  status: string;
  count: number;
}

export interface AuditEventOut {
  id: number;
  created_at: ISODateTime;
  actor_name: string;
  action: string;
  target_type: string;
  target_id: string | null;
  application_id: string | null;
  details: Record<string, unknown>;
  request_id: string | null;
}

export interface ApplicationDetailOut extends ApplicationOut {
  description: string | null;
  business_owner_email: string | null;
  technical_owner_email: string | null;
  escalation_contact: string | null;
  escalation_contact_email: string | null;
  sla_tier: string;
  owner_group_id: string | null;
  member_group_id: string | null;
  notify_emails: string[];
  teams_channel_configured: boolean;
  onboarded_at: ISODateTime | null;
  repositories: RepositoryOut[];
  environments: EnvironmentOut[];
  workflows: WorkflowCoverageOut[];
  trend: TrendPoint[];
  matrix: MatrixCell[];
  assignees: PersonOut[];
  recent_activity: AuditEventOut[];
  can_edit: boolean;
  row_version: number;
}

export interface ApplicationUpdate extends VersionedRequest {
  name?: string | null;
  description?: string | null;
  business_owner?: string | null;
  business_owner_email?: string | null;
  technical_owner?: string | null;
  technical_owner_email?: string | null;
  escalation_contact?: string | null;
  escalation_contact_email?: string | null;
  notify_emails?: string[] | null;
  status?: "onboarding" | "active" | "retired" | null;
  tracking_mode?: "dry_run" | "official" | null;
  sla_tier?: string | null;
  owner_group_id?: string | null;
  member_group_id?: string | null;
}

// --------------------------------------------------------------------------- overview

export interface CoverageSummary {
  required_workflows: number;
  fresh: number;
  stale: number;
  missing: number;
  dq_failed: number;
  items: WorkflowCoverageOut[];
}

export interface Kpis {
  open_critical: number;
  open_high: number;
  open_total: number;
  overdue: number;
  due_soon: number;
  sla_met_rate: number | null;
  sla_window_days: number;
  mttr_days: number | null;
  pending_exceptions: number;
  ready_for_retest: number;
}

export interface CountItem {
  key: string;
  count: number;
}

export interface AppRankingItem {
  application_id: string;
  application_name: string;
  open_critical: number;
  open_high: number;
  overdue: number;
  backlog: number;
  sla_met_rate: number | null;
  closed_30d: number;
  freshness: Freshness;
}

export interface OverviewOut {
  generated_at: ISODateTime;
  scope_application_ids: string[];
  coverage: CoverageSummary;
  kpis: Kpis;
  trend: TrendPoint[];
  priority_distribution: CountItem[];
  status_distribution: CountItem[];
  type_distribution: CountItem[];
  app_ranking: AppRankingItem[];
  recent_problems: ScanRunOut[];
}

// --------------------------------------------------------------------------- reports

export interface ReportDescriptor {
  key: string;
  title: string;
  description: string;
  formats: string[];
}

export interface HolidayIn {
  day: ISODate;
  name: string;
}

export interface HolidayOut {
  day: ISODate;
  name: string;
  source: string;
}

// --------------------------------------------------------------------------- system (spec 0001)

export type SyncHealth = "healthy" | "delayed" | "failing" | "never";

export interface SyncHealthOut {
  last_sync_at: string | null;
  health: SyncHealth;
}

export interface GithubStatusOut {
  credential: "app" | "none";
  configured: boolean;
  org: string;
  rate_limit_remaining: number | null;
  last_error: string | null;
}

export interface SyncStatusOut {
  last_reconcile_at: string | null;
  next_reconcile_at: string | null;
  interval_minutes: number;
  lookback_hours: number;
  consecutive_failures: number;
  health: SyncHealth;
  last_consistency_check_at: string | null;
  last_consistency_result: { enqueued?: number; count_mismatches?: number[]; audit_chain_ok?: boolean | null } | null;
}

export interface StorageStatusOut {
  engine: "sqlite" | "sql";
  database_path: string | null;
  database_bytes: number | null;
  wal_bytes: number | null;
  schema_version: string | null;
  artifact_dir: string | null;
  artifact_bytes: number;
  artifact_files: number;
  backup_dir: string | null;
  last_backup_at: string | null;
  last_backup_path: string | null;
  last_backup_bytes: number | null;
}

export interface SystemStatusOut {
  github: GithubStatusOut;
  sync: SyncStatusOut;
  storage: StorageStatusOut;
  generated_at: string;
}

export interface AdminJobOut {
  id: number;
  kind: string;
  status: string;
  dedupe_key: string | null;
  attempts: number;
  last_error: string | null;
  created_at: string;
  available_at: string;
  finished_at: string | null;
}

export interface JobQueueOut {
  counts: Record<"pending" | "running" | "done" | "dead", number>;
  oldest_pending_age_s: number | null;
  dead: AdminJobOut[];
}

export interface BackupOut {
  path: string;
  bytes: number;
  removed: string[];
}

export interface AuditChainOut {
  ok: boolean;
  checked: number;
  first_bad_event_id: number | null;
  reason: string | null;
}
