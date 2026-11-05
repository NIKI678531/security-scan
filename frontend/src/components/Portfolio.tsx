// Portfolio building blocks shared by Overview, Findings groups and Applications (spec 0002).

import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import type { OwnerOut, Progress30d, RunHealthRun, RunProgress as RunProgressData } from "../api/types";
import { fmtInt, fmtPct } from "../lib/format";
import { RESULT_STATUS_LABEL, RUN_STEPS, STEP_META } from "../lib/vocab";

export type SeverityLevel = "critical" | "high" | "medium";

const SEVERITY_LABEL: Record<SeverityLevel, string> = { critical: "Critical", high: "High", medium: "Medium" };

/** Shape carries the meaning without colour: octagon = Critical, triangle = High, circle = Medium. */
export function SeverityIcon({ level }: { level: SeverityLevel }) {
  return (
    <svg className={`sev-icon sev-icon--${level}`} viewBox="0 0 16 16" aria-hidden="true">
      {level === "critical" && (
        <>
          <path className="sev-icon__shape" d="M5.2 1h5.6L15 5.2v5.6L10.8 15H5.2L1 10.8V5.2Z" />
          <path className="sev-icon__mark" d="M8 4.4v4.4M8 11.2v.1" />
        </>
      )}
      {level === "high" && (
        <>
          <path className="sev-icon__shape" d="M8 1.2 15.2 14H.8Z" />
          <path className="sev-icon__mark" d="M8 5.6v4M8 11.9v.1" />
        </>
      )}
      {level === "medium" && <circle className="sev-icon__shape" cx="8" cy="8" r="6.2" />}
    </svg>
  );
}

/** Icon + number, never a bare icon (spec 0002). Zero is a real count of findings, shown muted. */
export function SeverityCount({ level, value, to }: { level: SeverityLevel; value: number; to?: string }) {
  const label = `${SEVERITY_LABEL[level]}: ${fmtInt(value)}`;
  const body = (
    <>
      <SeverityIcon level={level} />
      <span className="num">{fmtInt(value)}</span>
    </>
  );
  const className = `sev-num${value === 0 ? " sev-num--zero" : ""}`;
  return to ? (
    <Link to={to} className={className} aria-label={label} title={label}>
      {body}
    </Link>
  ) : (
    <span className={className} aria-label={label} title={label}>
      {body}
    </span>
  );
}

/** 30-day progress: completed / total with a bar. A null rate (nothing in scope) reads "—", never 0%. */
export function ProgressMeter({ progress, compact }: { progress: Progress30d; compact?: boolean }) {
  if (progress.rate === null) {
    return (
      <span className="muted" title="No findings were open or opened in the last 30 days">
        —
      </span>
    );
  }
  const pct = Math.max(0, Math.min(1, progress.rate)) * 100;
  return (
    <span
      className={`progress-meter${compact ? " progress-meter--compact" : ""}`}
      title={`${fmtInt(progress.completed)} of ${fmtInt(progress.total)} closed in the last 30 days`}
    >
      <span className="progress-meter__track" aria-hidden="true">
        <span className="progress-meter__bar" style={{ "--pct": `${pct}%` }} />
      </span>
      <span className="progress-meter__value num">{fmtPct(progress.rate, 0)}</span>
      <span className="progress-meter__count num">
        {fmtInt(progress.completed)}/{fmtInt(progress.total)}
      </span>
    </span>
  );
}

/** Native SVG progress ring. A null rate stays unknown instead of becoming a misleading 0%. */
export function ProgressDonut({ progress, label }: { progress: Progress30d; label: string }) {
  const rate = progress.rate === null ? null : Math.max(0, Math.min(1, progress.rate));
  const pct = rate === null ? null : Math.round(rate * 100);
  const ariaLabel =
    pct === null
      ? `${label} 30 day progress: no data`
      : `${label} 30 day progress: ${pct}%, ${fmtInt(progress.completed)} of ${fmtInt(progress.total)} completed`;
  return (
    <span className={`progress-donut${rate === null ? " progress-donut--empty" : ""}`} role="img" aria-label={ariaLabel}>
      <svg className="progress-donut__chart" viewBox="0 0 44 44" aria-hidden="true">
        <circle className="progress-donut__track" cx="22" cy="22" r="17" pathLength="100" />
        {rate !== null && (
          <circle
            className="progress-donut__value"
            cx="22"
            cy="22"
            r="17"
            pathLength="100"
            strokeDasharray={`${rate * 100} 100`}
          />
        )}
      </svg>
      <span className="progress-donut__label num">{pct === null ? "—" : `${pct}%`}</span>
      <span className="progress-donut__count num">
        {rate === null ? "No activity" : `${fmtInt(progress.completed)}/${fmtInt(progress.total)} closed`}
      </span>
    </span>
  );
}

