// Keeps the last good data visible when a 60 s refresh fails and reports since when (Spec 0011 §页头).
import type { UseQueryResult } from "@tanstack/react-query";

export function useRefreshState<T>(query: UseQueryResult<T>): { failedSince: string | null } {
  if (query.isError && query.data !== undefined && query.dataUpdatedAt > 0) {
    return { failedSince: new Date(query.dataUpdatedAt).toISOString() };
  }
  return { failedSince: null };
}
