// Overview (Spec 0010 §Overview, Spec 0011 §Overview): page filter, KPI band, Application risk trend,
// Application list, AI risk summary, hotspots and run anomalies. No Run health or Pipeline status here.
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { useOverview, useRiskSeries } from "../api/hooks";
import type { AnomalyKind, Importance, Overview, OverviewApp, RiskSeries, Segment, Severity } from "../api/types";
import { SEVERITIES } from "../api/types";
import { useMeRequired } from "../auth/context";
import { Icon, type IconName } from "../components/Icon";
import { KpiBand, type KpiKey } from "../components/KpiBand";
import { Cites, NarrativeProvider, Segments } from "../components/Narrative";
import { PageFilters } from "../components/PageFilters";
import { useToast } from "../components/toast";
import { DataUpdated, Delta, EmptyState, Glyph, PageHead, Seg } from "../components/ui";
import { useI18n, type MessageKey } from "../i18n";
import { filterQuery, findingsDrillHref, readPageFilter, rememberSearch, writePageFilter, type PageFilterState } from "../lib/filters";
import { fmtDateTime, fmtPct } from "../lib/format";
import { useSevLabel } from "../lib/labels";
import { can } from "../lib/permissions";
import { useRefreshState } from "../lib/useRefreshState";
import { LineSwatch, RiskLineChart, RiskTable } from "./overview/RiskTrend";
import { seriesRows } from "./overview/series";

type Range = "4w" | "8w" | "6m" | "12m";
type Metric = "to_do" | "new" | "overdue";
type Dim = "rule" | "cve" | "component" | "type";

export default function OverviewPage() {
  const { t } = useI18n();
  const me = useMeRequired();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const filter = readPageFilter("overview", params);
  const [dim, setDim] = useState<Dim>("rule");
  const query = { ...filterQuery("overview", filter), hs_dim: dim };
  const overview = useOverview(query);
  const refresh = useRefreshState(overview);
  const [hl, setHl] = useState<string | null>(null);

  useEffect(() => rememberSearch("overview", params.toString()), [params]);
  const setFilter = (next: PageFilterState) => setParams(writePageFilter("overview", next, new URLSearchParams(params)));
  const findings = can(me, "view_findings");
  const actions = useMemo(
    () => ({
      from: "overview",
      openApp: (id: string) => navigate(`/applications/${encodeURIComponent(id)}`),
      drill: (seg: Extract<Segment, { t: "query" }>) => {
        if (findings) navigate(seg.kind ? findingsDrillHref(filter, {}, { scan: seg.kind }) : findingsDrillHref(filter, {}, { q: seg.q }));
      },
    }),
    [findings, navigate, filter],
  );
  const data = overview.data;

  const drill = (key: KpiKey) => {
    if (SEVERITIES.includes(key as Severity)) navigate(findingsDrillHref(filter, { sev: key }));
    else if (key === "overdue") navigate(findingsDrillHref(filter, {}, { sla: "overdue", preset: "overdue" }));
    else if (key === "due") navigate(findingsDrillHref(filter, {}, { sla: "due", preset: "due" }));
    else if (key === "done") navigate(findingsDrillHref(filter, { state: "done" }, { preset: "done" }));
    else navigate(findingsDrillHref(filter));
  };
  // The list row opens Findings for the Application (or its detail without Findings); a count opens exactly those.
  const openRow = (id: string) => (findings ? navigate(findingsDrillHref(filter, { apps: [id] }, {}, id)) : actions.openApp(id));
  const drillRow = (id: string, key: "todo" | "done" | Severity) => {
    if (!findings) return actions.openApp(id);
    const band = key === "todo" || key === "done" ? { apps: [id], state: key === "done" ? ("done" as const) : ("to_do" as const) } : { apps: [id], sev: key, state: "to_do" as const };
    navigate(findingsDrillHref(filter, band, {}, id));
  };

  return (
    <NarrativeProvider value={actions}>
      <div className="page">
        <PageHead title={t("page.overview")} actions={<DataUpdated at={data?.data_updated_at} failedSince={refresh.failedSince} />} />
        <PageFilters multi scopePage="overview" value={filter} onChange={setFilter} />
        <KpiBand kpis={data?.kpis ?? null} label="KPI" drillable={() => findings} onDrill={drill} />
        <div className="ov-grid">
          <RiskTrendCard filter={filter} highlight={hl} onHighlight={setHl} />
          <AppListCard data={data} filter={filter} highlight={hl} onHighlight={setHl} onOpen={openRow} onDrill={drillRow} />
        </div>
        <div className="insights">
          <AiCard data={data} onRegenerate={() => void overview.refetch()} />
          <HotspotCard data={data} dim={dim} onDim={setDim} />
          <AnomalyCard data={data} />
        </div>
      </div>
    </NarrativeProvider>
  );
}

