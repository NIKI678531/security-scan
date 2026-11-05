import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type UseQueryOptions,
} from "@tanstack/react-query";

import { apiDelete, apiGet, apiPatch, apiPost, apiPut, type QueryParams } from "./client";
import type {
  ApplicationDetailOut,
  ApplicationPortfolioItem,
  ApplicationRemediationBoardOut,
  ApplicationUpdate,
  AuditEventOut,
  BulkRequest,
  BulkResult,
  ClientConfigOut,
  ExceptionDecisionRequest,
  ExceptionOut,
  FindingDetailOut,
  FindingGroupOut,
  FindingOut,
  JobOut,
  MeOut,
  OverviewOut,
  OwnersUpdate,
  OwnerWorkloadOut,
  Page,
  PersonOut,
  ReportDescriptor,
  RunApplicationGroupOut,
  RunHealthItem,
  SavedViewIn,
  SavedViewOut,
  ScanRunDetailOut,
  ScanRunOut,
  SyncHealthOut,
} from "./types";

export const qk = {
  config: ["config"] as const,
  me: ["me"] as const,
  overview: (params: QueryParams) => ["overview", params] as const,
  runHealth: (applicationId: string) => ["run-health", applicationId] as const,
  scanRuns: (params: QueryParams) => ["scan-runs", params] as const,
  scanRunGroups: (params: QueryParams) => ["scan-run-groups", params] as const,
  scanRun: (id: number) => ["scan-run", id] as const,
  findings: (params: QueryParams) => ["findings", params] as const,
  findingGroups: (params: QueryParams) => ["finding-groups", params] as const,
  finding: (id: number) => ["finding", id] as const,
  exceptions: (params: QueryParams) => ["exceptions", params] as const,
  applications: ["applications"] as const,
  remediationBoard: (params: QueryParams) => ["remediation-board", params] as const,
  remediationLane: (applicationId: string, lane: string, params: QueryParams) =>
    ["remediation-lane", applicationId, lane, params] as const,
  ownerWorkloads: ["owner-workloads"] as const,
  application: (id: string) => ["application", id] as const,
  reports: ["reports"] as const,
  audit: (params: QueryParams) => ["audit-events", params] as const,
  savedViews: ["saved-views"] as const,
  people: (q: string) => ["people", q] as const,
  syncHealth: ["system-health"] as const,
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

/** Latest default-branch run per required workflow of one Application (spec 0002). */
export const useRunHealth = (applicationId: string) =>
  useQuery({
    queryKey: qk.runHealth(applicationId),
    queryFn: () => apiGet<RunHealthItem[]>("/api/run-health", { application_id: applicationId }),
    enabled: Boolean(applicationId),
  });

export const useScanRuns = (params: QueryParams, enabled = true) =>
  useQuery({
    queryKey: qk.scanRuns(params),
    queryFn: () => apiGet<Page<ScanRunOut>>("/api/scan-runs", params),
    placeholderData: keepPreviousData,
    enabled,
  });

/** Runs matching the monitoring filters, grouped by Application (spec 0004). */
export const useScanRunGroups = (params: QueryParams) =>
  useQuery({
    queryKey: qk.scanRunGroups(params),
    queryFn: () => apiGet<Page<RunApplicationGroupOut>>("/api/scan-runs/groups", params),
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
      void client.invalidateQueries({ queryKey: ["run-health"] });
    },
  });
}

export const useFindings = (params: QueryParams, enabled = true) =>
  useQuery({
    queryKey: qk.findings(params),
    queryFn: () => apiGet<Page<FindingOut>>("/api/findings", params),
    placeholderData: keepPreviousData,
    enabled,
  });

/** Findings grouped by Application, paginated by group (spec 0002). */
export const useFindingGroups = (params: QueryParams) =>
  useQuery({
    queryKey: qk.findingGroups(params),
    queryFn: () => apiGet<Page<FindingGroupOut>>("/api/findings/groups", params),
    placeholderData: keepPreviousData,
  });

