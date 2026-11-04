import { useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";

import { useApplications } from "../api/hooks";
import type { ApplicationOut } from "../api/types";
import { FreshnessBadge } from "../components/Badges";
import { SearchInput, SortHeader } from "../components/Controls";
import { PageHeader } from "../components/Layout";
import { EmptyState, ErrorState, TableSkeleton } from "../components/States";
import { fmtDateTime, fmtInt, fmtPct, fmtRelative } from "../lib/format";
import { findingsLink } from "../lib/links";
import { nextSort, useUrlFilters } from "../lib/url";
import { humanize } from "../lib/vocab";

const FRESH_RANK: Record<string, number> = { dq_failed: 4, missing: 3, stale: 2, fresh: 1 };

function compare(a: ApplicationOut, b: ApplicationOut, key: string): number {
  switch (key) {
    case "name":
      return a.name.localeCompare(b.name);
    case "freshness":
      return (FRESH_RANK[a.freshness] ?? 0) - (FRESH_RANK[b.freshness] ?? 0);
    case "risk":
      return a.open_critical - b.open_critical || a.open_high - b.open_high || a.overdue - b.overdue;
    case "sla":
      return (a.sla_met_rate ?? -1) - (b.sla_met_rate ?? -1);
    default: {
      const av = (a as unknown as Record<string, number | null>)[key] ?? 0;
      const bv = (b as unknown as Record<string, number | null>)[key] ?? 0;
      return (av ?? 0) - (bv ?? 0);
    }
  }
}

export default function ApplicationsPage() {
  const apps = useApplications();
  const f = useUrlFilters();
  const navigate = useNavigate();
  const sort = f.get("sort") || "-risk";
  const q = f.get("q").toLowerCase();

  const rows = useMemo(() => {
    const list = (apps.data ?? []).filter(
      (a) => !q || a.name.toLowerCase().includes(q) || a.id.toLowerCase().includes(q) || (a.technical_owner ?? "").toLowerCase().includes(q),
    );
    const desc = sort.startsWith("-");
    const key = sort.replace(/^-/, "");
    return [...list].sort((a, b) => (desc ? -1 : 1) * compare(a, b, key));
  }, [apps.data, q, sort]);

  const onSort = (key: string) => f.update({ sort: nextSort(sort, key) || null });

  return (
    <div className="page">
      <PageHeader
        title="Applications"
        subtitle="Application registry: owners, scan freshness and remediation progress. Retired applications keep their history."
      />
      <div className="toolbar" role="search" aria-label="Filter applications">
        <SearchInput value={f.get("q")} onCommit={(value) => f.update({ q: value })} placeholder="Name, ID or owner" label="Search applications" />
      </div>
      <section className="card" aria-label="Applications">
        {apps.isPending ? (
          <TableSkeleton cols={9} rows={5} />
        ) : apps.isError ? (
          <ErrorState error={apps.error} onRetry={() => void apps.refetch()} />
        ) : rows.length === 0 ? (
          <EmptyState title={q ? "No applications match" : "No applications in your scope"} />
        ) : (
          <div className="table-wrap">
            <table className="dt">
              <thead>
                <tr>
                  <SortHeader label="Application" sortKey="name" current={sort} onSort={onSort} />
                  <th className="col-opt">Owners</th>
                  <SortHeader label="Scans" sortKey="freshness" current={sort} onSort={onSort} />
                  <SortHeader label="Critical / High" sortKey="risk" current={sort} onSort={onSort} numeric />
                  <SortHeader label="Backlog" sortKey="backlog" current={sort} onSort={onSort} numeric />
                  <SortHeader label="Overdue" sortKey="overdue" current={sort} onSort={onSort} numeric />
                  <SortHeader label="SLA met" sortKey="sla" current={sort} onSort={onSort} numeric />
                  <SortHeader label="New 30 d" sortKey="new_30d" current={sort} onSort={onSort} numeric className="col-opt" />
                  <SortHeader label="Closed 30 d" sortKey="closed_30d" current={sort} onSort={onSort} numeric className="col-opt" />
                  <th className="col-opt-lg">Last deploy</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((a) => (
                  <tr
                    key={a.id}
                    className="is-clickable"
                    onClick={(e) => {
                      if ((e.target as HTMLElement).closest("a,button")) return;
                      navigate(`/applications/${encodeURIComponent(a.id)}`);
                    }}
                  >
                    <td>
                      <Link to={`/applications/${encodeURIComponent(a.id)}`} className="cell-title">
                        {a.name}
                      </Link>
                      <span className="sub">
                        <span className="mono">{a.id}</span> · {humanize(a.status)}
                        {a.tracking_mode === "dry_run" && (
                          <span className="tag" style={{ marginLeft: 5 }} title="Dry run: results are not counted in official KPIs yet">
                            DRY RUN
                          </span>
                        )}
                      </span>
                    </td>
                    <td className="col-opt">
                      {a.technical_owner ?? "—"}
                      <span className="sub">Business: {a.business_owner ?? "—"}</span>
                    </td>
                    <td className="nowrap">
                      <FreshnessBadge value={a.freshness} />
                      <span className="sub num" title={`${fmtDateTime(a.last_scan_at)} HKT`}>
                        {a.last_scan_at ? fmtRelative(a.last_scan_at) : "never"}
                      </span>
                    </td>
                    <td className="num nowrap">
                      <Link to={findingsLink({ application_id: a.id, priority: "critical", open_only: true })}>{fmtInt(a.open_critical)}</Link>
                      <span className="muted"> / </span>
                      <Link to={findingsLink({ application_id: a.id, priority: "high", open_only: true })}>{fmtInt(a.open_high)}</Link>
                    </td>
                    <td className="num">
                      <Link to={findingsLink({ application_id: a.id, open_only: true })}>{fmtInt(a.backlog)}</Link>
                    </td>
                    <td className="num">
                      <Link
                        to={findingsLink({ application_id: a.id, sla_state: "overdue", open_only: true })}
                        className={a.overdue > 0 ? "mismatch" : undefined}
                      >
                        {fmtInt(a.overdue)}
                      </Link>
                    </td>
                    <td className="num">{fmtPct(a.sla_met_rate)}</td>
                    <td className="num col-opt">{fmtInt(a.new_30d)}</td>
                    <td className="num col-opt">{fmtInt(a.closed_30d)}</td>
                    <td className="col-opt-lg tabular nowrap">{a.last_deploy_at ? fmtDateTime(a.last_deploy_at) : <span className="muted">—</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
