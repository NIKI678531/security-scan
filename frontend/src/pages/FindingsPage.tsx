import { useCallback, useEffect, useId, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import type { QueryParams } from "../api/client";
import {
  useApplications,
  useBulkAction,
  useCreateSavedView,
  useDeleteSavedView,
  useFindingGroups,
  useFindings,
  useRunHealth,
  useSavedViews,
  useScanRuns,
} from "../api/hooks";
import type { BulkResult, FindingGroupOut, FindingOut, Priority } from "../api/types";
import { ConclusionText, DqBadge, FreshnessBadge, PriorityCell, SlaChip, StatusChip, TypeTag } from "../components/Badges";
import { ExternalLink, MultiSelect, Pagination, SearchInput, SortHeader } from "../components/Controls";
import { FormDialog } from "../components/Dialog";
import { PageHeader } from "../components/Layout";
import { ExpandButton, OwnerList, ProgressMeter, SeverityCount } from "../components/Portfolio";
import { RunHealthTable } from "../components/RunHealth";
import { ImportedCell } from "../components/RunCells";
import { BlockSkeleton, EmptyState, ErrorState, TableSkeleton } from "../components/States";
import { useToast } from "../components/toastContext";
import { fmtDate, fmtDateTime, fmtInt, fmtRelative, shortSha } from "../lib/format";
import { runLink } from "../lib/links";
import { nextSort, useUrlFilters } from "../lib/url";
import { useDismiss } from "../lib/useDismiss";
import { FINDING_TYPES, PRIORITIES, PRIORITY_META, priorityRailColor, STATUSES, statusMeta, typeMeta } from "../lib/vocab";

const DEFAULT_QUERY = "open_only=true";
const FILTER_KEYS = ["q", "priority", "status", "finding_type", "application_id", "sla_state", "scanner", "open_only"] as const;
const GROUP_PAGE_SIZE = 20;
const ROWS_PAGE_SIZE = 20;

function sameQuery(a: string, b: string): boolean {
  const norm = (q: string) => {
    const p = new URLSearchParams(q);
    p.delete("page");
    p.delete("expand");
    p.sort();
    return p.toString();
  };
  return norm(a) === norm(b);
}

export default function FindingsPage() {
  const f = useUrlFilters();
  const apps = useApplications();
  const toast = useToast();

  // Default view: every open finding in scope, grouped by Application (spec 0002). Bare URL only.
  useEffect(() => {
    if (!f.raw) f.replaceAll(DEFAULT_QUERY, { replace: true });
  }, [f]);

  const sort = f.get("sort") || "-priority";
  const page = f.getNumber("page", 1);
  const expanded = f.getList("expand");

  const filters = useMemo(() => {
    const out: QueryParams = {};
    for (const key of FILTER_KEYS) {
      const value = f.get(key);
      if (value) out[key] = value;
    }
    return out;
  }, [f]);
  const filterKey = JSON.stringify(filters);
  const groups = useFindingGroups({ ...filters, page, page_size: GROUP_PAGE_SIZE });

  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [bulk, setBulk] = useState<null | "set_priority" | "request_retest">(null);
  const [saveOpen, setSaveOpen] = useState(false);

  // Selection never survives a change of filter.
  useEffect(() => setSelected(new Set()), [filterKey]);

  const onSort = useCallback((key: string) => f.update({ sort: nextSort(sort, key) || null, page }), [f, sort, page]);
  const toggleExpand = (appId: string) =>
    f.update({ expand: expanded.includes(appId) ? expanded.filter((e) => e !== appId) : [...expanded, appId], page });
  const toggleSelect = (ids: number[], on: boolean) =>
    setSelected((prev) => {
      const next = new Set(prev);
      for (const id of ids) {
        if (on) next.add(id);
        else next.delete(id);
      }
      return next;
    });

  const openOnly = f.get("open_only") === "true";
  const items = groups.data?.items ?? [];

  return (
    <div className="page">
      <PageHeader
        title="Findings"
        actions={
          <>
            <Link className="btn" to="/reports?tab=approvals">
              Pending approvals
            </Link>
            <SavedViews currentQuery={f.raw} onApply={(q) => f.replaceAll(q)} onSave={() => setSaveOpen(true)} />
          </>
        }
      />

      <div className="toolbar" role="search" aria-label="Filter findings">
        <SearchInput value={f.get("q")} onCommit={(q) => f.update({ q })} placeholder="Title, key, rule, file, package" label="Search findings" />
        <MultiSelect
          label="Priority"
          options={PRIORITIES.map((p) => ({
            value: p,
            label: PRIORITY_META[p].label,
            adornment: (
              <span aria-hidden="true" className={`option__glyph option__glyph--${p}`}>
                {PRIORITY_META[p].glyph}
              </span>
            ),
          }))}
          selected={f.getList("priority")}
          onChange={(v) => f.update({ priority: v })}
        />
        <MultiSelect
          label="Status"
          options={STATUSES.map((s) => ({ value: s, label: statusMeta(s).label }))}
          selected={f.getList("status")}
          onChange={(v) => f.update({ status: v })}
        />
        <MultiSelect
          label="Type"
          options={FINDING_TYPES.map((t) => ({ value: t, label: typeMeta(t).label }))}
          selected={f.getList("finding_type")}
          onChange={(v) => f.update({ finding_type: v })}
        />
        <MultiSelect
          label="Application"
          options={(apps.data ?? []).map((a) => ({ value: a.id, label: a.name }))}
          selected={f.getList("application_id")}
          onChange={(v) => f.update({ application_id: v })}
        />
        <select className="select" aria-label="SLA" value={f.get("sla_state")} onChange={(e) => f.update({ sla_state: e.target.value || null })}>
          <option value="">Any SLA state</option>
          <option value="overdue">Overdue</option>
          <option value="due_soon">Due soon</option>
        </select>
        <input
          className="input input--scanner"
          aria-label="Scanner"
          placeholder="Scanner"
          key={f.get("scanner")}
          defaultValue={f.get("scanner")}
          maxLength={50}
          onBlur={(e) => f.update({ scanner: e.target.value.trim() || null })}
          onKeyDown={(e) => {
            if (e.key === "Enter") f.update({ scanner: (e.target as HTMLInputElement).value.trim() || null });
          }}
        />
        <label className="checkbox">
          <input type="checkbox" checked={openOnly} onChange={(e) => f.update({ open_only: e.target.checked ? "true" : "false" })} />
          Open only
        </label>
        <span className="spacer" />
        <button type="button" className="btn btn--sm btn--ghost" onClick={() => f.replaceAll(DEFAULT_QUERY)}>
          Clear filters
        </button>
      </div>

      {groups.isPending ? (
        <section className="card" aria-label="Findings by application">
          <TableSkeleton cols={6} rows={4} />
        </section>
      ) : groups.isError ? (
        <section className="card" aria-label="Findings by application">
          <ErrorState error={groups.error} onRetry={() => void groups.refetch()} />
        </section>
      ) : items.length === 0 ? (
        <section className="card" aria-label="Findings by application">
          <EmptyState title="No findings match">
            <button type="button" className="link-btn" onClick={() => f.replaceAll(DEFAULT_QUERY)}>
              Clear filters
            </button>
          </EmptyState>
        </section>
      ) : (
        <div className={`stack finding-groups${groups.isFetching ? " is-refreshing" : ""}`} aria-label="Findings by application" role="list">
          {items.map((group) => (
            <FindingGroup
              key={group.application.id}
              group={group}
              expanded={expanded.includes(group.application.id)}
              onToggle={() => toggleExpand(group.application.id)}
              filters={filters}
              sort={sort}
              onSort={onSort}
              selected={selected}
              onSelect={toggleSelect}
            />
          ))}
          {groups.data.total > GROUP_PAGE_SIZE && (
            <div className="card">
              <Pagination page={page} pageSize={GROUP_PAGE_SIZE} total={groups.data.total} onPage={(p) => f.update({ page: p })} />
            </div>
          )}
        </div>
      )}

      {selected.size > 0 && (
        <div className="bulkbar" role="region" aria-label="Bulk actions">
          <strong className="num">{selected.size} selected</strong>
          <button type="button" className="btn btn--sm" onClick={() => setBulk("set_priority")}>
            Set priority…
          </button>
          <button type="button" className="btn btn--sm" onClick={() => setBulk("request_retest")}>
            Request retest…
          </button>
          <button type="button" className="btn btn--sm btn--ghost" onClick={() => setSelected(new Set())}>
            Clear
          </button>
        </div>
      )}

      {bulk && (
        <BulkDialog
          action={bulk}
          ids={[...selected]}
          onClose={() => setBulk(null)}
          onDone={(result) => {
            const failed = result.results.filter((r) => !r.ok).length;
            toast(failed ? `${result.results.length - failed} updated, ${failed} rejected` : `${result.results.length} finding(s) updated`, failed ? "bad" : "info");
            if (!failed) {
              setSelected(new Set());
              setBulk(null);
            }
          }}
        />
      )}

      <SaveViewDialog open={saveOpen} query={f.raw} onClose={() => setSaveOpen(false)} />
    </div>
  );
}

// ------------------------------------------------------------------ one Application group

function FindingGroup({
  group,
  expanded,
  onToggle,
  filters,
  sort,
  onSort,
  selected,
  onSelect,
}: {
  group: FindingGroupOut;
  expanded: boolean;
  onToggle: () => void;
  filters: QueryParams;
  sort: string;
  onSort: (key: string) => void;
  selected: Set<number>;
  onSelect: (ids: number[], on: boolean) => void;
}) {
  const app = group.application;
  const bodyId = useId();
  const [showRuns, setShowRuns] = useState(false);
  return (
    <section className="card finding-group" role="listitem" aria-label={app.name}>
      <div className="finding-group__summary">
        <ExpandButton expanded={expanded} onToggle={onToggle} controls={bodyId} label={`${expanded ? "Collapse" : "Expand"} ${app.name}`} />
        <div className="finding-group__name">
          <Link to={`/applications/${encodeURIComponent(app.id)}`} className="finding-group__title">
            {app.name}
          </Link>
          {app.tracking_mode === "dry_run" && <span className="tag tag--inline">DRY RUN</span>}
          <span className="finding-group__owners">
            <OwnerList owners={app.owners} required={app.owner_migration_required} />
          </span>
        </div>
        <div className="finding-group__metric">
          <span className="finding-group__label">30 d progress</span>
          <ProgressMeter progress={app.progress_30d} compact />
        </div>
        <div className="finding-group__metric">
          <span className="finding-group__label">Open</span>
          <span className="sev-nums">
            <SeverityCount level="critical" value={app.open_critical} />
            <SeverityCount level="high" value={app.open_high} />
            <SeverityCount level="medium" value={app.open_medium} />
          </span>
        </div>
        <div className="finding-group__metric">
          <span className="finding-group__label">Overdue</span>
          <span className={`num${app.overdue > 0 ? " mismatch" : ""}`}>{fmtInt(app.overdue)}</span>
        </div>
        <div className="finding-group__metric">
          <span className="finding-group__label">Scans</span>
          <span className="row">
            <FreshnessBadge value={app.scans.freshness} />
            <span className="num muted" title="Healthy required workflows">
              {fmtInt(app.scans.healthy_required)}/{fmtInt(app.scans.required_total)}
            </span>
          </span>
        </div>
        <div className="finding-group__metric finding-group__metric--end">
          <span className="finding-group__label">Matching</span>
          <strong className="num">{fmtInt(group.matched)}</strong>
        </div>
      </div>
      {expanded && (
        <div className="finding-group__body" id={bodyId}>
          <GroupFindings applicationId={app.id} filters={filters} sort={sort} onSort={onSort} selected={selected} onSelect={onSelect} />
          <div className="finding-group__section">
            <h3 className="section-title">Run health</h3>
            <GroupRunHealth applicationId={app.id} />
          </div>
          <div className="finding-group__section">
            <button type="button" className="btn btn--sm" aria-expanded={showRuns} onClick={() => setShowRuns((v) => !v)}>
              {showRuns ? "Hide runs" : "View all runs"}
            </button>
            {showRuns && <GroupRuns applicationId={app.id} />}
          </div>
        </div>
      )}
    </section>
  );
}

function GroupFindings({
  applicationId,
  filters,
  sort,
  onSort,
  selected,
  onSelect,
}: {
  applicationId: string;
  filters: QueryParams;
  sort: string;
  onSort: (key: string) => void;
  selected: Set<number>;
  onSelect: (ids: number[], on: boolean) => void;
}) {
  const navigate = useNavigate();
  const [page, setPage] = useState(1);
  const filterKey = JSON.stringify(filters);
  useEffect(() => setPage(1), [filterKey, sort]);
  const findings = useFindings({ ...filters, application_id: applicationId, sort, page, page_size: ROWS_PAGE_SIZE });
  const items = findings.data?.items ?? [];
  const allSelected = items.length > 0 && items.every((i) => selected.has(i.id));

  if (findings.isPending) return <TableSkeleton cols={8} rows={4} />;
  if (findings.isError) return <ErrorState error={findings.error} onRetry={() => void findings.refetch()} />;
  if (items.length === 0) return <EmptyState title="No findings match" />;
  return (
    <>
      <div className={`table-wrap table-wrap--auto${findings.isFetching ? " is-fetching" : ""}`}>
        <table className="dt">
          <thead>
            <tr>
              <th className="col-check">
                <input
                  type="checkbox"
                  aria-label="Select all findings on this page"
                  checked={allSelected}
                  onChange={() => onSelect(items.map((i) => i.id), !allSelected)}
                />
              </th>
              <SortHeader label="Priority" sortKey="priority" current={sort} onSort={onSort} />
              <SortHeader label="Finding" sortKey="title" current={sort} onSort={onSort} className="col-title" />
              <th className="col-opt-lg">Scanner</th>
              <SortHeader label="Status" sortKey="status" current={sort} onSort={onSort} />
              <SortHeader label="First seen" sortKey="first_seen_at" current={sort} onSort={onSort} className="col-opt-lg" />
              <SortHeader label="Last seen" sortKey="last_seen_at" current={sort} onSort={onSort} className="col-opt" />
              <SortHeader label="Due / SLA" sortKey="fix_due_at" current={sort} onSort={onSort} />
              <th className="col-opt-lg">Latest fix</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <FindingRow
                key={item.id}
                item={item}
                selected={selected.has(item.id)}
                onToggle={() => onSelect([item.id], !selected.has(item.id))}
                onOpen={() => navigate(`/findings/${item.id}`)}
              />
            ))}
          </tbody>
        </table>
      </div>
      {findings.data.total > ROWS_PAGE_SIZE && (
        <Pagination page={page} pageSize={ROWS_PAGE_SIZE} total={findings.data.total} onPage={setPage} />
      )}
    </>
  );
}

