// Reports & Audit (Spec 0011 §Reports & Audit): 「报告 / 审计」 views on one 12-column grid with 8 : 4 rows.
// Report view: page filter, period comparison and remediation pace, CSV / PDF in the page head (audited,
// no snapshot). Audit view: its own filters, the append-only event table and activity charts.
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { apiDownload } from "../api/client";
import { useAuditEvents, useReports } from "../api/hooks";
import type { AuditCategory, AuditView, KpiValues, Severity } from "../api/types";
import { SEVERITIES } from "../api/types";
import { Icon } from "../components/Icon";
import { PageFilters } from "../components/PageFilters";
import { useToast } from "../components/toast";
import { Avatar, DataUpdated, Delta, EmptyState, Glyph, PageHead, Seg } from "../components/ui";
import { useI18n, type MessageKey } from "../i18n";
import { filterQuery, readPageFilter, rememberSearch, writePageFilter, type PageFilterState } from "../lib/filters";
import { fmtDate, fmtDateTime, fmtPct, fmtShort, hkToday } from "../lib/format";
import { useSevLabel } from "../lib/labels";
import { useRefreshState } from "../lib/useRefreshState";

type Tab = "reports" | "audit";
const CATS: AuditCategory[] = ["access", "work", "package", "export", "notify", "replay"];

export default function ReportsPage() {
  const { t } = useI18n();
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const tab: Tab = params.get("tab") === "audit" ? "audit" : "reports";
  const filter = readPageFilter("reports", params);
  const query = filterQuery("reports", filter);
  const reports = useReports(query, tab === "reports");
  const audit = useAuditState(tab === "audit");
  const reportsRefresh = useRefreshState(reports);
  const auditRefresh = useRefreshState(audit.query);
  const refresh = tab === "audit" ? auditRefresh : reportsRefresh;
  useEffect(() => rememberSearch("reports", params.toString()), [params]);

  const setTab = (next: Tab) => {
    const p = new URLSearchParams(params);
    if (next === "audit") p.set("tab", "audit");
    else p.delete("tab");
    setParams(p);
  };
  const setFilter = (next: PageFilterState) => setParams(writePageFilter("reports", next, new URLSearchParams(params)));
  async function exportFile(format: "csv" | "pdf") {
    await apiDownload("/api/reports/export", { ...query, format }, `sscc-report-${hkToday()}.${format}`);
    toast(t("rp.saved"), t("rp.savedSub"));
  }

  const head = (
    <>
      <DataUpdated at={tab === "audit" ? audit.query.data?.data_updated_at : reports.data?.data_updated_at} failedSince={refresh.failedSince} />
      <Seg<Tab>
        label={t("page.reports")}
        size="lg"
        value={tab}
        onChange={setTab}
        options={[
          { value: "reports", label: t("rp.reports") },
          { value: "audit", label: t("rp.audit") },
        ]}
      />
      {tab === "reports" ? (
        <>
          <button className="btn" type="button" onClick={() => void exportFile("csv")}>
            <Icon name="download" />
            {t("rp.csv")}
          </button>
          <button className="btn btn--primary" type="button" onClick={() => void exportFile("pdf")}>
            <Icon name="download" />
            {t("rp.pdf")}
          </button>
        </>
      ) : null}
    </>
  );

  return (
    <div className="page">
      <PageHead title={t("page.reports")} actions={head} />
      {tab === "reports" ? (
        <>
          <PageFilters value={filter} onChange={setFilter} />
          <div className="rp-grid">
            <CompareCard current={reports.data?.current ?? null} previous={reports.data?.previous ?? null} state={filter.state} />
            <PaceCard current={reports.data?.current ?? null} previous={reports.data?.previous ?? null} />
          </div>
        </>
      ) : (
        <AuditTab state={audit} />
      )}
    </div>
  );
}

function Stack({ m, prev, label }: { m: KpiValues | null; prev: boolean; label: string }) {
  const sevLabel = useSevLabel();
  const { lang } = useI18n();
  if (!m) return <span className="faint">—</span>;
  const total = m.to_do || 1;
  let x = 0;
  const sep = lang === "zh-CN" ? "：" : ": ";
  const id = prev ? "cc-p" : "cc-c";
  return (
    <svg role="img" aria-label={`${label}${sep}${SEVERITIES.map((s) => `${sevLabel(s)} ${m[s]}`).join(", ")}`}>
      <defs>
        <clipPath id={id}>
          <rect width="100%" height="16" rx="4" />
        </clipPath>
      </defs>
      <rect className="comp__track" width="100%" height="16" rx="4" />
      <g clipPath={`url(#${id})`}>
        {SEVERITIES.map((s) => {
          const w = (m[s] / total) * 100;
          const rect = m[s] ? (
            <rect key={s} className={`seg-${s}${prev ? " is-prev" : ""}`} x={`${x.toFixed(2)}%`} y="0" width={`${w.toFixed(2)}%`} height="16" data-tip={`${sevLabel(s)} · ${label}\n${m[s]} / ${m.to_do}`} />
          ) : null;
          x += w;
          return rect;
        })}
      </g>
    </svg>
  );
}

