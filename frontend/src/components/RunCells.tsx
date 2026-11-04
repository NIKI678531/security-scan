import type { DQMessage, ScanRunOut } from "../api/types";
import { fmtInt } from "../lib/format";
import { dqMeta, isDqProblem } from "../lib/vocab";

/** Imported/raw cell: a run that failed data quality is never shown as "0" - it is "not counted". */
export function ImportedCell({ run }: { run: Pick<ScanRunOut, "dq_status" | "imported_observation_count" | "raw_record_count"> }) {
  if (isDqProblem(run.dq_status)) {
    return (
      <span className="dq-blocked" title="Data quality failed — results are quarantined and not counted">
        <span aria-hidden="true">⊘</span> Not counted
      </span>
    );
  }
  if (run.dq_status === "pending" || run.imported_observation_count === null) return <span className="muted">—</span>;
  const mismatch = run.raw_record_count !== null && run.raw_record_count !== run.imported_observation_count;
  return (
    <span className={mismatch ? "mismatch" : undefined} title="Imported observations / raw scanner records">
      {fmtInt(run.imported_observation_count)}
      <span className="muted"> / {fmtInt(run.raw_record_count)}</span>
    </span>
  );
}

/** The blocking banner shown instead of any counts when a run failed data quality (plan 6.2 / 6.3). */
export function DqHero({ status, messages }: { status: string; messages: DQMessage[] }) {
  if (!isDqProblem(status)) return null;
  const errors = messages.filter((m) => m.level === "error");
  const shown = errors.length ? errors : messages;
  return (
    <div className="dq-hero" role="alert">
      <span className="dq-hero__icon" aria-hidden="true">
        ⊘
      </span>
      <div className="stack-sm">
        <div className="dq-hero__title">Data quality failed — results not counted</div>
        <div>
          {dqMeta(status).label}. This run is quarantined: none of its records update findings, KPIs or reports, and it
          must not be read as “zero findings”. Fix the input or parser, then replay.
        </div>
        {shown.length > 0 && (
          <ul style={{ margin: "2px 0 0", paddingLeft: 18 }}>
            {shown.slice(0, 8).map((m, i) => (
              <li key={`${m.code}-${i}`}>
                <code>{m.code}</code> — {m.message}
                {m.file ? <span className="mono"> ({m.file})</span> : null}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
