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
  app_roles: Record<string, string[]>; // application_id -> [app_owner|auditor]
  capabilities: string[];
  auth_mode: string;
}

export interface PersonOut {
  oid: string;
  name: string;
  email: string | null;
}

/** An Application Owner (ADR 0014). */
export interface OwnerOut {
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

/** Legacy Finding assignment history (ADR 0014): read-only. */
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
  owners: OwnerOut[];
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
  action: "set_priority" | "request_retest";
  finding_ids: number[];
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

/** Findings open 30 days ago plus findings first seen since; completed = currently closed (spec 0002). */
export interface Progress30d {
  completed: number;
  total: number;
  rate: number | null; // null when total == 0
}

export interface SlaSummary {
  met: number;
  total: number;
  rate: number | null;
}

export interface ScanSummary {
  healthy_required: number;
  required_total: number;
  runs_30d: number;
  freshness: Freshness;
}

/** One row per Application, shared by Overview, Findings groups and Applications (spec 0002). */
export interface ApplicationPortfolioItem {
  id: string;
  name: string;
  status: string;
  tracking_mode: string;
  owner_migration_required: boolean;
  owners: OwnerOut[];
  progress_30d: Progress30d;
  next_due_at: ISODateTime | null;
  remediation: RemediationCounts;
  open_critical: number;
  open_high: number;
  open_medium: number;
  backlog: number;
  overdue: number;
  sla: SlaSummary;
  closed_30d: number;
  scans: ScanSummary;
  row_version: number;
}

export interface RunApplicationGroupOut {
  application: ApplicationPortfolioItem;
  matched: number;
}

export interface RemediationCounts {
  to_do: number;
  in_progress: number;
  done: number;
}

export interface RemediationLaneOut {
  items: FindingOut[];
  total: number;
}

export interface ApplicationRemediationBoardOut {
  application: ApplicationPortfolioItem;
  to_do: RemediationLaneOut;
  in_progress: RemediationLaneOut;
  done: RemediationLaneOut;
}

export interface OwnersUpdate extends VersionedRequest {
  owner_oids: string[];
}

export interface OwnerWorkloadOut {
  key: string; // owner oids in display order, comma separated; "" = applications without owners
  owners: OwnerOut[];
  application_ids: string[];
  applications: number;
  progress_30d: Progress30d;
  open_critical: number;
  open_high: number;
  open_medium: number;
  overdue: number;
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

export interface ApplicationDetailOut extends ApplicationPortfolioItem {
  description: string | null;
  escalation_contact: string | null;
  escalation_contact_email: string | null;
  sla_tier: string;
  auditor_group_id: string | null;
  notify_emails: string[];
  teams_channel_configured: boolean;
  onboarded_at: ISODateTime | null;
  repositories: RepositoryOut[];
  environments: EnvironmentOut[];
  workflows: WorkflowCoverageOut[];
  trend: TrendPoint[];
  matrix: MatrixCell[];
  recent_activity: AuditEventOut[];
  can_edit: boolean;
  can_manage_owners: boolean;
}

export interface ApplicationUpdate extends VersionedRequest {
  name?: string | null;
  description?: string | null;
  escalation_contact?: string | null;
  escalation_contact_email?: string | null;
  notify_emails?: string[] | null;
  status?: "onboarding" | "active" | "retired" | null;
  tracking_mode?: "dry_run" | "official" | null;
  sla_tier?: string | null;
  auditor_group_id?: string | null;
}

// --------------------------------------------------------------------------- overview & run health

export type StepState = "done" | "warn" | "active" | "failed" | "skipped" | "pending";

/** Four pipeline stages mapped from the Run's own status fields; never a fabricated percentage. */
export interface RunProgress {
  workflow: StepState;
  artifact: StepState;
  ingest: StepState;
  dq: StepState;
}

export interface RunResult {
  critical: number;
  high: number;
  medium: number;
  low: number;
  info: number;
}

export type RunResultStatus = "counted" | "not_counted" | "pending" | "not_applicable";

export interface RunHealthRun {
  id: number;
  github_run_id: number;
  run_number: number | null;
  run_attempt: number;
  html_url: string | null;
  event: string | null;
  head_branch: string | null;
  started_at: ISODateTime | null;
  completed_at: ISODateTime | null;
  status: string | null;
  conclusion: string | null;
  ingest_status: string;
  dq_status: DQStatus;
  progress: RunProgress;
  result: RunResult | null; // Scanner Severity counts; null unless imported with DQ passed
  result_status: RunResultStatus;
}

export interface RunHealthItem {
  application_id: string;
  application_name: string;
  tracking_mode: string;
  workflow_id: number;
  workflow_name: string;
  repository: string;
  environment: string | null;
  freshness: Freshness;
  latest: RunHealthRun | null;
  recent_problems: RunHealthRun[];
}

export interface Kpis {
  open_critical: number;
  open_high: number;
  overdue: number;
  due_soon: number;
}

export interface OverviewOut {
  generated_at: ISODateTime;
  scope_application_ids: string[];
  kpis: Kpis | null; // null when no official Application is in the selected scope
  applications: ApplicationPortfolioItem[];
  run_health: RunHealthItem[];
}

export interface FindingGroupOut {
  application: ApplicationPortfolioItem;
  matched: number;
}

// --------------------------------------------------------------------------- reports

export interface ReportDescriptor {
  key: string;
  title: string;
  description: string;
  formats: string[];
}

// --------------------------------------------------------------------------- system health (ADR 0013)

export type SyncHealth = "healthy" | "delayed" | "failing" | "never";

export interface SyncHealthOut {
  last_sync_at: ISODateTime | null;
  health: SyncHealth;
}
