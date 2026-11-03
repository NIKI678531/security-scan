import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router-dom";

import type { QueryParams } from "../api/client";

/** URL query string as the single source of truth for list filters (shareable links). */
export function useUrlFilters() {
  const [searchParams, setSearchParams] = useSearchParams();

  const get = useCallback((key: string): string => searchParams.get(key) ?? "", [searchParams]);

  const getList = useCallback(
    (key: string): string[] =>
      (searchParams.get(key) ?? "")
        .split(",")
        .map((v) => v.trim())
        .filter(Boolean),
    [searchParams],
  );

  const getNumber = useCallback(
    (key: string, fallback: number): number => {
      const parsed = Number(searchParams.get(key));
      return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
    },
    [searchParams],
  );

  /** Update several keys at once. Filter changes reset pagination unless `page` is set explicitly. */
  const update = useCallback(
    (changes: Record<string, string | string[] | number | boolean | null | undefined>, opts?: { replace?: boolean }) => {
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          for (const [key, value] of Object.entries(changes)) {
            if (value === null || value === undefined || value === "" || value === false) next.delete(key);
            else if (Array.isArray(value)) {
              if (value.length) next.set(key, value.join(","));
              else next.delete(key);
            } else next.set(key, String(value));
          }
          if (!("page" in changes)) next.delete("page");
          return next;
        },
        { replace: opts?.replace ?? false },
      );
    },
    [setSearchParams],
  );

  const replaceAll = useCallback(
    (query: string, opts?: { replace?: boolean }) =>
      setSearchParams(new URLSearchParams(query), { replace: opts?.replace ?? false }),
    [setSearchParams],
  );

  /** All current params as an API query object. */
  const asParams = useMemo<QueryParams>(() => {
    const out: QueryParams = {};
    searchParams.forEach((value, key) => {
      out[key] = value;
    });
    return out;
  }, [searchParams]);

  return { searchParams, get, getList, getNumber, update, replaceAll, asParams, raw: searchParams.toString() };
}

/** Toggle a sort key: none -> desc -> asc. Values look like "-priority" / "priority". */
export function nextSort(current: string, key: string, defaultDesc = true): string {
  if (current === `-${key}`) return defaultDesc ? key : "";
  if (current === key) return defaultDesc ? "" : `-${key}`;
  return defaultDesc ? `-${key}` : key;
}

export function sortDirection(current: string, key: string): "ascending" | "descending" | "none" {
  if (current === `-${key}`) return "descending";
  if (current === key) return "ascending";
  return "none";
}
