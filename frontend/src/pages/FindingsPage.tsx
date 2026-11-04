import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import {
  useApplications,
  useAssignFromList,
  useBulkAction,
  useCreateSavedView,
  useDeleteSavedView,
  useFindings,
  useSavedViews,
} from "../api/hooks";
import type { BulkResult, FindingOut, PersonOut, Priority } from "../api/types";
import { PriorityCell, SlaChip, StatusChip, TypeTag } from "../components/Badges";
import { ExternalLink, MultiSelect, Pagination, SearchInput, SortHeader } from "../components/Controls";
import { FormDialog } from "../components/Dialog";
import { PageHeader } from "../components/Layout";
import { PersonPicker } from "../components/PersonPicker";
import { EmptyState, ErrorState, InlineError, TableSkeleton } from "../components/States";
import { useToast } from "../components/toastContext";
import { useAccess } from "../lib/access";
import { fmtDate, fmtDateTime, fmtRelative, shortSha } from "../lib/format";
import { nextSort, useUrlFilters } from "../lib/url";
import { FINDING_TYPES, PRIORITIES, PRIORITY_META, priorityRailColor, STATUSES, statusMeta, typeMeta } from "../lib/vocab";

const DEFAULT_QUERY = "assignee=me&open_only=true";

const QUICK_VIEWS = [
  { key: "mine", label: "My open", query: "assignee=me&open_only=true" },
  { key: "unassigned", label: "Unassigned", query: "assignee=unassigned&open_only=true" },
  { key: "overdue", label: "Overdue", query: "sla_state=overdue&open_only=true&sort=fix_due_at" },
  { key: "retest", label: "Ready for retest", query: "status=ready_for_retest" },
  { key: "all-open", label: "All open", query: "open_only=true" },
];

function sameQuery(a: string, b: string): boolean {
  const norm = (q: string) => {
    const p = new URLSearchParams(q);
    p.delete("page");
    p.sort();
    return p.toString();
  };
  return norm(a) === norm(b);
}

