// React Query hooks. Page queries re-read every 60 s (Spec 0011 §页头与数据更新) and keep the previous data
// while refreshing, so filters, open groups and scroll position never reset and numbers never flash to 0.
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useI18n } from "../i18n";
import { apiGet, apiPatch, apiPost, apiPostForm, apiPut, type QueryParams } from "./client";
import type {
  AppDetail,
  AuthConfig,
  ClosingFinding,
  ConsoleApps,
  FilterScope,
  FindingDetail,
  FindingGroups,
  FindingsSummary,
  Gateway,
  GatewayUser,
  GrantedRole,
  ItemInput,
  Lane,
  LanePage,
  ManualDraft,
  Me,
  Overview,
  PackageResult,
  Person,
  Permission,
  PriorityPolicy,
  RemovedApp,
  ReportView,
  RiskSeries,
  RoleRow,
  RunDetail,
  RunGroups,
  RunSummary,
  SlaPreview,
  TestType,
  UploadMethod,
} from "./types";

export const REFRESH_MS = 60_000;

const page = { refetchInterval: REFRESH_MS, placeholderData: keepPreviousData, refetchIntervalInBackground: false };

export function useAuthConfig() {
  return useQuery({ queryKey: ["auth-config"], queryFn: () => apiGet<AuthConfig>("/api/auth/config"), staleTime: Infinity });
}

export function useMe(enabled: boolean) {
  return useQuery({ queryKey: ["me"], queryFn: () => apiGet<Me>("/api/me"), enabled, staleTime: 30_000, retry: false });
}

/** Filter options of one page (its view permission's scope). */
export function useScope(pageKey?: "overview" | "findings" | "runs" | "reports") {
  return useQuery({
    queryKey: ["scope", pageKey ?? "any"],
    queryFn: () => apiGet<FilterScope>("/api/scope", { page: pageKey }),
    staleTime: 60_000,
  });
}

export function useOverview(params: QueryParams) {
  const { lang } = useI18n();
  return useQuery({ queryKey: ["overview", lang, params], queryFn: () => apiGet<Overview>("/api/overview", params), ...page });
}

export function useRiskSeries(params: QueryParams) {
  return useQuery({ queryKey: ["risk-series", params], queryFn: () => apiGet<RiskSeries>("/api/overview/risk-series", params), ...page });
}

export function useFindingGroups(params: QueryParams, enabled = true) {
  const { lang } = useI18n();
  return useQuery({
    queryKey: ["finding-groups", lang, params],
    queryFn: () => apiGet<FindingGroups>("/api/findings/groups", params),
    enabled,
    ...page,
  });
}

/** 「展开其余 n 条」: the rest of one column with the page's filters and card order. */
export function useLane(appId: string, lane: Lane, params: QueryParams, enabled: boolean) {
  const { lang } = useI18n();
  return useQuery({
    queryKey: ["lane", lang, appId, lane, params],
    queryFn: () => apiGet<LanePage>(`/api/findings/groups/${encodeURIComponent(appId)}/lane/${lane}`, params),
    enabled,
    ...page,
  });
}

export function useFindingsSummary(params: QueryParams, enabled: boolean) {
  const { lang } = useI18n();
  return useQuery({
    queryKey: ["findings-summary", lang, params],
    queryFn: () => apiGet<FindingsSummary>("/api/findings/summary", params),
    enabled,
    ...page,
  });
}

export function useFinding(id: number) {
  const { lang } = useI18n();
  return useQuery({ queryKey: ["finding", lang, id], queryFn: () => apiGet<FindingDetail>(`/api/findings/${id}`), enabled: id > 0, ...page });
}

export function useRunGroups(enabled: boolean) {
  return useQuery({ queryKey: ["run-groups"], queryFn: () => apiGet<RunGroups>("/api/scan-runs/groups"), enabled, ...page });
}

export function useManualRuns(enabled: boolean) {
  return useQuery({
    queryKey: ["manual-runs"],
    queryFn: () => apiGet<{ items: Array<RunSummary & { application_id: string }> }>("/api/scan-runs", { source: "manual_upload", limit: 100 }),
    enabled,
    ...page,
  });
}

export function useRun(id: number) {
  const { lang } = useI18n();
  return useQuery({ queryKey: ["run", lang, id], queryFn: () => apiGet<RunDetail>(`/api/scan-runs/${id}`), enabled: id > 0, ...page });
}

export function useAppDetail(appId: string) {
  const { lang } = useI18n();
  return useQuery({ queryKey: ["app", lang, appId], queryFn: () => apiGet<AppDetail>(`/api/applications/${encodeURIComponent(appId)}`), ...page });
}

export function useConsoleApps(enabled: boolean) {
  return useQuery({ queryKey: ["console-apps"], queryFn: () => apiGet<ConsoleApps>("/api/applications", { manage: true }), enabled, ...page });
}

export function useRemovedApps(enabled: boolean) {
  return useQuery({ queryKey: ["removed-apps"], queryFn: () => apiGet<{ items: RemovedApp[] }>("/api/applications", { removed: true }), enabled, ...page });
}

