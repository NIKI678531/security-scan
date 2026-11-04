import { toQueryString, type QueryParams } from "../api/client";

export const findingsLink = (params: QueryParams) => `/findings${toQueryString(params)}`;
export const runsLink = (params: QueryParams) => `/scan-runs${toQueryString(params)}`;
