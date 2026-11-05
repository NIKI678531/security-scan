import { useMemo } from "react";
import { Link } from "react-router-dom";

import type { QueryParams } from "../api/client";
import { useApplications, useOverview, useSyncHealth } from "../api/hooks";
import type { ApplicationPortfolioItem, Kpis } from "../api/types";
import { FreshnessBadge, SyncBadge } from "../components/Badges";
import { StatTile } from "../components/charts/Bars";
import { PageHeader } from "../components/Layout";
import { OwnerTags, ProgressDonut, SeverityCount } from "../components/Portfolio";
import { RunHealthTable } from "../components/RunHealth";
import { BlockSkeleton, EmptyState, ErrorState } from "../components/States";
import { fmtDate, fmtInt } from "../lib/format";
import { appFindingsLink, findingsLink } from "../lib/links";
import { sortPortfolio } from "../lib/portfolio";
import { useUrlFilters } from "../lib/url";

const DEFAULT_SORT = "-risk";

export function OverviewPage() {
  const filters = useUrlFilters();
  const appId = filters.get("application_id");
  const overview = useOverview({ application_id: appId || undefined });
  const apps = useApplications();
  const health = useSyncHealth();
  const scope: QueryParams = appId ? { application_id: appId } : {};

  return (
    <div className="page page--overview">
      <PageHeader
        title="Overview"
        badges={health.data ? <SyncBadge health={health.data.health} lastSyncAt={health.data.last_sync_at} /> : null}
        actions={
          <label className="page-scope">
            <span>Application scope</span>
            <select className="select" value={appId} onChange={(e) => filters.update({ application_id: e.target.value || null })}>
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
        <div className={`stack overview-layout${overview.isFetching && !overview.isPending ? " is-refreshing" : ""}`}>
          <KpiTiles kpis={overview.data.kpis} scope={scope} />
          <RemediationMatrix items={overview.data.applications} />
          <section className="card" aria-labelledby="run-health-title">
            <div className="card__header">
              <h2 className="card__title" id="run-health-title">
                Run health
              </h2>
            </div>
            <RunHealthTable items={overview.data.run_health} />
          </section>
        </div>
      )}
    </div>
  );
}

function KpiTiles({ kpis, scope }: { kpis: Kpis | null; scope: QueryParams }) {
  const value = (n: number | undefined) => (kpis ? fmtInt(n) : "—");
  const notCounted = kpis ? undefined : "Dry-run applications are not counted";
  return (
    <section className="stats stats--primary" aria-label="Key indicators">
      <StatTile
        label="Open critical"
        glyph="◆"
        tone="critical"
        value={value(kpis?.open_critical)}
        context={notCounted}
        to={findingsLink({ ...scope, priority: "critical", open_only: true, expand: scope.application_id })}
      />
      <StatTile
        label="Open high"
        glyph="▲"
        tone="high"
        value={value(kpis?.open_high)}
        context={notCounted}
        to={findingsLink({ ...scope, priority: "high", open_only: true, expand: scope.application_id })}
      />
      <StatTile
        label="Overdue"
        glyph="!"
        tone="bad"
        value={value(kpis?.overdue)}
        context={notCounted}
        to={findingsLink({ ...scope, sla_state: "overdue", open_only: true, expand: scope.application_id })}
      />
      <StatTile
        label="Due soon"
        glyph="◷"
        tone="warn"
        value={value(kpis?.due_soon)}
        context={notCounted}
        to={findingsLink({ ...scope, sla_state: "due_soon", open_only: true, expand: scope.application_id })}
      />
    </section>
  );
}

function RemediationMatrix({ items }: { items: ApplicationPortfolioItem[] }) {
  const rows = useMemo(() => sortPortfolio(items, DEFAULT_SORT), [items]);
  return (
    <section className="card" aria-labelledby="remediation-title">
      <div className="card__header">
        <h2 className="card__title" id="remediation-title">
          Application remediation
        </h2>
      </div>
      {rows.length === 0 ? (
        <EmptyState title="No applications in scope" />
      ) : (
        <div className="remediation-grid">
          {rows.map((app) => (
            <article className="remediation-card" key={app.id}>
              <header className="remediation-card__header">
                <span className="remediation-card__identity">
                  <Link className="remediation-card__name" to={`/applications/${encodeURIComponent(app.id)}`}>{app.name}</Link>
                  {app.tracking_mode === "dry_run" && <span className="tag">Dry-run</span>}
                </span>
                <OwnerTags owners={app.owners} required={app.owner_migration_required} />
              </header>
              <div className="remediation-card__body">
                <ProgressDonut progress={app.progress_30d} label={app.name} />
                <dl className="remediation-card__lanes">
                  <div><dt>To do</dt><dd className="num">{fmtInt(app.remediation.to_do)}</dd></div>
                  <div><dt>In progress</dt><dd className="num">{fmtInt(app.remediation.in_progress)}</dd></div>
                  <div><dt>Done</dt><dd className="num">{fmtInt(app.remediation.done)}</dd></div>
                </dl>
              </div>
              <div className="remediation-card__risk" aria-label={`${app.name} risk summary`}>
                <SeverityCount level="critical" value={app.open_critical} to={appFindingsLink(app.id, { priority: "critical" })} />
                <SeverityCount level="high" value={app.open_high} to={appFindingsLink(app.id, { priority: "high" })} />
                <SeverityCount level="medium" value={app.open_medium} to={appFindingsLink(app.id, { priority: "medium" })} />
                <Link className={app.overdue > 0 ? "overdue-count" : "overdue-count overdue-count--zero"} to={appFindingsLink(app.id, { sla_state: "overdue" })} aria-label={`Overdue: ${app.overdue}`}>
                  <span aria-hidden="true">!</span><span className="num">{fmtInt(app.overdue)}</span>
                </Link>
              </div>
              <footer className="remediation-card__footer">
                <span>Next due <strong className="num">{fmtDate(app.next_due_at)}</strong></span>
                <FreshnessBadge value={app.scans.freshness} />
              </footer>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