export function usePeople(q: string, enabled: boolean) {
  return useQuery({ queryKey: ["people", q], queryFn: () => apiGet<Person[]>("/api/people", { q }), enabled, staleTime: 30_000 });
}

export function useReports(params: QueryParams, enabled: boolean) {
  return useQuery({ queryKey: ["reports", params], queryFn: () => apiGet<ReportView>("/api/reports", params), enabled, ...page });
}

export function useGateway(q: string) {
  return useQuery({ queryKey: ["gateway", q], queryFn: () => apiGet<Gateway>("/api/gateway/users", { q }), ...page });
}

export function useRoles(enabled: boolean) {
  return useQuery({ queryKey: ["gateway-roles"], queryFn: () => apiGet<{ roles: RoleRow[] }>("/api/gateway/roles"), enabled, ...page });
}

export function useSlaPreview(params: QueryParams, enabled: boolean) {
  return useQuery({
    queryKey: ["sla-preview", params],
    queryFn: () => apiGet<SlaPreview>("/api/applications/sla-policy/preview", params),
    enabled,
    staleTime: 5_000,
  });
}

export function useDraft(uploadId: number | null) {
  return useQuery({
    queryKey: ["manual-draft", uploadId],
    queryFn: () => apiGet<ManualDraft>(`/api/manual-uploads/${uploadId ?? 0}`),
    enabled: uploadId !== null,
  });
}

// ------------------------------------------------------------------ mutations

/** Re-read every page query after a write (and after the Admin console's two-step save). */
export function useRefreshAll() {
  const client = useQueryClient();
  return () => client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "auth-config" });
}

export function usePutOwners(appId: string) {
  const invalidate = useRefreshAll();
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
  const invalidate = useRefreshAll();
  return useMutation({
    mutationFn: (body: SlaRequest) => apiPut<{ audit_events: string[] }>("/api/applications/sla-policy", body),
    onSuccess: invalidate,
  });
}

export function usePutPriority() {
  const invalidate = useRefreshAll();
  return useMutation({
    mutationFn: (body: { applications: Array<{ id: string; row_version: number }>; priorities: PriorityPolicy }) =>
      apiPut<{ applications: Array<{ id: string; row_version: number }>; audit_events: string[] }>("/api/applications/priority-policy", body),
    onSuccess: invalidate,
  });
}

/** One package per Application with all its current To do Findings (ADR 0035 D5). */
export function useCreatePackage(appId: string) {
  return useMutation({ mutationFn: () => apiPost<PackageResult>(`/api/applications/${encodeURIComponent(appId)}/remediation-package`, {}) });
}

export function useReplay(runId: number) {
  const invalidate = useRefreshAll();
  return useMutation({
    mutationFn: (body: { reason: string; idempotency_key: string }) => apiPost<{ job_id: number; duplicate: boolean }>(`/api/scan-runs/${runId}/replay`, body),
    onSuccess: invalidate,
  });
}

export function useGate(runId: number) {
  const invalidate = useRefreshAll();
  return useMutation({
    mutationFn: (body: { decision: "approve" | "reject"; reason: string }) => apiPost<{ id: number }>(`/api/security-gates/${runId}/decision`, body),
    onSuccess: invalidate,
  });
}

export function usePatchApp(appId: string) {
  const invalidate = useRefreshAll();
  return useMutation({
    mutationFn: (body: { row_version: number; name?: string; importance?: string; notify_emails?: string[]; cadence_hours?: Record<string, number> }) =>
      apiPatch<{ row_version: number; importance: string }>(`/api/applications/${encodeURIComponent(appId)}`, body),
    onSuccess: invalidate,
  });
}

export function useCreateApp() {
  const invalidate = useRefreshAll();
  return useMutation({
    mutationFn: (body: { name: string; importance: string; owner_oids: string[]; notify_emails: string[]; repository?: string }) =>
      apiPost<{ id: string; name: string; row_version: number }>("/api/applications", body),
    onSuccess: invalidate,
  });
}

export function useRemoveApp() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { id: string; row_version: number }) =>
      apiPost<{ id: string; audit_event: string }>(`/api/applications/${encodeURIComponent(body.id)}/remove`, { row_version: body.row_version }),
    // The removed Application's own detail is gone (404); everything else re-reads.
    onSuccess: (r) =>
      client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "auth-config" && !(q.queryKey[0] === "app" && q.queryKey[2] === r.id) }),
  });
}

export function useRestoreApp() {
  const invalidate = useRefreshAll();
  return useMutation({
    mutationFn: (body: { id: string; row_version: number }) =>
      apiPost<{ id: string; audit_event: string }>(`/api/applications/${encodeURIComponent(body.id)}/restore`, { row_version: body.row_version }),
    onSuccess: invalidate,
  });
}

// ------------------------------------------------------------------ manual upload (Spec 0016)

export interface UploadMetaInput {
  application_id: string;
  method: UploadMethod;
  test_type: TestType;
  test_completed_on: string;
  tool_vendor?: string;
  version_ref?: string;
  notes?: string;
}