export const useFinding = (id: number) =>
  useQuery({
    queryKey: qk.finding(id),
    queryFn: () => apiGet<FindingDetailOut>(`/api/findings/${id}`),
    enabled: Number.isFinite(id),
  });

export type FindingAction = "transition" | "priority" | "evidence" | "retest" | "exceptions" | "merge" | "split";

/** All single-finding writes return the refreshed FindingDetailOut. */
export function useFindingAction(id: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ action, body }: { action: FindingAction; body: unknown }) =>
      apiPost<FindingDetailOut>(`/api/findings/${id}/${action}`, body),
    onSuccess: (detail) => {
      client.setQueryData(qk.finding(id), detail);
      void client.invalidateQueries({ queryKey: ["findings"] });
      void client.invalidateQueries({ queryKey: ["finding-groups"] });
      void client.invalidateQueries({ queryKey: ["exceptions"] });
      void client.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useBulkAction() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: BulkRequest) => apiPost<BulkResult>("/api/findings/bulk", body),
    onSettled: () => {
      void client.invalidateQueries({ queryKey: ["findings"] });
      void client.invalidateQueries({ queryKey: ["finding-groups"] });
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
      void client.invalidateQueries({ queryKey: ["finding-groups"] });
      void client.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export const useApplications = () =>
  useQuery({
    queryKey: qk.applications,
    queryFn: () => apiGet<ApplicationPortfolioItem[]>("/api/applications"),
  });

/** Read-only Jira-style Finding lanes grouped inside each Application (spec 0003). */
export const useRemediationBoard = (params: QueryParams) =>
  useQuery({
    queryKey: qk.remediationBoard(params),
    queryFn: () => apiGet<Page<ApplicationRemediationBoardOut>>("/api/applications/remediation-board", params),
    placeholderData: keepPreviousData,
  });

export const useRemediationLane = (
  applicationId: string,
  lane: "to_do" | "in_progress" | "done",
  params: QueryParams,
  enabled = true,
) =>
  useQuery({
    queryKey: qk.remediationLane(applicationId, lane, params),
    queryFn: () =>
      apiGet<Page<FindingOut>>(
        `/api/applications/${encodeURIComponent(applicationId)}/remediation-lanes/${lane}`,
        params,
      ),
    enabled,
  });

export const useOwnerWorkloads = () =>
  useQuery({
    queryKey: qk.ownerWorkloads,
    queryFn: () => apiGet<OwnerWorkloadOut[]>("/api/applications/owner-workloads"),
  });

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

/** Replace the Application Owners (1-2 people, Security Admin only; ADR 0014). */
export function useSetOwners(id: string) {
  const client = useQueryClient();
  const invalidate = () => {
    void client.invalidateQueries({ queryKey: qk.applications });
    void client.invalidateQueries({ queryKey: ["remediation-board"] });
    void client.invalidateQueries({ queryKey: qk.application(id) });
    void client.invalidateQueries({ queryKey: qk.ownerWorkloads });
    void client.invalidateQueries({ queryKey: ["overview"] });
    void client.invalidateQueries({ queryKey: ["finding-groups"] });
  };
  return useMutation({
    mutationFn: (body: OwnersUpdate) =>
      apiPut<ApplicationPortfolioItem>(`/api/applications/${encodeURIComponent(id)}/owners`, body),
    onSuccess: invalidate,
    onError: invalidate,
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

/** People directory for the owner picker - Security Admin only (spec 0002). */
export const usePeople = (q: string, enabled = true) =>
  useQuery({
    queryKey: qk.people(q),
    queryFn: () => apiGet<PersonOut[]>("/api/people", { q }),
    staleTime: 60_000,
    enabled,
  });

export const useSyncHealth = () =>
  useQuery({
    queryKey: qk.syncHealth,
    queryFn: () => apiGet<SyncHealthOut>("/api/system/health"),
    staleTime: 60_000,
    refetchInterval: 60_000,
  });
