// Finding Detail (Spec 0011 §Finding Detail): what it is · why it matters · how to fix · how it gets closed,
// then the scanner record, lifecycle, Series status basis and related runs; work fields on the side.
// No remediation package here (ADR 0023).
import { useEffect, useState, type FormEvent } from "react";
import { Link, useLocation, useParams } from "react-router-dom";

import { ApiError } from "../api/client";
import { useFinding, usePatchFinding } from "../api/hooks";
import type { FindingDetail } from "../api/types";
import { useMeRequired } from "../auth/context";
import { Icon } from "../components/Icon";
import { useToast } from "../components/toast";
import { CveLink, EmptyState, Fact, PageHead, SevBadge, SlaTag, StateTag, type Crumb } from "../components/ui";
import { useI18n, type MessageKey } from "../i18n";
import { fmtDate, fmtDateTime, safeHttpUrl } from "../lib/format";
import { SlaAdjustedTag } from "./findings/Groups";
import { RunStatusTag, Stages } from "./findings/RunsCard";

const EVENT_LABEL: Record<string, MessageKey> = {
  appeared: "fd.tl.found",
  reappeared: "fd.tl.reappeared",
  done: "fd.tl.done",
  projection_corrected: "fd.tl.corrected",
};

export default function FindingDetailPage() {
  const { id = "" } = useParams();
  const fid = Number(id);
  const query = useFinding(Number.isSafeInteger(fid) ? fid : 0);
  if (query.isError && !query.data) return <NotFoundBody />;
  if (!query.data) return <div className="page" aria-busy="true" />;
  return <Detail f={query.data} key={query.data.id} />;
}

export function NotFoundBody() {
  const { t } = useI18n();
  const me = useMeRequired();
  return (
    <div className="page">
      <PageHead
        title={t("nf.title")}
        actions={
          <Link className="btn" to={me.home === "applications" ? "/applications" : "/"}>
            <Icon name="back" />
            {t("nf.back")}
          </Link>
        }
      />
      <section className="card">
        <EmptyState title={t("nf.title")} icon="lock">
          <span>{t("nf.text")}</span>
        </EmptyState>
      </section>
    </div>
  );
}

