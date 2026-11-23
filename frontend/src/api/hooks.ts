// React Query hooks. Page queries re-read every 60 s (Spec 0011 §页头与数据更新) and keep the previous data
// while refreshing, so filters, open groups and scroll position never reset and numbers never flash to 0.
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useI18n } from "../i18n";
import { apiGet, apiPatch, apiPost, apiPut, type QueryParams } from "./client";
import type {
  AppDetail,
  AuditView,
  AuthConfig,
  Board,
  BulkItem,
  FilterScope,
  FindingDetail,
  FindingGroups,
  FindingRow,
  FindingsSummary,
  Gateway,
  GatewayUser,
  Me,
  Overview,
  PackageResult,
  Person,
  RemediationDashboard,
  ReportView,
  RiskSeries,
  RunDetail,
  RunGroups,
  RunSummary,
  SlaPreview,
} from "./types";

export const REFRESH_MS = 60_000;

const page = { refetchInterval: REFRESH_MS, placeholderData: keepPreviousData, refetchIntervalInBackground: false };

export function useAuthConfig() {
  return useQuery({ queryKey: ["auth-config"], queryFn: () => apiGet<AuthConfig>("/api/auth/config"), staleTime: Infinity });
}

export function useMe(enabled: boolean, role: string | null) {
  return useQuery({ queryKey: ["me", role], queryFn: () => apiGet<Me>("/api/me"), enabled, staleTime: 30_000, retry: false });
}

export function useScope() {
  return useQuery({ queryKey: ["scope"], queryFn: () => apiGet<FilterScope>("/api/scope"), staleTime: 60_000 });
}

export function useOverview(params: QueryParams) {
  const { lang } = useI18n();
  return useQuery({ queryKey: ["overview", lang, params], queryFn: () => apiGet<Overview>("/api/overview", params), ...page });
}

export function useRiskSeries(params: QueryParams) {
  return useQuery({ queryKey: ["risk-series", params], queryFn: () => apiGet<RiskSeries>("/api/overview/risk-series", params), ...page });
}

export function useFindingGroups(params: QueryParams) {
  const { lang } = useI18n();
  return useQuery({ queryKey: ["finding-groups", lang, params], queryFn: () => apiGet<FindingGroups>("/api/findings/groups", params), ...page });
}

export function useFindingList(params: QueryParams, enabled: boolean) {
  const { lang } = useI18n();
  return useQuery({
    queryKey: ["findings", lang, params],
    queryFn: () => apiGet<{ total: number; items: FindingRow[] }>("/api/findings", params),
    enabled,
    ...page,
  });
}

export function useFindingsSummary(params: QueryParams) {
  const { lang } = useI18n();
  return useQuery({ queryKey: ["findings-summary", lang, params], queryFn: () => apiGet<FindingsSummary>("/api/findings/summary", params), ...page });
}

export function useFinding(id: number) {
  const { lang } = useI18n();
  return useQuery({ queryKey: ["finding", lang, id], queryFn: () => apiGet<FindingDetail>(`/api/findings/${id}`), enabled: id > 0, ...page });
}

export function useRunGroups(enabled: boolean) {
  return useQuery({ queryKey: ["run-groups"], queryFn: () => apiGet<RunGroups>("/api/scan-runs/groups"), enabled, ...page });
}

export function useRun(id: number) {
  const { lang } = useI18n();
  return useQuery({ queryKey: ["run", lang, id], queryFn: () => apiGet<RunDetail>(`/api/scan-runs/${id}`), enabled: id > 0, ...page });
}

export function useRunHistory(applicationId: string, enabled = true) {
  return useQuery({
    queryKey: ["run-history", applicationId],
    queryFn: () => apiGet<{ items: Array<RunSummary & { application_id: string }> }>("/api/scan-runs", { application_id: applicationId, limit: 12 }),
    enabled,
    ...page,
  });
}

export function useDashboard(params: QueryParams) {
  const { lang } = useI18n();
  return useQuery({
    queryKey: ["dashboard", lang, params],
    queryFn: () => apiGet<RemediationDashboard>("/api/applications/remediation-dashboard", params),
    ...page,
  });
}

export function useBoard(appId: string, params: QueryParams, enabled: boolean) {
  const { lang } = useI18n();
  return useQuery({
    queryKey: ["board", lang, appId, params],
    queryFn: () => apiGet<Board>(`/api/applications/${encodeURIComponent(appId)}/remediation-board`, params),
    enabled,
    ...page,
  });
}

export function useAppDetail(appId: string) {
  const { lang } = useI18n();
  return useQuery({ queryKey: ["app", lang, appId], queryFn: () => apiGet<AppDetail>(`/api/applications/${encodeURIComponent(appId)}`), ...page });
}

export function usePeople(q: string, enabled: boolean) {
  return useQuery({ queryKey: ["people", q], queryFn: () => apiGet<Person[]>("/api/people", { q }), enabled, staleTime: 30_000 });
}