export default function FindingsPage() {
  const f = useUrlFilters();
  const navigate = useNavigate();
  const access = useAccess();
  const apps = useApplications();
  const toast = useToast();

  // Default view: my open findings (plan 12.3). Applies only to a bare /findings URL.
  useEffect(() => {
    if (!f.raw) f.replaceAll(DEFAULT_QUERY, { replace: true });
  }, [f]);

  const sort = f.get("sort") || "-priority";
  const page = f.getNumber("page", 1);
  const pageSize = f.getNumber("page_size", 50);
  const params = useMemo(() => ({ ...f.asParams, sort, page, page_size: pageSize }), [f.asParams, sort, page, pageSize]);
  const findings = useFindings(params);

  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [bulk, setBulk] = useState<null | "assign" | "set_priority" | "request_retest">(null);
  const [saveOpen, setSaveOpen] = useState(false);

  // Selection never survives a change of filter.
  useEffect(() => setSelected(new Set()), [f.raw]);

  const onSort = useCallback((key: string) => f.update({ sort: nextSort(sort, key) || null }), [f, sort]);
  const items = findings.data?.items ?? [];
  const allSelected = items.length > 0 && items.every((i) => selected.has(i.id));

  const toggle = (id: number) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const openOnly = f.get("open_only") === "true";

  return (
    <div className="page">
      <PageHeader
        title="Findings"
        subtitle="Work queue. Business priority leads; scanner severity is kept unchanged alongside it."
        actions={
          <>
            <Link className="btn" to="/reports?tab=approvals">
              Pending approvals
            </Link>
            <SavedViews currentQuery={f.raw} onApply={(q) => f.replaceAll(q)} onSave={() => setSaveOpen(true)} />
          </>
        }
      />

      <div className="row-wrap" role="group" aria-label="Quick views">
        {QUICK_VIEWS.map((v) => (
          <button key={v.key} type="button" className="btn btn--sm" aria-pressed={sameQuery(f.raw, v.query)} onClick={() => f.replaceAll(v.query)}>
            {v.label}
          </button>
        ))}
      </div>

      <div className="toolbar" role="search" aria-label="Filter findings">
        <SearchInput value={f.get("q")} onCommit={(q) => f.update({ q })} placeholder="Title, key, rule, file, package" label="Search findings" />
        <MultiSelect
          label="Priority"
          options={PRIORITIES.map((p) => ({
            value: p,
            label: PRIORITY_META[p].label,
            adornment: (
              <span aria-hidden="true" style={{ color: `var(--sev-${p})`, width: 12, textAlign: "center" }}>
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
        <select className="select" aria-label="Assignee" value={f.get("assignee")} onChange={(e) => f.update({ assignee: e.target.value || null })}>
          <option value="">Any assignee</option>
          <option value="me">Assigned to me</option>
          <option value="unassigned">Unassigned</option>
        </select>
        <select className="select" aria-label="SLA" value={f.get("sla_state")} onChange={(e) => f.update({ sla_state: e.target.value || null })}>
          <option value="">Any SLA state</option>
          <option value="overdue">Overdue</option>
          <option value="due_soon">Due soon</option>
        </select>
        <input
          className="input"
          style={{ width: 130 }}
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
        <button type="button" className="btn btn--sm btn--ghost" onClick={() => f.replaceAll("open_only=false")}>
          Clear filters
        </button>
      </div>

      <section className="card" aria-label="Findings">
        {findings.isPending ? (
          <TableSkeleton cols={9} />
        ) : findings.isError ? (
          <ErrorState error={findings.error} onRetry={() => void findings.refetch()} />
        ) : items.length === 0 ? (
          <EmptyState title={f.get("assignee") === "me" && openOnly ? "Nothing assigned to you is open" : "No findings match these filters"}>
            {f.get("assignee") === "me" ? (
              <button type="button" className="link-btn" onClick={() => f.replaceAll("open_only=true")}>
                Show all open findings in your scope
              </button>
            ) : (
              "Adjust or clear the filters."
            )}
          </EmptyState>
        ) : (
          <>
            <div className={`table-wrap${findings.isFetching ? " is-fetching" : ""}`}>
              <table className="dt">
                <thead>
                  <tr>
                    <th className="col-check">
                      <input
                        type="checkbox"
                        aria-label="Select all on this page"
                        checked={allSelected}
                        onChange={() => setSelected(allSelected ? new Set() : new Set(items.map((i) => i.id)))}
                      />
                    </th>
                    <SortHeader label="Priority" sortKey="priority" current={sort} onSort={onSort} />
                    <SortHeader label="Finding" sortKey="title" current={sort} onSort={onSort} className="col-title" />
                    <SortHeader label="Application" sortKey="application" current={sort} onSort={onSort} className="col-opt" />
                    <th className="col-opt-lg">Scanner</th>
                    <SortHeader label="Status" sortKey="status" current={sort} onSort={onSort} />
                    <th>Assignee</th>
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
                      onToggle={() => toggle(item.id)}
                      canAssign={access.canAssignIn(item.application_id)}
                      onOpen={() => navigate(`/findings/${item.id}`)}
                    />
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination
              page={page}
              pageSize={pageSize}
              total={findings.data.total}
              onPage={(p) => f.update({ page: p })}
              onPageSize={(size) => f.update({ page_size: size })}
            />
          </>
        )}
      </section>

      {selected.size > 0 && (
        <div className="bulkbar" role="region" aria-label="Bulk actions">
          <strong className="num">{selected.size} selected</strong>
          <button type="button" className="btn btn--sm" onClick={() => setBulk("assign")}>
            Assign…
          </button>
          <button type="button" className="btn btn--sm" onClick={() => setBulk("set_priority")}>
            Set priority…
          </button>
          <button type="button" className="btn btn--sm" onClick={() => setBulk("request_retest")}>
            Request retest…
          </button>
          <span className="bulkbar__note">Close, false positive and risk acceptance are per finding only.</span>
          <button type="button" className="btn btn--sm btn--ghost" onClick={() => setSelected(new Set())}>
            Clear
          </button>
        </div>
      )}

      {bulk && (
        <BulkDialog
          action={bulk}
          ids={[...selected]}
          applicationId={items.find((i) => selected.has(i.id))?.application_id ?? null}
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

function FindingRow({
  item,
  selected,
  onToggle,
  canAssign,
  onOpen,
}: {
  item: FindingOut;
  selected: boolean;
  onToggle: () => void;
  canAssign: boolean;
  onOpen: () => void;
}) {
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
      <td className="priority-rail nowrap" style={{ ["--rail" as string]: priorityRailColor(item.effective_priority) }}>
        <PriorityCell business={item.business_priority} scanner={item.scanner_severity} />
      </td>
      <td className="col-title">
        <Link to={`/findings/${item.id}`} className="cell-title" title={item.title}>
          {item.title}
        </Link>
        <span className="sub row" style={{ gap: 6 }}>
          <span className="fkey">{item.key}</span>
          <TypeTag value={item.finding_type} />
          <span className="truncate mono" title={item.location ?? undefined} style={{ minWidth: 0 }}>
            {item.location ?? item.rule_id ?? ""}
          </span>
        </span>
      </td>
      <td className="col-opt nowrap">
        {item.application_name}
        {item.environment && <span className="sub">{item.environment}</span>}
      </td>
      <td className="col-opt-lg nowrap">
        {item.scanner}
        <span className="sub">×{item.observation_count} obs.</span>
      </td>
      <td>
        <StatusChip value={item.status} />
      </td>
      <td className="nowrap">
        <InlineAssign item={item} canAssign={canAssign} />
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

/** Ordinary assignment is inline-editable (plan 12.7); everything else needs a form. */
function InlineAssign({ item, canAssign }: { item: FindingOut; canAssign: boolean }) {
  const [open, setOpen] = useState(false);
  const [person, setPerson] = useState<PersonOut | null>(null);
  const assign = useAssignFromList();
  const toast = useToast();
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const name = item.assignee_name ?? <span className="muted">Unassigned</span>;
  if (!canAssign) return <span>{name}</span>;

  return (
    <div className="popover-anchor" ref={ref}>
      <button
        type="button"
        className="link-btn row"
        style={{ gap: 4, color: "var(--ink)" }}
        aria-expanded={open}
        aria-label={`Change assignee for ${item.key}`}
        onClick={() => setOpen((v) => !v)}
      >
        {name}
        <svg width="11" height="11" viewBox="0 0 12 12" aria-hidden="true" style={{ color: "var(--ink-faint)" }}>
          <path d="M8.5 1.5l2 2L4 10H2V8z" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
        </svg>
      </button>
      {open && (
        <div className="popover popover--right" style={{ width: 300, padding: 10 }} role="dialog" aria-label={`Assign ${item.key}`}>
          <div className="stack-sm">
            <PersonPicker applicationId={item.application_id} value={person} onChange={setPerson} autoFocus />
            {assign.error && <InlineError error={assign.error} />}
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="btn btn--sm" onClick={() => setOpen(false)}>
                Cancel
              </button>
              <button
                type="button"
                className="btn btn--sm btn--primary"
                disabled={!person || assign.isPending}
                onClick={() =>
                  person &&
                  assign.mutate(
                    { id: item.id, row_version: item.row_version, assignee_oid: person.oid, assignee_name: person.name },
                    {
                      onSuccess: () => {
                        toast(`${item.key} assigned to ${person.name}`);
                        setOpen(false);
                      },
                    },
                  )
                }
              >
                Assign
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function BulkDialog({
  action,
  ids,
  applicationId,
  onClose,
  onDone,
}: {
  action: "assign" | "set_priority" | "request_retest";
  ids: number[];
  applicationId: string | null;
  onClose: () => void;
  onDone: (result: BulkResult) => void;
}) {
  const bulk = useBulkAction();
  const [person, setPerson] = useState<PersonOut | null>(null);
  const [priority, setPriority] = useState<Priority | "">("");
  const [reason, setReason] = useState("");
  const [result, setResult] = useState<BulkResult | null>(null);

  const titles = { assign: "Assign findings", set_priority: "Set business priority", request_retest: "Request retest" };
  const ready =
    reason.trim().length >= 5 && (action !== "assign" || person !== null) && (action !== "set_priority" || priority !== "");

  return (
    <FormDialog
      open
      title={`${titles[action]} · ${ids.length} selected`}
      description={
        action === "request_retest"
          ? "Each finding must already have fix evidence. Findings that are not eligible are rejected individually."
          : "Each change is applied and audited per finding."
      }
      onClose={onClose}
      onSubmit={() =>
        bulk.mutate(
          {
            action,
            finding_ids: ids,
            reason: reason.trim(),
            assignee_oid: person?.oid ?? null,
            assignee_name: person?.name ?? null,
            priority: priority || null,
          },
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
      {action === "assign" && <PersonPicker applicationId={applicationId} value={person} onChange={setPerson} autoFocus />}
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
          <div className="field__hint">Lowering a priority never extends an existing SLA due date.</div>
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
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);
  const list = (views.data ?? []).filter((v) => v.page === "findings");
  return (
    <div className="popover-anchor" ref={ref}>
      <button type="button" className="btn" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        Saved views
        {list.length > 0 && <span className="count">{list.length}</span>}
        <span aria-hidden="true" style={{ fontSize: 9, opacity: 0.7 }}>
          ▾
        </span>
      </button>
      {open && (
        <div className="popover popover--right" style={{ width: 280 }}>
          {views.isPending && <div className="option muted">Loading…</div>}
          {!views.isPending && list.length === 0 && <div className="option muted">No saved views yet</div>}
          {list.map((v) => (
            <div key={v.id} className="row" style={{ gap: 2 }}>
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
              <button
                type="button"
                className="icon-btn"
                aria-label={`Delete view ${v.name}`}
                disabled={remove.isPending}
                onClick={() => remove.mutate(v.id)}
              >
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
    return p.toString();
  }, [query]);
  return (
    <FormDialog
      open={open}
      title="Save view"
      description="Saves the current filters and sort for you only."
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
