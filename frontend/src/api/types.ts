// API shapes (backend/sscc/api/*). Kept in one place so pages and tests share them.

export type Severity = "critical" | "high" | "medium" | "low";
export type AnySeverity = Severity | "info";
export type Role = "dashboard_admin" | "it_head" | "security_admin" | "application_owner";
export type PageKey = "overview" | "findings" | "applications" | "reports";
export type Pipeline = "ci" | "uat" | "cd";
export type FindingState = "to_do" | "done";
export type SlaState = "done" | "overdue" | "due_soon" | "on_track" | "none";
export type Kind = "dep" | "code" | "ai" | "secret" | "config" | "dast";
export type StageState = "ok" | "fail" | "warn" | "na";
export type AnomalyKind = "failed" | "parse" | "incomplete" | "stale";
export type PipelineStatus = "ok" | "failed" | "not_counted" | "stale" | "none";
export type AuditCategory = "access" | "work" | "package" | "export" | "notify" | "replay";
export type OnboardingStatus = "onboarded" | "not_onboarded";

export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low"];
export const LEAD_SEVERITIES: Severity[] = ["critical", "high", "medium"];
export const PIPELINES: Pipeline[] = ["ci", "uat", "cd"];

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

export interface Me {
  oid: string;
  name: string;
  email: string | null;
  roles: Role[];
  active_role: Role;
  pages: PageKey[];
  home: PageKey | null;
  gateway: boolean;
  capabilities: string[];
  scope: { all: boolean; application_ids: string[] };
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

export interface FindingRow {
  id: number;
  key: string;
  title: string;
  name: string;
  explained: boolean;
  application: { id: string; name: string };
  owners: string[];
  rule_id: string | null;
  cve: string | null;
  kind: Kind;
  finding_type: string;
  pipeline: Pipeline | null;
  scanner: string;
  severity: AnySeverity;
  state: FindingState;
  sla_state: SlaState;
  days_left: number | null;
  overdue_days: number;
  first_seen_at: string;
  response_started_at: string;
  done_at: string | null;
  due_date: string | null;
  location: string | null;
  source_run: { id: number; label: string } | null;
  processing: boolean;
  business_priority: string | null;
  expected_completion: string | null;
  sla_adjusted: boolean;
  row_version: number;
}

/** A selected Finding and the row_version the user saw (bulk edit optimistic lock). */
export interface BulkItem {
  id: number;
  row_version: number;
}

export interface GroupApp extends AppHeader {
  counts: AppCounts;
  anomalies: Array<{ pipeline: Pipeline; kind: AnomalyKind }>;
  sla_policy: SlaPolicy;
}

export interface FindingGroup {
  application: GroupApp;
  matched: number;
  total: number;
  items: FindingRow[];
}

export interface FindingGroups {
  filtered: boolean;
  total: number;
  applications_with_matches: number;
  groups: FindingGroup[];
  rest: FindingGroup[];
  not_onboarded: Array<AppHeader & { counts: null; sla_policy: SlaPolicy }>;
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
  rule_id: string | null;
  cwe: string | null;
  cve: string | null;
  kind: Kind;
  finding_type: string;
  scanner: string;
  pipeline: Pipeline | null;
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
  bindings: Array<{ series_id: number; pipeline: Pipeline; workflow: string; scanner: string; presence: string; last_present_at: string; cleared_at: string | null; watermark_at: string; retired: boolean }>;
  related_runs: RunSummary[];
  work: { business_priority: string | null; expected_completion: string | null; work_note: string | null; processing: boolean };
  permissions: { set_priority: boolean; update_work_fields: boolean };
  row_version: number;
}

// ------------------------------------------------------------------ scan runs

export interface RunSummary {
  id: number;
  label: string;
  github_run_id: number;
  pipeline: Pipeline | null;
  workflow: string | null;
  completed_at: string | null;
  conclusion: string | null;
  dq_status: string;
  ingest_status: string;
  counted: boolean;
  results: number | null;
  raw: number | null;
  stages: StageState[];
  status: PipelineStatus;
  failed_stage: number | null;
  error: string | null;
  branch: string | null;
  sha: string | null;
}

export type PipelineCell = RunSummary | { workflow: string; status: "none" } | null;

export interface RunGroups {
  rows: Array<{
    application: AppHeader;
    pipelines: Record<Pipeline, PipelineCell> | null;
    anomalies: Array<{ pipeline: Pipeline; kind: AnomalyKind }>;
  }>;
  data_updated_at: string;
}

export interface RunDetail extends RunSummary {
  application: AppHeader;
  repository: string;
  html_url: string | null;
  event: string | null;
  actor: string | null;
  started_at: string | null;
  display_title: string | null;
  dq_messages: Array<{ code: string; level: string; message: string; file: string | null }>;
  artifacts: Array<{ name: string; size_bytes: number | null; status: string; sha256: string | null; parses: Array<{ file: string; parser: string; status: string; raw: number | null; parsed: number | null }> }>;
  impact: { application: string; pipeline: Pipeline; state_not_updated: number; counted: boolean };
  related_findings: Array<{ id: number; key: string; name: string; severity: AnySeverity; state: FindingState; location: string | null }>;
  related_total: number;
  gate_decisions: Array<{ decision: string; reason: string; actor: string; at: string }>;
  permissions: { replay: boolean; gate: boolean };
}

// ------------------------------------------------------------------ applications

export interface AppRow extends AppHeader {
  metrics: AppCounts | null;
  pipelines: Record<Pipeline, { status: PipelineStatus; run_id: number | null; label: string | null; completed_at: string | null; workflow: string | null }> | null;
  latest_scan_at: string | null;
}

export interface Opportunity {
  key: string;
  name: string;
  cve: string | null;
  severity: AnySeverity;
  applications: number;
  to_do: number;
  segments: Segment[];
  citations: Citation[];
}

export interface BoardSection {
  application: AppHeader;
  onboarded: boolean;
  counts: { to_do: number; overdue: number; done_in_period: number } | null;
  score: number;
}

export interface RemediationDashboard {
  data_updated_at: string;
  applied: { count: number; scope_total: number; names: string[] };
  kpis: Kpis | null;
  sections: BoardSection[];
  board_severity_counts: SevCounts;
  applications: AppRow[];
  opportunities: Opportunity[];
}

export interface BoardCard {
  id: number;
  key: string;
  name: string;
  title: string;
  severity: AnySeverity;
  cve: string | null;
  rule_id: string | null;
  kind: Kind;
  state: FindingState;
  sla_state: SlaState;
  days_left: number | null;
  overdue_days: number;
  processing: boolean;
  due_date: string | null;
  explanation: { summary: string | null; risk: string | null; fix: string | null; source: string };
  location: string | null;
  scanner: string;
  run: { id: number; label: string } | null;
  done_at: string | null;
}

export interface Board {
  application: AppHeader;
  ai: { lead: Sentence | null; more: Array<Sentence & { label: string }> } | null;
  to_do: BoardCard[];
  done: BoardCard[];
  done_window: "period" | "60d" | null;
}

export interface AppDetail extends AppRow {
  description: string | null;
  notify_emails: string[];
  sla_policy: SlaPolicy;
  workflows: Partial<Record<Pipeline, { id: number; name: string; cadence_hours: number | null; path: string | null }>>;
  kpis: Kpis | null;
  history: Array<{ id: number; label: string; pipeline: Pipeline; workflow: string; completed_at: string | null; dq_status: string; conclusion: string | null; results: number | null; stages: StageState[] }>;
  opportunities: Opportunity[];
  permissions: { configure: boolean; package: boolean };
}

export interface PackageResult {
  id: number;
  file_name: string;
  sha256: string;
  size_bytes: number;
  files: string[];
  audit_event: string;
  download_url: string;
}

export interface SlaPreview {
  applications: number;
  affected: SevCounts;
  overdue: { before: number; after: number };
  due_soon: { before: number; after: number };
}

// ------------------------------------------------------------------ reports & audit

export interface ReportView {
  period: { start: string; end: string };
  previous_period: { start: string; end: string };
  current: KpiValues | null;
  previous: KpiValues | null;
  applications: Array<{ id: string; name: string; onboarded: boolean }>;
  data_updated_at: string;
}

export interface AuditItem {
  id: number;
  key: string;
  at: string;
  actor: { oid: string; name: string; role: string };
  role_label: string;
  category: AuditCategory;
  action: string;
  summary: string;
  application: { id: string; name: string } | null;
  target: { type: string; id: string | null };
  request_id: string | null;
}

export interface AuditView {
  total: number;
  items: AuditItem[];
  actors: Array<{ oid: string; name: string }>;
  by_day: Array<{ date: string; total: number; by_category: Partial<Record<AuditCategory, number>> }>;
  by_category: Partial<Record<AuditCategory, number>>;
  days: number;
  data_updated_at: string;
}

/** Shown instead of the password itself (ADR 0029 D2). */
export type PasswordStatus = "none" | "initial" | "initial_expired" | "user_set";

export interface GatewayUser {
  oid: string;
  name: string;
  email: string | null;
  source: string;
  roles: Role[];
  granted_roles: Role[];
  owned_applications: string[];
  pages: PageKey[] | null;
  scope_all: boolean;
  application_ids: string[];
  access_row_version: number;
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
  /** Account (e-mail, name, status) version. */
  row_version: number;
}

export interface Gateway {
  users: GatewayUser[];
  applications: ScopeApp[];
  roles: Role[];
  pages: PageKey[];
  role_pages: Record<Role, PageKey[]>;
}

export interface Person {
  oid: string;
  name: string;
  email: string | null;
}
