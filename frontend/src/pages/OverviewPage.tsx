import { Link, useNavigate } from "react-router-dom";

import type { QueryParams } from "../api/client";
import { useApplications, useOverview } from "../api/hooks";
import type { OverviewOut } from "../api/types";
import { ConclusionText, DqBadge, FreshnessBadge, PriorityBadge } from "../components/Badges";
import { BarList, SegmentedMeter, StatTile } from "../components/charts/Bars";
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
    <div className="page">
      <PageHeader
        title="Overview"
        subtitle={
          overview.data
            ? `Default-branch findings only · updated ${fmtDateTime(overview.data.generated_at)} HKT`
            : "Portfolio security posture"
        }
        actions={
          <label className="row" style={{ gap: 6 }}>
            <span className="muted" style={{ fontSize: "var(--fs-xs)" }}>
              Application
            </span>
            <select
              className="select"
              value={appId}
              onChange={(e) => filters.update({ application_id: e.target.value || null })}
            >
              <option value="">All in my scope</option>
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
        <div className="stack" style={{ opacity: overview.isFetching && !overview.isPending ? 0.6 : 1, transition: "opacity .15s" }}>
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
            <ChartCard title="Findings by status">
              <BarList
                ariaLabel="Findings by status"
                items={overview.data.status_distribution.map((d) => ({
                  key: d.key,
                  plainLabel: statusMeta(d.key).label,
                  label: statusMeta(d.key).label,
                  value: d.count,
                  to: findingsLink({ ...scope, status: d.key, open_only: false }),
                }))}
              />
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
        </div>
      )}
    </div>
  );
}

function Kpis({ data, scope }: { data: OverviewOut; scope: QueryParams }) {
  const k = data.kpis;
  return (
    <section className="stats" aria-label="Key indicators">
      <StatTile
        label="Open critical"
        glyph="◆"
        tone={k.open_critical > 0 ? "critical" : undefined}
        value={fmtInt(k.open_critical)}
        context={`of ${fmtInt(k.open_total)} open`}
        to={findingsLink({ ...scope, priority: "critical", open_only: true })}
      />
      <StatTile
        label="Open high"
        glyph="▲"
        tone={k.open_high > 0 ? "high" : undefined}
        value={fmtInt(k.open_high)}
        to={findingsLink({ ...scope, priority: "high", open_only: true })}
      />
      <StatTile
        label="Overdue"
        glyph="!"
        tone={k.overdue > 0 ? "bad" : undefined}
        value={fmtInt(k.overdue)}
        context="Past fix SLA"
        to={findingsLink({ ...scope, sla_state: "overdue", open_only: true, sort: "fix_due_at" })}
      />
      <StatTile
        label="Due soon"
        glyph="◷"
        tone={k.due_soon > 0 ? "warn" : undefined}
        value={fmtInt(k.due_soon)}
        context="Within SLA warning window"
        to={findingsLink({ ...scope, sla_state: "due_soon", open_only: true, sort: "fix_due_at" })}
      />
      <StatTile
        label="SLA met rate"
        value={fmtPct(k.sla_met_rate)}
        context={`Closed in last ${k.sla_window_days} d`}
        to={findingsLink({ ...scope, status: "closed", open_only: false, sort: "-last_seen_at" })}
      />
      <StatTile label="Mean time to remediate" value={fmtDays(k.mttr_days)} context="Closed findings" to="/reports" />
      <StatTile
        label="Pending exceptions"
        value={fmtInt(k.pending_exceptions)}
        context="Awaiting approval"
        to="/reports?tab=approvals"
      />
      <StatTile
        label="Ready for retest"
        value={fmtInt(k.ready_for_retest)}
        context="Awaiting Security/IT"
        to={findingsLink({ ...scope, status: "ready_for_retest" })}
      />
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
      title="New, closed and reopened"
      hint="Weekly · HKT · click a legend entry to open the list"
      table={<TrendTable periods={periods} series={series} />}
    >
      <TrendChart periods={periods} series={series} ariaLabel="Weekly new, closed and reopened findings" />
    </ChartCard>
  );
}

function CoverageCard({ data }: { data: OverviewOut }) {
  const c = data.coverage;
  return (
    <section className="card" aria-label="Scan coverage">
      <div className="card__header">
        <h2 className="card__title">Scan coverage</h2>
        <span className="card__hint">{c.required_workflows} required workflows</span>
        <span className="spacer" />
        <Link className="btn btn--sm btn--ghost" to="/scan-runs">
          All runs
        </Link>
      </div>
      <div className="card__body">
        <SegmentedMeter
          ariaLabel="Required workflow freshness"
          segments={[
            { key: "fresh", label: FRESHNESS_META.fresh.label, glyph: FRESHNESS_META.fresh.glyph, value: c.fresh, color: "var(--good)" },
            { key: "stale", label: FRESHNESS_META.stale.label, glyph: FRESHNESS_META.stale.glyph, value: c.stale, color: "var(--warn)" },
            { key: "missing", label: FRESHNESS_META.missing.label, glyph: FRESHNESS_META.missing.glyph, value: c.missing, color: "var(--bad-ink)" },
            {
              key: "dq_failed",
              label: FRESHNESS_META.dq_failed.label,
              glyph: FRESHNESS_META.dq_failed.glyph,
              value: c.dq_failed,
              color: "var(--bad)",
              to: runsLink({ dq_status: DQ_PROBLEM_STATUSES }),
            },
          ]}
        />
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
