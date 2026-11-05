import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import type { ApplicationPortfolioItem } from "../api/types";
import { fmtInt, fmtPct } from "../lib/format";
import { applicationBoardLink } from "../lib/links";
import { FreshnessBadge } from "./Badges";
import { SortHeader } from "./Controls";
import { OwnerList, ProgressMeter, SeverityCount } from "./Portfolio";

/** One row per Application: owners, 30-day progress, risk, SLA and scan health (spec 0002). */
export function PortfolioTable({
  items,
  sort,
  onSort,
  renderOwners,
  label,
}: {
  items: ApplicationPortfolioItem[];
  sort: string;
  onSort: (key: string) => void;
  renderOwners?: (item: ApplicationPortfolioItem) => ReactNode;
  label: string;
}) {
  return (
    <div className="table-wrap table-wrap--auto">
      <table className="dt portfolio" aria-label={label}>
        <thead>
          <tr>
            <SortHeader label="Application" sortKey="name" current={sort} onSort={onSort} />
            <th>Owners</th>
            <SortHeader label="30 d progress" sortKey="progress" current={sort} onSort={onSort} />
            <SortHeader label="Critical" sortKey="critical" current={sort} onSort={onSort} numeric />
            <SortHeader label="High" sortKey="high" current={sort} onSort={onSort} numeric />
            <SortHeader label="Medium" sortKey="medium" current={sort} onSort={onSort} numeric />
            <SortHeader label="Overdue" sortKey="overdue" current={sort} onSort={onSort} numeric />
            <SortHeader label="Backlog" sortKey="backlog" current={sort} onSort={onSort} numeric />
            <SortHeader label="SLA met" sortKey="sla" current={sort} onSort={onSort} numeric />
            <SortHeader label="Closed 30 d" sortKey="closed" current={sort} onSort={onSort} numeric className="col-opt" />
            <SortHeader label="Scans" sortKey="scans" current={sort} onSort={onSort} />
          </tr>
        </thead>
        <tbody>
          {items.map((a) => (
            <tr key={a.id} data-application={a.id}>
              <td>
                <Link to={`/applications/${encodeURIComponent(a.id)}`} className="cell-title">
                  {a.name}
                </Link>
                {a.tracking_mode === "dry_run" && <span className="tag tag--inline">DRY RUN</span>}
              </td>
              <td className="portfolio__owners">
                {renderOwners ? renderOwners(a) : <OwnerList owners={a.owners} required={a.owner_migration_required} />}
              </td>
              <td>
                <ProgressMeter progress={a.progress_30d} />
              </td>
              <td className="num">
                <SeverityCount level="critical" value={a.open_critical} to={applicationBoardLink(a.id, { priority: "critical" })} />
              </td>
              <td className="num">
                <SeverityCount level="high" value={a.open_high} to={applicationBoardLink(a.id, { priority: "high" })} />
              </td>
              <td className="num">
                <SeverityCount level="medium" value={a.open_medium} to={applicationBoardLink(a.id, { priority: "medium" })} />
              </td>
              <td className="num">
                <Link
                  to={applicationBoardLink(a.id, { sla_state: "overdue" })}
                  className={a.overdue > 0 ? "mismatch" : undefined}
                  aria-label={`Overdue: ${fmtInt(a.overdue)}`}
                >
                  {fmtInt(a.overdue)}
                </Link>
              </td>
              <td className="num">
                <Link to={applicationBoardLink(a.id)} aria-label={`Backlog: ${fmtInt(a.backlog)}`}>
                  {fmtInt(a.backlog)}
                </Link>
              </td>
              <td className="num" title={a.sla.total ? `${fmtInt(a.sla.met)} of ${fmtInt(a.sla.total)} closed within SLA · 90 d` : undefined}>
                {fmtPct(a.sla.rate)}
              </td>
              <td className="num col-opt">{fmtInt(a.closed_30d)}</td>
              <td className="nowrap">
                <FreshnessBadge value={a.scans.freshness} />
                <span className="sub num" title="Healthy required workflows · runs in the last 30 days">
                  {fmtInt(a.scans.healthy_required)}/{fmtInt(a.scans.required_total)} healthy · {fmtInt(a.scans.runs_30d)} runs
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
