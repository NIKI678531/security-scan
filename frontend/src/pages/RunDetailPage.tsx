// Run Detail (Spec 0010 §Findings 与详情): Repository, Workflow, Run ID, time, Artifact, counts, DQ, the four
// processing stages, failure stage and impact; Dashboard Admin replay / security-gate decision. Read-only to GitHub.
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { useGate, useReplay, useRun } from "../api/hooks";
import type { RunDetail } from "../api/types";
import { useMeRequired } from "../auth/context";
import { Icon } from "../components/Icon";
import { Modal } from "../components/Overlays";
import { useToast } from "../components/toast";
import { EmptyState, Fact, Glyph, PageHead, StateTag, type Crumb } from "../components/ui";
import { useI18n } from "../i18n";
import { fmtDateTime, safeHttpUrl } from "../lib/format";
import { dqLabel } from "../lib/labels";
import { NotFoundBody } from "./FindingDetailPage";
import { RunStatusTag } from "./findings/RunsCard";

export default function RunDetailPage() {
  const { id = "" } = useParams();
  const rid = Number(id);
  const query = useRun(Number.isSafeInteger(rid) ? rid : 0);
  if (query.isError && !query.data) return <NotFoundBody />;
  if (!query.data) return <div className="page" aria-busy="true" />;
  return <Body r={query.data} />;
}

