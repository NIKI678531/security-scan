// API shapes (backend/sscc/api/*). Kept in one place so pages and tests share them.

export type Severity = "critical" | "high" | "medium" | "low";
export type AnySeverity = Severity | "info";
/** Three roles (ADR 0031 / 0034): Dashboard Admin, Admin and the derived Application Owner. */
export type Role = "dashboard_admin" | "admin" | "application_owner";
export type PageKey = "overview" | "findings" | "reports";
export type ConsoleTab = "people" | "roles" | "applications";
export type Permission =
  | "view_overview"
  | "view_findings"
  | "view_scan_runs"
  | "view_reports"
  | "download_remediation_package"
  | "set_priority"
  | "set_application_sla"
  | "upload_scan_results"
  | "void_manual_upload"
  | "replay"
  | "decide_security_gate"
  | "maintain_application"
  | "maintain_owners"
  | "manage_access";
export type Pipeline = "ci" | "uat" | "cd";
export type FindingState = "to_do" | "done";
export type SlaState = "done" | "overdue" | "due_soon" | "on_track" | "none";
export type Kind = "dep" | "code" | "ai" | "secret" | "config" | "dast" | "pentest";
export type StageState = "ok" | "fail" | "warn" | "na" | "wait" | "void";
export type AnomalyKind = "failed" | "parse" | "incomplete" | "stale";
export type PipelineStatus = "ok" | "failed" | "not_counted" | "stale" | "none";
export type OnboardingStatus = "onboarded" | "not_onboarded";
export type Importance = "critical" | "high" | "medium";
export type Priority = "P0" | "P1" | "P2" | "P3";
export type Lane = "todo" | "done";
export type TestType = "pentest" | "sast" | "dast" | "sca" | "secret" | "other";
export type UploadMethod = "file" | "report" | "manual_entry";

export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low"];
export const LEAD_SEVERITIES: Severity[] = ["critical", "high", "medium"];
export const PIPELINES: Pipeline[] = ["ci", "uat", "cd"];
export const PRIORITIES: Priority[] = ["P0", "P1", "P2", "P3"];
export const IMPORTANCES: Importance[] = ["critical", "high", "medium"];
export const TEST_TYPES: TestType[] = ["pentest", "sast", "dast", "sca", "secret", "other"];
/** Permission groups of the Admin console tables (prototype round 11). */
export const PERMISSION_GROUPS: Array<{ group: "view" | "work" | "upload" | "manage"; items: Permission[] }> = [
  { group: "view", items: ["view_overview", "view_findings", "view_scan_runs", "view_reports"] },
  { group: "work", items: ["download_remediation_package", "set_priority", "set_application_sla"] },
  { group: "upload", items: ["upload_scan_results", "void_manual_upload"] },
  { group: "manage", items: ["replay", "decide_security_gate", "maintain_application", "maintain_owners", "manage_access"] },
];

export interface AuthConfig {
  mode: "entra" | "password" | "none";
  raw_mode: string;
  domain: string;
  microsoft_enabled: boolean;
  environment: string;
  session_hours: number;
  password_min_length: number;
}

export interface ScopeApp {
  id: string;
  name: string;
  onboarding_status: OnboardingStatus;
  onboarded_at: string | null;
}

export interface RoleAssignment {
  role: Role;
  scope_rule: "all" | "selected" | "owned";
  application_ids: string[];
  derived: boolean;
}

/** Where a permission applies: every live Application, or the listed ones. */
export interface PermissionScope {
  all: boolean;
  application_ids: string[];
}

export interface Me {
  oid: string;
  name: string;
  email: string | null;
  roles: RoleAssignment[];
  permissions: Partial<Record<Permission, PermissionScope>>;
  pages: PageKey[];
  home: PageKey | null;
  admin_console: ConsoleTab[];
  applications: ScopeApp[];
  auth_mode: string;
  session_expires_at: string | null;
}

export interface FilterScope {
  applications: Array<ScopeApp & { to_do: number | null; owners: string[] }>;
  owners: Array<{ oid: string; name: string }>;
}

// ------------------------------------------------------------------ narrative

export type Segment =
  | { t: "text"; v: string }
  | { t: "num"; v: number | string; tone?: "bad" | "overdue" }
  | { t: "app"; id: string; label: string }
  | { t: "finding"; id: number; label: string }
  | { t: "run"; id: number; label: string }
  | { t: "strong"; v: string }
  | { t: "code"; v: string }
  | { t: "query"; q: string; label: string; dim: string | null; kind: string | null };