export function useCreateUpload() {
  const invalidate = useRefreshAll();
  return useMutation({
    mutationFn: (body: { meta: UploadMetaInput; file?: File; items?: ItemInput[] }) => {
      if (body.file) {
        const form = new FormData();
        form.append("metadata", JSON.stringify(body.meta));
        form.append("file", body.file);
        return apiPostForm<ManualDraft>("/api/manual-uploads", form);
      }
      return apiPost<ManualDraft>("/api/manual-uploads", { ...body.meta, items: body.items ?? [] });
    },
    onSuccess: invalidate,
  });
}

export function useClosingPreview() {
  return useMutation({
    mutationFn: (body: { application_id: string; test_type: TestType; test_completed_on: string; items: ItemInput[] }) =>
      apiPost<{ closing_findings: ClosingFinding[]; can_confirm: boolean }>("/api/manual-uploads/closing-preview", body),
  });
}

export function useEditDraftItem(uploadId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { seq: number | null; row_version: number; changes: Partial<ItemInput> }) =>
      body.seq === null
        ? apiPost<ManualDraft>(`/api/manual-uploads/${uploadId}/items`, { row_version: body.row_version, changes: body.changes })
        : apiPatch<ManualDraft>(`/api/manual-uploads/${uploadId}/items/${body.seq}`, { row_version: body.row_version, changes: body.changes }),
    onSuccess: (draft) => client.setQueryData(["manual-draft", uploadId], draft),
  });
}

/** Confirm a draft; the ID travels with the call because manual entry only knows it after creating the draft. */
export function useConfirmUpload() {
  const invalidate = useRefreshAll();
  return useMutation({
    mutationFn: (body: { id: number; row_version: number; closing_finding_ids: number[] }) =>
      apiPost<{ scan_run_id: number; run_label: string; closing_finding_ids: number[] }>(`/api/manual-uploads/${body.id}/confirm`, {
        row_version: body.row_version,
        closing_finding_ids: body.closing_finding_ids,
      }),
    onSuccess: invalidate,
  });
}

export function useDiscardUpload(uploadId: number) {
  const invalidate = useRefreshAll();
  return useMutation({
    mutationFn: (body: { row_version: number }) => apiPost<{ id: number; status: string }>(`/api/manual-uploads/${uploadId}/discard`, body),
    onSuccess: invalidate,
  });
}

export function useVoidUpload(runId: number) {
  const invalidate = useRefreshAll();
  return useMutation({
    mutationFn: (body: { row_version: number; reason: string }) =>
      apiPost<{ id: number; status: string; affected_findings: number }>(`/api/scan-runs/${runId}/void`, body),
    onSuccess: invalidate,
  });
}

// ------------------------------------------------------------------ Admin console (Spec 0015)

export function useGatewayAdd() {
  const invalidate = useRefreshAll();
  return useMutation({
    mutationFn: (body: { account: string; display_name?: string; password?: string }) => apiPost<GatewayUser>("/api/gateway/users", body),
    onSuccess: invalidate,
  });
}

export interface AccessRequest {
  row_version: number;
  roles: GrantedRole[];
  owned_application_ids: string[];
}

/** Roles with their data scope and the Applications this person owns (one audited save). */
export function useGatewayAccess(oid: string) {
  return useMutation({
    mutationFn: (body: AccessRequest) => apiPut<GatewayUser>(`/api/gateway/users/${encodeURIComponent(oid)}/access`, body),
  });
}

export function useGatewayPermissions(oid: string) {
  return useMutation({
    mutationFn: (body: { row_version: number; adjustments: Array<{ role: string; permission: Permission; granted: boolean }> }) =>
      apiPut<GatewayUser>(`/api/gateway/users/${encodeURIComponent(oid)}/permissions`, body),
  });
}

export function useRolePermissions() {
  const invalidate = useRefreshAll();
  return useMutation({
    mutationFn: (body: { role: string; row_version: number; permissions: Permission[] }) =>
      apiPut<RoleRow>(`/api/gateway/roles/${body.role}/permissions`, { row_version: body.row_version, permissions: body.permissions }),
    onSuccess: invalidate,
  });
}

/** Set or reset an initial password (Spec 0013). The response never contains the password. */
export function useGatewayPassword(oid: string) {
  const invalidate = useRefreshAll();
  return useMutation({
    mutationFn: (body: { row_version: number; password: string }) =>
      apiPut<GatewayUser>(`/api/gateway/users/${encodeURIComponent(oid)}/password`, body),
    onSuccess: invalidate,
  });
}

export function useGatewayAccount(oid: string) {
  const invalidate = useRefreshAll();
  return useMutation({
    mutationFn: (body: { row_version: number; email?: string; display_name?: string }) =>
      apiPatch<GatewayUser>(`/api/gateway/users/${encodeURIComponent(oid)}`, body),
    onSuccess: invalidate,
  });
}

export function useGatewayStatus(oid: string) {
  const invalidate = useRefreshAll();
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
