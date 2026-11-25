// 应用风险趋势 (Spec 0011 §Overview): one coloured line per onboarded Application, a right-hand label rail joined
// by leader lines, hover / focus highlight, click-to-pin, a crosshair listing every Application, and an
// equivalent data table. Colours follow onboarding order (series_slot) and never move when filtering.
import { useEffect, useLayoutEffect, useRef, useState } from "react";

import type { RiskSeries } from "../../api/types";
import { useI18n } from "../../i18n";
import { fmtMonth, fmtNum, fmtShort } from "../../lib/format";
import { slotClass, type SeriesRow } from "./series";

export function LineSwatch({ slot }: { slot: number | null }) {
  if (slot === null) return null;
  const s = slotClass(slot);
  return (
    <svg className={`lsw ${s.color}`} viewBox="0 0 16 6" aria-hidden="true">
      <line x1="1" x2="15" y1="3" y2="3" className={s.dash ? "dash" : undefined} />
    </svg>
  );
}

function niceMax(max: number): number {
  for (const v of [5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 150, 200]) if (v >= max) return v;
  return Math.ceil(max / 50) * 50;
}

interface ChartProps {
  data: RiskSeries;
  rows: SeriesRow[];
  monthly: boolean;
  highlight: string | null;
  pins: Set<string>;
  onHighlight: (id: string | null) => void;
  onPin: (id: string) => void;
  onPoint: (appId: string) => void;
}

