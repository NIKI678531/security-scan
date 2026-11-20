// Page filters (ADR 0024 D14): each business page owns its own time / Application / Owner / severity /
// state band. The URL of the page is the source of truth; nothing is shared between pages, and a drill-down
// only seeds the target page's URL once.
import type { QueryParams } from "../api/client";
import type { PageKey } from "../api/types";

export type Period = "month" | "14d" | "week" | "custom";
export type StateFilter = "all" | "to_do" | "done";

export interface PageFilterState {
  period: Period;
  from: string;
  to: string;
  /** Single Application (Overview, Findings, Reports) or "all". */
  app: string;
  /** Applications page multi-select; empty = every Application in scope. */
  apps: string[];
  owner: string;
  sev: string;
  state: StateFilter;
}

const PERIODS: Period[] = ["month", "14d", "week", "custom"];
const STATES: StateFilter[] = ["all", "to_do", "done"];

export function filterDefaults(page: PageKey): PageFilterState {
  return { period: "month", from: "", to: "", app: "all", apps: [], owner: "all", sev: "all", state: page === "findings" ? "to_do" : "all" };
}

export function readPageFilter(page: PageKey, search: URLSearchParams): PageFilterState {
  const d = filterDefaults(page);
  const period = search.get("period");
  const state = search.get("state");
  const apps = search.getAll("application_id").filter(Boolean);
  return {
    period: PERIODS.includes(period as Period) ? (period as Period) : d.period,
    from: search.get("from") ?? "",
    to: search.get("to") ?? "",
    app: page === "applications" ? "all" : (apps[0] ?? "all"),
    apps: page === "applications" ? apps : [],
    owner: search.get("owner") ?? "all",
    sev: search.get("severity") ?? "all",
    state: STATES.includes(state as StateFilter) ? (state as StateFilter) : d.state,
  };
}

/** Writes the page band into ``search`` (other parameters of the page are kept). */
export function writePageFilter(page: PageKey, f: PageFilterState, search = new URLSearchParams()): URLSearchParams {
  const d = filterDefaults(page);
  for (const key of ["period", "from", "to", "application_id", "owner", "severity", "state"]) search.delete(key);
  if (f.period !== d.period) search.set("period", f.period);
  if (f.period === "custom") {
    if (f.from) search.set("from", f.from);
    if (f.to) search.set("to", f.to);
  }
  if (page === "applications") f.apps.forEach((id) => search.append("application_id", id));
  else if (f.app !== "all") search.set("application_id", f.app);
  if (f.owner !== "all") search.set("owner", f.owner);
  if (f.sev !== "all") search.set("severity", f.sev);
  if (f.state !== d.state) search.set("state", f.state);
  return search;
}

/** API query parameters of a page band. */
export function filterQuery(page: PageKey, f: PageFilterState): QueryParams {
  return {
    period: f.period,
    from: f.period === "custom" ? f.from || undefined : undefined,
    to: f.period === "custom" ? f.to || undefined : undefined,
    application_id: page === "applications" ? f.apps : f.app !== "all" ? [f.app] : undefined,
    owner: f.owner !== "all" ? f.owner : undefined,
    severity: f.sev !== "all" ? f.sev : undefined,
    state: f.state,
  };
}

export function filterEquals(a: PageFilterState, b: PageFilterState): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

// ------------------------------------------------------------------ remembered page URLs

const lastSearch: Partial<Record<PageKey, string>> = {};

/** Each page keeps its own filters while you visit other pages (navigation does not carry them over). */
export function rememberSearch(page: PageKey, search: string): void {
  lastSearch[page] = search;
}

export function pageHref(page: PageKey): string {
  const path = page === "overview" ? "/" : `/${page}`;
  const search = lastSearch[page];
  return search ? `${path}${search.startsWith("?") ? search : `?${search}`}` : path;
}

// ------------------------------------------------------------------ Findings list filters

export interface ListFilterState {
  sla: string;
  q: string;
  preset: string;
  scan: string;
  wf: string;
  found: string;
  sort: string;
  dir: "asc" | "desc";
  groupSort: string;
}

export function listDefaults(): ListFilterState {
  return { sla: "all", q: "", preset: "all", scan: "all", wf: "all", found: "all", sort: "sev", dir: "asc", groupSort: "risk" };
}

export function readListFilter(search: URLSearchParams): ListFilterState {
  const d = listDefaults();
  return {
    sla: search.get("sla") ?? d.sla,
    q: search.get("q") ?? d.q,
    preset: search.get("preset") ?? d.preset,
    scan: search.get("scan") ?? d.scan,
    wf: search.get("wf") ?? d.wf,
    found: search.get("found") ?? d.found,
    sort: search.get("sort") ?? d.sort,
    dir: search.get("dir") === "desc" ? "desc" : "asc",
    groupSort: search.get("group_sort") ?? d.groupSort,
  };
}

export function writeListFilter(l: ListFilterState, search: URLSearchParams): URLSearchParams {
  const d = listDefaults();
  const pairs: Array<[string, string, string]> = [
    ["sla", l.sla, d.sla],
    ["q", l.q, d.q],
    ["preset", l.preset, d.preset],
    ["scan", l.scan, d.scan],
    ["wf", l.wf, d.wf],
    ["found", l.found, d.found],
    ["sort", l.sort, d.sort],
    ["dir", l.dir, d.dir],
    ["group_sort", l.groupSort, d.groupSort],
  ];
  for (const [key, value, def] of pairs) {
    if (value && value !== def) search.set(key, value);
    else search.delete(key);
  }
  return search;
}

export function listQuery(l: ListFilterState): QueryParams {
  return { sla: l.sla, q: l.q || undefined, preset: l.preset, scan: l.scan, wf: l.wf, found: l.found, sort: l.sort, dir: l.dir, group_sort: l.groupSort };
}

export function listActive(l: ListFilterState): boolean {
  const d = listDefaults();
  return l.sla !== d.sla || l.q !== d.q || l.preset !== d.preset || l.scan !== d.scan || l.wf !== d.wf || l.found !== d.found;
}

/** Drill into Findings from another page: the source band (time / app / owner / severity) seeds Findings once. */
export function findingsDrillHref(
  source: PageFilterState,
  band: Partial<PageFilterState> = {},
  list: Partial<ListFilterState> = {},
): string {
  const target: PageFilterState = {
    ...filterDefaults("findings"),
    period: source.period,
    from: source.from,
    to: source.to,
    app: source.apps.length === 1 ? (source.apps[0] ?? "all") : source.apps.length > 1 ? "all" : source.app,
    owner: source.owner,
    sev: source.sev,
    ...band,
  };
  const search = writeListFilter({ ...listDefaults(), ...list }, writePageFilter("findings", target));
  const qs = search.toString();
  return qs ? `/findings?${qs}` : "/findings";
}

export function clearedList(list: ListFilterState): ListFilterState {
  return { ...listDefaults(), sort: list.sort, dir: list.dir, groupSort: list.groupSort };
}