function FindingRow({ item, selected, onToggle, onOpen }: { item: FindingOut; selected: boolean; onToggle: () => void; onOpen: () => void }) {
  return (
    <tr
      className={`is-clickable${selected ? " is-selected" : ""}`}
      onClick={(e) => {
        if ((e.target as HTMLElement).closest("a,button,input,select,label,.popover")) return;
        onOpen();
      }}
    >
      <td className="col-check">
        <input type="checkbox" aria-label={`Select ${item.key}`} checked={selected} onChange={onToggle} />
      </td>
      <td className="priority-rail nowrap" style={{ "--rail": priorityRailColor(item.effective_priority) }}>
        <PriorityCell business={item.business_priority} scanner={item.scanner_severity} />
      </td>
      <td className="col-title">
        <Link to={`/findings/${item.id}`} className="cell-title" title={item.title}>
          {item.title}
        </Link>
        <span className="sub finding-meta">
          <span className="fkey">{item.key}</span>
          <TypeTag value={item.finding_type} />
          <span className="truncate mono finding-meta__location" title={item.location ?? undefined}>
            {item.location ?? item.rule_id ?? ""}
          </span>
        </span>
      </td>
      <td className="col-opt-lg nowrap">
        {item.scanner}
        <span className="sub">×{item.observation_count} obs.</span>
      </td>
      <td>
        <StatusChip value={item.status} />
      </td>
      <td className="col-opt-lg tabular nowrap" title={`${fmtDateTime(item.first_seen_at)} HKT`}>
        {fmtDate(item.first_seen_at)}
      </td>
      <td className="col-opt tabular nowrap" title={`${fmtDateTime(item.last_seen_at)} HKT`}>
        {fmtRelative(item.last_seen_at)}
      </td>
      <td className="nowrap">
        <SlaChip state={item.sla_state} dueAt={item.fix_due_at} overdueDays={item.overdue_days} />
      </td>
      <td className="col-opt-lg nowrap">
        {item.latest_pr_url ? (
          <ExternalLink href={item.latest_pr_url}>PR</ExternalLink>
        ) : item.latest_commit_sha ? (
          <span className="mono">{shortSha(item.latest_commit_sha)}</span>
        ) : (
          <span className="muted">—</span>
        )}
      </td>
    </tr>
  );
}

