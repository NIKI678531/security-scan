// Shared builders for page tests. Hooks are mocked per test file; these only shape the data.
import { vi } from "vitest";

import type {
  ApplicationPortfolioItem,
  FindingOut,
  OwnerOut,
  OwnerWorkloadOut,
  RunHealthItem,
  RunHealthRun,
} from "../api/types";

export const query = <T,>(data: T) => ({ data, isPending: false, isError: false, isFetching: false, error: null, refetch: vi.fn() });

export const pendingQuery = () => ({
  data: undefined,
  isPending: true,
  isError: false,
  isFetching: true,
  error: null,
  refetch: vi.fn(),
});

export const mutation = (error: unknown = null) => ({ mutate: vi.fn(), isPending: false, error, reset: vi.fn() });

export const DANIEL: OwnerOut = { oid: "oid-daniel", name: "Daniel Chan", email: "daniel.chan@example.invalid" };
export const PRIYA: OwnerOut = { oid: "oid-priya", name: "Priya Nair", email: "priya.nair@example.invalid" };
export const KEN: OwnerOut = { oid: "oid-ken", name: "Ken Wong", email: "ken.wong@example.invalid" };

export function portfolioItem(overrides: Partial<ApplicationPortfolioItem> = {}): ApplicationPortfolioItem {
  return {
    id: "datafabric2",
    name: "DataFabric 2",
    status: "active",
    tracking_mode: "official",
    owner_migration_required: false,
    owners: [DANIEL, PRIYA],
    progress_30d: { completed: 3, total: 12, rate: 0.25 },
    next_due_at: "2026-11-11T15:59:59Z",
    remediation: { to_do: 3, in_progress: 6, done: 3 },
    open_critical: 1,
    open_high: 4,
    open_medium: 6,
    backlog: 20,
    overdue: 2,
    sla: { met: 5, total: 6, rate: 5 / 6 },
    closed_30d: 3,
    scans: { healthy_required: 2, required_total: 3, runs_30d: 41, freshness: "stale" },
    row_version: 7,
    ...overrides,
  };
}

export function healthRun(overrides: Partial<RunHealthRun> = {}): RunHealthRun {
  return {
    id: 101,
    github_run_id: 17000000101,
    run_number: 88,
    run_attempt: 1,
    html_url: "https://github.com/csop-ai/datafabric2/actions/runs/17000000101",
    event: "push",
    head_branch: "main",
    started_at: "2026-11-03T01:00:00Z",
    completed_at: "2026-11-03T01:10:00Z",
    status: "completed",
    conclusion: "success",
    ingest_status: "imported",
    dq_status: "passed",
    progress: { workflow: "done", artifact: "done", ingest: "done", dq: "done" },
    result: { critical: 0, high: 2, medium: 5, low: 1, info: 0 },
    result_status: "counted",
    ...overrides,
  };
}

export function runHealthItem(overrides: Partial<RunHealthItem> = {}): RunHealthItem {
  return {
    application_id: "datafabric2",
    application_name: "DataFabric 2",
    tracking_mode: "official",
    workflow_id: 1,
    workflow_name: "CI Security Build Pipeline",
    repository: "csop-ai/datafabric2",
    environment: null,
    freshness: "fresh",
    latest: healthRun(),
    recent_problems: [],
    ...overrides,
  };
}

export function finding(overrides: Partial<FindingOut> = {}): FindingOut {
  return {
    id: 123,
    key: "F-000123",
    title: "Formatted SQL query",
    finding_type: "sast",
    scanner: "semgrep",
    rule_id: "python.lang.security.formatted-sql-query",
    application_id: "datafabric2",
    application_name: "DataFabric 2",
    environment: null,
    status: "in_remediation",
    business_priority: "high",
    scanner_severity: "medium",
    effective_priority: "high",
    first_seen_at: "2026-09-01T02:00:00Z",
    last_seen_at: "2026-11-03T02:00:00Z",
    ack_due_at: null,
    fix_due_at: "2026-12-01T02:00:00Z",
    sla_state: "on_track",
    overdue_days: null,
    location: "svr/loader.py:42",
    latest_pr_url: null,
    latest_commit_sha: null,
    observation_count: 4,
    row_version: 3,
    ...overrides,
  };
}

export function workload(owners: OwnerOut[], overrides: Partial<OwnerWorkloadOut> = {}): OwnerWorkloadOut {
  return {
    key: owners
      .map((o) => o.oid)
      .sort()
      .join(","),
    owners,
    application_ids: ["datafabric2"],
    applications: 1,
    progress_30d: { completed: 3, total: 12, rate: 0.25 },
    open_critical: 1,
    open_high: 4,
    open_medium: 6,
    overdue: 2,
    ...overrides,
  };
}

export const me = (globalRole: "security_admin" | "auditor" | "none") => ({
  oid: "oid-me",
  name: "Grace Ho",
  email: null,
  global_role: globalRole,
  app_roles: {},
  capabilities: [],
  auth_mode: "dev",
});