export function RiskLineChart({ data, rows, monthly, highlight, pins, onHighlight, onPin, onPoint }: ChartProps) {
  const { t, lang } = useI18n();
  const box = useRef<HTMLDivElement>(null);
  const tip = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 640, h: 340 });
  const [hover, setHover] = useState<number | null>(null);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => {
      if (!entry) return;
      const w = Math.round(entry.contentRect.width);
      const h = Math.round(entry.contentRect.height);
      if (w >= 240 && h >= 200) setSize({ w, h });
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const W = size.w;
  const H = size.h;
  const n = data.periods.length;
  const narrow = W < 520;
  const R = narrow ? 126 : 176;
  const Lm = 34;
  const T = 14;
  const B = 28;
  const iw = W - Lm - R;
  const ih = H - T - B;
  const max = niceMax(Math.max(1, ...rows.flatMap((r) => r.values.filter((v): v is number => v !== null))));
  const x = (i: number) => Lm + (n === 1 ? iw / 2 : (iw * i) / (n - 1));
  const y = (v: number) => T + ih - (ih * v) / max;
  const labels = data.periods.map((p) => (monthly ? fmtMonth(p.start, lang) : fmtShort(p.end, lang)));
  const every = Math.ceil(n / Math.max(2, Math.floor(iw / 54)));

  const tags = (() => {
    const th = 20;
    const list = rows.map((r) => {
      let last = r.values.length - 1;
      while (last >= 0 && r.values[last] === null) last -= 1;
      const v = last >= 0 ? (r.values[last] ?? null) : null;
      return { r, last, ey: v !== null ? y(v) : T + ih, ex: last >= 0 ? x(last) : W - R, ty: 0, v };
    });
    list.sort((a, b) => a.ey - b.ey || b.r.latest - a.r.latest);
    const step = Math.min(th + 4, (H - 8) / Math.max(1, list.length));
    const top = 4;
    const bottom = H - 4 - th;
    list.forEach((g, i) => {
      const prev = list[i - 1];
      g.ty = Math.max(g.ey - th / 2, prev ? prev.ty + step : top);
    });
    for (let j = list.length - 1; j >= 0; j -= 1) {
      const g = list[j];
      const nextTag = list[j + 1];
      if (!g) continue;
      const lim = nextTag ? nextTag.ty - step : bottom;
      if (g.ty > lim) g.ty = lim;
    }
    return list;
  })();

  // Measure the tip, then sit right of the crosshair; flip left where the plot area runs out and stay inside the chart.
  useLayoutEffect(() => {
    const el = tip.current;
    if (!el || hover === null) return;
    const tipW = el.offsetWidth;
    const tipH = el.offsetHeight;
    const cx = x(hover);
    const left = cx + 12 + tipW <= W - R ? cx + 12 : cx - 12 - tipW;
    el.style.left = `${Math.max(4, Math.min(left, W - tipW - 4))}px`;
    el.style.top = `${Math.max(0, Math.min(T + 6, H - tipH))}px`;
  });

  const focusId = highlight;
  const pinned = pins.size > 0;
  const cls = (id: string) => `${focusId === id ? " is-hl" : ""}${pins.has(id) ? " is-pinned" : ""}`;
  const rx = W - R + 18;
  const tw = R - 22;
  const sorted = hover === null ? [] : [...rows].sort((a, b) => (b.values[hover] ?? -1) - (a.values[hover] ?? -1));
  // Rows the chart height can hold (header + padding ≈ 44px, 18px per row); the rest fold into one line.
  const cap = Math.max(3, Math.floor((H - 44) / 18));
  const tipRows = sorted.length > cap ? sorted.slice(0, cap - 1) : sorted;
  const tipRest = sorted.length - tipRows.length;

  return (
    <div className={`chart chart--fill${focusId ? " has-hl" : ""}${pinned ? " has-pins" : ""}`} ref={box}>
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" aria-label={t("rm.title")} onMouseLeave={() => setHover(null)}>
        {[0, 1, 2, 3, 4].map((k) => {
          const gv = (max * k) / 4;
          const gy = y(gv);
          return (
            <g key={k}>
              <line className="gridline" x1={Lm} x2={W - R} y1={gy} y2={gy} />
              <text className="axis-text" x={Lm - 8} y={gy + 4} textAnchor="end">
                {Math.round(gv)}
              </text>
            </g>
          );
        })}
        {labels.map((label, i) =>
          i % every && i !== n - 1 ? null : (
            <text key={i} className="axis-text" x={x(i)} y={H - 8} textAnchor="middle">
              {label}
            </text>
          ),
        )}
        {rows.map((r) => {
          const s = slotClass(r.slot);
          let d = "";
          let pen = false;
          const dots: JSX.Element[] = [];
          const lastI = r.values.length - 1;
          r.values.forEach((v, i) => {
            if (v === null) {
              pen = false;
              return;
            }
            const start = !pen && i > 0;
            d += `${pen ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`;
            pen = true;
            dots.push(
              <circle
                key={i}
                className={`series-dot${s.dash || start ? " is-hollow" : ""}`}
                cx={x(i).toFixed(1)}
                cy={y(v).toFixed(1)}
                r={i === lastI ? 4 : 2.5}
                onClick={() => onPoint(r.id)}
              />,
            );
          });
          return (
            <g key={r.id} className={`series ${s.color}${cls(r.id)}`} onMouseEnter={() => onHighlight(r.id)} onMouseLeave={() => onHighlight(null)}>
              <path className={`series-line${s.dash ? " dash" : ""}`} d={d} />
              {dots}
            </g>
          );
        })}
        {tags.map((g) =>
          g.last >= 0 ? (
            <path
              key={`l-${g.r.id}`}
              className={`leader${cls(g.r.id)}`}
              d={`M${(g.ex + 5).toFixed(1)} ${g.ey.toFixed(1)} C${(g.ex + 12).toFixed(1)} ${g.ey.toFixed(1)} ${rx - 9} ${(g.ty + 10).toFixed(1)} ${rx - 1} ${(g.ty + 10).toFixed(1)}`}
            />
          ) : null,
        )}
        {hover !== null ? <line className="crosshair" x1={x(hover)} x2={x(hover)} y1={T} y2={T + ih} /> : null}
        {data.periods.map((_, i) => {
          const x0 = i === 0 ? Lm : (x(i - 1) + x(i)) / 2;
          const x1 = i === n - 1 ? W - R : (x(i) + x(i + 1)) / 2;
          return <rect key={i} x={x0} y={T} width={Math.max(0, x1 - x0)} height={ih} fill="transparent" onMouseEnter={() => setHover(i)} />;
        })}
        {tags.map((g) => {
          const s = slotClass(g.r.slot);
          const maxc = narrow ? 9 : 15;
          const name = g.r.name.length > maxc ? `${g.r.name.slice(0, maxc - 1)}…` : g.r.name;
          return (
            <g
              key={`t-${g.r.id}`}
              className={`rtag ${s.color}${cls(g.r.id)}`}
              role="button"
              tabIndex={0}
              aria-pressed={pins.has(g.r.id)}
              aria-label={`${g.r.name} · ${fmtNum(g.v)}`}
              transform={`translate(${rx} ${g.ty.toFixed(1)})`}
              onMouseEnter={() => onHighlight(g.r.id)}
              onMouseLeave={() => onHighlight(null)}
              onFocus={() => onHighlight(g.r.id)}
              onBlur={() => onHighlight(null)}
              onClick={() => onPin(g.r.id)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onPin(g.r.id);
                }
              }}
            >
              <title>{g.r.name}</title>
              <rect className="rtag__bg" x=".5" y=".5" width={tw - 1} height="19" rx="5" />
              <line className={`rtag__sw${s.dash ? " dash" : ""}`} x1="7" x2="19" y1="10" y2="10" />
              <text className="rtag__name" x="25" y="14">
                {name}
              </text>
              <text className="rtag__val" x={tw - 7} y="14" textAnchor="end">
                {fmtNum(g.v)}
              </text>
            </g>
          );
        })}
      </svg>
      {hover !== null ? (
        <div className="tip is-on tip--chart" ref={tip} role="tooltip">
          <b>
            {labels[hover]} · {t(`rm.m.${data.metric === "to_do" ? "todo" : data.metric === "new" ? "new" : "overdue"}`)}
          </b>
          {tipRows.map((r) => (
            <div className="tip__row" key={r.id}>
              <span className="tip__name">
                <LineSwatch slot={r.slot} />
                <span>{r.name}</span>
              </span>
              <span>{r.values[hover] === null ? t("rm.na") : fmtNum(r.values[hover])}</span>
            </div>
          ))}
          {tipRest ? <div className="tip__more">{t("rm.tipMore", { n: tipRest })}</div> : null}
        </div>
      ) : null}
    </div>
  );
}

export function RiskTable({ data, rows, monthly }: { data: RiskSeries; rows: SeriesRow[]; monthly: boolean }) {
  const { t, lang } = useI18n();
  return (
    <details className="data-table-toggle">
      <summary>{t("rm.table")}</summary>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>{t("rm.app")}</th>
              {data.periods.map((p) => (
                <th className="r" key={p.start}>
                  {monthly ? fmtMonth(p.start, lang) : fmtShort(p.end, lang)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>
                  <LineSwatch slot={r.slot} />
                  {r.name}
                </td>
                {r.values.map((v, i) => (
                  <td className="r num" key={i}>
                    {fmtNum(v)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
