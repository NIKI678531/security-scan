import { Link } from "react-router-dom";

import type { MatrixCell } from "../../api/types";
import { isPriority, PRIORITIES, PRIORITY_META, statusMeta, STATUSES } from "../../lib/vocab";

const STEPS = ["var(--seq-100)", "var(--seq-200)", "var(--seq-300)", "var(--seq-400)", "var(--seq-500)", "var(--seq-600)"];

/** Priority x status heat table - sequential single-hue ramp, numbers always printed (table-native). */
export function HeatMatrix({ cells, linkFor }: { cells: MatrixCell[]; linkFor?: (priority: string, status: string) => string }) {
  const statuses = STATUSES.filter((s) => cells.some((c) => c.status === s && c.count > 0));
  const max = Math.max(1, ...cells.map((c) => c.count));
  const lookup = new Map(cells.map((c) => [`${c.priority}|${c.status}`, c.count]));
  if (statuses.length === 0) return <div className="empty">No findings</div>;
  return (
    <div className="table-wrap table-wrap--auto">
      <table className="dt dt--compact heat">
        <caption className="visually-hidden">Findings by priority and status</caption>
        <thead>
          <tr>
            <th scope="col">Priority</th>
            {statuses.map((s) => (
              <th key={s} scope="col" className="num">
                {statusMeta(s).label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {PRIORITIES.map((p) => (
            <tr key={p}>
              <th scope="row" className="heat__row">
                <span className={`badge badge--${p}`}>
                  <span className="glyph" aria-hidden="true">
                    {PRIORITY_META[p].glyph}
                  </span>
                  {isPriority(p) ? PRIORITY_META[p].label : p}
                </span>
              </th>
              {statuses.map((s) => {
                const count = lookup.get(`${p}|${s}`) ?? 0;
                const step = count === 0 ? -1 : Math.min(STEPS.length - 1, Math.floor((count / max) * (STEPS.length - 1) + 0.0001));
                const dark = step >= 4; // white text only where it clears 4.5:1
                const style = count ? { background: STEPS[step], color: dark ? "var(--surface)" : "var(--ink)" } : undefined;
                return (
                  <td key={s} className="num heat__cell" style={style}>
                    {count === 0 ? (
                      <span className="faint">·</span>
                    ) : linkFor ? (
                      <Link to={linkFor(p, s)} style={{ color: "inherit" }} aria-label={`${PRIORITY_META[p].label} · ${statusMeta(s).label}: ${count}`}>
                        {count}
                      </Link>
                    ) : (
                      count
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
