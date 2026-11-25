// Page filters (ADR 0024 D14): each business page owns its own time / Application / Owner / severity / state
// band. The URL of the page is the source of truth; nothing is shared between pages, and a drill-down only seeds
// the target page's URL once. Overview and Findings pick several Applications (Spec 0014); Reports picks one.
import type { QueryParams } from "../api/client";
import type { PageKey } from "../api/types";

export type Period = "month" | "14d" | "week" | "custom";
export type StateFilter = "all" | "to_do" | "done";

export interface PageFilterState {
  period: Period;
  from: string;
  to: string;
  /** Single Application (Reports) or "all". */
  app: string;
  /** Multi-select (Overview, Findings); empty = every Application in scope. */
  apps: string[];
  owner: string;
  sev: string;
  state: StateFilter;
}

const PERIODS: Period[] = ["month", "14d", "week", "custom"];
const STATES: StateFilter[] = ["all", "to_do", "done"];

/** Pages whose Application filter is the multi-select (Spec 0014). */
export function isMulti(page: PageKey): boolean {
  return page === "overview" || page === "findings";
}

export function filterDefaults(_page: PageKey): PageFilterState {
  return { period: "month", from: "", to: "", app: "all", apps: [], owner: "all", sev: "all", state: "all" };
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
    app: isMulti(page) ? "all" : (apps[0] ?? "all"),
    apps: isMulti(page) ? apps : [],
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
  if (isMulti(page)) f.apps.forEach((id) => search.append("application_id", id));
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
    application_id: isMulti(page) ? f.apps : f.app !== "all" ? [f.app] : undefined,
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

export type CardSort = "urgency" | "due" | "found" | "severity" | "priority";
export const CARD_SORTS: CardSort[] = ["urgency", "due", "found", "severity", "priority"];

export interface ListFilterState {
  sla: string;
  q: string;
  preset: string;
  scan: string;
  wf: string;
  found: string;
  groupSort: string;
  cardSort: CardSort;
}

export function listDefaults(): ListFilterState {
  return { sla: "all", q: "", preset: "all", scan: "all", wf: "all", found: "all", groupSort: "risk", cardSort: "urgency" };
}

export function readListFilter(search: URLSearchParams): ListFilterState {
  const d = listDefaults();
  const cardSort = search.get("card_sort");
  return {
    sla: search.get("sla") ?? d.sla,
    q: search.get("q") ?? d.q,
    preset: search.get("preset") ?? d.preset,
    scan: search.get("scan") ?? d.scan,
    wf: search.get("wf") ?? d.wf,
    found: search.get("found") ?? d.found,
    groupSort: search.get("group_sort") ?? d.groupSort,
    cardSort: CARD_SORTS.includes(cardSort as CardSort) ? (cardSort as CardSort) : d.cardSort,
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
    ["group_sort", l.groupSort, d.groupSort],
    ["card_sort", l.cardSort, d.cardSort],
  ];
  for (const [key, value, def] of pairs) {
    if (value && value !== def) search.set(key, value);
    else search.delete(key);
  }
  return search;
}

export function listQuery(l: ListFilterState): QueryParams {
  return {
    sla: l.sla,
    q: l.q || undefined,
    preset: l.preset,
    scan: l.scan,
    wf: l.wf,
    found: l.found,
    group_sort: l.groupSort,
    card_sort: l.cardSort,
  };
}

export function listActive(l: ListFilterState): boolean {
  const d = listDefaults();
  return l.sla !== d.sla || l.q !== d.q || l.preset !== d.preset || l.scan !== d.scan || l.wf !== d.wf || l.found !== d.found;
}

/** Drill into Findings from another page: the source band (time / apps / owner / severity) seeds Findings once. */
export function findingsDrillHref(
  source: PageFilterState,
  band: Partial<PageFilterState> = {},
  list: Partial<ListFilterState> = {},
  open?: string,
): string {
  const target: PageFilterState = {
    ...filterDefaults("findings"),
    period: source.period,
    from: source.from,
    to: source.to,
    apps: source.apps.length ? source.apps : source.app !== "all" ? [source.app] : [],
    owner: source.owner,
    sev: source.sev,
    ...band,
  };
  const search = writeListFilter({ ...listDefaults(), ...list }, writePageFilter("findings", target));
  if (open) search.set("open", open);
  const qs = search.toString();
  return qs ? `/findings?${qs}` : "/findings";
}

export function clearedList(list: ListFilterState): ListFilterState {
  return { ...listDefaults(), groupSort: list.groupSort, cardSort: list.cardSort };
}
