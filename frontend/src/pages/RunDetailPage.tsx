// Run Detail (Spec 0010 §Findings 与详情, Spec 0016): a GitHub run shows Repository, Workflow, Run ID, time, Artifact,
// counts, DQ, the four processing stages, failure stage and impact, with Dashboard Admin replay / security-gate decision
// (read-only to GitHub). A manual upload shows what was uploaded, by whom, for which test series, its stored files,
// 「继续确认」 for a draft and 「作废本次上传」 (reason required; the record stays and is audited).
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ApiError, apiDownload } from "../api/client";
import { useGate, useReplay, useRun, useVoidUpload } from "../api/hooks";
import type { ManualInfo, RunDetail } from "../api/types";
import { useMeRequired } from "../auth/context";
import { Icon } from "../components/Icon";
import { Modal } from "../components/Overlays";
import { useToast } from "../components/toast";
import { EmptyState, Fact, Glyph, PageHead, StateTag, type Crumb } from "../components/ui";
import { useI18n } from "../i18n";
import { fmtDate, fmtDateTime, safeHttpUrl } from "../lib/format";
import { dqLabel } from "../lib/labels";
import { can } from "../lib/permissions";
import { NotFoundBody } from "./FindingDetailPage";
import { RunStatusTag } from "./findings/RunsCard";
import { UploadModal } from "./findings/Upload";

const METHOD_KEY = { file: "up.m.file", report: "up.m.pdf", manual_entry: "up.m.manual" } as const;

export default function RunDetailPage() {
  const { id = "" } = useParams();
  const rid = Number(id);
  const query = useRun(Number.isSafeInteger(rid) ? rid : 0);
  if (query.isError && !query.data) return <NotFoundBody />;
  if (!query.data) return <div className="page" aria-busy="true" />;
  return query.data.manual ? <ManualBody r={query.data} m={query.data.manual} /> : <Body r={query.data} />;
}

function useCrumbs(r: RunDetail): Crumb[] {
  const { t } = useI18n();
  const me = useMeRequired();
  return can(me, "view_scan_runs")
    ? [{ label: t("page.findings"), to: "/findings" }, { label: t("fv.runs"), to: "/findings?view=runs" }, { label: r.label }]
    : [{ label: t("page.overview"), to: "/" }, { label: r.application.name, to: `/applications/${encodeURIComponent(r.application.id)}` }, { label: r.label }];
}