function GroupRunHealth({ applicationId }: { applicationId: string }) {
  const health = useRunHealth(applicationId);
  if (health.isPending) return <BlockSkeleton height={80} />;
  if (health.isError) return <ErrorState error={health.error} onRetry={() => void health.refetch()} />;
  return <RunHealthTable items={health.data} hideApplication />;
}

/** Every run of the Application in the last 30 days, paginated independently of the findings. */
function GroupRuns({ applicationId }: { applicationId: string }) {
  const navigate = useNavigate();
  const [page, setPage] = useState(1);
  const [problemsOnly, setProblemsOnly] = useState(false);
  const runs = useScanRuns({
    application_id: applicationId,
    within_days: 30,
    problem_only: problemsOnly ? "true" : undefined,
    sort: "-completed_at",
    page,
    page_size: ROWS_PAGE_SIZE,
  });
  return (
    <div className="stack-sm group-runs">
      <label className="checkbox">
        <input
          type="checkbox"
          checked={problemsOnly}
          onChange={(e) => {
            setProblemsOnly(e.target.checked);
            setPage(1);
          }}
        />
        Problems only
      </label>
      {runs.isPending ? (
        <TableSkeleton cols={7} rows={3} />
      ) : runs.isError ? (
        <ErrorState error={runs.error} onRetry={() => void runs.refetch()} />
      ) : runs.data.items.length === 0 ? (
        <EmptyState title="No runs in the last 30 days" />
      ) : (
        <>
          <div className={`table-wrap table-wrap--auto${runs.isFetching ? " is-fetching" : ""}`}>
            <table className="dt" aria-label="Runs in the last 30 days">
              <thead>
                <tr>
                  <th>Workflow</th>
                  <th>Run</th>
                  <th>Branch · commit</th>
                  <th>Completed</th>
                  <th>Conclusion</th>
                  <th className="num">Imported</th>
                  <th>Data quality</th>
                </tr>
              </thead>
              <tbody>
                {runs.data.items.map((r) => (
                  <tr
                    key={r.id}
                    className="is-clickable"
                    onClick={(e) => {
                      if ((e.target as HTMLElement).closest("a,button")) return;
                      navigate(runLink(r.id));
                    }}
                  >
                    <td className="run-health__workflow">
                      <span className="cell-title" title={r.workflow_name}>
                        {r.workflow_name}
                      </span>
                    </td>
                    <td className="nowrap">
                      <Link to={runLink(r.id)}>
                        #{r.run_number ?? r.github_run_id}
                        {r.run_attempt > 1 ? ` · attempt ${r.run_attempt}` : ""}
                      </Link>
                      <span className="sub">
                        {r.event ?? "—"} · <ExternalLink href={r.html_url}>GitHub</ExternalLink>
                      </span>
                    </td>
                    <td className="nowrap">
                      <span className="mono">{r.head_branch ?? "—"}</span>
                      {r.is_default_branch && <span className="tag tag--inline">DEFAULT</span>}
                      <span className="sub mono">{shortSha(r.head_sha)}</span>
                    </td>
                    <td className="tabular nowrap">{fmtDateTime(r.completed_at)}</td>
                    <td>
                      <ConclusionText value={r.conclusion} />
                    </td>
                    <td className="num nowrap">
                      <ImportedCell run={r} />
                    </td>
                    <td>
                      <DqBadge value={r.dq_status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {runs.data.total > ROWS_PAGE_SIZE && <Pagination page={page} pageSize={ROWS_PAGE_SIZE} total={runs.data.total} onPage={setPage} />}
        </>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ bulk, saved views

function BulkDialog({
  action,
  ids,
  onClose,
  onDone,
}: {
  action: "set_priority" | "request_retest";
  ids: number[];
  onClose: () => void;
  onDone: (result: BulkResult) => void;
}) {
  const bulk = useBulkAction();
  const [priority, setPriority] = useState<Priority | "">("");
  const [reason, setReason] = useState("");
  const [result, setResult] = useState<BulkResult | null>(null);

  const titles = { set_priority: "Set business priority", request_retest: "Request retest" };
  const ready = reason.trim().length >= 5 && (action !== "set_priority" || priority !== "");

  return (
    <FormDialog
      open
      title={`${titles[action]} · ${ids.length} selected`}
      onClose={onClose}
      onSubmit={() =>
        bulk.mutate(
          { action, finding_ids: ids, reason: reason.trim(), priority: priority || null },
          {
            onSuccess: (r) => {
              setResult(r);
              onDone(r);
            },
          },
        )
      }
      submitLabel="Apply"
      submitDisabled={!ready}
      busy={bulk.isPending}
      error={bulk.error}
    >
      {action === "set_priority" && (
        <div className="field">
          <label htmlFor="bulk-priority" className="req">
            Business priority
          </label>
          <select id="bulk-priority" className="select" value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
            <option value="">Choose…</option>
            {PRIORITIES.map((p) => (
              <option key={p} value={p}>
                {PRIORITY_META[p].glyph} {PRIORITY_META[p].label}
              </option>
            ))}
          </select>
        </div>
      )}
      <div className="field">
        <label htmlFor="bulk-reason" className="req">
          Reason
        </label>
        <textarea id="bulk-reason" className="textarea" value={reason} maxLength={2000} onChange={(e) => setReason(e.target.value)} />
      </div>
      {result && result.results.some((r) => !r.ok) && (
        <div className="alert alert--warn" role="alert">
          <span className="alert__icon" aria-hidden="true">
            !
          </span>
          <div>
            <div className="alert__title">Some findings were rejected</div>
            <ul>
              {result.results
                .filter((r) => !r.ok)
                .map((r) => (
                  <li key={r.finding_id}>
                    <Link to={`/findings/${r.finding_id}`}>F-{String(r.finding_id).padStart(6, "0")}</Link> — {r.error}
                  </li>
                ))}
            </ul>
          </div>
        </div>
      )}
    </FormDialog>
  );
}

function SavedViews({ currentQuery, onApply, onSave }: { currentQuery: string; onApply: (q: string) => void; onSave: () => void }) {
  const views = useSavedViews();
  const remove = useDeleteSavedView();
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  const ref = useDismiss(open, close);
  const list = (views.data ?? []).filter((v) => v.page === "findings");
  return (
    <div className="popover-anchor" ref={ref}>
      <button type="button" className="btn" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        Saved views
        {list.length > 0 && <span className="count">{list.length}</span>}
        <span aria-hidden="true" className="btn__caret">
          ▾
        </span>
      </button>
      {open && (
        <div className="popover popover--right saved-views">
          {views.isPending && <div className="option muted">Loading…</div>}
          {!views.isPending && list.length === 0 && <div className="option muted">No saved views yet</div>}
          {list.map((v) => (
            <div key={v.id} className="row saved-views__row">
              <button
                type="button"
                className="option"
                aria-selected={sameQuery(v.query, currentQuery)}
                onClick={() => {
                  onApply(v.query);
                  setOpen(false);
                }}
              >
                {v.name}
              </button>
              <button type="button" className="icon-btn" aria-label={`Delete view ${v.name}`} disabled={remove.isPending} onClick={() => remove.mutate(v.id)}>
                <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
                  <path d="M3 3l6 6M9 3l-6 6" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
                </svg>
              </button>
            </div>
          ))}
          <div className="popover__footer">
            <button
              type="button"
              className="btn btn--sm btn--block"
              onClick={() => {
                setOpen(false);
                onSave();
              }}
            >
              Save current filters as a view…
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function SaveViewDialog({ open, query, onClose }: { open: boolean; query: string; onClose: () => void }) {
  const create = useCreateSavedView();
  const toast = useToast();
  const [name, setName] = useState("");
  const cleaned = useMemo(() => {
    const p = new URLSearchParams(query);
    p.delete("page");
    p.delete("expand");
    return p.toString();
  }, [query]);
  return (
    <FormDialog
      open={open}
      title="Save view"
      onClose={() => {
        create.reset();
        onClose();
      }}
      onSubmit={() =>
        create.mutate(
          { name: name.trim(), page: "findings", query: cleaned },
          {
            onSuccess: () => {
              toast(`View “${name.trim()}” saved`);
              setName("");
              onClose();
            },
          },
        )
      }
      submitLabel="Save view"
      submitDisabled={!name.trim()}
      busy={create.isPending}
      error={create.error}
    >
      <div className="field">
        <label htmlFor="view-name" className="req">
          Name
        </label>
        <input id="view-name" className="input" value={name} maxLength={100} autoFocus onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="field">
        <span className="field__label">Filters</span>
        <code className="code-block">{cleaned || "(none)"}</code>
      </div>
    </FormDialog>
  );
}