function pctLen(v: number, max: number): string {
  return `${(2 + (max ? v / max : 0) * 96).toFixed(2)}%`;
}

function CompareCard({ current: m, previous: p, state }: { current: KpiValues | null; previous: KpiValues | null; state: string }) {
  const { t } = useI18n();
  const sevLabel = useSevLabel();
  const showTodo = state !== "done";
  const showDone = state !== "to_do";
  const rows: Array<[MessageKey, keyof KpiValues, boolean]> = [
    ["rp.m.todo", "to_do", true],
    ["rp.m.overdue", "overdue", true],
    ["rp.m.new", "new", true],
    ["rp.m.done", "done_in_period", false],
  ];
  const visible = rows.filter(([, key]) => (key === "to_do" || key === "overdue" ? showTodo : key === "done_in_period" ? showDone : true));
  const num = (k: KpiValues | null, key: keyof KpiValues): number | null => {
    if (!k) return null;
    const v = k[key];
    return typeof v === "number" ? v : null;
  };
  const max = m ? Math.max(1, ...visible.flatMap(([, key]) => [num(m, key) ?? 0, num(p, key) ?? 0])) : 1;
  return (
    <section className="card span-8" aria-labelledby="rcTitle">
      <div className="card__head">
        <h2 id="rcTitle">{t("rp.compare")}</h2>
        <div className="rp-legend">
          <span className="rp-legend__item">
            <svg viewBox="0 0 16 10" aria-hidden="true">
              <circle className="dumb__p" cx="8" cy="5" r="4" />
            </svg>
            {t("rp.previous")}
          </span>
          <span className="rp-legend__item">
            <svg viewBox="0 0 16 10" aria-hidden="true">
              <circle className="dumb__c" cx="8" cy="5" r="4.5" />
            </svg>
            {t("rp.current")}
          </span>
        </div>
      </div>
      {showTodo ? (
        <div className="rp-sec">
          <div className="rp-sec__head">
            <span className="rp-sec__title">{t("rp.comp")}</span>
          </div>
          <div className="comp">
            <span className="comp__label">{t("rp.current")}</span>
            <Stack m={m} prev={false} label={t("rp.current")} />
            <span className="comp__total">{m ? m.to_do : "—"}</span>
            <span className="comp__label">{t("rp.previous")}</span>
            <Stack m={p} prev label={t("rp.previous")} />
            <span className="comp__total">{p ? p.to_do : "—"}</span>
          </div>
          <div className="sevstats">
            {SEVERITIES.map((s: Severity) => (
              <div className="sevstat" key={s}>
                <span className="sevstat__label">
                  <Glyph sev={s} />
                  {sevLabel(s)}
                </span>
                <span className="sevstat__val">
                  {m ? m[s] : "—"}
                  <small>{t("rp.prevV", { v: p ? p[s] : "—" })}</small>
                  {m && p ? <Delta value={m[s] - p[s]} worseWhenUp /> : null}
                </span>
              </div>
            ))}
          </div>
        </div>
      ) : null}
      <div className="rp-sec">
        <div className="rp-sec__head">
          <span className="rp-sec__title">{t("rp.flow")}</span>
        </div>
        <div className="dumb" role="table" aria-label={t("rp.flow")}>
          <span className="dumb__h" role="columnheader">
            {t("rp.metric")}
          </span>
          <span className="dumb__h r" role="columnheader">
            {t("rp.previous")}
          </span>
          <span className="dumb__h" aria-hidden="true" />
          <span className="dumb__h r" role="columnheader">
            {t("rp.current")}
          </span>
          <span className="dumb__h r" role="columnheader">
            {t("rp.change")}
          </span>
          {visible.map(([label, key, worse]) => {
            const c = num(m, key);
            const q = num(p, key);
            return (
              <div className="dumb__row" role="row" key={key}>
                <span className="dumb__name" role="cell">
                  {t(label)}
                </span>
                <span className="dumb__prev" role="cell">
                  {q ?? "—"}
                </span>
                <span className="dumb__track" aria-hidden="true">
                  {c !== null && q !== null ? (
                    <svg data-tip={`${t(label)}\n${t("rp.previous")} ${q} → ${t("rp.current")} ${c}`}>
                      <line className="dumb__base" x1="0" x2="100%" y1="12" y2="12" />
                      <line className="dumb__link" x1={pctLen(q, max)} x2={pctLen(c, max)} y1="12" y2="12" />
                      <circle className="dumb__p" cx={pctLen(q, max)} cy="12" r="5" />
                      <circle className="dumb__c" cx={pctLen(c, max)} cy="12" r="6" />
                    </svg>
                  ) : null}
                </span>
                <span className="dumb__cur" role="cell">
                  {c ?? "—"}
                </span>
                <span className="dumb__delta" role="cell">
                  {c !== null && q !== null ? <Delta value={c - q} worseWhenUp={worse} /> : null}
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}

function PaceCard({ current: m, previous: p }: { current: KpiValues | null; previous: KpiValues | null }) {
  const { t } = useI18n();
  const rate = m?.remediation_rate.rate ?? null;
  const prate = p?.remediation_rate.rate ?? null;
  const po = m?.remediation_time_per_owner.per_owner_days ?? null;
  const ppo = p?.remediation_time_per_owner.per_owner_days ?? null;
  const pp = ` ${t("rp.pp")}`;
  return (
    <section className="card span-4" aria-labelledby="rpTitle">
      <div className="card__head">
        <h2 id="rpTitle">{t("rp.pace")}</h2>
      </div>
      <div className="pace">
        <span className="pace__label">{t("rp.rate")}</span>
        <div className="pace__row">
          <span className={`pace__val${rate === null ? " is-na" : ""}`}>{fmtPct(rate)}</span>
          <span className="pace__prev">
            {t("rp.prevV", { v: fmtPct(prate) })} {rate !== null && prate !== null ? <Delta value={(rate - prate) * 100} worseWhenUp={false} unit={pp} /> : null}
          </span>
        </div>
        {rate !== null ? (
          <svg className="meter" role="img" aria-label={`${t("rp.rate")} ${fmtPct(rate)} · ${t("rp.prevV", { v: fmtPct(prate) })}`}>
            <rect className="meter__track" y="2" width="100%" height="10" rx="5" />
            <rect className="meter__fill" y="2" width={`${(Math.min(rate, 1) * 100).toFixed(2)}%`} height="10" rx="5" />
            {prate !== null ? (
              <line className="meter__tick" x1={`${(Math.min(prate, 1) * 100).toFixed(2)}%`} x2={`${(Math.min(prate, 1) * 100).toFixed(2)}%`} y1="0" y2="14" data-tip={t("rp.prevV", { v: fmtPct(prate) })} />
            ) : null}
          </svg>
        ) : null}
        <dl className="pace__facts">
          <div>
            <dt>{t("kpi.done")}</dt>
            <dd>{m ? m.done_in_period : "—"}</dd>
          </div>
          <div>
            <dt>{t("rp.f.opening")}</dt>
            <dd>{m ? m.opening : "—"}</dd>
          </div>
          <div>
            <dt>{t("rp.m.new")}</dt>
            <dd>{m ? m.new : "—"}</dd>
          </div>
        </dl>
      </div>
      <div className="pace">
        <span className="pace__label">{t("rp.time")}</span>
        <div className="pace__row">
          <span className={`pace__val${po === null ? " is-na" : ""}`}>
            {po === null ? (
              "—"
            ) : (
              <>
                {po}
                <small>{t("kpi.days")}</small>
              </>
            )}
          </span>
          <span className="pace__prev">
            {t("rp.prevV", { v: ppo === null ? "—" : `${ppo} ${t("kpi.days")}` })} {po !== null && ppo !== null ? <Delta value={po - ppo} worseWhenUp={null} /> : null}
          </span>
        </div>
        {po === null || !m ? (
          <span className="pace__prev">{t(m ? "rp.noDone" : "rp.na")}</span>
        ) : (
          <dl className="pace__facts">
            <div>
              <dt>{t("rp.f.owners")}</dt>
              <dd>{m.remediation_time_per_owner.owners}</dd>
            </div>
            <div>
              <dt>{t("rp.f.days")}</dt>
              <dd>{m.remediation_time_per_owner.total_days}</dd>
            </div>
            <div>
              <dt>{t("kpi.done")}</dt>
              <dd>{m.done_in_period}</dd>
            </div>
          </dl>
        )}
      </div>
    </section>
  );
}

// ------------------------------------------------------------------ audit view

/** Audit filters and query live with the page so the head's 「数据更新」 badge follows whichever tab is shown. */
function useAuditState(enabled: boolean) {
  const [days, setDays] = useState("14");
  const [actor, setActor] = useState("all");
  const [cat, setCat] = useState("all");
  const [q, setQ] = useState("");
  const [needle, setNeedle] = useState("");
  const [limit, setLimit] = useState(12);
  useEffect(() => {
    const timer = window.setTimeout(() => setNeedle(q), 200);
    return () => window.clearTimeout(timer);
  }, [q]);
  useEffect(() => setLimit(12), [days, actor, cat, needle]);
  const query = useAuditEvents({ days, actor: actor === "all" ? undefined : actor, category: cat === "all" ? undefined : cat, q: needle || undefined, limit }, enabled);
  return { days, setDays, actor, setActor, cat, setCat, q, setQ, setLimit, query };
}

function AuditTab({ state }: { state: ReturnType<typeof useAuditState> }) {
  const { t } = useI18n();
  const { days, setDays, actor, setActor, cat, setCat, q, setQ, setLimit } = state;
  const data = state.query.data;
  const sel = (id: string, label: string, value: string, onChange: (v: string) => void, options: Array<[string, string]>) => (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select className="select" id={id} value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map(([v, l]) => (
          <option key={v} value={v}>
            {l}
          </option>
        ))}
      </select>
    </div>
  );
  return (
    <>
      <section className="filters" aria-label={t("rp.audit")}>
        {sel("af-days", t("au.days"), days, setDays, [
          ["7", t("au.d.7")],
          ["14", t("au.d.14")],
          ["30", t("au.d.30")],
        ])}
        {sel("af-actor", t("au.actor"), actor, setActor, [["all", t("au.allActors")], ...(data?.actors ?? []).map((a): [string, string] => [a.oid, a.name])])}
        {sel("af-cat", t("au.cat"), cat, setCat, [["all", t("au.allCats")], ...CATS.map((c): [string, string] => [c, t(`au.cat.${c}`)])])}
        <div className="field field--wide">
          <label htmlFor="afQ">{t("au.th.what")}</label>
          <span className="search">
            <Icon name="search" />
            <input className="input" id="afQ" value={q} placeholder={t("au.search")} onChange={(e) => setQ(e.target.value)} />
          </span>
        </div>
      </section>
      <div className="rp-grid">
        <AuditTable data={data} onMore={() => setLimit((n) => n + 12)} />
        <ActivityCard data={data} days={days} />
      </div>
    </>
  );
}

function AuditTable({ data, onMore }: { data: AuditView | undefined; onMore: () => void }) {
  const { t, lang } = useI18n();
  const items = data?.items ?? [];
  return (
    <section className="card span-8" aria-labelledby="aeTitle">
      <div className="card__head">
        <h2 id="aeTitle">{t("rp.events")}</h2>
      </div>
      <div className="card__body card__body--flush">
        {items.length ? (
          <div className="table-wrap">
            <table className="table audit-t">
              <thead>
                <tr>
                  <th>{t("au.th.time")}</th>
                  <th>{t("au.th.actor")}</th>
                  <th>{t("au.th.cat")}</th>
                  <th>{t("au.th.what")}</th>
                  <th>{t("au.th.id")}</th>
                </tr>
              </thead>
              <tbody>
                {items.map((e) => {
                  const system = e.actor.role === "system" || e.actor.role === "none";
                  return (
                    <tr key={e.id}>
                      <td className="num muted">{fmtDateTime(e.at, lang)}</td>
                      <td>
                        <span className="who">
                          {system ? (
                            <span className="avatar">
                              <Icon name={e.actor.role === "system" ? "refresh" : "lock"} />
                            </span>
                          ) : (
                            <Avatar name={e.actor.name} />
                          )}
                          <span className="cell-title">
                            <strong>{e.actor.name}</strong>
                            <span>{e.role_label}</span>
                          </span>
                        </span>
                      </td>
                      <td>
                        <span className={`tag tag--cat-${e.category}`}>{t(`au.cat.${e.category}`)}</span>
                      </td>
                      <td className="what">
                        {e.summary}
                        {e.application ? <span>{e.application.name}</span> : null}
                      </td>
                      <td className="mono faint">{e.key}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title={t("au.empty")} />
        )}
      </div>
      <div className="audit-foot">
        <span className="num">{t("au.count", { n: data?.total ?? 0 })}</span>
        {data && data.total > items.length ? (
          <button className="btn btn--sm" type="button" onClick={onMore}>
            {t("au.more", { n: Math.min(12, data.total - items.length) })}
          </button>
        ) : null}
      </div>
    </section>
  );
}

function DailyColumns({ data }: { data: AuditView }) {
  const { t, lang } = useI18n();
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(320);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry) setWidth(Math.max(200, Math.round(entry.contentRect.width)));
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  const days = data.by_day;
  const W = width;
  const H = 150;
  const gut = 24;
  const base = 122;
  const top = 12;
  const n = days.length;
  const mx = Math.max(1, ...days.map((d) => d.total));
  const nice = mx <= 4 ? 4 : Math.ceil(mx / 2) * 2;
  const band = (W - gut) / Math.max(1, n);
  const cw = Math.min(24, Math.max(4, band * 0.62));
  const r = Math.min(4, cw / 2);
  const y = (v: number) => base - (v / nice) * (base - top);
  const idx = n <= 7 ? days.map((_, i) => i) : [0, Math.floor((n - 1) / 2), n - 1];
  return (
    <div className="chart" ref={box}>
      <svg className="cols" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t("au.byDay")}>
        {[0, nice / 2, nice].map((v) => (
          <g key={v}>
            <line className={v ? "cols__grid" : "cols__base"} x1={gut} x2={W} y1={y(v)} y2={y(v)} />
            <text x="0" y={y(v) + 4}>
              {v}
            </text>
          </g>
        ))}
        {days.map((d, i) => {
          const x = gut + band * i + (band - cw) / 2;
          const yy = y(d.total);
          const tip = [t("au.dayTip", { d: fmtDate(d.date, lang), n: d.total }), ...Object.entries(d.by_category).map(([c, v]) => `${t(`au.cat.${c as AuditCategory}`)} ${v}`)].join("\n");
          return (
            <g key={d.date}>
              <rect className="cols__hit" x={gut + band * i} y={top} width={band} height={base - top} data-tip={tip} tabIndex={0} />
              {d.total ? (
                <path
                  className={`cols__bar${i === n - 1 ? " is-today" : ""}`}
                  d={`M${x} ${base}V${yy + r}Q${x} ${yy} ${x + r} ${yy}H${x + cw - r}Q${x + cw} ${yy} ${x + cw} ${yy + r}V${base}Z`}
                />
              ) : null}
            </g>
          );
        })}
        {idx.map((i) => {
          const d = days[i];
          return d ? (
            <text key={d.date} x={gut + band * i + band / 2} y={H - 10} textAnchor="middle">
              {fmtShort(d.date, lang)}
            </text>
          ) : null;
        })}
      </svg>
    </div>
  );
}

function ActivityCard({ data, days }: { data: AuditView | undefined; days: string }) {
  const { t, lang } = useI18n();
  const cats = CATS.map((c) => ({ c, n: data?.by_category[c] ?? 0 }))
    .filter((x) => x.n)
    .sort((a, b) => b.n - a.n);
  const mx = cats[0]?.n ?? 1;
  return (
    <section className="card span-4" aria-labelledby="acTitle">
      <div className="card__head">
        <h2 id="acTitle">{t("rp.activity")}</h2>
      </div>
      <div className="act">
        <div className="act__total">
          <b>{data?.total ?? 0}</b>
          {t("au.total")} · {t(`au.d.${days as "7" | "14" | "30"}`)}
        </div>
        <span className="rp-sec__title">{t("au.byDay")}</span>
        {data ? <DailyColumns data={data} /> : null}
        <details className="data-table-toggle">
          <summary>{t("rp.table")}</summary>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>{t("au.th.time")}</th>
                  <th className="r">{t("au.byDay")}</th>
                </tr>
              </thead>
              <tbody>
                {[...(data?.by_day ?? [])].reverse().map((d) => (
                  <tr key={d.date}>
                    <td className="num">{fmtDate(d.date, lang)}</td>
                    <td className="r num">{d.total}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </div>
      <div className="rp-sec">
        <span className="rp-sec__title">{t("au.byCat")}</span>
        <div className="hbars">
          {cats.length ? (
            cats.map((x) => (
              <div className="hbars__row" key={x.c}>
                <span>{t(`au.cat.${x.c}`)}</span>
                <svg aria-hidden="true">
                  <rect className="hbars__track" width="100%" height="8" rx="4" />
                  <rect className="hbars__fill" width={`${((x.n / mx) * 100).toFixed(2)}%`} height="8" rx="4" />
                </svg>
                <b>{x.n}</b>
              </div>
            ))
          ) : (
            <span className="muted">{t("au.empty")}</span>
          )}
        </div>
      </div>
    </section>
  );
}