function Detail({ f }: { f: FindingDetail }) {
  const { t, lang } = useI18n();
  const me = useMeRequired();
  const location = useLocation();
  const fromApps = me.active_role === "application_owner" || (location.state as { from?: string } | null)?.from === "applications";
  const crumbs: Crumb[] = fromApps
    ? [{ label: t("page.applications"), to: "/applications" }, { label: f.application.name, to: `/applications/${f.application.id}` }, { label: f.key }]
    : [{ label: t("page.findings"), to: "/findings" }, { label: f.application.name }, { label: f.key }];
  const ex = f.explanation;
  const todo = f.state === "to_do";
  const left =
    todo && f.due_date ? ` · ${f.sla_state === "overdue" ? t("lbl.overdueDays", { n: f.overdue_days }) : t("fd.days", { n: f.days_left ?? 0 })}` : "";
  const evidence = [
    `${f.evidence.scanner} · ${f.rule_id ?? "—"}`,
    `${t("fd.loc")}${lang === "zh-CN" ? "：" : ": "}${f.location ?? "—"}`,
    f.evidence.masked ? `${t("fd.masked")}: ${f.evidence.masked}` : null,
    f.evidence.snippet ? f.evidence.snippet : null,
    t("fd.evidenceNote"),
  ]
    .filter(Boolean)
    .join("\n");

  return (
    <div className="page">
      <PageHead
        title={f.name}
        crumbs={crumbs}
        actions={
          <>
            <SevBadge sev={f.severity} />
            <StateTag state={f.state} />
            <SlaTag sla={f.sla_state} overdueDays={f.overdue_days} daysLeft={f.days_left} />
          </>
        }
      />
      <div className="detail">
        <div className="stack">
          <section className="card" aria-labelledby="exTitle">
            <div className="card__head">
              <h2 id="exTitle">{t("fd.what")}</h2>
            </div>
            {ex.summary ? (
              <div className="explain">
                <p className="explain__lead">{ex.summary}</p>
                <div className="explain__block">
                  <h3>{t("fd.risk")}</h3>
                  <p>{ex.risk}</p>
                </div>
                {ex.fix ? (
                  <div className="explain__block">
                    <h3>{t("fd.fix")}</h3>
                    <p>{ex.fix}</p>
                  </div>
                ) : null}
                <div className="explain__block">
                  <h3>{t("fd.accept")}</h3>
                  <p>{ex.acceptance}</p>
                </div>
                {f.cve || ex.references.length ? (
                  <div className="explain__block">
                    <h3>{t("fd.refs")}</h3>
                    <div className="refs">
                      {f.cve ? <CveLink cve={f.cve} /> : null}
                      {ex.references
                        .filter((r) => !f.cve || !r.includes(f.cve))
                        .map((r) => {
                          const url = safeHttpUrl(r);
                          return url ? (
                            <a key={r} className="link" href={url} target="_blank" rel="noopener noreferrer">
                              {new URL(url).hostname}
                              <Icon name="external" />
                            </a>
                          ) : null;
                        })}
                    </div>
                  </div>
                ) : null}
              </div>
            ) : (
              <div className="explain">
                <p className="muted">{t("fd.noKb")}</p>
                <div className="explain__block">
                  <h3>{t("fd.accept")}</h3>
                  <p>{ex.acceptance}</p>
                </div>
              </div>
            )}
          </section>
          <section className="card" aria-labelledby="rawTitle">
            <div className="card__head">
              <h2 id="rawTitle">{t("fd.raw")}</h2>
            </div>
            <dl className="facts">
              <Fact label={t("fd.rawTitle")}>{f.title}</Fact>
              <Fact label={t("fd.rule")}>
                <span className="mono">{f.rule_id ?? "—"}</span>
              </Fact>
              <Fact label={t("fd.loc")}>
                <span className="mono">{f.location ?? "—"}</span>
              </Fact>
              <Fact label={t("fd.scanner")}>{`${f.scanner}${f.pipeline ? ` · ${f.pipeline.toUpperCase()}` : ""}`}</Fact>
              <Fact label={t("fd.app")}>{f.application.name}</Fact>
              <Fact label={t("fd.run")}>
                {f.status_basis_run ? (
                  <Link className="mono" to={`/findings/runs/${f.status_basis_run.id}`}>
                    {f.status_basis_run.label}
                  </Link>
                ) : (
                  "—"
                )}
              </Fact>
              <Fact label={t("fd.found")}>{fmtDate(f.first_seen_at, lang)}</Fact>
              <Fact label={t("fd.due")}>
                {todo ? `${fmtDate(f.due_date, lang)}${left}` : "—"} <SlaAdjustedTag policy={f.sla_policy} />
              </Fact>
              {f.package ? (
                <Fact label={t("fd.package")}>
                  <span className="mono">{`${f.package.name}${f.package.version ? `@${f.package.version}` : ""}${f.package.fixed_version ? ` → ${f.package.fixed_version}` : ""}`}</span>
                </Fact>
              ) : null}
              <Fact label={t("fd.response")}>{todo ? t("fd.age", { n: f.age_days ?? 0 }) : t("fd.responseDays", { n: f.response_days ?? 0 })}</Fact>
            </dl>
            <pre className="evidence">{evidence}</pre>
          </section>
          <section className="card" aria-labelledby="lfTitle">
            <div className="card__head">
              <h2 id="lfTitle">{t("fd.life")}</h2>
            </div>
            <div className="timeline">
              {f.lifecycle.map((e, i) => (
                <div className="timeline__item" key={`${e.kind}-${e.cycle_no}-${e.revision}-${i}`}>
                  <span className={`timeline__dot${e.to_state === "done" ? " timeline__dot--done" : ""}`} />
                  <strong>
                    {t(EVENT_LABEL[e.kind] ?? "fd.tl.found")}
                    {e.revision > 1 ? <span className="faint"> · r{e.revision}</span> : null}
                  </strong>
                  <time>{fmtDateTime(e.at, lang)}</time>
                </div>
              ))}
              {todo ? (
                <div className="timeline__item">
                  <span className="timeline__dot" />
                  <strong>{t("fd.tl.still")}</strong>
                  <time>{fmtDateTime(f.last_seen_at, lang)}</time>
                </div>
              ) : null}
            </div>
            <div className="card__body card__body--flush">
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>{t("fd.series")}</th>
                      <th>{t("fd.presence")}</th>
                      <th>{t("fd.lastSeen")}</th>
                      <th>{t("fd.cleared")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {f.bindings.map((b) => (
                      <tr key={b.series_id}>
                        <td>{`${b.pipeline.toUpperCase()} · ${b.workflow} · ${b.scanner}`}</td>
                        <td>{b.presence === "present" ? <span className="tag tag--todo">{t("fd.present")}</span> : <span className="tag tag--done">{t("fd.absent")}</span>}</td>
                        <td className="num muted">{fmtDateTime(b.last_present_at, lang)}</td>
                        <td className="num muted">{fmtDateTime(b.cleared_at, lang)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </section>
          <section className="card" aria-labelledby="rrTitle">
            <div className="card__head">
              <h2 id="rrTitle">{t("fd.related")}</h2>
            </div>
            <div className="card__body card__body--flush">
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>{t("rd.id")}</th>
                      <th>{t("rd.wf")}</th>
                      <th>{t("rd.time")}</th>
                      <th>{t("rd.stages")}</th>
                      <th>{t("rd.dq")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {f.related_runs.map((r) => (
                      <tr key={r.id}>
                        <td>
                          <Link className="mono" to={`/findings/runs/${r.id}`}>
                            {r.label}
                          </Link>
                        </td>
                        <td>{`${(r.pipeline ?? "").toUpperCase()} · ${r.workflow ?? ""}`}</td>
                        <td className="num muted">{fmtDateTime(r.completed_at, lang)}</td>
                        <td>
                          <Stages stages={r.stages} />
                        </td>
                        <td>
                          <RunStatusTag run={r} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </section>
        </div>
        <PlanForm f={f} />
      </div>
    </div>
  );
}

function PlanForm({ f }: { f: FindingDetail }) {
  const { t } = useI18n();
  const toast = useToast();
  const patch = usePatchFinding(f.id);
  const [prio, setPrio] = useState(f.work.business_priority ?? "");
  const [eta, setEta] = useState(f.work.expected_completion ?? "");
  const [note, setNote] = useState(f.work.work_note ?? "");
  const [proc, setProc] = useState(f.work.processing);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setPrio(f.work.business_priority ?? "");
    setEta(f.work.expected_completion ?? "");
    setNote(f.work.work_note ?? "");
    setProc(f.work.processing);
  }, [f.work.business_priority, f.work.expected_completion, f.work.work_note, f.work.processing]);
  const state = t(f.state === "to_do" ? "state.todo" : "state.done");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const body: { row_version: number; business_priority?: string | null; expected_completion?: string | null; work_note?: string | null; processing?: boolean } = { row_version: f.row_version };
    if (f.permissions.set_priority && prio !== (f.work.business_priority ?? "")) body.business_priority = prio || null;
    if (eta !== (f.work.expected_completion ?? "")) body.expected_completion = eta || null;
    if (note !== (f.work.work_note ?? "")) body.work_note = note || null;
    if (proc !== f.work.processing) body.processing = proc;
    try {
      await patch.mutateAsync(body);
      toast(t("fd.saved"), t("fd.savedSub", { state }));
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? t("own.conflict") : e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <aside className="card" aria-labelledby="plTitle">
      <div className="card__head">
        <h2 id="plTitle">{t("fd.plan")}</h2>
      </div>
      <form className="form" onSubmit={(e) => void submit(e)}>
        <div className="lock-note">
          <Icon name="lock" />
          <span>{t("fd.lock", { state })}</span>
        </div>
        <div className="field">
          <label htmlFor="fdPrio">{t("fd.priority")}</label>
          <select className="select" id="fdPrio" value={prio} disabled={!f.permissions.set_priority} title={f.permissions.set_priority ? undefined : t("fd.ownerOnly")} onChange={(e) => setPrio(e.target.value)}>
            <option value="">—</option>
            {["P0", "P1", "P2", "P3"].map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="fdEta">{t("fd.eta")}</label>
          <input className="input" type="date" id="fdEta" value={eta} disabled={!f.permissions.update_work_fields} onChange={(e) => setEta(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="fdNote">{t("fd.note")}</label>
          <textarea className="textarea" id="fdNote" value={note} disabled={!f.permissions.update_work_fields} onChange={(e) => setNote(e.target.value)} />
        </div>
        <label className="check-row">
          <input className="checkbox" type="checkbox" checked={proc} disabled={!f.permissions.update_work_fields} onChange={(e) => setProc(e.target.checked)} />
          <span>
            <strong>{t("fd.processing")}</strong>
            <br />
            <span className="muted">{t("fd.processingHint")}</span>
          </span>
        </label>
        {error ? (
          <span className="field__error" role="alert">
            {error}
          </span>
        ) : null}
        <button className="btn btn--primary" type="submit" disabled={!f.permissions.update_work_fields || patch.isPending}>
          {t("save")}
        </button>
      </form>
    </aside>
  );
}