export interface Citation {
  type: "finding" | "run" | "app";
  id: number | string;
  label: string;
  tip: string | null;
}

export interface Sentence {
  segments: Segment[];
  citations: Citation[];
  key?: string;
  icon?: string;
}

export interface AiLine {
  lead: Sentence | null;
  more: Array<Sentence & { label: string }>;
}

// ------------------------------------------------------------------ metrics

export interface Rate {
  done: number;
  denominator: number;
  rate: number | null;
}

export interface OwnerTime {
  total_days: number;
  owners: number;
  per_owner_days: number | null;
  done: number;
}

export interface KpiValues {
  to_do: number;
  critical: number;
  high: number;
  medium: number;
  low: number;
  overdue: number;
  overdue_by_severity: Record<Severity, number>;
  due_soon: number | null;
  opening: number;
  new: number;
  reappeared: number;
  done_in_period: number;
  remediation_rate: Rate;
  remediation_time_per_owner: OwnerTime;
}

export interface Kpis extends KpiValues {
  previous: KpiValues;
  period: { start: string; end: string };
}

export interface Owner {
  oid: string;
  name: string;
  email: string | null;
}

export interface AppHeader {
  id: string;
  name: string;
  importance: string;
  owners: Owner[];
  onboarding_status: OnboardingStatus;
  onboarded_at: string | null;
  onboarding_source: "github" | "manual" | null;
  repository: string | null;
  series_slot: number | null;
  row_version: number;
}

export interface AppCounts {
  to_do: number;
  critical: number;
  high: number;
  medium: number;
  low: number;
  overdue: number;
  due_soon: number | null;
  done_in_period: number;
  remediation_rate: Rate;
  remediation_time_per_owner: OwnerTime;
  next_due: string | null;
  score: number;
}

export interface SlaPolicy {
  adjusted: boolean;
  days: Record<Severity, number>;
  default_days: Record<Severity, number>;
  clock_start: string | null;
  reason: string | null;
  changed_by: string | null;
  changed_at: string | null;
}

export type PriorityPolicy = Record<Severity, Priority>;

export interface AnomalyItem {
  kind: AnomalyKind;
  application: { id: string; name: string };
  pipeline: Pipeline;
  workflow: string;
  run: { id: number; label: string; dq_status: string } | null;
  at: string | null;
  days: number | null;
  reason: string;
}

export interface HotspotItem {
  key: string;
  raw_key: string | null;
  name: string;
  drill: Extract<Segment, { t: "query" }>;
  severity: AnySeverity;
  applications: number;
  application_names: string[];
  to_do: number;
  history: number[];
  delta: number;
  is_new: boolean;
}

export interface OverviewApp extends AppHeader {
  metrics: {
    to_do: number;
    done_in_period: number;
    remediation_rate: Rate;
    remediation_time_per_owner: OwnerTime;
    critical: number;
    high: number;
    medium: number;
    low: number;
    overdue: number;
  } | null;
  has_critical: boolean;
  has_overdue: boolean;
  score: number;
}

export interface Overview {
  data_updated_at: string;
  kpis: Kpis | null;
  applications: OverviewApp[];
  ai_summary: { lead: Sentence; items: Sentence[]; citation_count: number; generated_at: string };
  hotspots: { dimension: string; lead: Sentence | null; items: HotspotItem[]; total?: number };
  run_anomalies: { lead: Sentence | null; items: AnomalyItem[]; total: number };
}

export type SevCounts = Record<Severity, number>;

export interface RiskSeries {
  range: string;
  metric: string;
  periods: Array<{ start: string; end: string }>;
  series: Array<{
    application_id: string;
    name: string;
    series_slot: number | null;
    values: Array<SevCounts | null>;
    blocked: boolean[];
  }>;
}

// ------------------------------------------------------------------ findings

/** One card of a To do | Done column (Findings groups and Application Detail, Spec 0014). */
export interface LaneCard {
  id: number;
  key: string;
  name: string;
  title: string;
  severity: AnySeverity;
  business_priority: Priority | null;
  cve: string | null;
  rule_id: string | null;
  kind: Kind;
  state: FindingState;
  sla_state: SlaState;
  days_left: number | null;
  overdue_days: number;
  due_date: string | null;
  explanation: { summary: string | null; risk: string | null; fix: string | null; source: string };
  location: string | null;
  scanner: string;
  run: { id: number; label: string } | null;
  done_at: string | null;
}

