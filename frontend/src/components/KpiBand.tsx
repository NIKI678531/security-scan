// One KPI band for Overview and Applications (ADR 0024 D10): the original one-row height; Critical, High and
// Medium lead with severity colour, Low / To do / the rest follow quietly. Unknown values show —, never 0.
import type { ReactNode } from "react";

import type { Kpis, Severity } from "../api/types";
import { LEAD_SEVERITIES } from "../api/types";
import { useI18n, type MessageKey } from "../i18n";
import { fmtPct } from "../lib/format";
import { useSevLabel } from "../lib/labels";
import { Delta, Glyph } from "./ui";

export type KpiKey = Severity | "todo" | "due" | "overdue" | "done" | "rate" | "time";

const MINOR_KEY: Record<Exclude<KpiKey, "critical" | "high" | "medium">, MessageKey> = {
  low: "sev.low",
  todo: "kpi.todo",
  due: "kpi.due",
  overdue: "kpi.overdue",
  done: "kpi.done",
  rate: "kpi.rate",
  time: "kpi.time",
};

interface CellProps {
  className: string;
  label: string;
  sev?: Severity;
  value: ReactNode;
  foot?: ReactNode;
  title?: string;
  onClick?: () => void;
}

function Cell({ className, label, sev, value, foot, title, onClick }: CellProps) {
  const inner = (
    <>
      <span className="kpi__label">
        {sev ? <Glyph sev={sev} /> : null}
        {label}
      </span>
      <span className="kpi__value">{value}</span>
      <span className="kpi__foot">{foot}</span>
    </>
  );
  return onClick ? (
    <button className={`kpi ${className}`} type="button" title={title} onClick={onClick}>
      {inner}
    </button>
  ) : (
    <div className={`kpi ${className}`} title={title}>
      {inner}
    </div>
  );
}

export function KpiBand({
  kpis,
  label,
  withDueSoon = false,
  drillable,
  onDrill,
}: {
  kpis: Kpis | null;
  label: string;
  withDueSoon?: boolean;
  drillable: (key: KpiKey) => boolean;
  onDrill: (key: KpiKey) => void;
}) {
  const { t, lang } = useI18n();
  const sevLabel = useSevLabel();
  const minors: Array<Exclude<KpiKey, "critical" | "high" | "medium">> = ["low", "todo", ...(withDueSoon ? (["due"] as const) : []), "overdue", "done", "rate", "time"];
  const cls = `card kband${withDueSoon ? " kband--10" : ""}`;
  const minorClass = (i: number) => `kpi--minor${i ? "" : " kpi--split"}`;
  const click = (key: KpiKey) => (drillable(key) ? () => onDrill(key) : undefined);

  if (!kpis) {
    return (
      <section className={cls} aria-label={label}>
        {LEAD_SEVERITIES.map((s) => (
          <Cell key={s} className={`kpi--sev kpi--${s}`} sev={s} label={sevLabel(s)} value="—" />
        ))}
        {minors.map((k, i) => (
          <Cell key={k} className={minorClass(i)} sev={k === "low" ? "low" : undefined} label={t(MINOR_KEY[k])} value="—" />
        ))}
      </section>
    );
  }
  const p = kpis.previous;
  const sevFoot = (s: Severity) => (
    <>
      <Delta value={kpis[s] - p[s]} worseWhenUp />
      {kpis.overdue_by_severity[s] ? <span className="kpi__od">{t("kpi.od", { n: kpis.overdue_by_severity[s] })}</span> : null}
    </>
  );
  const rate = kpis.remediation_rate;
  const prevRate = p.remediation_rate;
  const time = kpis.remediation_time_per_owner;
  const prevTime = p.remediation_time_per_owner;
  const pp = lang === "zh-CN" ? " 百分点" : " pp";
  const dayUnit = lang === "zh-CN" ? " 天" : " d";

  const minorCell = (k: (typeof minors)[number], i: number) => {
    const base = { className: minorClass(i), label: t(MINOR_KEY[k]), onClick: click(k) };
    switch (k) {
      case "low":
        return <Cell key={k} {...base} sev="low" value={kpis.low} foot={sevFoot("low")} />;
      case "todo":
        return (
          <Cell
            key={k}
            {...base}
            value={kpis.to_do}
            foot={
              <>
                <Delta value={kpis.to_do - kpis.opening} worseWhenUp />
                <span>{t("kpi.vsPrev")}</span>
              </>
            }
          />
        );
      case "due":
        return <Cell key={k} {...base} value={kpis.due_soon ?? "—"} />;
      case "overdue":
        return <Cell key={k} {...base} value={kpis.overdue} foot={<Delta value={kpis.overdue - p.overdue} worseWhenUp />} />;
      case "done":
        return <Cell key={k} {...base} value={kpis.done_in_period} foot={<Delta value={kpis.done_in_period - p.done_in_period} worseWhenUp={false} />} />;
      case "rate":
        return (
          <Cell
            key={k}
            {...base}
            value={fmtPct(rate.rate)}
            title={t("kpi.rateTitle")}
            foot={
              <>
                <span className="num">
                  {rate.done} / {rate.denominator}
                </span>
                {rate.rate !== null && prevRate.rate !== null ? <Delta value={(rate.rate - prevRate.rate) * 100} worseWhenUp={false} unit={pp} /> : null}
              </>
            }
          />
        );
      case "time":
        return (
          <Cell
            key={k}
            {...base}
            value={
              time.per_owner_days === null ? (
                "—"
              ) : (
                <>
                  {time.per_owner_days}
                  <small>{t("kpi.days")}</small>
                </>
              )
            }
            title={time.owners ? t("kpi.timeTitle", { n: time.done, p: time.owners, d: time.total_days }) : t("kpi.noSample")}
            foot={
              <>
                {time.owners ? <span>{t("kpi.people", { n: time.owners })}</span> : null}
                {time.per_owner_days !== null && prevTime.per_owner_days !== null ? (
                  // More Done Findings raise this number, so its change carries no good / bad colour.
                  <Delta value={time.per_owner_days - prevTime.per_owner_days} worseWhenUp={null} unit={dayUnit} />
                ) : null}
              </>
            }
          />
        );
    }
  };

  return (
    <section className={cls} aria-label={label}>
      {LEAD_SEVERITIES.map((s) => (
        <Cell key={s} className={`kpi--sev kpi--${s}`} sev={s} label={sevLabel(s)} value={kpis[s]} foot={sevFoot(s)} onClick={click(s)} />
      ))}
      {minors.map((k, i) => minorCell(k, i))}
    </section>
  );
}