export function useReports(params: QueryParams, enabled: boolean) {
  return useQuery({ queryKey: ["reports", params], queryFn: () => apiGet<ReportView>("/api/reports", params), enabled, ...page });
}

export function useAuditEvents(params: QueryParams, enabled: boolean) {
  const { lang } = useI18n();
  return useQuery({ queryKey: ["audit", lang, params], queryFn: () => apiGet<AuditView>("/api/audit-events", params), enabled, ...page });
}

export function useGateway(q: string) {
  return useQuery({ queryKey: ["gateway", q], queryFn: () => apiGet<Gateway>("/api/gateway/users", { q }), ...page });
}

export function useSlaPreview(params: QueryParams, enabled: boolean) {
  return useQuery({
    queryKey: ["sla-preview", params],
    queryFn: () => apiGet<SlaPreview>("/api/applications/sla-policy/preview", params),
    enabled,
    staleTime: 5_000,
  });
}

// ------------------------------------------------------------------ mutations

function useInvalidate() {
  const client = useQueryClient();
  return () => client.invalidateQueries({ predicate: (q) => !["auth-config", "me"].includes(String(q.queryKey[0])) });
}

export interface WorkFields {
  business_priority?: string | null;
  expected_completion?: string | null;
  work_note?: string | null;
  processing?: boolean;
}

export function usePatchFinding(id: number) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: WorkFields & { row_version: number }) => apiPatch<{ row_version: number }>(`/api/findings/${id}`, body),
    onSuccess: invalidate,
  });
}

export function useBulkUpdate() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: WorkFields & { items: BulkItem[] }) => apiPost<{ updated: number; requested: number }>("/api/findings/bulk", body),
    onSuccess: invalidate,
  });
}

export function usePutOwners(appId: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: { row_version: number; owner_oids: string[] }) =>
      apiPut<{ row_version: number }>(`/api/applications/${encodeURIComponent(appId)}/owners`, body),
    onSuccess: invalidate,
  });
}

export interface SlaRequest {
  items: Array<{ application_id: string; row_version: number }>;
  days: Record<"critical" | "high" | "medium" | "low", number>;
  clock_start: { mode: "first_seen" | "date"; date?: string };
  reason: string;
}

export function usePutSla() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: SlaRequest) => apiPut<{ audit_events: string[] }>("/api/applications/sla-policy", body),
    onSuccess: invalidate,
  });
}

export function useCreatePackage(appId: string) {
  return useMutation({
    mutationFn: (body: { finding_ids: number[]; filters: Record<string, string | string[]> }) =>
      apiPost<PackageResult>(`/api/applications/${encodeURIComponent(appId)}/remediation-package`, body),
  });
}

export function useReplay(runId: number) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: { reason: string; idempotency_key: string }) => apiPost<{ job_id: number; duplicate: boolean }>(`/api/scan-runs/${runId}/replay`, body),
    onSuccess: invalidate,
  });
}

export function useGate(runId: number) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: { decision: "approve" | "reject"; reason: string }) => apiPost<{ id: number }>(`/api/security-gates/${runId}/decision`, body),
    onSuccess: invalidate,
  });
}

export function usePatchApp(appId: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: { row_version: number; name?: string; importance?: string; notify_emails?: string[]; cadence_hours?: Record<string, number> }) =>
      apiPatch<{ row_version: number }>(`/api/applications/${encodeURIComponent(appId)}`, body),
    onSuccess: invalidate,
  });
}

export function useGatewayAdd() {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: { account: string; display_name?: string; password?: string }) => apiPost<GatewayUser>("/api/gateway/users", body),
    onSuccess: invalidate,
  });
}

export function useGatewayAccess(oid: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: { row_version: number; roles: string[]; pages: string[] | null; scope_all: boolean; application_ids: string[] }) =>
      apiPut<GatewayUser>(`/api/gateway/users/${encodeURIComponent(oid)}/access`, body),
    onSuccess: invalidate,
  });
}

/** Set or reset an initial password (Spec 0013). The response never contains the password. */
export function useGatewayPassword(oid: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: { row_version: number; password: string }) =>
      apiPut<GatewayUser>(`/api/gateway/users/${encodeURIComponent(oid)}/password`, body),
    onSuccess: invalidate,
  });
}

export function useGatewayAccount(oid: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: { row_version: number; email?: string; display_name?: string }) =>
      apiPatch<GatewayUser>(`/api/gateway/users/${encodeURIComponent(oid)}`, body),
    onSuccess: invalidate,
  });
}

export function useGatewayStatus(oid: string) {
  const invalidate = useInvalidate();
  return useMutation({
    mutationFn: (body: { row_version: number; enabled: boolean }) =>
      apiPut<GatewayUser>(`/api/gateway/users/${encodeURIComponent(oid)}/status`, body),
    onSuccess: invalidate,
  });
}

/** Change one's own password (current password required; other sessions end). */
export function useChangePassword() {
  return useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) => apiPost<undefined>("/api/auth/password", body),
  });
}
