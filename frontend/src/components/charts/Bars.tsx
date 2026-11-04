import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { fmtInt } from "../../lib/format";

export interface BarItem {
  key: string;
  label: ReactNode;
  plainLabel: string;
  value: number;
  color?: string; // defaults to series slot 1 (single series -> single colour)
  to?: string;
}

/** Horizontal bars: <=14px thick, 4px rounded data end (square at the baseline), value at the tip. */
export function BarList({ items, ariaLabel, max }: { items: BarItem[]; ariaLabel: string; max?: number }) {
  const top = Math.max(1, max ?? Math.max(0, ...items.map((i) => i.value)));
  if (items.length === 0) return <div className="empty">No data</div>;
  return (
    <ul className="barlist" aria-label={ariaLabel}>
      {items.map((item) => {
        const pct = (item.value / top) * 100;
        const body = (
          <>
            <span className="barlist__label">{item.label}</span>
            <span className="barlist__track" aria-hidden="true">
              <span
                className="barlist__bar"
                style={{ width: `${item.value > 0 ? Math.max(pct, 1.5) : 0}%`, background: item.color ?? "var(--series-1)" }}
              />
              <span className="barlist__value num">{fmtInt(item.value)}</span>
            </span>
            <span className="visually-hidden">
              {item.plainLabel}: {item.value}
            </span>
          </>
        );
        return (
          <li key={item.key}>
            {item.to ? (
              <Link to={item.to} className="barlist__row barlist__row--link" title={`${item.plainLabel}: ${item.value} — open list`}>
                {body}
              </Link>
            ) : (
              <div className="barlist__row">{body}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

export interface Segment {
  key: string;
  label: string;
  glyph: string;
  value: number;
  color: string;
  to?: string;
}

/** Part-to-whole meter with 2px surface gaps between segments; the legend carries glyph + label + count. */
export function SegmentedMeter({ segments, ariaLabel }: { segments: Segment[]; ariaLabel: string }) {
  const total = segments.reduce((sum, s) => sum + s.value, 0);
  return (
    <div className="meter" role="group" aria-label={ariaLabel}>
      <div className="meter__bar" aria-hidden="true">
        {total === 0 ? (
          <span className="meter__seg" style={{ flex: 1, background: "var(--grid)" }} />
        ) : (
          segments
            .filter((s) => s.value > 0)
            .map((s) => <span key={s.key} className="meter__seg" style={{ flex: s.value, background: s.color }} title={`${s.label}: ${s.value}`} />)
        )}
      </div>
      <ul className="meter__legend">
        {segments.map((s) => {
          const content = (
            <>
              <span className="meter__swatch" style={{ background: s.color }} aria-hidden="true" />
              <span className="meter__glyph" aria-hidden="true">
                {s.glyph}
              </span>
              <span>{s.label}</span>
              <strong className="num">{fmtInt(s.value)}</strong>
            </>
          );
          return <li key={s.key}>{s.to ? <Link to={s.to} className="meter__item meter__item--link">{content}</Link> : <span className="meter__item">{content}</span>}</li>;
        })}
      </ul>
    </div>
  );
}

/** Stat tile: label (sentence case) - value (proportional figures) - optional context line. */
export function StatTile({
  label,
  value,
  context,
  to,
  tone,
  glyph,
}: {
  label: string;
  value: string;
  context?: ReactNode;
  to?: string;
  tone?: "critical" | "high" | "bad" | "warn" | "good";
  glyph?: string;
}) {
  const inner = (
    <>
      <span className="stat__label">
        {glyph && (
          <span className={`stat__glyph stat__glyph--${tone ?? "none"}`} aria-hidden="true">
            {glyph}
          </span>
        )}
        {label}
      </span>
      <span className="stat__value">{value}</span>
      {context && <span className="stat__context">{context}</span>}
    </>
  );
  return to ? (
    <Link to={to} className={`stat stat--link${tone ? ` stat--${tone}` : ""}`}>
      {inner}
    </Link>
  ) : (
    <div className={`stat${tone ? ` stat--${tone}` : ""}`}>{inner}</div>
  );
}
