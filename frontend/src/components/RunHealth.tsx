import { Fragment, useState } from "react";
import { Link } from "react-router-dom";

import type { RunHealthItem, RunHealthRun } from "../api/types";
import { fmtDateTime, fmtRelative } from "../lib/format";
import { runLink } from "../lib/links";
import { ConclusionText, DqBadge, FreshnessBadge } from "./Badges";
import { ExternalLink } from "./Controls";
import { ExpandButton, RunProgress, RunResultCell } from "./Portfolio";
import { EmptyState } from "./States";

function RunCells({ run }: { run: RunHealthRun }) {
  return (
    <>
      <td className="nowrap">
        <Link to={runLink(run.id)} className="cell-title">
          #{run.run_number ?? run.github_run_id}
          {run.run_attempt > 1 ? ` · attempt ${run.run_attempt}` : ""}
        </Link>
        <span className="sub">
          {run.event ?? "—"} · <ExternalLink href={run.html_url}>GitHub</ExternalLink>
        </span>
      </td>
      <td className="tabular nowrap" title={run.completed_at ? `${fmtDateTime(run.completed_at)} HKT` : undefined}>
        {run.completed_at ? fmtRelative(run.completed_at) : <span className="muted">—</span>}
      </td>
      <td>
        <RunProgress progress={run.progress} />
      </td>
      <td className="nowrap">
        <RunResultCell run={run} />
      </td>
      <td>
        <ConclusionText value={run.status === "completed" ? run.conclusion : null} />
      </td>
      <td>
        <DqBadge value={run.dq_status} />
      </td>
    </>
  );
}

function EmptyRunCells() {
  return (
    <>
      <td className="muted">No runs</td>
      <td className="muted">—</td>
      <td className="muted">—</td>
      <td className="muted">—</td>
      <td className="muted">—</td>
      <td className="muted">—</td>
    </>
  );
}

/** Latest default-branch run per required workflow; a row expands to the last 30 days' problem runs. */
export function RunHealthTable({ items, hideApplication }: { items: RunHealthItem[]; hideApplication?: boolean }) {
  const [open, setOpen] = useState<Set<string>>(new Set());
  if (items.length === 0) return <EmptyState title="No required workflows" />;

  const toggle = (key: string) =>
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  return (
    <div className="table-wrap table-wrap--auto">
      <table className="dt run-health" aria-label="Run health">
        <thead>
          <tr>
            <th className="col-expand">
              <span className="visually-hidden">Problem runs</span>
            </th>
            {!hideApplication && <th>Application</th>}
            <th>Workflow</th>
            <th>Run</th>
            <th>Completed</th>
            <th>Progress</th>
            <th>Result</th>
            <th>Conclusion</th>
            <th>DQ Status</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => {
            const key = `${item.application_id}:${item.workflow_id}`;
            const expanded = open.has(key);
            const problems = item.recent_problems;
            return (
              <Fragment key={key}>
                <tr>
                  <td className="col-expand">
                    {problems.length > 0 && (
                      <ExpandButton
                        expanded={expanded}
                        onToggle={() => toggle(key)}
                        label={`${expanded ? "Hide" : "Show"} ${problems.length} problem run(s) for ${item.workflow_name}`}
                      >
                        <span className="num">{problems.length}</span>
                      </ExpandButton>
                    )}
                  </td>
                  {!hideApplication && (
                    <td className="nowrap">
                      {item.application_name}
                      {item.tracking_mode === "dry_run" && <span className="tag tag--inline">DRY RUN</span>}
                    </td>
                  )}
                  <td className="run-health__workflow">
                    <span className="cell-title" title={item.workflow_name}>
                      {item.workflow_name}
                    </span>
                    <span className="sub row-wrap">
                      <span className="truncate">
                        {item.repository}
                        {item.environment ? ` · ${item.environment}` : ""}
                      </span>
                      <FreshnessBadge value={item.freshness} />
                    </span>
                  </td>
                  {item.latest ? <RunCells run={item.latest} /> : <EmptyRunCells />}
                </tr>
                {expanded &&
                  problems.map((run) => (
                    <tr key={run.id} className="run-health__problem">
                      <td className="col-expand" />
                      {!hideApplication && <td />}
                      <td className="muted">Problem run</td>
                      <RunCells run={run} />
                    </tr>
                  ))}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
