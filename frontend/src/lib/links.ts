import { toQueryString, type QueryParams } from "../api/client";

export const findingsLink = (params: QueryParams) => `/findings${toQueryString(params)}`;

export const applicationsLink = (params: QueryParams) => `/applications${toQueryString(params)}`;

/** Finding remediation lives on the per-Application board (spec 0004). */
export const applicationBoardLink = (applicationId: string, params: QueryParams = {}) =>
  applicationsLink({ application_id: applicationId, expand: applicationId, ...params });

/** Workflow/run monitoring lives under Findings and defaults to the last 30 days. */
export const applicationRunMonitoringLink = (applicationId: string, params: QueryParams = {}) =>
  findingsLink({ within_days: 30, application_id: applicationId, expand: applicationId, ...params });

export const workflowRunMonitoringLink = (applicationId: string, workflowId: number, params: QueryParams = {}) =>
  applicationRunMonitoringLink(applicationId, { expand_workflow: workflowId, ...params });

export const runLink = (id: number) => `/findings/runs/${id}`;
