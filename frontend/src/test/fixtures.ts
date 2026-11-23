// Shared builders for component and route tests. Hooks are mocked per test file; these only shape the data.
import { vi } from "vitest";

import type { AppCounts, FindingGroup, FindingRow, Me, PageKey, Role, SlaPolicy } from "../api/types";
import type { AuthValue } from "../auth/context";

export const pendingQuery = () => ({ data: undefined, isPending: true, isError: false, isFetching: true, error: null, dataUpdatedAt: 0, refetch: vi.fn() });

export const mutation = () => ({ mutate: vi.fn(), mutateAsync: vi.fn(), isPending: false, error: null, reset: vi.fn() });

const PAGES: Record<Role, PageKey[]> = {
  dashboard_admin: ["overview", "findings", "applications", "reports"],
  it_head: ["overview", "findings", "reports"],
  security_admin: ["overview", "findings", "reports"],
  application_owner: ["applications", "reports"],
};

export function me(role: Role, extra: Partial<Me> = {}): Me {
  return {
    oid: `oid-${role}`,
    name: "Niki Li",
    email: "niki.li@csopasset.com",
    roles: [role],
    active_role: role,
    pages: PAGES[role],
    home: role === "application_owner" ? "applications" : "overview",
    gateway: role === "dashboard_admin",
    capabilities: [],
    scope: { all: role !== "application_owner", application_ids: role === "application_owner" ? ["datafabric2"] : [] },
    applications: [],
    auth_mode: "password",
    session_expires_at: null,
    ...extra,
  };
}

export function auth(user: Me | null, extra: Partial<AuthValue> = {}): AuthValue {
  return {
    config: { mode: "password", raw_mode: "password", domain: "csopasset.com", microsoft_enabled: false, environment: "dev", session_hours: 8, password_min_length: 12 },
    me: user,
    loading: false,
    signedOut: user === null,
    unavailable: null,
    switchRole: vi.fn(),
    signOut: vi.fn(),
    refresh: vi.fn(),
    ...extra,
  };
}

const POLICY: SlaPolicy = {
  adjusted: false,
  days: { critical: 1, high: 5, medium: 15, low: 30 },
  default_days: { critical: 1, high: 5, medium: 15, low: 30 },
  clock_start: null,
  reason: null,
  changed_by: null,
  changed_at: null,
};

const COUNTS: AppCounts = {
  to_do: 1,
  critical: 1,
  high: 0,
  medium: 0,
  low: 0,
  overdue: 1,
  due_soon: 0,
  done_in_period: 0,
  remediation_rate: { done: 0, denominator: 1, rate: 0 },
  remediation_time_per_owner: { total_days: 0, owners: 0, per_owner_days: null, done: 0 },
  next_due: null,
  score: 10,
};

export function findingRow(extra: Partial<FindingRow> = {}): FindingRow {
  return {
    id: 13,
    key: "F-000013",
    title: "pillow: buffer overflow",
    name: "Pillow 图像库缓冲区溢出",
    explained: true,
    application: { id: "datafabric2", name: "Datafabric2" },
    owners: ["Daniel Chan"],
    rule_id: "CVE-2024-28219",
    cve: "CVE-2024-28219",
    kind: "dep",
    finding_type: "dependency",
    pipeline: "ci",
    scanner: "trivy",
    severity: "critical",
    state: "to_do",
    sla_state: "overdue",
    days_left: null,
    overdue_days: 74,
    first_seen_at: "2026-09-05T01:00:00Z",
    response_started_at: "2026-09-05T01:00:00Z",
    done_at: null,
    due_date: "2026-09-07",
    location: "requirements.txt",
    source_run: { id: 267, label: "RUN-17000000267" },
    processing: false,
    business_priority: null,
    expected_completion: null,
    sla_adjusted: false,
    row_version: 1,
    ...extra,
  };
}

export function findingGroup(items: FindingRow[] = [findingRow()]): FindingGroup {
  return {
    application: {
      id: "datafabric2",
      name: "Datafabric2",
      importance: "critical",
      owners: [{ oid: "oid-daniel", name: "Daniel Chan", email: null }],
      onboarding_status: "onboarded",
      onboarded_at: "2026-03-04",
      repository: "csop-ai/datafabric2",
      series_slot: 0,
      row_version: 1,
      counts: COUNTS,
      anomalies: [{ pipeline: "uat", kind: "incomplete" }],
      sla_policy: POLICY,
    },
    matched: items.length,
    total: items.length,
    items,
  };
}
