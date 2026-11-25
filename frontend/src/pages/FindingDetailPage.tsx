// Finding Detail (Spec 0011 §Finding Detail, ADR 0035 D1): what it is · why it matters · how to fix · how it gets
// closed, then the scanner record (or the manual upload and report page), lifecycle, Series status basis and related
// runs. The side card only says the state comes from scans and shows the Priority; no work fields, no package.
import { Link, useLocation, useParams } from "react-router-dom";

import { useFinding } from "../api/hooks";
import type { FindingDetail } from "../api/types";
import { useMeRequired } from "../auth/context";
import { Icon } from "../components/Icon";
import {
  CveLink,
  EmptyState,
  Fact,
  PageHead,
  SevBadge,
  SlaTag,
  StateTag,
  type Crumb,
} from "../components/ui";
import { useI18n, type MessageKey } from "../i18n";
import { fmtDate, fmtDateTime, safeHttpUrl } from "../lib/format";
import { useRunName } from "../lib/labels";
import { can } from "../lib/permissions";
import { SlaAdjustedTag } from "./findings/Groups";
import { PriorityTag } from "./findings/Lanes";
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
          <Link className="btn" to={me.home === "findings" ? "/findings" : "/"}>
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
  const runName = useRunName();
  // Opened from Overview or Application Detail (or without Findings access): the trail goes back through Overview.
  const from = (location.state as { from?: string } | null)?.from;
  const viaOverview =
    from === "overview" || from === "app" || !can(me, "view_findings");
  const crumbs: Crumb[] = [
    viaOverview
      ? { label: t("page.overview"), to: "/" }
      : { label: t("page.findings"), to: "/findings" },
    {
      label: f.application.name,
      to: `/applications/${encodeURIComponent(f.application.id)}`,
    },
    { label: f.key },
  ];
  const ex = f.explanation;
  const man = f.manual;
  const todo = f.state === "to_do";
  const left =
    todo && f.due_date
      ? ` · ${f.sla_state === "overdue" ? t("lbl.overdueDays", { n: f.overdue_days }) : t("fd.days", { n: f.days_left ?? 0 })}`
      : "";
  const evidence = man
    ? t("fd.evidenceManual", {
        vendor: f.scanner,
        rule: f.rule_id ?? "—",
        loc: f.location ?? "—",
        file: man.file ?? "—",
        page: man.page ?? "—",
      })
    : [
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
            <SlaTag
              sla={f.sla_state}
              overdueDays={f.overdue_days}
              daysLeft={f.days_left}
            />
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
                            <a
                              key={r}
                              className="link"
                              href={url}
                              target="_blank"
                              rel="noopener noreferrer"
                            >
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
              <Fact label={man ? t("fd.src") : t("fd.scanner")}>
                {man
                  ? `${t("src.manual")} · ${t(`up.t.${man.test_type}`)} · ${f.scanner}`
                  : `${f.scanner}${f.pipeline ? ` · ${f.pipeline.toUpperCase()}` : ""}`}
              </Fact>
              <Fact label={t("fd.app")}>{f.application.name}</Fact>
              <Fact label={t("fd.run")}>
                {f.status_basis_run ? (
                  <Link
                    className="mono"
                    to={`/findings/runs/${f.status_basis_run.id}`}
                  >
                    {f.status_basis_run.label}
                  </Link>
                ) : (
                  "—"
                )}
              </Fact>
              {man?.file ? (
                <Fact label={t("fd.report")}>
                  <span className="mono">{man.file}</span> ·{" "}
                  {t("fd.page", { n: man.page ?? "—" })}
                </Fact>
              ) : null}
              <Fact label={t("fd.found")}>
                {fmtDate(f.first_seen_at, lang)}
              </Fact>
              <Fact label={t("fd.due")}>
                {todo ? `${fmtDate(f.due_date, lang)}${left}` : "—"}{" "}
                <SlaAdjustedTag policy={f.sla_policy} />
              </Fact>
              {f.package ? (
                <Fact label={t("fd.package")}>
                  <span className="mono">{`${f.package.name}${f.package.version ? `@${f.package.version}` : ""}${f.package.fixed_version ? ` → ${f.package.fixed_version}` : ""}`}</span>
                </Fact>
              ) : null}
              <Fact label={t("fd.response")}>
                {todo
                  ? t("fd.age", { n: f.age_days ?? 0 })
                  : t("fd.responseDays", { n: f.response_days ?? 0 })}
              </Fact>
            </dl>
            <pre className="evidence">{evidence}</pre>
          </section>
          <section className="card" aria-labelledby="lfTitle">
            <div className="card__head">
              <h2 id="lfTitle">{t("fd.life")}</h2>
            </div>
            <div className="timeline">
              {f.lifecycle.map((e, i) => (
                <div
                  className="timeline__item"
                  key={`${e.kind}-${e.cycle_no}-${e.revision}-${i}`}
                >
                  <span
                    className={`timeline__dot${e.to_state === "done" ? " timeline__dot--done" : ""}`}
                  />
                  <strong>
                    {t(EVENT_LABEL[e.kind] ?? "fd.tl.found")}
                    {e.revision > 1 ? (
                      <span className="faint"> · r{e.revision}</span>
                    ) : null}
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
                        <td>
                          {b.source === "manual"
                            ? `${t("src.manual")} · ${b.test_type ? t(`up.t.${b.test_type}`) : "—"}`
                            : `${(b.pipeline ?? "").toUpperCase()} · ${b.workflow ?? ""} · ${b.scanner}`}
                        </td>
                        <td>
                          {b.presence === "present" ? (
                            <span className="tag tag--todo">
                              {t("fd.present")}
                            </span>
                          ) : (
                            <span className="tag tag--done">
                              {t("fd.absent")}
                            </span>
                          )}
                        </td>
                        <td className="num muted">
                          {fmtDateTime(b.last_present_at, lang)}
                        </td>
                        <td className="num muted">
                          {fmtDateTime(b.cleared_at, lang)}
                        </td>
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
                        <td>{runName(r)}</td>
                        <td className="num muted">
                          {fmtDateTime(r.completed_at, lang)}
                        </td>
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
        <StatusCard f={f} />
      </div>
    </div>
  );
}

/** Round 11 (ADR 0035 D1): the state comes from scans; the Priority follows the Application × severity setting. */
function StatusCard({ f }: { f: FindingDetail }) {
  const { t } = useI18n();
  return (
    <aside className="card" aria-labelledby="plTitle">
      <div className="card__head">
        <h2 id="plTitle">{t("fd.plan")}</h2>
      </div>
      <div className="form">
        <div className="lock-note">
          <Icon name="lock" />
          <span>
            {t("fd.lock", {
              state: t(f.state === "to_do" ? "state.todo" : "state.done"),
            })}
          </span>
        </div>
        <div className="field">
          <span className="field__label">{t("fd.priority")}</span>
          <span>
            {f.business_priority ? (
              <PriorityTag priority={f.business_priority} />
            ) : (
              "—"
            )}
          </span>
        </div>
      </div>
    </aside>
  );
}
