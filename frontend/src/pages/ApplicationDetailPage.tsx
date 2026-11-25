// Application Detail (ADR 0030, Spec 0014): opened from the Overview list, Findings groups and summaries with the trail
// 安全问题 › 应用. KPIs, the same To do | Done columns as its Findings group (always open, with 「下载整改包」), facts and
// run history. Upload, Owners and configuration appear by permission on this Application.
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ApiError } from "../api/client";
import { useAppDetail, usePatchApp } from "../api/hooks";
import type { AppDetail, Importance } from "../api/types";
import { IMPORTANCES, PIPELINES } from "../api/types";
import { useMeRequired } from "../auth/context";
import { Icon } from "../components/Icon";
import { Modal } from "../components/Overlays";
import { useToast } from "../components/toast";
import { EmptyState, Fact, PageHead } from "../components/ui";
import { useI18n, type MessageKey } from "../i18n";
import { fmtDate, fmtDateTime, fmtPct } from "../lib/format";
import { useRunName } from "../lib/labels";
import { can } from "../lib/permissions";
import { NotFoundBody } from "./FindingDetailPage";
import { PackageButton } from "./findings/Groups";
import { AiLineView, AppLanes } from "./findings/Lanes";
import { OwnerModal, PackageModal } from "./findings/Modals";
import { RunStatusTag, Stages } from "./findings/RunsCard";
import { UploadModal } from "./findings/Upload";

function cadence(t: (k: MessageKey) => string, hours: number | null): string {
  const h = hours ?? 24;
  return h >= 168 ? t("cad.week") : h >= 72 ? t("cad.3d") : t("cad.day");
}

export default function ApplicationDetailPage() {
  const { id = "" } = useParams();
  const query = useAppDetail(id);
  if (query.isError && !query.data) return <NotFoundBody />;
  if (!query.data) return <div className="page" aria-busy="true" />;
  return <Body a={query.data} />;
}

