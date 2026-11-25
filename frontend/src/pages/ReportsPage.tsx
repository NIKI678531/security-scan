// Reports (Spec 0011 §Reports, ADR 0035): page filter, period comparison and remediation pace on one 12-column grid
// with 8 : 4 rows; CSV / PDF in the page head (audited, no snapshot). Round 11 removed the 「审计」 view.
import { useEffect } from "react";
import { useSearchParams } from "react-router-dom";

import { apiDownload } from "../api/client";
import { useReports } from "../api/hooks";
import type { KpiValues, Severity } from "../api/types";
import { SEVERITIES } from "../api/types";
import { Icon } from "../components/Icon";
import { PageFilters } from "../components/PageFilters";
import { useToast } from "../components/toast";
import { DataUpdated, Delta, Glyph, PageHead } from "../components/ui";
import { useI18n, type MessageKey } from "../i18n";
import { filterQuery, readPageFilter, rememberSearch, writePageFilter, type PageFilterState } from "../lib/filters";
import { fmtPct, hkToday } from "../lib/format";
import { useSevLabel } from "../lib/labels";
import { useRefreshState } from "../lib/useRefreshState";

export default function ReportsPage() {
  const { t } = useI18n();
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const filter = readPageFilter("reports", params);
  const query = filterQuery("reports", filter);
  const reports = useReports(query, true);
  const refresh = useRefreshState(reports);
  useEffect(() => rememberSearch("reports", params.toString()), [params]);

  const setFilter = (next: PageFilterState) => setParams(writePageFilter("reports", next, new URLSearchParams(params)));
  async function exportFile(format: "csv" | "pdf") {
    await apiDownload("/api/reports/export", { ...query, format }, `sscc-report-${hkToday()}.${format}`);
    toast(t("rp.saved"), t("rp.savedSub"));
  }

  return (
    <div className="page">
      <PageHead
        title={t("page.reports")}
        actions={
          <>
            <DataUpdated at={reports.data?.data_updated_at} failedSince={refresh.failedSince} />
            <button className="btn" type="button" onClick={() => void exportFile("csv")}>
              <Icon name="download" />
              {t("rp.csv")}
            </button>
            <button className="btn btn--primary" type="button" onClick={() => void exportFile("pdf")}>
              <Icon name="download" />
              {t("rp.pdf")}
            </button>
          </>
        }
      />
      <PageFilters scopePage="reports" value={filter} onChange={setFilter} />
      <div className="rp-grid">
        <CompareCard current={reports.data?.current ?? null} previous={reports.data?.previous ?? null} state={filter.state} />
        <PaceCard current={reports.data?.current ?? null} previous={reports.data?.previous ?? null} />
      </div>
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
