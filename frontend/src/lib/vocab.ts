// Labels, ordering and glyphs for the domain vocabulary. Every visual state = glyph + label (+ colour).

import type { DQStatus, FindingStatus, FindingType, Freshness, Priority, RunResultStatus, SlaState, StepState, SyncHealth } from "../api/types";

export const PRIORITIES: Priority[] = ["critical", "high", "medium", "low", "info"];

export const PRIORITY_META: Record<Priority, { label: string; glyph: string; rank: number }> = {
  critical: { label: "Critical", glyph: "◆", rank: 5 },
  high: { label: "High", glyph: "▲", rank: 4 },
  medium: { label: "Medium", glyph: "●", rank: 3 },
  low: { label: "Low", glyph: "○", rank: 2 },
  info: { label: "Info", glyph: "·", rank: 1 },
};

export function isPriority(value: string | null | undefined): value is Priority {
  return Boolean(value) && Object.hasOwn(PRIORITY_META, value as string);
}

export function priorityRailColor(value: string | null | undefined): string {
  return isPriority(value) ? `var(--sev-${value})` : "transparent";
}

export const STATUSES: FindingStatus[] = [
  "new",
  "triage",
  "in_remediation",
  "ready_for_retest",
  "reopened",
  "closed",
  "false_positive",
  "risk_accepted",
  "duplicate",
  "invalidated",
];

export const OPEN_STATUSES: FindingStatus[] = [
  "new",
  "triage",
  "in_remediation",
  "ready_for_retest",
  "reopened",
];

export const STATUS_META: Record<FindingStatus, { label: string; glyph: string; tone: string }> = {
  new: { label: "New", glyph: "✦", tone: "new" },
  triage: { label: "Triage", glyph: "◇", tone: "triage" },
  in_remediation: { label: "In remediation", glyph: "⟳", tone: "active" },
  ready_for_retest: { label: "Ready for retest", glyph: "⧗", tone: "retest" },
  closed: { label: "Closed", glyph: "✓", tone: "closed" },
  reopened: { label: "Reopened", glyph: "↺", tone: "reopened" },
  false_positive: { label: "False positive", glyph: "⊘", tone: "muted" },
  risk_accepted: { label: "Risk accepted", glyph: "⚑", tone: "accepted" },
  duplicate: { label: "Duplicate", glyph: "⧉", tone: "muted" },
  invalidated: { label: "Invalidated", glyph: "✕", tone: "muted" },
};

/** Retired statuses that still appear in history (ADR 0014). Never offered as a filter or a target. */
const LEGACY_STATUS_META: Record<string, { label: string; glyph: string; tone: string }> = {
  assigned: { label: "Assigned (legacy)", glyph: "→", tone: "muted" },
};

export function statusMeta(value: string) {
  return (
    STATUS_META[value as FindingStatus] ?? LEGACY_STATUS_META[value] ?? { label: humanize(value), glyph: "•", tone: "muted" }
  );
}

export const DQ_PROBLEM_STATUSES: DQStatus[] = [
  "missing_artifact",
  "unsupported_schema",
  "partial_import",
  "failed",
];

export function isDqProblem(status: string): boolean {
  return (DQ_PROBLEM_STATUSES as string[]).includes(status);
}

export const DQ_META: Record<DQStatus, { label: string; glyph: string; tone: "good" | "warn" | "bad" | "muted" }> = {
  pending: { label: "Pending", glyph: "…", tone: "muted" },
  passed: { label: "Passed", glyph: "✓", tone: "good" },
  passed_with_warnings: { label: "Passed · warnings", glyph: "!", tone: "warn" },
  missing_artifact: { label: "Missing artifact", glyph: "✕", tone: "bad" },
  unsupported_schema: { label: "Unsupported schema", glyph: "✕", tone: "bad" },
  partial_import: { label: "Partial import", glyph: "✕", tone: "bad" },
  failed: { label: "DQ failed", glyph: "✕", tone: "bad" },
  not_applicable: { label: "Not applicable", glyph: "–", tone: "muted" },
};

export function dqMeta(value: string) {
  return DQ_META[value as DQStatus] ?? { label: humanize(value), glyph: "•", tone: "muted" as const };
}