function RiskTrendCard({ filter, highlight, onHighlight }: { filter: PageFilterState; highlight: string | null; onHighlight: (id: string | null) => void }) {
  const { t } = useI18n();
  const sevLabel = useSevLabel();
  const navigate = useNavigate();
  const [range, setRange] = useState<Range>("8w");
  const [metric, setMetric] = useState<Metric>("to_do");
  const [sevs, setSevs] = useState<Record<Severity, boolean>>({ critical: true, high: true, medium: true, low: false });
  const [pins, setPins] = useState<Set<string>>(new Set());
  const selected = SEVERITIES.filter((s) => sevs[s]);
  const series = useRiskSeries({ ...filterQuery("overview", filter), range, metric, sev: SEVERITIES.join(",") });
  const data: RiskSeries | undefined = series.data;
  const rows = seriesRows(data, selected);
  const monthly = range === "6m" || range === "12m";

  let body: JSX.Element;
  if (!selected.length) body = <EmptyState title={t("rm.noSev")} />;
  else if (!data) body = <div className="chart chart--fill" aria-busy="true" />;
  else if (!rows.length) body = <EmptyState title={t("rm.noApps")} />;
  else
    body = (
      <RiskLineChart
        data={data}
        rows={rows}
        monthly={monthly}
        highlight={highlight}
        pins={pins}
        onHighlight={onHighlight}
        onPin={(id) =>
          setPins((p) => {
            const next = new Set(p);
            if (next.has(id)) next.delete(id);
            else next.add(id);
            return next;
          })
        }
        onPoint={(appId) => navigate(findingsDrillHref(filter, { app: appId, sev: selected.length === 1 ? (selected[0] ?? "all") : filter.sev }))}
      />
    );

  return (
    <section className="card trend-card" aria-labelledby="rmTitle">
      <div className="card__head">
        <div className="card__title">
          <h2 id="rmTitle">{t("rm.title")}</h2>
          <span className="card__meta">{t("al.count", { n: rows.length })}</span>
        </div>
        {pins.size ? (
          <button className="btn btn--sm btn--ghost" type="button" onClick={() => setPins(new Set())}>
            {t("rm.clearPins")}
          </button>
        ) : null}
      </div>
      <div className="rm-controls">
        <div className="toolbar toolbar--split">
          <Seg<Range>
            label={t("rm.range")}
            value={range}
            onChange={setRange}
            options={(["4w", "8w", "6m", "12m"] as const).map((r) => ({ value: r, label: t(`rm.r.${r}`) }))}
          />
          <label className="toolbar__group">
            <span className="toolbar__label">{t("rm.metric")}</span>
            <select className="select select--inline" value={metric} onChange={(e) => setMetric(e.target.value as Metric)}>
              <option value="to_do">{t("rm.m.todo")}</option>
              <option value="new">{t("rm.m.new")}</option>
              <option value="overdue">{t("rm.m.overdue")}</option>
            </select>
          </label>
        </div>
        <div className="toolbar__group" role="group" aria-label={t("rm.sev")}>
          <span className="toolbar__label">{t("rm.sev")}</span>
          {SEVERITIES.map((s) => (
            <button key={s} className={`chip chip--${s}`} type="button" aria-pressed={sevs[s]} onClick={() => setSevs((v) => ({ ...v, [s]: !v[s] }))}>
              <Glyph sev={s} />
              {sevLabel(s)}
            </button>
          ))}
        </div>
      </div>
      <div className="card__body">
        {body}
        {data && rows.length && selected.length ? <RiskTable data={data} rows={rows} monthly={monthly} /> : null}
      </div>
    </section>
  );
}

