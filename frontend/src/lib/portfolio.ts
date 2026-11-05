import type { ApplicationPortfolioItem, OwnerOut } from "../api/types";

/** Owner workload key: owner oids sorted ascending, comma separated; "" = no owners (backend contract). */
export const ownerKey = (owners: OwnerOut[]): string =>
  owners
    .map((o) => o.oid)
    .sort()
    .join(",");

/** Risk order: Critical, then High, then Overdue (spec 0002). */
export function compareRisk(
  a: Pick<ApplicationPortfolioItem, "open_critical" | "open_high" | "overdue">,
  b: Pick<ApplicationPortfolioItem, "open_critical" | "open_high" | "overdue">,
): number {
  return a.open_critical - b.open_critical || a.open_high - b.open_high || a.overdue - b.overdue;
}

const scanRatio = (a: ApplicationPortfolioItem) =>
  a.scans.required_total ? a.scans.healthy_required / a.scans.required_total : -1;

export function comparePortfolio(a: ApplicationPortfolioItem, b: ApplicationPortfolioItem, key: string): number {
  switch (key) {
    case "name":
      return a.name.localeCompare(b.name);
    case "progress":
      return (a.progress_30d.rate ?? -1) - (b.progress_30d.rate ?? -1);
    case "critical":
      return a.open_critical - b.open_critical;
    case "high":
      return a.open_high - b.open_high;
    case "medium":
      return a.open_medium - b.open_medium;
    case "overdue":
      return a.overdue - b.overdue;
    case "backlog":
      return a.backlog - b.backlog;
    case "sla":
      return (a.sla.rate ?? -1) - (b.sla.rate ?? -1);
    case "closed":
      return a.closed_30d - b.closed_30d;
    case "scans":
      return scanRatio(a) - scanRatio(b);
    default:
      return compareRisk(a, b);
  }
}

/** Client-side sort of a portfolio list; ties break by name. `-key` = descending. */
export function sortPortfolio(items: ApplicationPortfolioItem[], sort: string): ApplicationPortfolioItem[] {
  const desc = sort.startsWith("-");
  const key = sort.replace(/^-/, "");
  return [...items].sort((a, b) => (desc ? -1 : 1) * comparePortfolio(a, b, key) || a.name.localeCompare(b.name));
}
