// Findings → 扫描运行 (Spec 0010, Spec 0016): Application × CI / UAT / CD latest Run, the latest manual upload,
// processing stages and anomaly tags; 「新增应用」 in the title row, upload and 「⋯ 删除应用」 per row; below it the
// manual upload list. Not onboarded Applications are listed without numbers.
import { useState } from "react";
import { Link } from "react-router-dom";

import { useManualRuns, useRunGroups } from "../../api/hooks";
import type { PipelineCell, RunSummary, StageState } from "../../api/types";
import { PIPELINES } from "../../api/types";
import { Icon } from "../../components/Icon";
import { EmptyState } from "../../components/ui";
import { useI18n } from "../../i18n";
import { fmtDateTime } from "../../lib/format";
import { NewAppModal, RemoveAppModal, RowMenu } from "./AppDialogs";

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

export function RunStatusTag({ run }: { run: Pick<RunSummary, "status" | "counted" | "dq_status" | "manual"> }) {
  const { t } = useI18n();
  if (run.manual) {
    const s = run.manual.status;
    if (s === "draft") return <span className="tag tag--warn">{t("mr.s.draft")}</span>;
    if (s === "voided") return <span className="tag">{t("mr.s.voided")}</span>;
    return <span className="tag tag--good">{t("mr.s.confirmed")}</span>;
  }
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
  // count-or-status (CLAUDE.md rule 3): an unknown count is —, never 0.
  const res = !cell.counted ? t("sr.notCounted") : cell.results === null ? "—" : t("sr.results", { n: cell.results });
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

function ManualCell({ run }: { run: RunSummary | null }) {
  const { t, lang } = useI18n();
  if (!run?.manual) return <span className="faint">—</span>;
  const res =
    run.manual.status !== "confirmed"
      ? t(run.manual.status === "draft" ? "mr.s.draft" : "mr.s.voided")
      : run.results === null
        ? "—"
        : t("sr.results", { n: run.results });
  return (
    <Link className="pipe" to={`/findings/runs/${run.id}`}>
      <span className="pipe__top">
        <RunStatusTag run={run} />
        <Stages stages={run.stages} />
      </span>
      <span className="pipe__meta">
        {t(`up.t.${run.manual.test_type}`)} · {fmtDateTime(run.manual.confirmed_at ?? run.manual.uploaded_at, lang)} · {res}
      </span>
    </Link>
  );
}

export function RunsCard({ onUpload }: { onUpload: (appId?: string) => void }) {
  const { t } = useI18n();
  const groups = useRunGroups(true);
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);
  const data = groups.data;
  return (
    <>
      <section className="card runs-grid" aria-labelledby="srTitle">
        <div className="card__head">
          <h2 id="srTitle">{t("sr.title")}</h2>
          {data?.permissions.add_application ? (
            <button className="btn btn--sm" type="button" onClick={() => setAdding(true)}>
              <Icon name="plus" />
              {t("al.add")}
            </button>
          ) : null}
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
                  <th>{t("sr.manual")}</th>
                  <th>{t("sr.anomaly")}</th>
                </tr>
              </thead>
              <tbody>
                {(data?.rows ?? []).map((row) => {
                  const a = row.application;
                  const tags = row.anomalies.length ? (
                    row.anomalies.map((x) => (
                      <span key={`${x.pipeline}-${x.kind}`} className={`tag${x.kind === "stale" ? "" : x.kind === "incomplete" ? " tag--warn" : " tag--bad"}`}>
                        {x.pipeline.toUpperCase()} · {t(`an.k.${x.kind}`)}
                      </span>
                    ))
                  ) : (
                    <span className="faint">—</span>
                  );
                  return (
                    <tr key={a.id} id={`runs-${a.id}`}>
                      <td>
                        <div className="toolbar__group">
                          <div className="app-cell">
                            <strong>{a.name}</strong>
                            <span>{a.repository ?? a.owners.map((o) => o.name).join(", ")}</span>
                          </div>
                          {row.permissions.upload ? (
                            <button className="icon-btn icon-btn--sm" type="button" aria-label={`${t("up.open")} · ${a.name}`} data-tip={t("up.open")} onClick={() => onUpload(a.id)}>
                              <Icon name="upload" />
                            </button>
                          ) : null}
                          {row.permissions.remove ? <RowMenu label={a.name} onRemove={() => setRemoving(a.id)} /> : null}
                        </div>
                      </td>
                      {a.onboarding_status !== "onboarded" ? (
                        <>
                          <td colSpan={3}>
                            <span className="tag">
                              <Icon name="plug" />
                              {t("sr.pending")}
                            </span>
                          </td>
                          <td>
                            <ManualCell run={row.manual} />
                          </td>
                          <td>
                            <span className="faint">—</span>
                          </td>
                        </>
                      ) : row.manual_only ? (
                        <>
                          <td colSpan={3}>
                            <span className="tag tag--manual">{t("sr.manualOnly")}</span>
                          </td>
                          <td>
                            <ManualCell run={row.manual} />
                          </td>
                          <td>{tags}</td>
                        </>
                      ) : (
                        <>
                          {PIPELINES.map((p) => (
                            <td key={p}>
                              <PipeCell cell={row.pipelines?.[p] ?? null} />
                            </td>
                          ))}
                          <td>
                            <ManualCell run={row.manual} />
                          </td>
                          <td>{tags}</td>
                        </>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </section>
      <ManualRunsCard />
      {adding ? <NewAppModal onClose={() => setAdding(false)} /> : null}
      {removing ? <RemoveAppModal appId={removing} onClose={() => setRemoving(null)} /> : null}
    </>
  );
}

function ManualRunsCard() {
  const { t, lang } = useI18n();
  const runs = useManualRuns(true);
  const scope = useRunGroups(true);
  const names = Object.fromEntries((scope.data?.rows ?? []).map((r) => [r.application.id, r.application.name]));
  const items = runs.data?.items ?? [];
  return (
    <section className="card" aria-labelledby="mrTitle">
      <div className="card__head">
        <div className="card__title">
          <h2 id="mrTitle">{t("mr.title")}</h2>
          <span className="card__meta">{items.length}</span>
        </div>
      </div>
      {items.length ? (
        <div className="card__body card__body--flush">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>{t("mr.th.id")}</th>
                  <th>{t("th.app")}</th>
                  <th>{t("up.type")}</th>
                  <th>{t("up.vendor")}</th>
                  <th>{t("mr.th.by")}</th>
                  <th>{t("mr.th.at")}</th>
                  <th>{t("mr.status")}</th>
                  <th className="r">{t("mr.th.n")}</th>
                </tr>
              </thead>
              <tbody>
                {items.map((r) =>
                  r.manual ? (
                    <tr key={r.id}>
                      <td>
                        <Link className="mono" to={`/findings/runs/${r.id}`}>
                          {r.label}
                        </Link>
                      </td>
                      <td>{names[r.application_id] ?? r.application_id}</td>
                      <td>{t(`up.t.${r.manual.test_type}`)}</td>
                      <td>{r.manual.tool_vendor ?? "—"}</td>
                      <td>{r.manual.uploaded_by}</td>
                      <td className="num muted">{fmtDateTime(r.manual.uploaded_at, lang)}</td>
                      <td>
                        <RunStatusTag run={r} />
                      </td>
                      <td className="r num">{r.manual.status === "confirmed" ? (r.results ?? "—") : "—"}</td>
                    </tr>
                  ) : null,
                )}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <EmptyState title={t("mr.empty")} />
      )}
    </section>
  );
}