type ListFilter = "all" | "critical" | "overdue" | "pending";
type ListSort = "imp" | "risk" | "todo" | "rate" | "name";
const IMPORTANCE_ORDER: string[] = ["critical", "high", "medium"];

function RateMini({ rate }: { rate: number | null }) {
  return (
    <span className="rate-mini">
      <span className="num">{fmtPct(rate)}</span>
      {rate !== null ? (
        <svg className="rate-mini__bar" viewBox="0 0 34 3" preserveAspectRatio="none" aria-hidden="true">
          <rect className="rate-mini__track" width="34" height="3" rx="1.5" />
          <rect className="rate-mini__fill" width={Math.max(0, Math.min(34, rate * 34))} height="3" rx="1.5" />
        </svg>
      ) : null}
    </span>
  );
}

/** A count in the list: opens exactly those Findings (round 9); 0 stays plain. */
function DrillCell({ n, className, title, onDrill }: { n: number; className: string; title: string; onDrill: () => void }) {
  return (
    <td className={`val${className}`}>
      {n ? (
        <button
          className="cell-btn"
          type="button"
          title={title}
          aria-label={`${title} · ${n}`}
          onClick={(e) => {
            e.stopPropagation();
            onDrill();
          }}
        >
          {n}
        </button>
      ) : (
        n
      )}
    </td>
  );
}

/** Applications (ADR 0035 D2): ordered by importance by default; the row opens Findings for the Application, a count
 * opens exactly those Findings (severity → To do of that severity). */