export interface LanePage {
  items: LaneCard[];
  total: number;
}

export interface GroupPermissions {
  package: boolean;
  owners: boolean;
  upload: boolean;
  sla: boolean;
  priority: boolean;
}

export interface GroupApp extends AppHeader {
  counts: AppCounts;
  anomalies: Array<{ pipeline: Pipeline; kind: AnomalyKind }>;
  sla_policy: SlaPolicy;
  priority_policy: PriorityPolicy;
}

export interface FindingGroup {
  application: GroupApp;
  matched: number;
  todo: LanePage;
  done: LanePage;
  ai_line: AiLine;
  permissions: GroupPermissions;
  package_count: number;
}

export interface FindingGroups {
  filtered: boolean;
  lanes: Lane[];
  total: number;
  applications_with_matches: number;
  groups: FindingGroup[];
  rest: FindingGroup[];
  not_onboarded: Array<AppHeader & { counts: null; sla_policy: SlaPolicy; permissions: GroupPermissions }>;
  data_updated_at: string;
}

export interface ConcentratedCard {
  key: string;
  name: string;
  severity: AnySeverity;
  applications: number;
  application_names: string[];
  to_do: number;
  overdue: number;
  fix: string | null;
  citations: Citation[];
}

export interface FindingsSummary {
  concentrated: { to_do: number; overdue: number; kinds: number; lead: Segment[]; cards: ConcentratedCard[] };
  blind_spots: {
    total: number;
    lead: Segment[];
    not_onboarded: Array<{ id: string; name: string; owners: string[] }>;
    stale: AnomalyItem[];
    not_counted: AnomalyItem[];
  };
}

export interface FindingDetail {
  id: number;
  key: string;
  name: string;
  title: string;
  description: string | null;
  recommendation: string | null;
  application: AppHeader;
  owners: string[];
  severity: AnySeverity;
  state: FindingState;
  sla_state: SlaState;
  days_left: number | null;
  overdue_days: number;
  due_date: string | null;
  sla_policy: SlaPolicy;
  business_priority: Priority | null;
  priority_policy: PriorityPolicy;
  rule_id: string | null;
  cwe: string | null;
  cve: string | null;
  kind: Kind;
  finding_type: string;
  scanner: string;
  pipeline: string | null;
  location: string | null;
  component: string | null;
  package: { name: string; version: string | null; fixed_version: string | null } | null;
  first_seen_at: string;
  response_started_at: string;
  done_at: string | null;
  last_seen_at: string;
  cycle_no: number;
  age_days: number | null;
  response_days: number | null;
  status_basis_run: { id: number; label: string; completed_at: string | null } | null;
  explanation: {
    source: "kb" | "template" | "fallback";
    kb_key: string | null;
    name: string | null;
    summary: string | null;
    risk: string | null;
    fix: string | null;
    acceptance: string;
    references: string[];
  };
  evidence: { scanner: string; rule: string | null; location: string | null; masked: string | null; snippet: string | null; message: string | null };
  identity: { fingerprint: string; asset_scope_key: string; quality: string; rule: string; location: string };
  lifecycle: Array<{ kind: string; from_state: string | null; to_state: string; cycle_no: number; revision: number; at: string; run_id: number | null }>;
  bindings: Array<{
    series_id: number;
    pipeline: string | null;
    workflow: string | null;
    source: "github" | "manual";
    test_type: TestType | null;
    scanner: string;
    presence: string;
    last_present_at: string;
    cleared_at: string | null;
    watermark_at: string;
    retired: boolean;
  }>;
  related_runs: RunSummary[];
  /** The upload behind a manually reported Finding (Spec 0016). */
  manual: { upload_id: number; run_id: number | null; run_label: string | null; test_type: TestType; tool_vendor: string | null; file: string | null; page: number | null } | null;
}

// ------------------------------------------------------------------ scan runs and manual uploads