function Body({ a }: { a: AppDetail }) {
  const { t, lang } = useI18n();
  const me = useMeRequired();
  const runName = useRunName();
  const [configure, setConfigure] = useState(false);
  const [owners, setOwners] = useState(false);
  const [upload, setUpload] = useState(false);
  const [pkg, setPkg] = useState(false);
  const onboarded = a.onboarding_status === "onboarded";
  const actions = (
    <>
      {a.permissions.upload ? (
        <button className="btn" type="button" onClick={() => setUpload(true)}>
          <Icon name="upload" />
          {t("up.open")}
        </button>
      ) : null}
      {a.permissions.owners ? (
        <button className="btn" type="button" onClick={() => setOwners(true)}>
          <Icon name="users" />
          {t("ad.owners")}
        </button>
      ) : null}
      {a.permissions.configure ? (
        <button className="btn" type="button" onClick={() => setConfigure(true)}>
          {t("ad.configure")}
        </button>
      ) : null}
    </>
  );
  const crumbs = [
    can(me, "view_findings") ? { label: t("page.findings"), to: "/findings" } : { label: t("page.overview"), to: "/" },
    { label: a.name },
  ];
  const source = a.sources.github && a.sources.manual ? "ad.src.both" : a.sources.github ? "ad.src.github" : a.sources.manual ? "ad.src.manual" : null;
  const facts = (
    <section className="card" aria-labelledby="afTitle">
      <div className="card__head">
        <h2 id="afTitle">{t("ad.facts")}</h2>
      </div>
      <dl className="facts">
        <Fact label={t("ad.importance")}>{t(`imp.${a.importance as Importance}`)}</Fact>
        <Fact label={t("ad.owners")}>{a.owners.map((o) => o.name).join(", ") || "—"}</Fact>
        <Fact label={t("ad.repo")}>{a.repository ? <span className="mono">{a.repository}</span> : "—"}</Fact>
        <Fact label={t("ad.onboarded")}>
          {onboarded ? (
            <>
              {fmtDate(a.onboarded_at, lang)}
              {a.onboarding_source === "manual" ? (
                <>
                  {" "}
                  <span className="tag tag--manual">{t("al.manual")}</span>
                </>
              ) : null}
            </>
          ) : (
            <span className="tag">{t("ad.notOnboarded")}</span>
          )}
        </Fact>
        <Fact label={t("ad.source")}>{source ? t(source) : "—"}</Fact>
        <Fact label={t("ad.notify")}>{a.notify_emails.join(", ") || "—"}</Fact>
        {onboarded
          ? PIPELINES.map((p) => {
              const wf = a.workflows[p];
              return wf ? (
                <Fact key={p} label={p.toUpperCase()}>
                  {wf.name} <span className="faint">· {cadence(t, wf.cadence_hours)}</span>
                </Fact>
              ) : null;
            })
          : null}
      </dl>
    </section>
  );
  const modals = (
    <>
      {configure ? <ConfigureModal app={a} onClose={() => setConfigure(false)} /> : null}
      {owners ? <OwnerModal app={a} onClose={() => setOwners(false)} /> : null}
      {upload ? <UploadModal appId={a.id} onClose={() => setUpload(false)} /> : null}
      {pkg ? <PackageModal app={a} count={a.package_count} onClose={() => setPkg(false)} /> : null}
    </>
  );

  if (!onboarded || !a.lanes)
    return (
      <div className="page">
        <PageHead title={a.name} crumbs={crumbs} actions={actions} />
        {facts}
        <section className="card">
          <EmptyState title={t("board.pending")} icon="plug" />
        </section>
        {modals}
      </div>
    );

  const k = a.kpis;
  return (
    <div className="page">
      <PageHead title={a.name} crumbs={crumbs} actions={actions} />
      <section className="card kpis kpis--4" aria-label="KPI">
        {[
          { label: t("kpi.todo"), value: k ? k.to_do : "—" },
          { label: t("kpi.done"), value: k ? k.done_in_period : "—" },
          { label: t("kpi.overdue"), value: k ? k.overdue : "—" },
          {
            label: t("kpi.rate"),
            value: k ? fmtPct(k.remediation_rate.rate) : "—",
            foot: k ? `${k.remediation_rate.done} / ${k.remediation_rate.denominator}` : "",
            title: t("kpi.rateTitle"),
          },
        ].map((c) => (
          <div className="kpi" key={c.label} title={c.title}>
            <span className="kpi__label">{c.label}</span>
            <span className="kpi__value">{c.value}</span>
            <span className="kpi__foot">{c.foot ? <span className="num">{c.foot}</span> : null}</span>
          </div>
        ))}
      </section>
      <section className="card agroup" aria-labelledby="alnTitle">
        <div className="card__head">
          <h2 id="alnTitle">{t("ad.lanes")}</h2>
          <PackageButton app={a} count={a.package_count} permitted={a.permissions.package} onPackage={() => setPkg(true)} />
        </div>
        <div className="agroup__lanes">
          <AiLineView line={a.ai_line} />
          <AppLanes
            appId={a.id}
            appName={a.name}
            todo={a.lanes.todo}
            done={a.lanes.done}
            lanes={["todo", "done"]}
            params={null}
            cardSort="urgency"
            emptyTodo="board.emptyTodo"
            emptyDone="board.emptyDone"
          />
        </div>
      </section>
      {facts}
      <section className="card" aria-labelledby="ahTitle">
        <div className="card__head">
          <h2 id="ahTitle">{t("ad.history")}</h2>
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
                  <th className="r">{t("rd.counts")}</th>
                </tr>
              </thead>
              <tbody>
                {a.history.map((r) => {
                  const n = r.manual ? (r.manual.status === "confirmed" ? (r.results ?? "—") : "—") : r.counted ? (r.results ?? "—") : t("sr.notCounted");
                  return (
                    <tr key={r.id}>
                      <td>
                        <Link className="mono" to={`/findings/runs/${r.id}`}>
                          {r.label}
                        </Link>
                      </td>
                      <td>{runName(r)}</td>
                      <td className="num muted">{fmtDateTime(r.manual ? (r.manual.confirmed_at ?? r.manual.uploaded_at) : r.completed_at, lang)}</td>
                      <td>
                        <Stages stages={r.stages} />
                      </td>
                      <td>
                        <RunStatusTag run={r} />
                      </td>
                      <td className="r num">{n}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </section>
      {modals}
    </div>
  );
}

function ConfigureModal({ app, onClose }: { app: AppDetail; onClose: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const patch = usePatchApp(app.id);
  const [name, setName] = useState(app.name);
  const [importance, setImportance] = useState(app.importance);
  const [emails, setEmails] = useState(app.notify_emails.join(", "));
  const [cad, setCad] = useState<Record<string, string>>(
    Object.fromEntries(PIPELINES.filter((p) => app.workflows[p]).map((p) => [p, String(app.workflows[p]?.cadence_hours ?? 24)])),
  );
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setError(null);
    const cadence_hours = Object.fromEntries(Object.entries(cad).map(([k, v]) => [k, Number(v)]));
    if (Object.values(cadence_hours).some((v) => !Number.isInteger(v) || v < 1 || v > 1440)) return setError(t("cfg.badCadence"));
    try {
      await patch.mutateAsync({
        row_version: app.row_version,
        name: name.trim() || app.name,
        importance,
        notify_emails: emails.split(",").map((e) => e.trim()).filter(Boolean),
        cadence_hours,
      });
      toast(t("save"), app.name);
      onClose();
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? t("own.conflict") : e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <Modal
      title={t("ad.configure")}
      sub={app.name}
      onClose={onClose}
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={patch.isPending} onClick={() => void save()}>
            {t("save")}
          </button>
        </>
      }
    >
      <div className="field">
        <label htmlFor="cfName">{t("f.app")}</label>
        <input className="input" id="cfName" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="cfImp">{t("ad.importance")}</label>
        <select className="select" id="cfImp" value={importance} onChange={(e) => setImportance(e.target.value)}>
          {IMPORTANCES.map((x) => (
            <option key={x} value={x}>
              {t(`imp.${x}`)}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label htmlFor="cfMail">{t("cfg.notify")}</label>
        <input className="input" id="cfMail" value={emails} onChange={(e) => setEmails(e.target.value)} />
      </div>
      {Object.keys(cad).map((p) => (
        <div className="field" key={p}>
          <label htmlFor={`cfCad-${p}`}>{t("cfg.cadence", { p: p.toUpperCase() })}</label>
          <input
            className="input input--num"
            type="number"
            min={1}
            max={1440}
            id={`cfCad-${p}`}
            value={cad[p]}
            onChange={(e) => setCad((c) => ({ ...c, [p]: e.target.value }))}
          />
        </div>
      ))}
      {error ? (
        <span className="field__error" role="alert">
          {error}
        </span>
      ) : null}
    </Modal>
  );
}
