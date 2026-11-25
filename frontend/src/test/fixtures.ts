// Shared builders for component and route tests. Hooks are mocked per test file; these only shape the data.
import { vi } from "vitest";

import type { AppCounts, ConsoleTab, FindingGroup, LaneCard, Me, PageKey, Permission, Role, RoleAssignment, SlaPolicy } from "../api/types";
import type { AuthValue } from "../auth/context";

export const pendingQuery = () => ({ data: undefined, isPending: true, isError: false, isFetching: true, error: null, dataUpdatedAt: 0, refetch: vi.fn() });

export const mutation = () => ({ mutate: vi.fn(), mutateAsync: vi.fn(), isPending: false, error: null, reset: vi.fn() });

const VIEW: Permission[] = ["view_overview", "view_findings", "view_scan_runs", "view_reports"];

/** Role defaults as seeded (ADR 0033 D5, ADR 0035): Admin without replay / gate / manage_access; Owner works only
 * on their own Applications. */
const PERMISSIONS: Record<Role, Permission[]> = {
  dashboard_admin: [
    ...VIEW,
    "download_remediation_package",
    "set_priority",
    "set_application_sla",
    "upload_scan_results",
    "void_manual_upload",
    "replay",
    "decide_security_gate",
    "maintain_application",
    "maintain_owners",
    "manage_access",
  ],
  admin: [...VIEW, "download_remediation_package", "set_priority", "set_application_sla", "upload_scan_results", "void_manual_upload", "maintain_application", "maintain_owners"],
  application_owner: [...VIEW, "download_remediation_package", "upload_scan_results", "void_manual_upload"],
};

const CONSOLE: Record<Role, ConsoleTab[]> = {
  dashboard_admin: ["people", "roles", "applications"],
  admin: ["applications"],
  application_owner: [],
};

export function me(role: Role, extra: Partial<Me> = {}): Me {
  const owned = role === "application_owner" ? ["datafabric2"] : [];
  const assignment: RoleAssignment = {
    role,
    scope_rule: role === "application_owner" ? "owned" : "all",
    application_ids: owned,
    derived: role === "application_owner",
  };
  const pages: PageKey[] = ["overview", "findings", "reports"];
  return {
    oid: `oid-${role}`,
    name: "Niki Li",
    email: "niki.li@csopasset.com",
    roles: [assignment],
    permissions: Object.fromEntries(PERMISSIONS[role].map((p) => [p, { all: role !== "application_owner", application_ids: owned }])),
    pages,
    home: "overview",
    admin_console: CONSOLE[role],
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

export function laneCard(extra: Partial<LaneCard> = {}): LaneCard {
  return {
    id: 13,
    key: "F-000013",
    name: "Pillow 图像库缓冲区溢出",
    title: "pillow: buffer overflow",
    severity: "critical",
    business_priority: "P0",
    cve: "CVE-2024-28219",
    rule_id: "CVE-2024-28219",
    kind: "dep",
    state: "to_do",
    sla_state: "overdue",
    days_left: null,
    overdue_days: 74,
    due_date: "2026-09-07",
    explanation: { summary: "图像库存在缓冲区溢出。", risk: null, fix: "升级到 10.3.0。", source: "kb" },
    location: "requirements.txt",
    scanner: "trivy",
    run: { id: 267, label: "RUN-17000000267" },
    done_at: null,
    ...extra,
  };
}

export function findingGroup(todo: LaneCard[] = [laneCard()], done: LaneCard[] = []): FindingGroup {
  return {
    application: {
      id: "datafabric2",
      name: "Datafabric2",
      importance: "critical",
      owners: [{ oid: "oid-daniel", name: "Daniel Chan", email: null }],
      onboarding_status: "onboarded",
      onboarded_at: "2026-03-04",
      onboarding_source: "github",
      repository: "csop-ai/datafabric2",
      series_slot: 0,
      row_version: 1,
      counts: COUNTS,
      anomalies: [{ pipeline: "uat", kind: "incomplete" }],
      sla_policy: POLICY,
      priority_policy: { critical: "P0", high: "P1", medium: "P2", low: "P3" },
    },
    matched: todo.length + done.length,
    todo: { items: todo, total: todo.length },
    done: { items: done, total: done.length },
    ai_line: { lead: null, more: [] },
    permissions: { package: true, owners: false, upload: true, sla: true, priority: true },
    package_count: todo.length,
  };
}

export const SLA_POLICY = POLICY;