export interface ManualInfo {
  upload_id: number;
  status: "draft" | "confirmed" | "discarded" | "voided";
  method: UploadMethod;
  test_type: TestType;
  tool_vendor: string | null;
  test_completed_on: string;
  version_ref: string | null;
  notes: string | null;
  uploaded_by: string;
  uploaded_at: string;
  confirmed_by: string | null;
  confirmed_at: string | null;
  voided_by: string | null;
  voided_at: string | null;
  void_reason: string | null;
  row_version: number;
}

export interface RunSummary {
  id: number;
  label: string;
  source: "github" | "manual_upload";
  manual_number: string | null;
  github_run_id: number | null;
  pipeline: string | null;
  workflow: string | null;
  completed_at: string | null;
  conclusion: string | null;
  dq_status: string;
  ingest_status: string;
  counted: boolean;
  results: number | null;
  raw: number | null;
  stages: StageState[];
  status: string;
  failed_stage: number | null;
  error: string | null;
  branch: string | null;
  sha: string | null;
  manual: ManualInfo | null;
}

export type PipelineCell = RunSummary | { workflow: string; status: "none" } | null;

export interface RunGroups {
  rows: Array<{
    application: AppHeader;
    pipelines: Record<Pipeline, PipelineCell> | null;
    manual_only: boolean;
    manual: RunSummary | null;
    anomalies: Array<{ pipeline: Pipeline; kind: AnomalyKind }>;
    permissions: { upload: boolean; remove: boolean };
  }>;
  permissions: { upload: boolean; add_application: boolean };
  data_updated_at: string;
}

export interface RelatedFinding {
  id: number;
  key: string;
  name: string;
  severity: AnySeverity;
  state: FindingState;
  location: string | null;
}

export interface UploadFile {
  id: number;
  name: string;
  size: number;
  sha256: string;
  content_type: string;
}

export interface RunDetail extends RunSummary {
  application: AppHeader;
  related_findings: RelatedFinding[];
  related_total: number;
  permissions: { replay: boolean; gate: boolean; continue: boolean; void: boolean };
  // GitHub runs
  repository?: string;
  html_url?: string | null;
  event?: string | null;
  actor?: string | null;
  started_at?: string | null;
  display_title?: string | null;
  dq_messages?: Array<{ code: string; level: string; message: string; file: string | null }>;
  artifacts?: Array<{ name: string; size_bytes: number | null; status: string; sha256: string | null; parses: Array<{ file: string; parser: string; status: string; raw: number | null; parsed: number | null }> }>;
  impact?: { application: string; pipeline: Pipeline; state_not_updated: number; counted: boolean };
  gate_decisions?: Array<{ decision: string; reason: string; actor: string; at: string }>;
  // manual uploads
  files?: UploadFile[];
  series?: { key: string; test_type: TestType } | null;
  draft_count?: number | null;
  closed_findings?: Array<{ id: number; key: string }>;
  withdrawn?: number;
}

export interface DraftItem {
  seq: number;
  title: string;
  severity: AnySeverity;
  cve: string | null;
  cwe: string | null;
  vendor_issue_id: string | null;
  rule_id: string | null;
  endpoint: string | null;
  http_method: string | null;
  parameter: string | null;
  file_path: string | null;
  symbol: string | null;
  line: number | null;
  location: string | null;
  description: string | null;
  recommendation: string | null;
  evidence_page: number | null;
  extracted_by: string;
  edited: boolean;
  included: boolean;
}

export interface ClosingFinding {
  id: number;
  key: string;
  title: string;
  severity: AnySeverity;
}

export interface ManualDraft {
  id: number;
  scan_run_id: number | null;
  run_label: string | null;
  application: { id: string; name: string };
  method: UploadMethod;
  test_type: TestType;
  tool_vendor: string | null;
  test_completed_on: string;
  version_ref: string | null;
  notes: string | null;
  status: ManualInfo["status"];
  parse_status: "parsed" | "unrecognised";
  messages: Array<{ code: string; level: string; message: string; file?: string | null }>;
  raw_count: number | null;
  items: DraftItem[];
  counts: { total: number; included: number };
  files: UploadFile[];
  closing_findings: ClosingFinding[];
  can_confirm: boolean;
  uploaded_by: string;
  uploaded_at: string;
  row_version: number;
}

/** A hand-entered / edited row as the API takes it (plain text; the server validates). */
export interface ItemInput {
  title: string;
  severity: AnySeverity;
  cve?: string | null;
  cwe?: string | null;
  vendor_issue_id?: string | null;
  endpoint?: string | null;
  http_method?: string | null;
  parameter?: string | null;
  file_path?: string | null;
  symbol?: string | null;
  line?: number | null;
  description?: string | null;
  recommendation?: string | null;
  evidence_page?: number | null;
  included?: boolean;
}