export const FRESHNESS_META: Record<Freshness, { label: string; glyph: string; tone: "good" | "warn" | "bad" }> = {
  fresh: { label: "Fresh", glyph: "●", tone: "good" },
  stale: { label: "Stale", glyph: "◐", tone: "warn" },
  missing: { label: "No scan", glyph: "○", tone: "bad" },
  dq_failed: { label: "DQ failed", glyph: "✕", tone: "bad" },
};

export const SLA_META: Record<SlaState, { label: string; tone: "good" | "warn" | "bad" | "muted" | "neutral" }> = {
  on_track: { label: "On track", tone: "neutral" },
  due_soon: { label: "Due soon", tone: "warn" },
  overdue: { label: "Overdue", tone: "bad" },
  paused: { label: "Paused", tone: "muted" },
  met: { label: "Met", tone: "good" },
  missed: { label: "Missed", tone: "bad" },
  none: { label: "No SLA", tone: "muted" },
};

export const FINDING_TYPES: FindingType[] = ["sast", "dependency", "secret", "dast", "ai_review"];

export const TYPE_META: Record<FindingType, { label: string; short: string }> = {
  sast: { label: "SAST", short: "SAST" },
  dependency: { label: "Dependency", short: "DEP" },
  secret: { label: "Secret", short: "SECRET" },
  dast: { label: "DAST", short: "DAST" },
  ai_review: { label: "AI review", short: "AI" },
};

export function typeMeta(value: string) {
  return TYPE_META[value as FindingType] ?? { label: humanize(value), short: value.toUpperCase() };
}

export const EXCEPTION_LABEL: Record<string, string> = {
  false_positive: "False positive",
  risk_accepted: "Risk accepted",
  duplicate: "Duplicate",
  invalidated: "Invalidated",
};

export const EVIDENCE_LABEL: Record<string, string> = {
  pull_request: "Pull request",
  commit: "Commit",
  deployment: "Deployment",
  configuration: "Configuration",
  scanner_retest: "Scanner retest",
  manual_verification: "Manual verification",
  note: "Note",
};

export const ROLE_LABEL: Record<string, string> = {
  security_admin: "Security Admin",
  auditor: "Management / Auditor",
  app_owner: "Application Owner",
  none: "No global role",
};

export function humanize(value: string | null | undefined): string {
  if (!value) return "—";
  const text = value.replace(/[_-]+/g, " ").trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

const ENV_TYPE_LABEL: Record<string, string> = {
  dev: "Development",
  uat: "UAT",
  production: "Production",
  other: "Other",
};

export function envTypeLabel(value: string): string {
  return ENV_TYPE_LABEL[value] ?? humanize(value);
}

export const SYNC_HEALTH_META: Record<SyncHealth, { label: string; glyph: string; tone: "good" | "warn" | "bad" | "muted" }> = {
  healthy: { label: "Healthy", glyph: "●", tone: "good" },
  delayed: { label: "Delayed", glyph: "◐", tone: "warn" },
  failing: { label: "Failing", glyph: "✕", tone: "bad" },
  never: { label: "Never synced", glyph: "○", tone: "muted" },
};

/** Run health progress: one glyph + state per pipeline stage (spec 0002). */
export const RUN_STEPS: Array<{ key: "workflow" | "artifact" | "ingest" | "dq"; label: string }> = [
  { key: "workflow", label: "Workflow" },
  { key: "artifact", label: "Artifact" },
  { key: "ingest", label: "Import" },
  { key: "dq", label: "DQ" },
];

export const STEP_META: Record<StepState, { label: string; glyph: string }> = {
  done: { label: "Done", glyph: "✓" },
  warn: { label: "Done with warnings", glyph: "!" },
  active: { label: "In progress", glyph: "…" },
  failed: { label: "Failed", glyph: "✕" },
  skipped: { label: "Skipped", glyph: "–" },
  pending: { label: "Pending", glyph: "○" },
};

export const RESULT_STATUS_LABEL: Record<Exclude<RunResultStatus, "counted">, string> = {
  not_counted: "Not counted",
  pending: "Pending",
  not_applicable: "Not applicable",
};
