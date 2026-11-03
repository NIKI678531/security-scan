import { useId, useMemo, useState, type KeyboardEvent, type PointerEvent } from "react";

import { fmtInt, fmtMonthDay } from "../../lib/format";
import { compactTick, niceTicks, spreadLabels, useWidth } from "./chartUtils";

export interface Series {
  key: string;
  label: string;
  color: string; // CSS colour (series slot), fixed per entity - never by rank
  values: number[];
  onSelect?: () => void;
}

interface TrendChartProps {
  periods: string[]; // ISO dates (period starts)
  series: Series[];
  height?: number;
  ariaLabel: string;
  periodLabel?: string;
}

const M = { top: 12, right: 64, bottom: 26, left: 36 };

/** Multi-line trend: 2px lines, ringed end markers, crosshair + one tooltip for every series. */
export function TrendChart({ periods, series, height = 220, ariaLabel, periodLabel = "Week of" }: TrendChartProps) {
  const { ref, width } = useWidth<HTMLDivElement>();
  const [active, setActive] = useState<number | null>(null);
  const descId = useId();

  const plotW = Math.max(60, width - M.left - M.right);
  const plotH = height - M.top - M.bottom;
  const n = periods.length;
  const max = Math.max(1, ...series.flatMap((s) => s.values));
  const ticks = niceTicks(max);
  const top = ticks[ticks.length - 1] ?? 1;

  const x = (i: number) => M.left + (n <= 1 ? plotW / 2 : (i / (n - 1)) * plotW);
  const y = (v: number) => M.top + plotH - (v / top) * plotH;

  const xLabelEvery = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(plotW / 70))));

  const endLabels = useMemo(() => {
    if (n === 0) return [];
    const ys = series.map((s) => y(s.values[n - 1] ?? 0));
    const spread = spreadLabels(ys, 13, M.top + 4, M.top + plotH);
    return series.map((s, i) => ({ key: s.key, y: spread[i] ?? 0, dotY: ys[i] ?? 0, value: s.values[n - 1] ?? 0, label: s.label }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [series, n, plotH, top]);

  const onPointer = (event: PointerEvent<SVGRectElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const px = event.clientX - rect.left;
    const index = n <= 1 ? 0 : Math.round((px / rect.width) * (n - 1));
    setActive(Math.min(n - 1, Math.max(0, index)));
  };

  const onKey = (event: KeyboardEvent<SVGSVGElement>) => {
    if (n === 0) return;
    if (event.key === "ArrowRight") setActive((i) => Math.min(n - 1, (i ?? -1) + 1));
    else if (event.key === "ArrowLeft") setActive((i) => Math.max(0, (i ?? n) - 1));
    else if (event.key === "Escape") setActive(null);
    else return;
    event.preventDefault();
  };

  if (n === 0) return <div className="empty">No activity in this period</div>;

  const tooltipLeft = active === null ? 0 : x(active);
  const flip = active !== null && tooltipLeft > width - 190;

  return (
    <div className="trend">
      <ul className="legend" aria-label="Series">
        {series.map((s) => (
          <li key={s.key}>
            {s.onSelect ? (
              <button type="button" className="legend__item legend__item--btn" onClick={s.onSelect}>
                <span className="legend__line" style={{ background: s.color }} aria-hidden="true" />
                {s.label}
              </button>
            ) : (
              <span className="legend__item">
                <span className="legend__line" style={{ background: s.color }} aria-hidden="true" />
                {s.label}
              </span>
            )}
          </li>
        ))}
      </ul>
      <div ref={ref} className="chart-frame" style={{ height }}>
        <svg
          width={width}
          height={height}
          role="img"
          aria-label={ariaLabel}
          aria-describedby={descId}
          tabIndex={0}
          onKeyDown={onKey}
          onBlur={() => setActive(null)}
          className="chart-svg"
        >
          <desc id={descId}>Use left and right arrow keys to read values per period. A table view is available.</desc>
          {ticks.map((t) => (
            <g key={t}>
              <line x1={M.left} x2={M.left + plotW} y1={y(t)} y2={y(t)} className={t === 0 ? "axis-line" : "grid-line"} />
              <text x={M.left - 8} y={y(t)} dy="0.32em" textAnchor="end" className="tick">
                {compactTick(t)}
              </text>
            </g>
          ))}
          {periods.map((p, i) =>
            i % xLabelEvery === 0 || i === n - 1 ? (
              <text key={p} x={x(i)} y={height - 8} textAnchor="middle" className="tick">
                {fmtMonthDay(p)}
              </text>
            ) : null,
          )}
          {series.map((s) => {
            const d = s.values.map((v, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
            return <path key={s.key} d={d} fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />;
          })}
          {active !== null && (
            <line x1={x(active)} x2={x(active)} y1={M.top} y2={M.top + plotH} className="crosshair" />
          )}
          {series.map((s) => {
            const i = active ?? n - 1;
            return (
              <circle
                key={s.key}
                cx={x(i)}
                cy={y(s.values[i] ?? 0)}
                r={4}
                fill={s.color}
                stroke="var(--surface)"
                strokeWidth={2}
              />
            );
          })}
          {/* Selective direct labels: series end values, de-overlapped with leader lines. */}
          {endLabels.map((l) => (
            <g key={l.key} className="end-label">
              {Math.abs(l.y - l.dotY) > 2 && (
                <line x1={x(n - 1) + 5} y1={l.dotY} x2={x(n - 1) + 12} y2={l.y} className="leader" />
              )}
              <text x={x(n - 1) + 14} y={l.y} dy="0.32em" className="end-text">
                <tspan className="end-value">{fmtInt(l.value)}</tspan> {l.label}
              </text>
            </g>
          ))}
          <rect
            x={M.left}
            y={M.top}
            width={plotW}
            height={plotH}
            fill="transparent"
            onPointerMove={onPointer}
            onPointerLeave={() => setActive(null)}
          />
        </svg>
        {active !== null && (
          <div
            className="chart-tooltip"
            role="status"
            style={{ left: flip ? tooltipLeft - 12 : tooltipLeft + 12, top: M.top, transform: flip ? "translateX(-100%)" : undefined }}
          >
            <div className="chart-tooltip__head">
              {periodLabel} {fmtMonthDay(periods[active] ?? "")}
            </div>
            {series.map((s) => (
              <div key={s.key} className="chart-tooltip__row">
                <span className="legend__line" style={{ background: s.color }} aria-hidden="true" />
                <strong className="num">{fmtInt(s.values[active] ?? 0)}</strong>
                <span>{s.label}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function TrendTable({ periods, series, periodLabel = "Week of" }: { periods: string[]; series: Series[]; periodLabel?: string }) {
  return (
    <div className="table-wrap table-wrap--auto">
      <table className="dt dt--compact">
        <thead>
          <tr>
            <th>{periodLabel}</th>
            {series.map((s) => (
              <th key={s.key} className="num">
                {s.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {periods.map((p, i) => (
            <tr key={p}>
              <td className="tabular">{p}</td>
              {series.map((s) => (
                <td key={s.key} className="num">
                  {fmtInt(s.values[i] ?? 0)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
