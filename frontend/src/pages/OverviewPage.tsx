import { type CSSProperties } from "react";
import { Link, useNavigate } from "react-router-dom";

import type { QueryParams } from "../api/client";
import { useApplications, useOverview } from "../api/hooks";
import type { OverviewOut } from "../api/types";
import { ConclusionText, DqBadge, FreshnessBadge, PriorityBadge } from "../components/Badges";
import { BarList, StatTile } from "../components/charts/Bars";
import { ChartCard } from "../components/charts/ChartCard";
import { TrendChart, TrendTable, type Series } from "../components/charts/TrendChart";
import { PageHeader } from "../components/Layout";
import { BlockSkeleton, EmptyState, ErrorState } from "../components/States";
import { fmtDateTime, fmtDays, fmtInt, fmtPct, fmtRelative } from "../lib/format";
import { findingsLink, runsLink } from "../lib/links";
import { useUrlFilters } from "../lib/url";
import { DQ_PROBLEM_STATUSES, FRESHNESS_META, isPriority, PRIORITY_META, statusMeta, typeMeta } from "../lib/vocab";


export function OverviewPage() {
  const filters = useUrlFilters();
  const appId = filters.get("application_id");
  const overview = useOverview({ application_id: appId || undefined });
  const apps = useApplications();
  const scope = appId ? { application_id: appId } : {};

  return (
    <div className="page page--overview">
      <PageHeader
        title="Overview"
        eyebrow={<><span className="page-eyebrow__dot" aria-hidden="true" />Portfolio posture · Default branch only</>}
        subtitle={
          overview.data
            ? `Findings detected on each application's default branch. Last updated ${fmtDateTime(overview.data.generated_at)} HKT.`
            : "Portfolio security posture"
        }
        actions={
          <label className="page-scope">
            <span>Application scope</span>
            <select
              className="select"
              value={appId}
              onChange={(e) => filters.update({ application_id: e.target.value || null })}
            >
              <option value="">All applications in my scope</option>
              {(apps.data ?? []).map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          </label>
        }
      />

      {overview.isPending && <BlockSkeleton height={320} />}
      {overview.isError && (
        <div className="card">
          <ErrorState error={overview.error} onRetry={() => void overview.refetch()} />
        </div>
      )}
      {overview.data && (
          <div className="stack overview-layout" style={{ opacity: overview.isFetching && !overview.isPending ? 0.6 : 1, transition: "opacity .15s" }}>
          <Kpis data={overview.data} scope={scope} />
          <div className="grid grid-wide-narrow overview-secondary">
            <TrendCard data={overview.data} scope={scope} />
            <CoverageCard data={overview.data} />
          </div>
          <div className="grid grid-3 overview-secondary">
            <ChartCard title="Open findings by priority" hint="Business priority, else scanner severity">
              <BarList
                ariaLabel="Open findings by priority"
                items={overview.data.priority_distribution.map((d) => ({
                  key: d.key,
                  plainLabel: isPriority(d.key) ? PRIORITY_META[d.key].label : d.key,
                  label: <PriorityBadge value={d.key} />,
                  value: d.count,
                  color: isPriority(d.key) ? `var(--sev-${d.key})` : undefined,
                  to: findingsLink({ ...scope, priority: d.key, open_only: true }),
                }))}
              />
            </ChartCard>
            <ChartCard title="Findings by status" hint="Current remediation state">
              <StatusDistribution data={overview.data.status_distribution} scope={scope} />
            </ChartCard>
            <ChartCard title="Open findings by type">
              <BarList
                ariaLabel="Open findings by type"
                items={overview.data.type_distribution.map((d) => ({
                  key: d.key,
                  plainLabel: typeMeta(d.key).label,
                  label: typeMeta(d.key).label,
                  value: d.count,
                  to: findingsLink({ ...scope, finding_type: d.key, open_only: true }),
                }))}
              />
            </ChartCard>
          </div>
          <div className="grid grid-wide-narrow">
            <RankingCard data={overview.data} />
            <ProblemsCard data={overview.data} scope={scope} />
          </div>
          <footer className="page-note">
            <span>Scope: default branch · HKT reporting</span>
            <span>Security Scan Control Center</span>
          </footer>
        </div>
      )}
    </div>
  );
}

function Kpis({ data, scope }: { data: OverviewOut; scope: QueryParams }) {
  const k = data.kpis;
  return (
    <section className="overview-metrics" aria-label="Key indicators">
      <div className="stats stats--primary">
        <StatTile
          label="Open critical"
          glyph="◆"
          tone={k.open_critical > 0 ? "critical" : undefined}
          value={fmtInt(k.open_critical)}
          context={`of ${fmtInt(k.open_total)} open findings`}
          to={findingsLink({ ...scope, priority: "critical", open_only: true })}
        />
        <StatTile
          label="Open high"
          glyph="▲"
          tone={k.open_high > 0 ? "high" : undefined}
          value={fmtInt(k.open_high)}
          context="Requires prioritized remediation"
          to={findingsLink({ ...scope, priority: "high", open_only: true })}
        />
        <StatTile
          label="Overdue"
          glyph="!"
          tone={k.overdue > 0 ? "bad" : undefined}
          value={fmtInt(k.overdue)}
          context="Past the fix SLA"
          to={findingsLink({ ...scope, sla_state: "overdue", open_only: true, sort: "fix_due_at" })}
        />
        <StatTile
          label="Due soon"
          glyph="◷"
          tone={k.due_soon > 0 ? "warn" : undefined}
          value={fmtInt(k.due_soon)}
          context="Within the SLA warning window"
          to={findingsLink({ ...scope, sla_state: "due_soon", open_only: true, sort: "fix_due_at" })}
        />
      </div>
      <div className="secondary-stats" aria-label="Remediation performance">
        <Link to={findingsLink({ ...scope, status: "closed", open_only: false, sort: "-last_seen_at" })}>
          <strong>{fmtPct(k.sla_met_rate)}</strong><span>SLA met rate · last {k.sla_window_days} days</span>
        </Link>
        <Link to="/reports"><strong>{fmtDays(k.mttr_days)}</strong><span>Mean time to remediate</span></Link>
        <Link to="/reports?tab=approvals"><strong>{fmtInt(k.pending_exceptions)}</strong><span>Pending exceptions</span></Link>
        <Link to={findingsLink({ ...scope, status: "ready_for_retest" })}><strong>{fmtInt(k.ready_for_retest)}</strong><span>Ready for retest</span></Link>
      </div>
    </section>
  );
}

function TrendCard({ data, scope }: { data: OverviewOut; scope: QueryParams }) {
  const navigate = useNavigate();
  const periods = data.trend.map((t) => t.period_start);
  // Colour follows the entity (fixed slots 1-3), never the rank.
  const series: Series[] = [
    {
      key: "new",
      label: "New",
      color: "var(--series-1)",
      values: data.trend.map((t) => t.new),
      onSelect: () => navigate(findingsLink({ ...scope, open_only: false, sort: "-first_seen_at" })),
    },
    {
      key: "closed",
      label: "Closed",
      color: "var(--series-2)",
      values: data.trend.map((t) => t.closed),
      onSelect: () => navigate(findingsLink({ ...scope, status: "closed", open_only: false })),
    },
    {
      key: "reopened",
      label: "Reopened",
      color: "var(--series-3)",
      values: data.trend.map((t) => t.reopened),
      onSelect: () => navigate(findingsLink({ ...scope, status: "reopened" })),
    },
  ];
  return (
    <ChartCard
      title="Finding activity"
      hint="New, closed and reopened findings · weekly · HKT"
      table={<TrendTable periods={periods} series={series} />}
    >
      <TrendChart periods={periods} series={series} ariaLabel="Weekly new, closed and reopened findings" />
    </ChartCard>
  );
}

function CoverageCard({ data }: { data: OverviewOut }) {
  const c = data.coverage;
  const total = c.fresh + c.stale + c.missing + c.dq_failed;
  const freshRate = total > 0 ? c.fresh / total : 0;
  const donutStyle = { "--coverage-angle": `${freshRate * 360}deg` } as CSSProperties;
  const coverage = [
    { key: "fresh", label: FRESHNESS_META.fresh.label, value: c.fresh, className: "good" },
    { key: "stale", label: FRESHNESS_META.stale.label, value: c.stale, className: "warn" },
    { key: "missing", label: FRESHNESS_META.missing.label, value: c.missing, className: "high" },
    { key: "dq_failed", label: FRESHNESS_META.dq_failed.label, value: c.dq_failed, className: "bad" },
  ];
  return (
    <section className="card coverage-card" aria-label="Scan coverage">
      <div className="card__header">
        <h2 className="card__title">Scan coverage</h2>
        <span className="card__hint">Default branch · {c.required_workflows} required workflows</span>
        <span className="spacer" />
        <Link className="btn btn--sm btn--ghost" to="/scan-runs">
          View details
        </Link>
      </div>
      <div className="card__body">
        <div className="coverage-summary">
          <div className="coverage-donut" style={donutStyle} aria-label={`${fmtPct(freshRate)} of required workflows have fresh scan data`}>
            <span><strong>{fmtPct(freshRate)}</strong><small>fresh</small></span>
          </div>
          <ul className="coverage-legend">
            {coverage.map((item) => (
              <li key={item.key}>
                <span className={`coverage-dot coverage-dot--${item.className}`} aria-hidden="true" />
                {item.key === "dq_failed" ? <Link to={runsLink({ dq_status: DQ_PROBLEM_STATUSES })}>{item.label}</Link> : <span>{item.label}</span>}
                <strong className="num">{fmtInt(item.value)}</strong>
              </li>
            ))}
          </ul>
        </div>
        {c.items.length === 0 ? (
          <p className="muted" style={{ marginTop: 10 }}>
            No required workflows registered in this scope.
          </p>
        ) : (
          <ul className="coverage-list">
            {c.items.map((w) => (
              <li key={w.workflow_id}>
                <span className="truncate">
                  <Link to={runsLink({ workflow_id: w.workflow_id })} title={w.name}>
                    {w.name}
                  </Link>
                  <span className="sub muted" style={{ display: "block", fontSize: "var(--fs-xs)" }}>
                    {w.repository}
                    {w.environment ? ` · ${w.environment}` : ""}
                  </span>
                </span>
                <span className="muted num" style={{ fontSize: "var(--fs-xs)" }} title={`Last import ${fmtDateTime(w.last_import_at)} HKT`}>
                  {w.last_import_at ? fmtRelative(w.last_import_at) : "never"}
                </span>
                <FreshnessBadge value={w.freshness} />
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

function StatusDistribution({ data, scope }: { data: OverviewOut["status_distribution"]; scope: QueryParams }) {
  const total = data.reduce((sum, item) => sum + item.count, 0);
  const colors = ["var(--accent)", "var(--warn)", "var(--good)", "var(--sev-high)", "var(--ink-faint)"];
  let cursor = 0;
  const stops = data.map((item, index) => {
    const start = cursor;
    cursor += total > 0 ? (item.count / total) * 100 : 0;
    return `${colors[index % colors.length]} ${start}% ${cursor}%`;
  });
  const background = total > 0 ? `conic-gradient(${stops.join(", ")})` : "var(--grid)";

  if (data.length === 0) return <div className="empty">No status data</div>;
  return (
    <div className="status-distribution">
      <div className="status-donut" style={{ background }} aria-label={`${fmtInt(total)} findings across ${data.length} statuses`}>
        <span><strong>{fmtInt(total)}</strong><small>findings</small></span>
      </div>
      <ul className="status-legend">
        {data.map((item, index) => (
          <li key={item.key}>
            <span className="coverage-dot" style={{ background: colors[index % colors.length] }} aria-hidden="true" />
            <Link to={findingsLink({ ...scope, status: item.key, open_only: false })}>{statusMeta(item.key).label}</Link>
            <strong className="num">{fmtInt(item.count)}</strong>
          </li>
        ))}
      </ul>
    </div>
  );
}

function RankingCard({ data }: { data: OverviewOut }) {
  return (
    <section className="card overview-secondary" aria-label="Application ranking">
      <div className="card__header">
        <h2 className="card__title">Applications by risk</h2>
        <span className="card__hint">Open critical, then high, then overdue</span>
        <span className="spacer" />
        <Link className="btn btn--sm btn--ghost" to="/applications">
          All applications
        </Link>
      </div>
      {data.app_ranking.length === 0 ? (
        <EmptyState title="No applications in scope" />
      ) : (
        <div className="table-wrap table-wrap--auto">
          <table className="dt">
            <thead>
              <tr>
                <th>Application</th>
                <th className="num">Critical</th>
                <th className="num">High</th>
                <th className="num">Overdue</th>
                <th className="num col-opt">Backlog</th>
                <th className="num col-opt">SLA met</th>
                <th className="num col-opt-lg">Closed 30 d</th>
                <th>Scans</th>
              </tr>
            </thead>
            <tbody>
              {data.app_ranking.map((a) => (
                <tr key={a.application_id}>
                  <td>
                    <Link to={`/applications/${encodeURIComponent(a.application_id)}`} className="cell-title">
                      {a.application_name}
                    </Link>
                  </td>
                  <td className="num">
                    <Link to={findingsLink({ application_id: a.application_id, priority: "critical", open_only: true })}>
                      {fmtInt(a.open_critical)}
                    </Link>
                  </td>
                  <td className="num">
                    <Link to={findingsLink({ application_id: a.application_id, priority: "high", open_only: true })}>
                      {fmtInt(a.open_high)}
                    </Link>
                  </td>
                  <td className="num">
                    <Link
                      to={findingsLink({ application_id: a.application_id, sla_state: "overdue", open_only: true })}
                      className={a.overdue > 0 ? "mismatch" : undefined}
                    >
                      {fmtInt(a.overdue)}
                    </Link>
                  </td>
                  <td className="num col-opt">{fmtInt(a.backlog)}</td>
                  <td className="num col-opt">{fmtPct(a.sla_met_rate)}</td>
                  <td className="num col-opt-lg">{fmtInt(a.closed_30d)}</td>
                  <td>
                    <FreshnessBadge value={a.freshness} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function ProblemsCard({ data, scope }: { data: OverviewOut; scope: QueryParams }) {
  return (
    <section className="card" aria-label="Recent problem runs">
      <div className="card__header">
        <h2 className="card__title">Recent problem runs</h2>
        <span className="card__hint">Failed, missing artifact or data quality</span>
        <span className="spacer" />
        <Link className="btn btn--sm btn--ghost" to={runsLink({ ...scope, dq_status: DQ_PROBLEM_STATUSES })}>
          View all
        </Link>
      </div>
      {data.recent_problems.length === 0 ? (
        <div className="empty" role="status">
          <div className="empty__title">No problem runs</div>
          <div>Every recent run imported and passed data quality checks.</div>
        </div>
      ) : (
        <div className="table-wrap table-wrap--auto">
          <table className="dt dt--compact">
            <thead>
              <tr>
                <th>Run</th>
                <th>Completed</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody>
              {data.recent_problems.map((r) => (
                <tr key={r.id}>
                  <td style={{ maxWidth: 260 }}>
                    <Link to={`/scan-runs/${r.id}`} className="cell-title" title={r.workflow_name}>
                      {r.workflow_name}
                    </Link>
                    <span className="sub">
                      {r.application_name} · #{r.run_number ?? r.github_run_id}
                    </span>
                  </td>
                  <td className="tabular nowrap" title={`${fmtDateTime(r.completed_at)} HKT`}>
                    {fmtRelative(r.completed_at)}
                  </td>
                  <td>
                    {r.dq_status === "passed" || r.dq_status === "pending" ? (
                      <ConclusionText value={r.conclusion} />
                    ) : (
                      <DqBadge value={r.dq_status} />
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
