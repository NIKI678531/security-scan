import { useEffect, useId, useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";

import type { QueryParams } from "../api/client";
import { useApplications, useRemediationBoard, useRemediationLane } from "../api/hooks";
import type {
  ApplicationRemediationBoardOut,
  FindingOut,
  OwnerOut,
  RemediationLaneOut,
} from "../api/types";
import { PriorityBadge, SlaChip, StatusChip, TypeTag } from "../components/Badges";
import { Pagination, SearchInput } from "../components/Controls";
import { PageHeader } from "../components/Layout";
import { OwnerEditor } from "../components/OwnerEditor";
import { ExpandButton, OwnerTags, SeverityCount } from "../components/Portfolio";
import { BlockSkeleton, EmptyState, ErrorState } from "../components/States";
import { useAccess } from "../lib/access";
import { fmtDate, fmtInt } from "../lib/format";
import { useUrlFilters } from "../lib/url";
import { STATUSES, statusMeta } from "../lib/vocab";

const PAGE_SIZE = 25;
const BOARD_FILTER_KEYS = ["q", "application_id", "owner", "priority", "status", "finding_type", "sla_state"] as const;

const LANES = [
  { key: "to_do", label: "To do", statuses: "new,triage,reopened" },
  { key: "in_progress", label: "In progress", statuses: "in_remediation,ready_for_retest" },
  { key: "done", label: "Done", statuses: "closed,false_positive,risk_accepted,duplicate,invalidated" },
] as const;

const PRIORITIES = ["critical", "high", "medium", "low", "info"];
const FINDING_TYPES = [
  ["sast", "SAST"],
  ["dependency", "Dependency"],
  ["secret", "Secret"],
  ["dast", "DAST"],
  ["ai_review", "AI review"],
] as const;
const SLA_STATES = [
  ["overdue", "Overdue"],
  ["due_soon", "Due soon"],
  ["on_track", "On track"],
  ["met", "Met"],
  ["missed", "Missed"],
] as const;

export default function ApplicationsPage() {
  const applications = useApplications();
  const { isAdmin } = useAccess();
  const filters = useUrlFilters();
  const page = filters.getNumber("page", 1);
  const expanded = filters.getList("expand");
  const params = useMemo(
    () => {
      const out: QueryParams = { page, page_size: PAGE_SIZE };
      for (const key of BOARD_FILTER_KEYS) {
        const value = filters.get(key);
        if (value) out[key] = value;
      }
      return out;
    },
    [filters, page],
  );
  const boards = useRemediationBoard(params);

  const owners = useMemo(() => {
    const unique = new Map<string, OwnerOut>();
    for (const app of applications.data ?? []) {
      for (const owner of app.owners) unique.set(owner.oid, owner);
    }
    return [...unique.values()].sort((a, b) => a.name.localeCompare(b.name));
  }, [applications.data]);

  const clearFilters = () =>
    filters.update({ q: null, application_id: null, owner: null, priority: null, status: null, finding_type: null, sla_state: null });
  const hasFilters = BOARD_FILTER_KEYS.some((key) => filters.get(key));
  const toggleExpand = (applicationId: string) =>
    filters.update({
      expand: expanded.includes(applicationId)
        ? expanded.filter((id) => id !== applicationId)
        : [...expanded, applicationId],
      page,
    });

  return (
    <div className="page page--applications">
      <PageHeader title="Applications" />

      <div className="toolbar remediation-toolbar" role="search" aria-label="Filter remediation board">
        <SearchInput
          value={filters.get("q")}
          onCommit={(value) => filters.update({ q: value })}
          placeholder="Finding, Application or owner"
          label="Search remediation board"
        />
        <BoardFilter label="Application" value={filters.get("application_id")} onChange={(value) => filters.update({ application_id: value || null })}>
          {(applications.data ?? []).map((app) => <option key={app.id} value={app.id}>{app.name}</option>)}
        </BoardFilter>
        <BoardFilter label="Owner" value={filters.get("owner")} onChange={(value) => filters.update({ owner: value || null })}>
          {owners.map((owner) => <option key={owner.oid} value={owner.oid}>{owner.name}</option>)}
          <option value="none">No owner</option>
        </BoardFilter>
        <BoardFilter label="Priority" value={filters.get("priority")} onChange={(value) => filters.update({ priority: value || null })}>
          {PRIORITIES.map((priority) => <option key={priority} value={priority}>{priority.charAt(0).toUpperCase() + priority.slice(1)}</option>)}
        </BoardFilter>
        <BoardFilter label="Status" value={filters.get("status")} onChange={(value) => filters.update({ status: value || null })}>
          {STATUSES.map((status) => <option key={status} value={status}>{statusMeta(status).label}</option>)}
        </BoardFilter>
        <BoardFilter label="Type" value={filters.get("finding_type")} onChange={(value) => filters.update({ finding_type: value || null })}>
          {FINDING_TYPES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </BoardFilter>
        <BoardFilter label="SLA" value={filters.get("sla_state")} onChange={(value) => filters.update({ sla_state: value || null })}>
          {SLA_STATES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </BoardFilter>
        {hasFilters && <button type="button" className="btn btn--sm" onClick={clearFilters}>Clear filters</button>}
      </div>

      {boards.isPending ? (
        <BlockSkeleton height={540} />
      ) : boards.isError ? (
        <section className="card"><ErrorState error={boards.error} onRetry={() => void boards.refetch()} /></section>
      ) : !boards.data || boards.data.items.length === 0 ? (
        <section className="card"><EmptyState title={hasFilters ? "No remediation work matches these filters" : "No applications in your scope"} /></section>
      ) : (
        <>
          <div className="remediation-boards">
            {boards.data.items.map((board) => (
              <ApplicationBoard
                key={board.application.id}
                board={board}
                canEditOwners={isAdmin}
                expanded={expanded.includes(board.application.id)}
                onToggle={() => toggleExpand(board.application.id)}
                filters={params}
              />
            ))}
          </div>
          {boards.data.total > PAGE_SIZE && (
            <Pagination page={boards.data.page} pageSize={boards.data.page_size} total={boards.data.total} onPage={(next) => filters.update({ page: next })} />
          )}
        </>
      )}
    </div>
  );
}

function BoardFilter({ label, value, onChange, children }: { label: string; value: string; onChange: (value: string) => void; children: ReactNode }) {
  return (
    <label className="board-filter">
      <span className="visually-hidden">{label}</span>
      <select className="select" value={value} aria-label={label} onChange={(event) => onChange(event.target.value)}>
        <option value="">{label}</option>
        {children}
      </select>
    </label>
  );
}

function ApplicationBoard({
  board,
  canEditOwners,
  expanded,
  onToggle,
  filters,
}: {
  board: ApplicationRemediationBoardOut;
  canEditOwners: boolean;
  expanded: boolean;
  onToggle: () => void;
  filters: QueryParams;
}) {
  const app = board.application;
  const bodyId = useId();
  const filterKey = JSON.stringify(filters);
  return (
    <section className="remediation-board card" aria-label={`${app.name} remediation board`}>
      <header className="remediation-board__header">
        <div className="remediation-board__topline">
          <ExpandButton expanded={expanded} onToggle={onToggle} controls={bodyId} label={`${expanded ? "Collapse" : "Expand"} ${app.name}`} />
          <div className="remediation-board__title-group">
            <span className="remediation-board__identity">
              <Link className="remediation-board__title" to={`/applications/${encodeURIComponent(app.id)}`}>{app.name}</Link>
              {app.tracking_mode === "dry_run" && <span className="tag">Dry-run</span>}
            </span>
            {canEditOwners ? <OwnerEditor app={app} /> : <OwnerTags owners={app.owners} required={app.owner_migration_required} />}
          </div>
          <div className="remediation-board__counts" aria-label={`${app.name} remediation counts`}>
            <LaneCount label="To do" value={board.to_do.total} tone="todo" />
            <LaneCount label="In progress" value={board.in_progress.total} tone="progress" />
            <LaneCount label="Done" value={board.done.total} tone="done" />
          </div>
        </div>
        <div className="remediation-board__summary">
          <span><strong className="num">{fmtInt(app.progress_30d.completed)}/{fmtInt(app.progress_30d.total)}</strong> closed · 30 d</span>
          <SeverityCount level="critical" value={app.open_critical} />
          <SeverityCount level="high" value={app.open_high} />
          <SeverityCount level="medium" value={app.open_medium} />
          <span className={app.overdue > 0 ? "overdue-label" : "muted"}>Overdue <strong className="num">{fmtInt(app.overdue)}</strong></span>
          <span className="muted">Next due <strong className="num">{fmtDate(app.next_due_at)}</strong></span>
        </div>
      </header>
      {expanded && (
        <div className="remediation-lanes" id={bodyId}>
          {LANES.map((definition) => (
            <RemediationLane
              key={`${definition.key}:${filterKey}`}
              appId={app.id}
              laneKey={definition.key}
              label={definition.label}
              lane={board[definition.key]}
              filters={filters}
            />
          ))}
        </div>
      )}
    </section>
  );
}

function LaneCount({ label, value, tone }: { label: string; value: number; tone: "todo" | "progress" | "done" }) {
  return (
    <span className={`lane-count lane-count--${tone}`}>
      <strong className="lane-count__value num">{fmtInt(value)}</strong>
      <span className="lane-count__label">{label}</span>
    </span>
  );
}

function RemediationLane({ appId, laneKey, label, lane, filters }: {
  appId: string;
  laneKey: "to_do" | "in_progress" | "done";
  label: string;
  lane: RemediationLaneOut;
  filters: QueryParams;
}) {
  const [loadPage, setLoadPage] = useState(1);
  const [additional, setAdditional] = useState<FindingOut[]>([]);
  const next = useRemediationLane(
    appId,
    laneKey,
    { ...filters, page: loadPage, page_size: 20 },
    loadPage > 1,
  );
  useEffect(() => {
    if (!next.data || next.data.page !== loadPage) return;
    setAdditional((current) => {
      const byId = new Map(current.map((item) => [item.id, item]));
      let changed = false;
      for (const item of next.data.items) {
        if (!byId.has(item.id)) {
          byId.set(item.id, item);
          changed = true;
        }
      }
      return changed ? [...byId.values()] : current;
    });
  }, [loadPage, next.data]);
  const items = useMemo(() => {
    const byId = new Map(lane.items.map((item) => [item.id, item]));
    for (const item of additional) byId.set(item.id, item);
    return [...byId.values()];
  }, [additional, lane.items]);
  const remaining = Math.max(0, lane.total - items.length);
  return (
    <section className="remediation-lane" aria-label={label}>
      <h3 className="remediation-lane__title"><span>{label}</span><span className="remediation-lane__count num">{fmtInt(lane.total)}</span></h3>
      <div className="remediation-lane__cards">
        {items.length === 0 ? <p className="remediation-lane__empty">No findings</p> : items.map((finding) => <FindingCard key={finding.id} finding={finding} />)}
      </div>
      {remaining > 0 && (
        <button
          type="button"
          className="remediation-lane__more"
          disabled={next.isFetching}
          onClick={() => setLoadPage((current) => current + 1)}
        >
          {next.isFetching ? "Loading…" : `Load more · ${fmtInt(remaining)} remaining`}
        </button>
      )}
      {next.isError && <div className="remediation-lane__error"><ErrorState error={next.error} onRetry={() => void next.refetch()} /></div>}
    </section>
  );
}

function FindingCard({ finding }: { finding: FindingOut }) {
  return (
    <article className={`finding-card finding-card--${finding.effective_priority}`}>
      <div className="finding-card__topline">
        <PriorityBadge value={finding.effective_priority} untriaged={finding.business_priority === null} />
        <TypeTag value={finding.finding_type} />
        <span className="finding-card__key num">{finding.key}</span>
      </div>
      <Link className="finding-card__title" to={`/findings/${finding.id}`}>{finding.title}</Link>
      {finding.location && <span className="finding-card__location" title={finding.location}>{finding.location}</span>}
      <div className="finding-card__footer">
        <StatusChip value={finding.status} />
        <SlaChip state={finding.sla_state} dueAt={finding.fix_due_at} overdueDays={finding.overdue_days} />
      </div>
    </article>
  );
}