function AppListCard({
  data,
  filter,
  highlight,
  onHighlight,
  onOpen,
  onDrill,
}: {
  data: Overview | undefined;
  filter: PageFilterState;
  highlight: string | null;
  onHighlight: (id: string | null) => void;
  onOpen: (id: string) => void;
  onDrill: (id: string, key: "todo" | "done" | Severity) => void;
}) {
  const { t } = useI18n();
  const sevLabel = useSevLabel();
  const [q, setQ] = useState("");
  const [f, setF] = useState<ListFilter>("all");
  const [sort, setSort] = useState<ListSort>("imp");
  const needle = q.trim().toLowerCase();
  const rows = (data?.applications ?? [])
    .filter((a) => {
      if (needle && !`${a.name} ${a.owners.map((o) => o.name).join(" ")}`.toLowerCase().includes(needle)) return false;
      if (f === "critical") return a.has_critical;
      if (f === "overdue") return a.has_overdue;
      if (f === "pending") return a.onboarding_status !== "onboarded";
      return true;
    })
    .sort((x, y) => {
      if (!x.metrics && y.metrics) return 1;
      if (x.metrics && !y.metrics) return -1;
      if (!x.metrics || !y.metrics) return x.name.localeCompare(y.name);
      if (sort === "imp") return IMPORTANCE_ORDER.indexOf(x.importance) - IMPORTANCE_ORDER.indexOf(y.importance) || y.score - x.score;
      if (sort === "todo") return y.metrics.to_do - x.metrics.to_do;
      if (sort === "rate") return (x.metrics.remediation_rate.rate ?? 2) - (y.metrics.remediation_rate.rate ?? 2);
      if (sort === "name") return x.name.localeCompare(y.name);
      return y.score - x.score;
    });
  const dim = (s: Severity) => (filter.sev !== "all" && filter.sev !== s ? " is-dimcol" : "");
  const cell = (a: OverviewApp) => (
    <>
      <td className="app">
        <div className="app-cell">
          <strong title={t("al.impTip", { app: a.name, imp: t(`imp.${a.importance as Importance}`) })}>
            <LineSwatch slot={a.onboarding_status === "onboarded" ? a.series_slot : null} />
            {a.name}
          </strong>
          {!a.metrics ? (
            <span>
              <span className="tag">
                <Icon name="plug" />
                {t("al.pending")}
              </span>
            </span>
          ) : a.onboarding_source === "manual" ? (
            <span>
              <span className="tag tag--manual">{t("al.manual")}</span>
            </span>
          ) : null}
        </div>
      </td>
      <td className="owner" title={a.owners.map((o) => o.name).join(", ")}>
        {a.owners.map((o) => o.name).join(", ")}
      </td>
    </>
  );

  return (
    <section className="card" aria-labelledby="alTitle">
      <div className="card__head">
        <div className="card__title">
          <h2 id="alTitle">{t("al.title")}</h2>
          <span className="card__meta">{t("al.count", { n: rows.length })}</span>
        </div>
        <div className="toolbar__group" role="group" aria-label={t("al.title")}>
          {(["all", "critical", "overdue", "pending"] as const).map((v) => (
            <button key={v} className="chip" type="button" aria-pressed={f === v} onClick={() => setF(v)}>
              {t(`al.f.${v}`)}
            </button>
          ))}
        </div>
      </div>
      <div className="card__body card__body--tight">
        <div className="toolbar toolbar--split">
          <label className="search">
            <Icon name="search" />
            <span className="sr-only">{t("al.search")}</span>
            <input className="input" value={q} placeholder={t("al.search")} onChange={(e) => setQ(e.target.value)} />
          </label>
          <label className="toolbar__group">
            <span className="toolbar__label">{t("al.sort")}</span>
            <select className="select select--inline" value={sort} onChange={(e) => setSort(e.target.value as ListSort)}>
              {(["imp", "risk", "todo", "rate", "name"] as const).map((s) => (
                <option key={s} value={s}>
                  {t(`al.s.${s}`)}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>
      {rows.length ? (
        <div className="table-wrap">
          <table className="table applist">
            <colgroup>
              <col className="c-no" />
              <col className="c-app" />
              <col className="c-owner" />
              <col />
              <col />
              <col />
              <col className="c-time" />
              <col />
              <col />
              <col />
            </colgroup>
            <thead>
              <tr>
                <th className="no" rowSpan={2}>
                  {t("al.no")}
                </th>
                <th rowSpan={2}>{t("al.app")}</th>
                <th rowSpan={2}>{t("al.owner")}</th>
                <th className="band band--progress" colSpan={4}>
                  {t("al.progress")}
                </th>
                <th className="band band--sev" colSpan={3}>
                  {t("al.levels")}
                </th>
              </tr>
              <tr>
                <th className="sub sub--progress">{t("al.todo")}</th>
                <th className="sub sub--progress" title={t("al.doneTitle")}>
                  {t("al.done")}
                </th>
                <th className="sub sub--progress" title={t("kpi.rateTitle")}>
                  {t("al.rate")}
                </th>
                <th className="sub sub--progress sub--wrap">{t("al.time")}</th>
                {(["critical", "high", "medium"] as const).map((s) => (
                  <th key={s} className={`sub sub--${s}`}>
                    <Glyph sev={s} />
                    {sevLabel(s)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((a, i) => {
                const m = a.metrics;
                const time = m?.remediation_time_per_owner;
                const tip = (label: string) => t("al.drill", { app: a.name, k: label });
                return (
                  <tr
                    key={a.id}
                    className={`is-click${highlight === a.id ? " is-hl" : ""}`}
                    tabIndex={0}
                    onClick={() => onOpen(a.id)}
                    onKeyDown={(e) => {
                      if (e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) {
                        e.preventDefault();
                        onOpen(a.id);
                      }
                    }}
                    onMouseEnter={() => (m ? onHighlight(a.id) : undefined)}
                    onMouseLeave={() => onHighlight(null)}
                    onFocus={() => (m ? onHighlight(a.id) : undefined)}
                  >
                    <td className="no">{i + 1}</td>
                    {cell(a)}
                    {m && time ? (
                      <>
                        <DrillCell n={m.to_do} className={m.to_do ? " is-todo" : ""} title={tip(t("al.todo"))} onDrill={() => onDrill(a.id, "todo")} />
                        <DrillCell n={m.done_in_period} className={m.done_in_period ? " is-done" : ""} title={tip(t("al.done"))} onDrill={() => onDrill(a.id, "done")} />
                        <td className="val is-rate">
                          <RateMini rate={m.remediation_rate.rate} />
                        </td>
                        <td className="val is-rate">
                          <span
                            className="num"
                            title={time.owners ? t("kpi.timeTitle", { n: time.done, p: time.owners, d: time.total_days }) : t("kpi.noSample")}
                          >
                            {time.per_owner_days === null ? "—" : `${time.per_owner_days} ${t("kpi.days")}`}
                          </span>
                        </td>
                        {(["critical", "high", "medium"] as const).map((s) => (
                          <DrillCell
                            key={s}
                            n={m[s]}
                            className={`${m[s] ? ` is-${s}` : ""}${dim(s)}`}
                            title={tip(sevLabel(s))}
                            onDrill={() => onDrill(a.id, s)}
                          />
                        ))}
                      </>
                    ) : (
                      Array.from({ length: 7 }, (_, k) => (
                        <td key={k} className="val">
                          —
                        </td>
                      ))
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyState title={t("al.empty")} />
      )}
      <div className="card__end" />
    </section>
  );
}

const AI_ICON: Record<string, IconName> = { change: "trend", watch: "target", concentrate: "layers", next: "arrow", blind: "eyeoff" };

function AiCard({ data, onRegenerate }: { data: Overview | undefined; onRegenerate: () => void }) {
  const { t, lang } = useI18n();
  const toast = useToast();
  const ai = data?.ai_summary;
  return (
    <section className="card insight" aria-labelledby="aiTitle">
      <div className="card__head">
        <div className="card__title">
          <h2 id="aiTitle" title={t("ai.title.attr")}>
            {t("ai.title")}
          </h2>
        </div>
        <button
          className="btn btn--sm"
          type="button"
          onClick={() => {
            onRegenerate();
            toast(t("toast.ai"), t("toast.aiSub", { n: ai?.citation_count ?? 0 }));
          }}
        >
          <Icon name="refresh" />
          {t("ai.regen")}
        </button>
      </div>
      {ai ? (
        <>
          <div className="card__sub">
            <span className="ai-meta">{t("ai.meta", { t: fmtDateTime(ai.generated_at, lang), n: ai.citation_count })}</span>
          </div>
          <p className="verdict">
            <Segments segments={ai.lead.segments} /> <Cites citations={ai.lead.citations} />
          </p>
          <div className="ilist">
            {ai.items.map((it) => (
              <div className="ilist__item" key={it.key}>
                <span className={`ilist__mark${it.key === "blind" ? " ilist__mark--muted" : ""}`}>
                  <Icon name={AI_ICON[it.key ?? ""] ?? "info"} />
                </span>
                <div className="ilist__body">
                  <span className="ilist__title">{t(`ai.k.${it.key ?? "change"}` as MessageKey)}</span>
                  <p className="ilist__text">
                    <Segments segments={it.segments} /> <Cites citations={it.citations} />
                  </p>
                </div>
                <span />
              </div>
            ))}
          </div>
        </>
      ) : null}
    </section>
  );
}

function MiniBars({ values }: { values: number[] }) {
  const max = Math.max(1, ...values);
  return (
    <svg className="mini-bars" viewBox={`0 0 ${values.length * 8} 22`} aria-hidden="true">
      {values.map((v, i) => {
        const h = Math.max(2, Math.round((v / max) * 22));
        return <rect key={i} className={i === values.length - 1 ? "mini-bars__last" : undefined} x={i * 8} y={22 - h} width="6" height={h} rx="1" />;
      })}
    </svg>
  );
}

function HotspotCard({ data, dim, onDim }: { data: Overview | undefined; dim: Dim; onDim: (d: Dim) => void }) {
  const { t, lang } = useI18n();
  const hs = data?.hotspots;
  const sep = lang === "zh-CN" ? "、" : ", ";
  return (
    <section className="card insight" aria-labelledby="hsTitle">
      <div className="card__head">
        <h2 id="hsTitle">{t("hs.title")}</h2>
        <Seg<Dim> label={t("hs.title")} value={dim} onChange={onDim} options={(["rule", "cve", "component", "type"] as const).map((d) => ({ value: d, label: t(`hs.dim.${d}`) }))} />
      </div>
      {!hs || !hs.items.length ? (
        <EmptyState title={t("hs.empty")} />
      ) : (
        <>
          {hs.lead ? (
            <p className="verdict">
              <Segments segments={hs.lead.segments} /> <Cites citations={hs.lead.citations} />
            </p>
          ) : null}
          <div className="ilist">
            {hs.items.map((g) => (
              <div className="ilist__item" key={g.key}>
                <span className="ilist__mark">
                  <Glyph sev={g.severity} />
                </span>
                <div className="ilist__body">
                  <span className="ilist__title">
                    <Segments segments={[g.drill]} />
                    {g.raw_key ? <span className="mono faint">{g.raw_key}</span> : null}
                  </span>
                  <span className="ilist__meta">
                    {t("hs.apps", { n: g.applications })} · {g.application_names.slice(0, 3).join(sep)}
                    {g.application_names.length > 3 ? " …" : ""}
                  </span>
                </div>
                <span className="ilist__aside">
                  <span className="num">{t("hs.todo", { n: g.to_do })}</span>
                  <span title={`${t("hs.weeks")}：${g.history.join(" / ")}`} aria-label={`${t("hs.weeks")} ${g.history.join(", ")}`}>
                    <MiniBars values={g.history} />
                  </span>
                  {g.is_new ? <span className="delta delta--worse">{t("hs.new")}</span> : <Delta value={g.delta} worseWhenUp />}
                </span>
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  );
}

const ANOMALY_MARK: Record<AnomalyKind, [IconName, string]> = {
  failed: ["xcircle", "bad"],
  parse: ["filex", "bad"],
  incomplete: ["warning", "warn"],
  stale: ["clock", "muted"],
};

function AnomalyCard({ data }: { data: Overview | undefined }) {
  const { t, lang } = useI18n();
  const an = data?.run_anomalies;
  return (
    <section className="card insight" aria-labelledby="anTitle">
      <div className="card__head">
        <h2 id="anTitle">{t("an.title")}</h2>
        <Link className="link" to="/findings?view=runs">
          {t("an.open")}
          <Icon name="chevron" />
        </Link>
      </div>
      {!an || !an.items.length ? (
        <EmptyState title={t("an.empty")} />
      ) : (
        <>
          {an.lead ? (
            <p className="verdict">
              <Segments segments={an.lead.segments} /> <Cites citations={an.lead.citations} />
            </p>
          ) : null}
          <div className="ilist">
            {an.items.map((x, i) => {
              const [icon, tone] = ANOMALY_MARK[x.kind];
              return (
                <div className="ilist__item" key={`${x.application.id}-${x.pipeline}-${x.kind}-${i}`}>
                  <span className={`ilist__mark ilist__mark--${tone}`}>
                    <Icon name={icon} />
                  </span>
                  <div className="ilist__body">
                    <span className="ilist__title">
                      <Segments segments={[{ t: "app", id: x.application.id, label: x.application.name }]} />
                      <span className={`tag${x.kind === "stale" ? "" : x.kind === "incomplete" ? " tag--warn" : " tag--bad"}`}>{t(`an.k.${x.kind}`)}</span>
                    </span>
                    <p className="ilist__text">{x.reason}</p>
                    <span className="ilist__meta">
                      {x.pipeline.toUpperCase()} · {x.workflow} · {fmtDateTime(x.at, lang)}
                    </span>
                  </div>
                  <span className="ilist__aside">
                    {x.run ? (
                      <Link className="link" to={`/findings/runs/${x.run.id}`}>
                        {t("an.detail")}
                        <Icon name="chevron" />
                      </Link>
                    ) : (
                      <Link className="link" to={`/findings?view=runs#runs-${x.application.id}`}>
                        {t("an.runs")}
                        <Icon name="chevron" />
                      </Link>
                    )}
                  </span>
                </div>
              );
            })}
          </div>
        </>
      )}
    </section>
  );
}
