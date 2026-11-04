import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type UseQueryOptions,
} from "@tanstack/react-query";

import { apiDelete, apiGet, apiPatch, apiPost, type QueryParams } from "./client";
import type {
  ApplicationDetailOut,
  ApplicationOut,
  ApplicationUpdate,
  AuditEventOut,
  BulkRequest,
  BulkResult,
  ClientConfigOut,
  ExceptionDecisionRequest,
  ExceptionOut,
  FindingDetailOut,
  FindingOut,
  JobOut,
  MeOut,
  OverviewOut,
  Page,
  PersonOut,
  ReportDescriptor,
  SavedViewIn,
  SavedViewOut,
  ScanRunDetailOut,
  ScanRunOut,
} from "./types";

export const qk = {
  config: ["config"] as const,
  me: ["me"] as const,
  overview: (params: QueryParams) => ["overview", params] as const,
  scanRuns: (params: QueryParams) => ["scan-runs", params] as const,
  scanRun: (id: number) => ["scan-run", id] as const,
  findings: (params: QueryParams) => ["findings", params] as const,
  finding: (id: number) => ["finding", id] as const,
  exceptions: (params: QueryParams) => ["exceptions", params] as const,
  applications: ["applications"] as const,
  application: (id: string) => ["application", id] as const,
  reports: ["reports"] as const,
  audit: (params: QueryParams) => ["audit-events", params] as const,
  savedViews: ["saved-views"] as const,
  people: (params: QueryParams) => ["people", params] as const,
};

type Opts<T> = Omit<UseQueryOptions<T, Error>, "queryKey" | "queryFn">;

export const useClientConfig = () =>
  useQuery({
    queryKey: qk.config,
    queryFn: () => apiGet<ClientConfigOut>("/api/config", undefined, false),
    staleTime: Infinity,
    retry: 1,
  });

export const useMe = (opts?: Opts<MeOut>) =>
  useQuery({ queryKey: qk.me, queryFn: () => apiGet<MeOut>("/api/me"), staleTime: 5 * 60_000, ...opts });

export const useOverview = (params: QueryParams) =>
  useQuery({
    queryKey: qk.overview(params),
    queryFn: () => apiGet<OverviewOut>("/api/overview", params),
    placeholderData: keepPreviousData,
  });

export const useScanRuns = (params: QueryParams) =>
  useQuery({
    queryKey: qk.scanRuns(params),
    queryFn: () => apiGet<Page<ScanRunOut>>("/api/scan-runs", params),
    placeholderData: keepPreviousData,
  });

export const useScanRun = (id: number) =>
  useQuery({
    queryKey: qk.scanRun(id),
    queryFn: () => apiGet<ScanRunDetailOut>(`/api/scan-runs/${id}`),
    enabled: Number.isFinite(id),
  });

export function useReplayRun(id: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (reason: string) => apiPost<JobOut>(`/api/scan-runs/${id}/replay`, { reason }),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: qk.scanRun(id) });
      void client.invalidateQueries({ queryKey: ["scan-runs"] });
    },
  });
}

export const useFindings = (params: QueryParams) =>
  useQuery({
    queryKey: qk.findings(params),
    queryFn: () => apiGet<Page<FindingOut>>("/api/findings", params),
    placeholderData: keepPreviousData,
  });

export const useFinding = (id: number) =>
  useQuery({
    queryKey: qk.finding(id),
    queryFn: () => apiGet<FindingDetailOut>(`/api/findings/${id}`),
    enabled: Number.isFinite(id),
  });

export type FindingAction =
  | "assign"
  | "transition"
  | "priority"
  | "evidence"
  | "retest"
  | "exceptions"
  | "merge"
  | "split";

/** All single-finding writes return the refreshed FindingDetailOut. */
export function useFindingAction(id: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ action, body }: { action: FindingAction; body: unknown }) =>
      apiPost<FindingDetailOut>(`/api/findings/${id}/${action}`, body),
    onSuccess: (detail) => {
      client.setQueryData(qk.finding(id), detail);
      void client.invalidateQueries({ queryKey: ["findings"] });
      void client.invalidateQueries({ queryKey: ["exceptions"] });
      void client.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

/** Inline assignment from a list row (needs the row's own id). */
export function useAssignFromList() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (vars: { id: number; row_version: number; assignee_oid: string; assignee_name: string }) =>
      apiPost<FindingDetailOut>(`/api/findings/${vars.id}/assign`, {
        row_version: vars.row_version,
        assignee_oid: vars.assignee_oid,
        assignee_name: vars.assignee_name,
      }),
    onSuccess: (detail) => {
      client.setQueryData(qk.finding(detail.id), detail);
      void client.invalidateQueries({ queryKey: ["findings"] });
    },
  });
}

export function useBulkAction() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: BulkRequest) => apiPost<BulkResult>("/api/findings/bulk", body),
    onSettled: () => {
      void client.invalidateQueries({ queryKey: ["findings"] });
      void client.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export const useExceptions = (params: QueryParams) =>
  useQuery({
    queryKey: qk.exceptions(params),
    queryFn: () => apiGet<ExceptionOut[]>("/api/exceptions", params),
  });

export function useDecideException() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: ExceptionDecisionRequest }) =>
      apiPost<ExceptionOut>(`/api/exceptions/${id}/decision`, body),
    onSuccess: (result) => {
      void client.invalidateQueries({ queryKey: ["exceptions"] });
      void client.invalidateQueries({ queryKey: qk.finding(result.finding_id) });
      void client.invalidateQueries({ queryKey: ["findings"] });
      void client.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export const useApplications = () =>
  useQuery({ queryKey: qk.applications, queryFn: () => apiGet<ApplicationOut[]>("/api/applications") });

export const useApplication = (id: string) =>
  useQuery({
    queryKey: qk.application(id),
    queryFn: () => apiGet<ApplicationDetailOut>(`/api/applications/${encodeURIComponent(id)}`),
    enabled: Boolean(id),
  });

export function useUpdateApplication(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: ApplicationUpdate) =>
      apiPatch<ApplicationDetailOut>(`/api/applications/${encodeURIComponent(id)}`, body),
    onSuccess: (detail) => {
      client.setQueryData(qk.application(id), detail);
      void client.invalidateQueries({ queryKey: qk.applications });
    },
  });
}

export const useReports = () =>
  useQuery({ queryKey: qk.reports, queryFn: () => apiGet<ReportDescriptor[]>("/api/reports") });

export const useAuditEvents = (params: QueryParams) =>
  useQuery({
    queryKey: qk.audit(params),
    queryFn: () => apiGet<Page<AuditEventOut>>("/api/audit-events", params),
    placeholderData: keepPreviousData,
  });

export const useSavedViews = () =>
  useQuery({ queryKey: qk.savedViews, queryFn: () => apiGet<SavedViewOut[]>("/api/saved-views") });

export function useCreateSavedView() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: SavedViewIn) => apiPost<SavedViewOut>("/api/saved-views", body),
    onSuccess: () => void client.invalidateQueries({ queryKey: qk.savedViews }),
  });
}

export function useDeleteSavedView() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => apiDelete(`/api/saved-views/${id}`),
    onSuccess: () => void client.invalidateQueries({ queryKey: qk.savedViews }),
  });
}

export const usePeople = (q: string, applicationId?: string | null) =>
  useQuery({
    queryKey: qk.people({ q, application_id: applicationId ?? undefined }),
    queryFn: () => apiGet<PersonOut[]>("/api/people", { q, application_id: applicationId ?? undefined }),
    staleTime: 60_000,
  });