// ------------------------------------------------------------------ applications

export interface AppDetail extends AppHeader {
  metrics: AppCounts | null;
  pipelines: Record<Pipeline, { status: PipelineStatus; run_id: number | null; label: string | null; completed_at: string | null; workflow: string | null }> | null;
  description: string | null;
  notify_emails: string[];
  requested_repository: string | null;
  sources: { github: boolean; manual: boolean };
  sla_policy: SlaPolicy;
  priority_policy: PriorityPolicy;
  workflows: Partial<Record<Pipeline, { id: number; name: string; cadence_hours: number | null; path: string | null }>>;
  kpis: Kpis | null;
  history: RunSummary[];
  lanes: { todo: LanePage; done: LanePage } | null;
  ai_line: AiLine | null;
  package_count: number;
  finding_counts: { total: number; to_do: number };
  permissions: { configure: boolean; owners: boolean; package: boolean; upload: boolean; onboard: boolean };
}

export interface PackageResult {
  id: number;
  file_name: string;
  sha256: string;
  size_bytes: number;
  files: string[];
  findings: string[];
  audit_event: string;
  download_url: string;
}

export interface SlaPreview {
  applications: number;
  affected: SevCounts;
  overdue: { before: number; after: number };
  due_soon: { before: number; after: number };
}

/** Admin console › 应用 row (Spec 0015). */
export interface ConsoleApp {
  id: string;
  name: string;
  importance: Importance;
  owners: Array<{ oid: string; name: string }>;
  onboarding_status: OnboardingStatus;
  onboarding_source: "github" | "manual" | null;
  row_version: number;
  permissions: { maintain_application: boolean; maintain_owners: boolean };
}

export interface ConsoleApps {
  items: ConsoleApp[];
  permissions: { add: boolean; restore: boolean };
}

export interface RemovedApp {
  id: string;
  name: string;
  owners: Array<{ oid: string; name: string }>;
  removed_at: string;
  removed_by: string | null;
  findings: number;
  to_do: number;
  row_version: number;
}

// ------------------------------------------------------------------ reports

export interface ReportView {
  period: { start: string; end: string };
  previous_period: { start: string; end: string };
  current: KpiValues | null;
  previous: KpiValues | null;
  applications: Array<{ id: string; name: string; onboarded: boolean }>;
  data_updated_at: string;
}

// ------------------------------------------------------------------ Admin console

/** Shown instead of the password itself (ADR 0029 D2). */
export type PasswordStatus = "none" | "initial" | "initial_expired" | "user_set";
export type ConfigurableRole = "admin" | "application_owner";
export type Adjustments = Partial<Record<ConfigurableRole, Partial<Record<Permission, boolean>>>>;

export interface GrantedRole {
  role: "dashboard_admin" | "admin";
  scope_rule: "all" | "selected";
  application_ids: string[];
}

export interface GatewayUser {
  oid: string;
  name: string;
  email: string | null;
  source: string;
  roles: GrantedRole[];
  owned_application_ids: string[];
  adjustments: Adjustments;
  has_adjustments: boolean;
  adjustable_roles: ConfigurableRole[];
  no_role: boolean;
  status: "active" | "disabled";
  disabled_at: string | null;
  disabled_by: string | null;
  password_status: PasswordStatus;
  password_set_at: string | null;
  password_set_by: string | null;
  password_expires_at: string | null;
  credential_row_version: number;
  last_sign_in_at: string | null;
  /** Person version: account, status, roles, ownership and adjustments all claim it. */
  row_version: number;
}

export interface Gateway {
  users: GatewayUser[];
  applications: Array<ScopeApp & { owners: Array<{ oid: string; name: string }> }>;
  roles: Role[];
  permissions: Permission[];
  role_defaults: Record<ConfigurableRole, Permission[]>;
  locked: Record<ConfigurableRole, Permission[]>;
}

export interface RoleRow {
  role: Role;
  permissions: Permission[];
  locked: Permission[];
  editable: boolean;
  holders: number;
  adjusted: number;
  row_version: number;
}

export interface Person {
  oid: string;
  name: string;
  email: string | null;
}
