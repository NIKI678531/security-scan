import { Fragment, useCallback, useEffect, useId, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import type { QueryParams } from "../api/client";
import {
  useApplications,
  useCreateSavedView,
  useDeleteSavedView,
  useRunHealth,
  useSavedViews,
  useScanRunGroups,
  useScanRuns,
} from "../api/hooks";
import type { DQStatus, RunApplicationGroupOut, RunHealthItem, RunHealthRun } from "../api/types";
import { ConclusionText, DqBadge, FreshnessBadge } from "../components/Badges";
import { ExternalLink, MultiSelect, Pagination, SearchInput } from "../components/Controls";
import { FormDialog } from "../components/Dialog";
import { PageHeader } from "../components/Layout";
import {
  ExpandButton,
  OwnerList,
  ProgressMeter,
  RunProgress,
  RunResultCell,
  SeverityCount,
} from "../components/Portfolio";
import { ImportedCell } from "../components/RunCells";
import { BlockSkeleton, EmptyState, ErrorState, TableSkeleton } from "../components/States";
import { useToast } from "../components/toastContext";
import { fmtDateTime, fmtInt, fmtRelative, shortSha } from "../lib/format";
import { runLink } from "../lib/links";
import { useUrlFilters } from "../lib/url";
import { useDismiss } from "../lib/useDismiss";
import { DQ_META } from "../lib/vocab";

const DEFAULT_QUERY = "within_days=30";
const FILTER_KEYS = [
  "q",
  "application_id",
  "conclusion",
  "import_state",
  "dq_status",
  "within_days",
  "date_from",
  "date_to",
] as const;
const GROUP_PAGE_SIZE = 20;
const ROWS_PAGE_SIZE = 20;

const RESULT_OPTIONS = [
  ["success", "Success"],
  ["failure", "Failure"],
  ["timed_out", "Timed out"],
  ["cancelled", "Cancelled"],
  ["skipped", "Skipped"],
  ["in_progress", "In progress"],
] as const;
const IMPORT_OPTIONS = [
  ["imported", "Imported"],
  ["pending", "Pending"],
  ["failed", "Failed"],
  ["skipped", "Skipped"],
] as const;

function sameQuery(a: string, b: string): boolean {
  const norm = (query: string) => {
    const params = new URLSearchParams(query);
    params.delete("page");
    params.delete("expand");
    params.delete("expand_workflow");
    params.sort();
    return params.toString();
  };
  return norm(a) === norm(b);
}

export default function FindingsPage() {
  const filters = useUrlFilters();
  const applications = useApplications();

  useEffect(() => {
    if (!filters.raw) filters.replaceAll(DEFAULT_QUERY, { replace: true });
  }, [filters]);

  const page = filters.getNumber("page", 1);
  const expandedApplications = filters.getList("expand");
  const expandedWorkflows = filters.getList("expand_workflow");
  const runFilters = useMemo(() => {
    const params: QueryParams = {};
    for (const key of FILTER_KEYS) {
      const value = filters.get(key);
      if (value) params[key] = value;
    }
    return params;
  }, [filters]);
  const groups = useScanRunGroups({ ...runFilters, page, page_size: GROUP_PAGE_SIZE });
  const items = groups.data?.items ?? [];

  const toggleApplication = (applicationId: string) =>
    filters.update({
      expand: expandedApplications.includes(applicationId)
        ? expandedApplications.filter((id) => id !== applicationId)
        : [...expandedApplications, applicationId],
      page,
    });
  const toggleWorkflow = (workflowId: number) => {
    const id = String(workflowId);
    filters.update({
      expand_workflow: expandedWorkflows.includes(id)
        ? expandedWorkflows.filter((value) => value !== id)
        : [...expandedWorkflows, id],
      page,
    });
  };
  const updateDate = (key: "date_from" | "date_to", value: string) => {
    const otherKey = key === "date_from" ? "date_to" : "date_from";
    const hasCustomRange = Boolean(value || filters.get(otherKey));
    filters.update({ [key]: value || null, within_days: hasCustomRange ? null : 30 });
  };

  return (
    <div className="page">
      <PageHeader
        title="Findings"
        actions={
          <>
            <Link className="btn" to="/reports?tab=approvals">Pending approvals</Link>
            <SavedViews currentQuery={filters.raw} onApply={(query) => filters.replaceAll(query || DEFAULT_QUERY)} />
          </>
        }
      />

      <div className="toolbar run-monitor-toolbar" role="search" aria-label="Filter workflow runs">
        <SearchInput
          value={filters.get("q")}
          onCommit={(value) => filters.update({ q: value })}
          placeholder="Workflow, run, branch or commit"
          label="Search workflow runs"
        />
        <MultiSelect
          label="Application"
          options={(applications.data ?? []).map((app) => ({ value: app.id, label: app.name }))}
          selected={filters.getList("application_id")}
          onChange={(value) => filters.update({ application_id: value })}
        />
        <MultiSelect
          label="Result"
          options={RESULT_OPTIONS.map(([value, label]) => ({ value, label }))}
          selected={filters.getList("conclusion")}
          onChange={(value) => filters.update({ conclusion: value })}
        />
        <label className="run-date-filter">
          <span>From</span>
          <input className="input" type="date" value={filters.get("date_from")} onChange={(event) => updateDate("date_from", event.target.value)} />
        </label>
        <label className="run-date-filter">
          <span>To</span>
          <input className="input" type="date" value={filters.get("date_to")} onChange={(event) => updateDate("date_to", event.target.value)} />
        </label>
        <MultiSelect
          label="Imported"
          options={IMPORT_OPTIONS.map(([value, label]) => ({ value, label }))}
          selected={filters.getList("import_state")}
          onChange={(value) => filters.update({ import_state: value })}
        />
        <MultiSelect
          label="Data quality"
          options={(Object.keys(DQ_META) as DQStatus[]).map((value) => ({ value, label: DQ_META[value].label }))}
          selected={filters.getList("dq_status")}
          onChange={(value) => filters.update({ dq_status: value })}
        />
        <span className="spacer" />
        <button type="button" className="btn btn--sm btn--ghost" onClick={() => filters.replaceAll(DEFAULT_QUERY)}>Clear filters</button>
      </div>

      {groups.isPending ? (
        <section className="card" aria-label="Runs by application"><TableSkeleton cols={6} rows={4} /></section>
      ) : groups.isError ? (
        <section className="card" aria-label="Runs by application"><ErrorState error={groups.error} onRetry={() => void groups.refetch()} /></section>
      ) : items.length === 0 ? (
        <section className="card" aria-label="Runs by application">
          <EmptyState title="No workflow runs match"><button type="button" className="link-btn" onClick={() => filters.replaceAll(DEFAULT_QUERY)}>Clear filters</button></EmptyState>
        </section>
      ) : (
        <div className={`stack finding-groups${groups.isFetching ? " is-refreshing" : ""}`} aria-label="Runs by application" role="list">
          {items.map((group) => (
            <RunApplicationGroup
              key={group.application.id}
              group={group}
              expanded={expandedApplications.includes(group.application.id)}
              onToggle={() => toggleApplication(group.application.id)}
              filters={runFilters}
              expandedWorkflows={expandedWorkflows}
              onToggleWorkflow={toggleWorkflow}
            />
          ))}
          {groups.data.total > GROUP_PAGE_SIZE && (
            <div className="card"><Pagination page={groups.data.page} pageSize={groups.data.page_size} total={groups.data.total} onPage={(next) => filters.update({ page: next })} /></div>
          )}
        </div>
      )}
    </div>
  );
}

function RunApplicationGroup({ group, expanded, onToggle, filters, expandedWorkflows, onToggleWorkflow }: {
  group: RunApplicationGroupOut;
  expanded: boolean;
  onToggle: () => void;
  filters: QueryParams;
  expandedWorkflows: string[];
  onToggleWorkflow: (workflowId: number) => void;
}) {
  const app = group.application;
  const bodyId = useId();
  return (
    <section className="card finding-group" role="listitem" aria-label={app.name}>
      <div className="finding-group__summary">
        <ExpandButton expanded={expanded} onToggle={onToggle} controls={bodyId} label={`${expanded ? "Collapse" : "Expand"} ${app.name}`} />
        <div className="finding-group__name">
          <Link to={`/applications/${encodeURIComponent(app.id)}`} className="finding-group__title">{app.name}</Link>
          {app.tracking_mode === "dry_run" && <span className="tag tag--inline">DRY RUN</span>}
          <span className="finding-group__owners"><OwnerList owners={app.owners} required={app.owner_migration_required} /></span>
        </div>
        <div className="finding-group__metric"><span className="finding-group__label">30 d progress</span><ProgressMeter progress={app.progress_30d} compact /></div>
        <div className="finding-group__metric">
          <span className="finding-group__label">Open</span>
          <span className="sev-nums"><SeverityCount level="critical" value={app.open_critical} /><SeverityCount level="high" value={app.open_high} /><SeverityCount level="medium" value={app.open_medium} /></span>
        </div>
        <div className="finding-group__metric"><span className="finding-group__label">Overdue</span><span className={`num${app.overdue > 0 ? " mismatch" : ""}`}>{fmtInt(app.overdue)}</span></div>
        <div className="finding-group__metric">
          <span className="finding-group__label">Scans</span>
          <span className="row"><FreshnessBadge value={app.scans.freshness} /><span className="num muted" title="Healthy required workflows">{fmtInt(app.scans.healthy_required)}/{fmtInt(app.scans.required_total)}</span></span>
        </div>
        <div className="finding-group__metric finding-group__metric--end"><span className="finding-group__label">Matching runs</span><strong className="num">{fmtInt(group.matched)}</strong></div>
      </div>
      {expanded && (
        <div className="finding-group__body" id={bodyId}>
          <div className="finding-group__section run-monitor-section">
            <GroupRunHealth applicationId={app.id} filters={filters} expandedWorkflows={expandedWorkflows} onToggleWorkflow={onToggleWorkflow} />
          </div>
        </div>
      )}
    </section>
  );
}

function GroupRunHealth({ applicationId, filters, expandedWorkflows, onToggleWorkflow }: {
  applicationId: string;
  filters: QueryParams;
  expandedWorkflows: string[];
  onToggleWorkflow: (workflowId: number) => void;
}) {
  const health = useRunHealth(applicationId);
  if (health.isPending) return <BlockSkeleton height={160} />;
  if (health.isError) return <ErrorState error={health.error} onRetry={() => void health.refetch()} />;
  if (health.data.length === 0) return <EmptyState title="No required workflows" />;
  return (
    <div className="table-wrap table-wrap--auto workflow-monitor">
      <table className="dt run-health" aria-label="Workflow run health">
        <thead><tr><th className="col-expand"><span className="visually-hidden">Run history</span></th><th>Workflow</th><th>Run</th><th>Completed</th><th>Progress</th><th>Result</th><th>Conclusion</th><th>DQ Status</th></tr></thead>
        <tbody>
          {health.data.map((item) => {
            const expanded = expandedWorkflows.includes(String(item.workflow_id));
            const bodyId = `workflow-runs-${item.workflow_id}`;
            return (
              <Fragment key={item.workflow_id}>
                <tr className="workflow-monitor__summary">
                  <td className="col-expand"><ExpandButton expanded={expanded} onToggle={() => onToggleWorkflow(item.workflow_id)} controls={bodyId} label={`${expanded ? "Collapse" : "Expand"} ${item.workflow_name} runs`} /></td>
                  <td className="run-health__workflow">
                    <span className="cell-title" title={item.workflow_name}>{item.workflow_name}</span>
                    <span className="sub row-wrap"><span className="truncate">{item.repository}{item.environment ? ` · ${item.environment}` : ""}</span><FreshnessBadge value={item.freshness} /></span>
                  </td>
                  {item.latest ? <HealthRunCells run={item.latest} /> : <EmptyHealthCells />}
                </tr>
                {expanded && <tr className="workflow-monitor__history"><td colSpan={8} id={bodyId}><WorkflowRuns applicationId={applicationId} workflow={item} filters={filters} /></td></tr>}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function HealthRunCells({ run }: { run: RunHealthRun }) {
  return (
    <>
      <td className="nowrap">
        <Link to={runLink(run.id)} className="cell-title">#{run.run_number ?? run.github_run_id}{run.run_attempt > 1 ? ` · attempt ${run.run_attempt}` : ""}</Link>
        <span className="sub">{run.event ?? "—"} · <ExternalLink href={run.html_url}>GitHub</ExternalLink></span>
      </td>
      <td className="tabular nowrap" title={run.completed_at ? `${fmtDateTime(run.completed_at)} HKT` : undefined}>{run.completed_at ? fmtRelative(run.completed_at) : <span className="muted">—</span>}</td>
      <td><RunProgress progress={run.progress} /></td><td className="nowrap"><RunResultCell run={run} /></td><td><ConclusionText value={run.status === "completed" ? run.conclusion : null} /></td><td><DqBadge value={run.dq_status} /></td>
    </>
  );
}

function EmptyHealthCells() {
  return <><td className="muted">No runs</td><td className="muted">—</td><td className="muted">—</td><td className="muted">—</td><td className="muted">—</td><td className="muted">—</td></>;
}

function WorkflowRuns({ applicationId, workflow, filters }: { applicationId: string; workflow: RunHealthItem; filters: QueryParams }) {
  const navigate = useNavigate();
  const [page, setPage] = useState(1);
  const filterKey = JSON.stringify(filters);
  useEffect(() => setPage(1), [filterKey, workflow.workflow_id]);
  const runs = useScanRuns({ ...filters, application_id: applicationId, workflow_id: workflow.workflow_id, sort: "-completed_at", page, page_size: ROWS_PAGE_SIZE });
  if (runs.isPending) return <TableSkeleton cols={6} rows={3} />;
  if (runs.isError) return <ErrorState error={runs.error} onRetry={() => void runs.refetch()} />;
  if (runs.data.items.length === 0) return <EmptyState title="No runs match this workflow" />;
  return (
    <div className="stack-sm workflow-runs">
      <div className={`table-wrap table-wrap--auto${runs.isFetching ? " is-fetching" : ""}`}>
        <table className="dt" aria-label={`${workflow.workflow_name} runs`}>
          <thead><tr><th>Run</th><th>Branch · commit</th><th>Completed</th><th>Conclusion</th><th className="num">Imported</th><th>Data quality</th></tr></thead>
          <tbody>
            {runs.data.items.map((run) => (
              <tr key={run.id} className="is-clickable" onClick={(event) => { if ((event.target as HTMLElement).closest("a,button")) return; navigate(runLink(run.id)); }}>
                <td className="nowrap"><Link to={runLink(run.id)}>#{run.run_number ?? run.github_run_id}{run.run_attempt > 1 ? ` · attempt ${run.run_attempt}` : ""}</Link><span className="sub">{run.event ?? "—"} · <ExternalLink href={run.html_url}>GitHub</ExternalLink></span></td>
                <td className="nowrap"><span className="mono">{run.head_branch ?? "—"}</span>{run.is_default_branch && <span className="tag tag--inline">DEFAULT</span>}<span className="sub mono">{shortSha(run.head_sha)}</span></td>
                <td className="tabular nowrap">{fmtDateTime(run.completed_at)}</td><td><ConclusionText value={run.conclusion} /></td><td className="num nowrap"><ImportedCell run={run} /></td><td><DqBadge value={run.dq_status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {runs.data.total > ROWS_PAGE_SIZE && <Pagination page={page} pageSize={ROWS_PAGE_SIZE} total={runs.data.total} onPage={setPage} />}
    </div>
  );
}

function SavedViews({ currentQuery, onApply }: { currentQuery: string; onApply: (query: string) => void }) {
  const views = useSavedViews();
  const remove = useDeleteSavedView();
  const [open, setOpen] = useState(false);
  const [saveOpen, setSaveOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  const ref = useDismiss(open, close);
  const runViews = (views.data ?? []).filter((view) => view.page === "scan_runs");
  const legacyViews = (views.data ?? []).filter((view) => view.page === "findings");
  return (
    <>
      <div className="popover-anchor" ref={ref}>
        <button type="button" className="btn" aria-expanded={open} onClick={() => setOpen((value) => !value)}>Saved views{runViews.length > 0 && <span className="count">{runViews.length}</span>}<span aria-hidden="true" className="btn__caret">▾</span></button>
        {open && (
          <div className="popover popover--right saved-views">
            {views.isPending && <div className="option muted">Loading…</div>}
            {!views.isPending && runViews.length === 0 && legacyViews.length === 0 && <div className="option muted">No saved views yet</div>}
            {runViews.map((view) => (
              <div key={view.id} className="row saved-views__row">
                <button type="button" className="option" aria-selected={sameQuery(view.query, currentQuery)} onClick={() => { onApply(view.query); setOpen(false); }}>{view.name}</button>
                <DeleteViewButton id={view.id} name={view.name} pending={remove.isPending} onDelete={(id) => remove.mutate(id)} />
              </div>
            ))}
            {legacyViews.map((view) => (
              <div key={view.id} className="row saved-views__row">
                <span className="option muted" title="Legacy Finding filters are incompatible with workflow run monitoring">{view.name} <span className="tag tag--inline">Incompatible</span></span>
                <DeleteViewButton id={view.id} name={view.name} pending={remove.isPending} onDelete={(id) => remove.mutate(id)} />
              </div>
            ))}
            <div className="popover__footer"><button type="button" className="btn btn--sm btn--block" onClick={() => { setOpen(false); setSaveOpen(true); }}>Save current filters as a view…</button></div>
          </div>
        )}
      </div>
      <SaveViewDialog open={saveOpen} query={currentQuery} onClose={() => setSaveOpen(false)} />
    </>
  );
}

function DeleteViewButton({ id, name, pending, onDelete }: { id: number; name: string; pending: boolean; onDelete: (id: number) => void }) {
  return <button type="button" className="icon-btn" aria-label={`Delete view ${name}`} disabled={pending} onClick={() => onDelete(id)}><svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M3 3l6 6M9 3l-6 6" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" /></svg></button>;
}

function SaveViewDialog({ open, query, onClose }: { open: boolean; query: string; onClose: () => void }) {
  const create = useCreateSavedView();
  const toast = useToast();
  const [name, setName] = useState("");
  const cleaned = useMemo(() => {
    const params = new URLSearchParams(query);
    params.delete("page");
    params.delete("expand");
    params.delete("expand_workflow");
    return params.toString() || DEFAULT_QUERY;
  }, [query]);
  return (
    <FormDialog
      open={open}
      title="Save view"
      onClose={() => { create.reset(); onClose(); }}
      onSubmit={() => create.mutate({ name: name.trim(), page: "scan_runs", query: cleaned }, { onSuccess: () => { toast(`View “${name.trim()}” saved`); setName(""); onClose(); } })}
      submitLabel="Save view"
      submitDisabled={!name.trim()}
      busy={create.isPending}
      error={create.error}
    >
      <div className="field"><label htmlFor="view-name" className="req">Name</label><input id="view-name" className="input" value={name} maxLength={100} autoFocus onChange={(event) => setName(event.target.value)} /></div>
      <div className="field"><span className="field__label">Filters</span><code className="code-block">{cleaned}</code></div>
    </FormDialog>
  );
}
