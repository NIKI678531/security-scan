import { useState, type ReactNode } from "react";

/** Card chrome for a chart, with the table-view twin toggle (WCAG-clean equivalent of every chart). */
export function ChartCard({
  title,
  hint,
  table,
  children,
  actions,
}: {
  title: string;
  hint?: ReactNode;
  table?: ReactNode;
  children: ReactNode;
  actions?: ReactNode;
}) {
  const [showTable, setShowTable] = useState(false);
  return (
    <section className="card chart-card" aria-label={title}>
      <div className="card__header">
        <h2 className="card__title">{title}</h2>
        {hint && <span className="card__hint">{hint}</span>}
        <span className="spacer" />
        {actions}
        {table && (
          <button
            type="button"
            className="btn btn--sm btn--ghost"
            aria-pressed={showTable}
            onClick={() => setShowTable((v) => !v)}
          >
            {showTable ? "Chart" : "Table"}
          </button>
        )}
      </div>
      <div className="card__body">{showTable && table ? table : children}</div>
    </section>
  );
}
