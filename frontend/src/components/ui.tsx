// Small presentational building blocks shared by every page (prototype classes: sev, tag, cve, spill, ring…).
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import type { AnySeverity, FindingState, Owner, SlaState } from "../api/types";
import { useI18n } from "../i18n";
import { fmtDateTime, initials, nvdUrl, personSlot } from "../lib/format";
import { useSevLabel, shortRule } from "../lib/labels";
import { Icon, type IconName } from "./Icon";

const GLYPH: Record<AnySeverity, JSX.Element> = {
  critical: <path d="M7 1h6l6 6v6l-6 6H7l-6-6V7Z" />,
  high: <path d="M10 1.5 19 18H1Z" />,
  medium: <circle cx="10" cy="10" r="8.5" />,
  low: <rect x="2" y="2" width="16" height="16" rx="2" />,
  info: <circle cx="10" cy="10" r="6" />,
};

/** Severity shapes (design system): Critical octagon, High triangle, Medium circle, Low square. */
export function Glyph({ sev }: { sev: AnySeverity }) {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" className={`glyph--${sev}`} aria-hidden="true">
      {GLYPH[sev]}
    </svg>
  );
}

export function SevBadge({ sev }: { sev: AnySeverity }) {
  const label = useSevLabel();
  return (
    <span className={`sev sev--${sev}`}>
      <Glyph sev={sev} />
      {label(sev)}
    </span>
  );
}

export function StateTag({ state }: { state: FindingState }) {
  const { t } = useI18n();
  return state === "to_do" ? <span className="tag tag--todo">{t("state.todo")}</span> : <span className="tag tag--done">{t("state.done")}</span>;
}

export function SlaTag({ sla, overdueDays, daysLeft }: { sla: SlaState; overdueDays: number; daysLeft: number | null }) {
  const { t } = useI18n();
  if (sla === "overdue")
    return (
      <span className="tag tag--overdue">
        <Icon name="clock" />
        {t("lbl.overdueDays", { n: overdueDays })}
      </span>
    );
  if (sla === "due_soon")
    return (
      <span className="tag tag--due">
        <Icon name="clock" />
        {daysLeft !== null && daysLeft <= 0 ? t("lbl.dueToday") : t("lbl.dueIn", { n: daysLeft ?? 0 })}
      </span>
    );
  return null;
}

export function ProcTag({ processing, state }: { processing: boolean; state: FindingState }) {
  const { t } = useI18n();
  return processing && state === "to_do" ? <span className="tag">{t("lbl.processing")}</span> : null;
}

/** CVE links go to NVD in a new window; anything not shaped like a CVE is plain text. */
export function CveLink({ cve }: { cve: string }) {
  const { t } = useI18n();
  const url = nvdUrl(cve);
  if (!url) return <span className="mono">{cve}</span>;
  return (
    <a className="cve" href={url} target="_blank" rel="noopener noreferrer" title={t("fd.nvd", { cve })}>
      {cve}
      <Icon name="external" />
    </a>
  );
}

export function RuleCell({ cve, rule }: { cve: string | null; rule: string | null }) {
  return cve ? <CveLink cve={cve} /> : <span className="mono">{shortRule(rule)}</span>;
}

export function Delta({ value, worseWhenUp, unit = "" }: { value: number | null; worseWhenUp: boolean | null; unit?: string }) {
  if (value === null || Number.isNaN(value)) return null;
  if (value === 0) return <span className="delta delta--flat">±0{unit}</span>;
  const up = value > 0;
  const tone = worseWhenUp === null ? "flat" : (worseWhenUp ? up : !up) ? "worse" : "better";
  return (
    <span className={`delta delta--${tone}`}>
      <Icon name={up ? "up" : "dn"} />
      {up ? "+" : "−"}
      {Math.abs(Math.round(value * 10) / 10)}
      {unit}
    </span>
  );
}

export function EmptyState({ title, icon = "search", children }: { title: string; icon?: IconName; children?: ReactNode }) {
  return (
    <div className="empty" role="status">
      <Icon name={icon} />
      <strong>{title}</strong>
      {children}
    </div>
  );
}