const ownerTone = (oid: string) => {
  let value = 0;
  for (const char of oid) value = (value * 31 + char.charCodeAt(0)) % 3;
  return value + 1;
};

/** Jira-like full-name owner tags. Colours identify people and never encode severity. */
export function OwnerTags({ owners, required }: { owners: OwnerOut[]; required?: boolean }) {
  return (
    <span className="owner-tags">
      {owners.map((owner) => (
        <span
          key={owner.oid}
          className={`owner-tag owner-tag--${ownerTone(owner.oid)}`}
          title={owner.email ? `${owner.name} <${owner.email}>` : owner.name}
        >
          <span className="owner-tag__avatar" aria-hidden="true">{owner.name.charAt(0).toUpperCase()}</span>
          <span>{owner.name}</span>
        </span>
      ))}
      {(required || owners.length === 0) && (
        <span className="chip chip--warn owner-list__required" title="Security Admin must assign 1–2 owners">
          <span className="glyph" aria-hidden="true">!</span>
          Owners required
        </span>
      )}
    </span>
  );
}

/** Owner names; an Application without owners (or pending migration) shows a status instead. */
export function OwnerList({ owners, required }: { owners: OwnerOut[]; required?: boolean }) {
  const names = owners.map((o) => o.name).join(", ");
  return (
    <span className="owner-list">
      {owners.length > 0 && (
        <span className="owner-list__names" title={owners.map((o) => (o.email ? `${o.name} <${o.email}>` : o.name)).join("\n")}>
          {names}
        </span>
      )}
      {(required || owners.length === 0) && (
        <span className="chip chip--warn owner-list__required" title="Security Admin must assign 1–2 owners">
          <span className="glyph" aria-hidden="true">
            !
          </span>
          Owners required
        </span>
      )}
    </span>
  );
}

/** Four pipeline stages, each a glyph with a text alternative; never a fabricated percentage. */
export function RunProgress({ progress }: { progress: RunProgressData }) {
  return (
    <ol className="run-steps" aria-label="Run progress">
      {RUN_STEPS.map((step) => {
        const state = progress[step.key];
        const meta = STEP_META[state];
        return (
          <li key={step.key} className={`run-step run-step--${state}`} title={`${step.label}: ${meta.label}`}>
            <span aria-hidden="true">{meta.glyph}</span>
            <span className="visually-hidden">
              {step.label}: {meta.label}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

/** Scanner Severity counts of a Run - or its status. A quarantined Run never reads as zero findings. */
export function RunResultCell({ run }: { run: Pick<RunHealthRun, "result" | "result_status"> }) {
  if (run.result_status === "not_counted") {
    return (
      <span className="dq-blocked" title="Data quality failed — results are quarantined and not counted">
        <span aria-hidden="true">⊘</span> Not counted
      </span>
    );
  }
  if (run.result_status !== "counted" || run.result === null) {
    const label = run.result_status === "counted" ? "—" : RESULT_STATUS_LABEL[run.result_status];
    return <span className="muted">{label}</span>;
  }
  const r = run.result;
  const minor = r.low + r.info;
  return (
    <span className="sev-nums">
      <SeverityCount level="critical" value={r.critical} />
      <SeverityCount level="high" value={r.high} />
      <SeverityCount level="medium" value={r.medium} />
      {minor > 0 && (
        <span className="muted num" title={`Low ${fmtInt(r.low)} · Info ${fmtInt(r.info)}`}>
          +{fmtInt(minor)}
        </span>
      )}
    </span>
  );
}

/** Small disclosure button (chevron rotates with aria-expanded). */
export function ExpandButton({
  expanded,
  onToggle,
  controls,
  label,
  children,
}: {
  expanded: boolean;
  onToggle: () => void;
  controls?: string;
  label: string;
  children?: ReactNode;
}) {
  return (
    <button
      type="button"
      className="expand-btn"
      aria-expanded={expanded}
      aria-controls={controls}
      aria-label={children ? undefined : label}
      title={label}
      onClick={onToggle}
    >
      <svg className="expand-btn__chevron" viewBox="0 0 12 12" aria-hidden="true">
        <path d="M4.5 2.5 8 6l-3.5 3.5" />
      </svg>
      {children}
    </button>
  );
}