function Body({ r }: { r: RunDetail }) {
  const { t, lang } = useI18n();
  const me = useMeRequired();
  const [mode, setMode] = useState<"replay" | "gate" | null>(null);
  const owner = me.active_role === "application_owner";
  const crumbs: Crumb[] = owner
    ? [{ label: t("page.applications"), to: "/applications" }, { label: r.application.name, to: `/applications/${r.application.id}` }, { label: r.label }]
    : [{ label: t("page.findings"), to: "/findings" }, { label: t("fv.runs"), to: "/findings?view=runs" }, { label: r.label }];
  const github = safeHttpUrl(r.html_url);
  const artifactsOk = r.artifacts.some((a) => a.status === "stored");

  return (
    <div className="page">
      <PageHead
        title={r.label}
        crumbs={crumbs}
        actions={
          <>
            <RunStatusTag run={r} />
            {r.permissions.gate ? (
              <button className="btn" type="button" onClick={() => setMode("gate")}>
                {t("rd.gate")}
              </button>
            ) : null}
            {r.permissions.replay ? (
              <button className="btn btn--primary" type="button" onClick={() => setMode("replay")}>
                <Icon name="refresh" />
                {t("rd.replay")}
              </button>
            ) : null}
          </>
        }
      />
      {!r.counted ? (
        <div className="dq-hero" role="status">
          <Icon name="warning" />
          <div>
            <strong>
              {t("rd.dqTitle")} · {r.status === "failed" ? t("run.failure") : dqLabel(t, r.dq_status)}
            </strong>
            <span>{t("rd.dqText")}</span>
          </div>
        </div>
      ) : null}
      <div className="detail">
        <div className="stack">
          <section className="card" aria-labelledby="rfTitle">
            <div className="card__head">
              <h2 id="rfTitle">{t("rd.facts")}</h2>
              {github ? (
                <a className="link" href={github} target="_blank" rel="noopener noreferrer">
                  {t("rd.github")}
                  <Icon name="external" />
                </a>
              ) : null}
            </div>
            <dl className="facts">
              <Fact label={t("rd.repo")}>
                <span className="mono">{r.repository}</span>
              </Fact>
              <Fact label={t("rd.wf")}>{`${(r.pipeline ?? "").toUpperCase()} · ${r.workflow ?? ""}`}</Fact>
              <Fact label={t("rd.id")}>
                <span className="mono">{r.github_run_id}</span>
              </Fact>
              <Fact label={t("rd.time")}>{fmtDateTime(r.completed_at, lang)}</Fact>
              <Fact label={t("rd.branch")}>
                <span className="mono">{`${r.branch ?? "—"} @ ${r.sha ?? "—"}`}</span>
              </Fact>
              <Fact label={t("rd.artifact")}>
                {artifactsOk ? t("rd.artifactOk") : t("rd.artifactMissing")}
                {r.artifacts.length ? <span className="faint">{` · ${r.artifacts.map((a) => a.name).join(", ")}`}</span> : null}
              </Fact>
              <Fact label={t("rd.counts")}>
                {r.counted ? t("rd.counts.v", { raw: r.raw ?? "—", imp: r.results ?? 0 }) : r.raw !== null ? t("rd.counts.blocked", { raw: r.raw }) : "—"}
              </Fact>
              <Fact label={t("rd.dq")}>{dqLabel(t, r.dq_status)}</Fact>
              {r.failed_stage !== null ? <Fact label={t("rd.errStage")}>{t(`stage.${r.failed_stage as 0 | 1 | 2 | 3}`)}</Fact> : null}
              {r.error ? <Fact label={t("rd.err")}>{r.error}</Fact> : null}
              <Fact label={t("rd.impact")}>
                {r.counted ? t("rd.impactOk") : t("rd.impactBlocked", { app: r.impact.application, p: r.impact.pipeline.toUpperCase(), n: r.impact.state_not_updated })}
              </Fact>
            </dl>
          </section>
          <section className="card" aria-labelledby="rsTitle">
            <div className="card__head">
              <h2 id="rsTitle">{t("rd.stages")}</h2>
            </div>
            <div className="stage-row">
              {r.stages.map((s, i) => (
                <div className="stage" key={i}>
                  <span className="stage__n">{`0${i + 1}`}</span>
                  <strong>{t(`stage.${i as 0 | 1 | 2 | 3}`)}</strong>
                  <span>
                    <span className={`tag ${s === "ok" ? "tag--good" : s === "fail" ? "tag--bad" : s === "warn" ? "tag--warn" : ""}`}>{t(`stage.${s}`)}</span>
                  </span>
                </div>
              ))}
            </div>
            {r.dq_messages.length ? (
              <div className="card__body">
                <ul className="dq-list">
                  {r.dq_messages.slice(0, 8).map((m, i) => (
                    <li key={i} className={`dq-list__item dq-list__item--${m.level}`}>
                      <span className="mono">{m.code}</span> {m.message}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </section>
          {r.gate_decisions.length ? (
            <section className="card" aria-labelledby="gdTitle">
              <div className="card__head">
                <h2 id="gdTitle">{t("rd.gate")}</h2>
              </div>
              <div className="timeline">
                {r.gate_decisions.map((g, i) => (
                  <div className="timeline__item" key={i}>
                    <span className={`timeline__dot${g.decision === "approve" ? " timeline__dot--done" : ""}`} />
                    <strong>
                      {t(g.decision === "approve" ? "rd.approve" : "rd.reject")} · {g.actor} · {g.reason}
                    </strong>
                    <time>{fmtDateTime(g.at, lang)}</time>
                  </div>
                ))}
              </div>
            </section>
          ) : null}
        </div>
        <section className="card" aria-labelledby="rlTitle">
          <div className="card__head">
            <h2 id="rlTitle">{t("rd.related")}</h2>
            <span className="card__meta">{r.related_total}</span>
          </div>
          {r.related_findings.length ? (
            <div className="ilist">
              {r.related_findings.slice(0, 12).map((f) => (
                <div className="ilist__item" key={f.id}>
                  <span className="ilist__mark">
                    <Glyph sev={f.severity} />
                  </span>
                  <div className="ilist__body">
                    <Link className="ilist__title" to={`/findings/${f.id}`}>
                      {f.name}
                    </Link>
                    <span className="ilist__meta mono">{`${f.key} · ${f.location ?? ""}`}</span>
                  </div>
                  <StateTag state={f.state} />
                </div>
              ))}
            </div>
          ) : (
            <EmptyState title={t("rd.noRelated")} />
          )}
        </section>
      </div>
      {mode ? <ActionModal run={r} mode={mode} onClose={() => setMode(null)} /> : null}
    </div>
  );
}

function ActionModal({ run, mode, onClose }: { run: RunDetail; mode: "replay" | "gate"; onClose: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const replay = useReplay(run.id);
  const gate = useGate(run.id);
  const [reason, setReason] = useState("");
  const [ack, setAck] = useState(false);
  const [decision, setDecision] = useState<"approve" | "reject">("approve");
  const [reasonErr, setReasonErr] = useState(false);
  const [ackErr, setAckErr] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [key] = useState(() => `${run.id}-${Date.now().toString(36)}`);
  const isReplay = mode === "replay";

  async function confirm() {
    const noReason = reason.trim().length < 3;
    setReasonErr(noReason);
    setAckErr(!ack);
    if (noReason || !ack) return;
    try {
      if (isReplay) await replay.mutateAsync({ reason: reason.trim(), idempotency_key: key });
      else await gate.mutateAsync({ decision, reason: reason.trim() });
      toast(t(isReplay ? "rd.replayed" : "rd.gated"), t("rd.actionSub"));
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <Modal
      title={t(isReplay ? "rd.replayTitle" : "rd.gateTitle")}
      sub={t(isReplay ? "rd.replaySub" : "rd.gateSub")}
      onClose={onClose}
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={replay.isPending || gate.isPending} onClick={() => void confirm()}>
            {t("confirm")}
          </button>
        </>
      }
    >
      {!isReplay ? (
        <div className="field">
          <label htmlFor="raDecision">{t("rd.decision")}</label>
          <select className="select" id="raDecision" value={decision} onChange={(e) => setDecision(e.target.value as "approve" | "reject")}>
            <option value="approve">{t("rd.approve")}</option>
            <option value="reject">{t("rd.reject")}</option>
          </select>
        </div>
      ) : null}
      <div className="field">
        <label htmlFor="raReason">{t("rd.reason")} *</label>
        <textarea className="textarea" id="raReason" required aria-invalid={reasonErr || undefined} value={reason} onChange={(e) => setReason(e.target.value)} />
        <span className="field__error">{reasonErr ? t("rd.reasonErr") : ""}</span>
      </div>
      <label className="check-row">
        <input className="checkbox" type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} />
        <span>{t("rd.ack")}</span>
      </label>
      <span className="field__error">{ackErr ? t("rd.ackErr") : (error ?? "")}</span>
    </Modal>
  );
}