export function Avatar({ name, className = "ochip__av" }: { name: string; className?: string }) {
  return (
    <span className={`${className} av-${personSlot(name)}`} aria-hidden="true">
      {initials(name)}
    </span>
  );
}

export function OwnerChips({ owners, onEdit, editLabel }: { owners: Owner[]; onEdit?: () => void; editLabel?: string }) {
  return (
    <span className="ochips">
      {owners.map((o) => (
        <span className="ochip" key={o.oid}>
          <Avatar name={o.name} />
          {o.name}
        </span>
      ))}
      {onEdit ? (
        <button className="icon-btn icon-btn--sm" type="button" onClick={onEdit} aria-label={editLabel} title={editLabel}>
          <Icon name="pencil" />
        </button>
      ) : null}
    </span>
  );
}

export function Spill({ sev, n }: { sev: AnySeverity; n: number | null }) {
  const label = useSevLabel();
  const na = n === null;
  return (
    <span className={`spill spill--${sev}${na ? " is-na" : n === 0 ? " is-zero" : ""}`}>
      <Glyph sev={sev} />
      <span>{label(sev)}</span>
      <b>{na ? "—" : n}</b>
    </span>
  );
}

export function Ring({ kind, n }: { kind: "todo" | "done"; n: number | null }) {
  const { t } = useI18n();
  const text = n === null ? "—" : String(n);
  const label = t(kind === "todo" ? "grp.todo" : "grp.done");
  return (
    <span className={`ring ring--${kind}${n === null ? " is-na" : ""}`} role="img" aria-label={`${label} ${text}`}>
      <svg viewBox="0 0 56 56" aria-hidden="true">
        <circle className="ring__track" cx="28" cy="28" r="26" />
        <text className="ring__num" x="28" y="34" textAnchor="middle">
          {text}
        </text>
      </svg>
      <span className="ring__label" aria-hidden="true">
        {label}
      </span>
    </span>
  );
}

/** 「数据更新 … HKT」; when the 60 s refresh fails the label turns into a warning and the old numbers stay. */
export function DataUpdated({ at, failedSince }: { at: string | null | undefined; failedSince?: string | null }) {
  const { t, lang } = useI18n();
  if (failedSince) {
    return (
      <span className="snapshot snapshot--failed" role="status">
        <i />
        {t("snapshot.failed", { t: fmtDateTime(failedSince, lang).slice(-5) })}
      </span>
    );
  }
  return (
    <span className="snapshot">
      <i />
      {t("snapshot", { d: fmtDateTime(at ?? null, lang) })}
    </span>
  );
}

export interface Crumb {
  label: string;
  to?: string;
}

export function PageHead({ title, actions, crumbs }: { title: string; actions?: ReactNode; crumbs?: Crumb[] }) {
  return (
    <header className="page-head">
      <div className="page-head__title">
        {crumbs ? (
          <nav className="crumbs" aria-label="breadcrumb">
            {crumbs.map((c, i) => (
              <span className="crumbs__item" key={`${c.label}-${i}`}>
                {i ? <Icon name="chevron" /> : null}
                {c.to ? <Link to={c.to}>{c.label}</Link> : <span>{c.label}</span>}
              </span>
            ))}
          </nav>
        ) : null}
        <h1>{title}</h1>
      </div>
      <div className="page-head__actions">{actions}</div>
    </header>
  );
}

export function Seg<T extends string>({
  label,
  options,
  value,
  onChange,
  size,
}: {
  label: string;
  options: Array<{ value: T; label: string }>;
  value: T;
  onChange: (value: T) => void;
  /** "lg": the page-level view switch in a page head (ADR 0028). */
  size?: "lg";
}) {
  return (
    <div className={`seg${size ? ` seg--${size}` : ""}`} role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} className="seg__btn" type="button" aria-pressed={value === o.value} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="fact">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

/** count-or-status: a value that is not known is shown as —, never as 0 (CLAUDE.md iron rule 3). */
export function CountOrDash({ value }: { value: number | null | undefined }) {
  return <>{value === null || value === undefined ? "—" : value}</>;
}
