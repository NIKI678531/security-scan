import { Link } from "react-router-dom";

import type { FindingType, Freshness, Priority, SlaState, SyncHealth } from "../api/types";
import { fmtDate, fmtDateTime } from "../lib/format";
import {
  dqMeta,
  FRESHNESS_META,
  isPriority,
  PRIORITY_META,
  SLA_META,
  statusMeta,
  SYNC_HEALTH_META,
  typeMeta,
} from "../lib/vocab";

export function PriorityBadge({ value, untriaged }: { value: Priority | string | null; untriaged?: boolean }) {
  if (!isPriority(value)) return <span className="badge badge--outline">—</span>;
  const meta = PRIORITY_META[value];
  return (
    <span
      className={`badge badge--${value}${untriaged ? " badge--untriaged" : ""}`}
      title={untriaged ? `${meta.label} (scanner severity — not yet triaged)` : meta.label}
    >
      <span className="glyph" aria-hidden="true">
        {meta.glyph}
      </span>
      {meta.label}
    </span>
  );
}

/** Business priority first; scanner severity as the secondary line (plan 10.1 dual-track fields). */
export function PriorityCell({
  business,
  scanner,
}: {
  business: Priority | null;
  scanner: Priority;
}) {
  if (!business) {
    return (
      <span>
        <PriorityBadge value={scanner} untriaged />
        <span className="sev-secondary">Untriaged · scanner</span>
      </span>
    );
  }
  return (
    <span>
      <PriorityBadge value={business} />
      <span className="sev-secondary">
        Scanner: {isPriority(scanner) ? PRIORITY_META[scanner].label : scanner}
      </span>
    </span>
  );
}

export function StatusChip({ value }: { value: string }) {
  const meta = statusMeta(value);
  return (
    <span className={`chip chip--${meta.tone}`}>
      <span className="glyph" aria-hidden="true">
        {meta.glyph}
      </span>
      {meta.label}
    </span>
  );
}

export function DqBadge({ value }: { value: string }) {
  const meta = dqMeta(value);
  return (
    <span className={`chip chip--${meta.tone}`} title={`Data quality: ${meta.label}`}>
      <span className="glyph" aria-hidden="true">
        {meta.glyph}
      </span>
      {meta.label}
    </span>
  );
}

export function FreshnessBadge({ value }: { value: Freshness | string }) {
  const meta = FRESHNESS_META[value as Freshness] ?? { label: value, glyph: "•", tone: "muted" };
  return (
    <span className={`chip chip--${meta.tone}`} title={`Scan freshness: ${meta.label}`}>
      <span className="glyph" aria-hidden="true">
        {meta.glyph}
      </span>
      {meta.label}
    </span>
  );
}

export function SlaChip({
  state,
  dueAt,
  overdueDays,
}: {
  state: SlaState;
  dueAt: string | null;
  overdueDays: number | null;
}) {
  const meta = SLA_META[state] ?? SLA_META.none;
  let text: string = meta.label;
  if (state === "overdue") text = overdueDays ? `Overdue ${overdueDays} d` : "Overdue";
  else if ((state === "on_track" || state === "due_soon") && dueAt) text = `Due ${fmtDate(dueAt)}`;
  const glyph = state === "overdue" || state === "missed" ? "!" : state === "due_soon" ? "◷" : state === "met" ? "✓" : "";
  return (
    <span className={`chip chip--${meta.tone}`} title={`SLA: ${meta.label}${dueAt ? ` · fix due ${fmtDate(dueAt)} HKT` : ""}`}>
      {glyph && (
        <span className="glyph" aria-hidden="true">
          {glyph}
        </span>
      )}
      <span className="num">{text}</span>
    </span>
  );
}

export function TypeTag({ value }: { value: FindingType | string }) {
  const meta = typeMeta(value);
  return (
    <span className="tag" title={meta.label}>
      {meta.short}
    </span>
  );
}

export function ConclusionText({ value }: { value: string | null }) {
  if (!value) return <span className="muted">In progress</span>;
  const tone = value === "success" ? "good" : value === "failure" ? "bad" : "muted";
  const glyph = value === "success" ? "✓" : value === "failure" ? "✕" : "–";
  return (
    <span className={`chip chip--${tone}`}>
      <span className="glyph" aria-hidden="true">
        {glyph}
      </span>
      {value === "failure" ? "Failure" : value.charAt(0).toUpperCase() + value.slice(1)}
    </span>
  );
}

/** Overview header badge: last successful sync and its health; links to the System page. */
export function SyncBadge({ health, lastSyncAt }: { health: SyncHealth; lastSyncAt: string | null }) {
  const meta = SYNC_HEALTH_META[health];
  return (
    <Link to="/system" className={`chip chip--${meta.tone} sync-badge`} title="Data sync status — open System">
      <span className="glyph" aria-hidden="true">
        {meta.glyph}
      </span>
      {lastSyncAt ? `Last sync ${fmtDateTime(lastSyncAt)} HKT` : "Last sync —"} · {meta.label}
    </Link>
  );
}
