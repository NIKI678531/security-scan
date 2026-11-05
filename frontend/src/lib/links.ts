import { toQueryString, type QueryParams } from "../api/client";

export const findingsLink = (params: QueryParams) => `/findings${toQueryString(params)}`;

/** Findings filtered to one Application with its group expanded (spec 0002 drill-down). */
export const appFindingsLink = (applicationId: string, params: QueryParams = {}) =>
  findingsLink({ application_id: applicationId, expand: applicationId, open_only: true, ...params });

export const runLink = (id: number) => `/findings/runs/${id}`;