function StageCard({ r }: { r: RunDetail }) {
  const { t } = useI18n();
  const messages = r.dq_messages ?? [];
  return (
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
              <span className={`tag ${s === "ok" ? "tag--good" : s === "fail" ? "tag--bad" : s === "warn" || s === "wait" ? "tag--warn" : ""}`}>{t(`stage.${s}`)}</span>
            </span>
          </div>
        ))}
      </div>
      {messages.length ? (
        <div className="card__body">
          <ul className="dq-list">
            {messages.slice(0, 8).map((m, i) => (
              <li key={i} className={`dq-list__item dq-list__item--${m.level}`}>
                <span className="mono">{m.code}</span> {m.message}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}

function RelatedCard({ r, title, note }: { r: RunDetail; title: string; note?: string | null }) {
  const { t } = useI18n();
  return (
    <section className="card" aria-labelledby="rlTitle">
      <div className="card__head">
        <h2 id="rlTitle">{title}</h2>
        <span className="card__meta">{r.related_total}</span>
      </div>
      {note ? (
        <div className="card__body">
          <span className="muted">{note}</span>
        </div>
      ) : null}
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
      ) : note ? null : (
        <EmptyState title={t("rd.noRelated")} />
      )}
    </section>
  );
}

function Body({ r }: { r: RunDetail }) {
  const { t, lang } = useI18n();
  const [mode, setMode] = useState<"replay" | "gate" | null>(null);
  const crumbs = useCrumbs(r);
  const github = safeHttpUrl(r.html_url ?? null);
  const artifacts = r.artifacts ?? [];
  const artifactsOk = artifacts.some((a) => a.status === "stored");
  const gates = r.gate_decisions ?? [];
  const impact = r.impact;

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
                <span className="mono">{r.repository ?? "—"}</span>
              </Fact>
              <Fact label={t("rd.wf")}>{`${(r.pipeline ?? "").toUpperCase()} · ${r.workflow ?? ""}`}</Fact>
              <Fact label={t("rd.id")}>
                <span className="mono">{r.github_run_id ?? "—"}</span>
              </Fact>
              <Fact label={t("rd.time")}>{fmtDateTime(r.completed_at, lang)}</Fact>
              <Fact label={t("rd.branch")}>
                <span className="mono">{`${r.branch ?? "—"} @ ${r.sha ?? "—"}`}</span>
              </Fact>
              <Fact label={t("rd.artifact")}>
                {artifactsOk ? t("rd.artifactOk") : t("rd.artifactMissing")}
                {artifacts.length ? <span className="faint">{` · ${artifacts.map((a) => a.name).join(", ")}`}</span> : null}
              </Fact>
              <Fact label={t("rd.counts")}>
                {r.counted ? t("rd.counts.v", { raw: r.raw ?? "—", imp: r.results ?? "—" }) : r.raw !== null ? t("rd.counts.blocked", { raw: r.raw }) : "—"}
              </Fact>
              <Fact label={t("rd.dq")}>{dqLabel(t, r.dq_status)}</Fact>
              {r.failed_stage !== null ? <Fact label={t("rd.errStage")}>{t(`stage.${r.failed_stage as 0 | 1 | 2 | 3}`)}</Fact> : null}
              {r.error ? <Fact label={t("rd.err")}>{r.error}</Fact> : null}
              <Fact label={t("rd.impact")}>
                {r.counted || !impact
                  ? t("rd.impactOk")
                  : t("rd.impactBlocked", { app: impact.application, p: impact.pipeline.toUpperCase(), n: impact.state_not_updated })}
              </Fact>
            </dl>
          </section>
          <StageCard r={r} />
          {gates.length ? (
            <section className="card" aria-labelledby="gdTitle">
              <div className="card__head">
                <h2 id="gdTitle">{t("rd.gate")}</h2>
              </div>
              <div className="timeline">
                {gates.map((g, i) => (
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
        <RelatedCard r={r} title={t("rd.related")} />
      </div>
      {mode ? <ActionModal run={r} mode={mode} onClose={() => setMode(null)} /> : null}
    </div>
  );
}

function ManualBody({ r, m }: { r: RunDetail; m: ManualInfo }) {
  const { t, lang } = useI18n();
  const crumbs = useCrumbs(r);
  const [resume, setResume] = useState(false);
  const [voiding, setVoiding] = useState(false);
  const colon = lang === "zh-CN" ? "：" : ": ";
  const files = r.files ?? [];
  const counts =
    m.status === "confirmed"
      ? t("rd.counts.v", { raw: r.raw ?? "—", imp: r.results ?? "—" })
      : m.status === "draft"
        ? t("up.draftSub", { file: files[0]?.name ?? "—", n: r.draft_count ?? 0 })
        : "—";

  return (
    <div className="page">
      <PageHead
        title={r.label}
        crumbs={crumbs}
        actions={
          <>
            <RunStatusTag run={r} />
            {r.permissions.continue ? (
              <button className="btn btn--primary" type="button" onClick={() => setResume(true)}>
                {t("mr.continue")}
              </button>
            ) : null}
            {r.permissions.void ? (
              <button className="btn" type="button" onClick={() => setVoiding(true)}>
                {t("mr.void")}
              </button>
            ) : null}
          </>
        }
      />
      {m.status === "voided" ? (
        <div className="dq-hero" role="status">
          <Icon name="warning" />
          <div>
            <strong>{t("mr.voidedBy", { who: m.voided_by ?? "—", when: fmtDateTime(m.voided_at, lang) })}</strong>
            <span>{`${t("rd.reason")}${colon}${m.void_reason ?? "—"}`}</span>
          </div>
        </div>
      ) : null}
      <div className="detail">
        <div className="stack">
          <section className="card" aria-labelledby="rfTitle">
            <div className="card__head">
              <h2 id="rfTitle">{t("rd.facts")}</h2>
            </div>
            <dl className="facts">
              <Fact label={t("fd.app")}>
                <Link className="link" to={`/applications/${encodeURIComponent(r.application.id)}`}>
                  {r.application.name}
                </Link>
              </Fact>
              <Fact label={t("fd.src")}>{`${t("src.manual")} · ${t(METHOD_KEY[m.method])}`}</Fact>
              <Fact label={t("up.type")}>{t(`up.t.${m.test_type}`)}</Fact>
              <Fact label={t("up.vendor")}>{m.tool_vendor ?? "—"}</Fact>
              <Fact label={t("up.date")}>{fmtDate(m.test_completed_on, lang)}</Fact>
              <Fact label={t("mr.version")}>{m.version_ref ? <span className="mono">{m.version_ref}</span> : "—"}</Fact>
              <Fact label={t("mr.uploader")}>{m.uploaded_by}</Fact>
              <Fact label={t("mr.uploadedAt")}>{fmtDateTime(m.uploaded_at, lang)}</Fact>
              <Fact label={t("mr.confirmedAt")}>{fmtDateTime(m.confirmed_at, lang)}</Fact>
              <Fact label={t("rd.counts")}>{counts}</Fact>
              <Fact label={t("mr.series")}>{`${t("src.manual")} · ${t(`up.t.${m.test_type}`)}`}</Fact>
              {m.notes ? <Fact label={t("mr.note")}>{m.notes}</Fact> : null}
            </dl>
            {files.length ? (
              <div className="card__body">
                <div className="field">
                  <span className="field__label">{t("mr.files")}</span>
                  <ul className="files">
                    {files.map((x) => (
                      <li key={x.id}>
                        <Icon name="file" />
                        <button
                          className="link"
                          type="button"
                          onClick={() => void apiDownload(`/api/manual-uploads/${m.upload_id}/files/${x.id}`, undefined, x.name)}
                        >
                          {x.name}
                        </button>
                        <span className="faint">{fmtSize(x.size)}</span>
                        <span className="faint mono">SHA-256 {x.sha256}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            ) : null}
          </section>
          <StageCard r={r} />
        </div>
        <RelatedCard r={r} title={t("mr.related")} note={r.withdrawn ? t("mr.removed", { n: r.withdrawn }) : null} />
      </div>
      {resume ? <UploadModal uploadId={m.upload_id} onClose={() => setResume(false)} /> : null}
      {voiding ? <VoidModal run={r} manual={m} onClose={() => setVoiding(false)} /> : null}
    </div>
  );
}

function fmtSize(n: number): string {
  return n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`;
}

function VoidModal({ run, manual, onClose }: { run: RunDetail; manual: ManualInfo; onClose: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const voidUpload = useVoidUpload(run.id);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function confirm() {
    if (!reason.trim()) return setError(t("rd.reasonErr"));
    setError(null);
    try {
      await voidUpload.mutateAsync({ row_version: manual.row_version, reason: reason.trim() });
      toast(t("mr.voided"), run.label);
      onClose();
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? t("own.conflict") : e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <Modal
      title={t("mr.void")}
      sub={t("mr.voidSub")}
      onClose={onClose}
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={voidUpload.isPending} onClick={() => void confirm()}>
            {t("mr.void")}
          </button>
        </>
      }
    >
      <div className="field">
        <label htmlFor="vdReason">{t("rd.reason")} *</label>
        <textarea className="textarea" id="vdReason" aria-invalid={error ? true : undefined} value={reason} onChange={(e) => setReason(e.target.value)} />
        <span className="field__error" role="alert">
          {error ?? ""}
        </span>
      </div>
    </Modal>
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
