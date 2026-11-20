// Findings → 扫描运行: one table, Application × CI / UAT / CD latest Run with status, results (or ⊘), the four
// processing stages and anomaly tags. Not onboarded Applications are listed without numbers.
import { Link } from "react-router-dom";

import { useRunGroups } from "../../api/hooks";
import type { PipelineCell, RunSummary, StageState } from "../../api/types";
import { PIPELINES } from "../../api/types";
import { Icon } from "../../components/Icon";
import { useI18n } from "../../i18n";
import { fmtDateTime } from "../../lib/format";

export function Stages({ stages }: { stages: StageState[] }) {
  const { t } = useI18n();
  return (
    <span className="stages" aria-label={stages.map((s, i) => `${t(`stage.${i as 0 | 1 | 2 | 3}`)} ${t(`stage.${s}`)}`).join(", ")}>
      {stages.map((s, i) => (
        <i key={i} className={s} />
      ))}
    </span>
  );
}

export function RunStatusTag({ run }: { run: Pick<RunSummary, "status" | "counted" | "dq_status"> }) {
  const { t } = useI18n();
  if (run.status === "failed") return <span className="tag tag--bad">{t("run.failure")}</span>;
  if (!run.counted) return <span className="tag tag--warn">{t("sr.notCounted")}</span>;
  if (run.status === "stale") return <span className="tag">{t("run.stale")}</span>;
  return <span className="tag tag--good">{t("run.success")}</span>;
}

function isRun(cell: PipelineCell): cell is RunSummary {
  return cell !== null && "id" in cell;
}

function PipeCell({ cell }: { cell: PipelineCell }) {
  const { t, lang } = useI18n();
  if (!isRun(cell)) return <span className="faint">{t("sr.none")}</span>;
  const res = cell.counted ? t("sr.results", { n: cell.results ?? 0 }) : t("sr.notCounted");
  return (
    <Link className="pipe" to={`/findings/runs/${cell.id}`}>
      <span className="pipe__top">
        <RunStatusTag run={cell} />
        <Stages stages={cell.stages} />
      </span>
      <span className="pipe__meta">
        {fmtDateTime(cell.completed_at, lang)} · {res}
      </span>
    </Link>
  );
}

export function RunsCard() {
  const { t } = useI18n();
  const groups = useRunGroups(true);
  return (
    <section className="card runs-grid" aria-labelledby="srTitle">
      <div className="card__head">
        <h2 id="srTitle">{t("sr.title")}</h2>
      </div>
      <div className="card__body card__body--flush">
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>{t("th.app")}</th>
                <th>{t("sr.ci")}</th>
                <th>{t("sr.uat")}</th>
                <th>{t("sr.cd")}</th>
                <th>{t("sr.anomaly")}</th>
              </tr>
            </thead>
            <tbody>
              {(groups.data?.rows ?? []).map((row) => (
                <tr key={row.application.id} id={`runs-${row.application.id}`}>
                  <td>
                    <div className="app-cell">
                      <strong>{row.application.name}</strong>
                      <span>{row.pipelines ? (row.application.repository ?? "") : row.application.owners.map((o) => o.name).join(", ")}</span>
                    </div>
                  </td>
                  {row.pipelines ? (
                    <>
                      {PIPELINES.map((p) => (
                        <td key={p}>
                          <PipeCell cell={row.pipelines?.[p] ?? null} />
                        </td>
                      ))}
                      <td>
                        {row.anomalies.length ? (
                          row.anomalies.map((x) => (
                            <span key={`${x.pipeline}-${x.kind}`} className={`tag${x.kind === "stale" ? "" : x.kind === "incomplete" ? " tag--warn" : " tag--bad"}`}>
                              {x.pipeline.toUpperCase()} · {t(`an.k.${x.kind}`)}
                            </span>
                          ))
                        ) : (
                          <span className="faint">—</span>
                        )}
                      </td>
                    </>
                  ) : (
                    <td colSpan={4}>
                      <span className="tag">
                        <Icon name="plug" />
                        {t("sr.pending")}
                      </span>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
