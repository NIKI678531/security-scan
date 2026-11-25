// Findings filter card (Spec 0011 round 5, Spec 0014): row 1 = page band (Application multi-select) + SLA state;
// row 2 = search, quick views, clear, more filters, bulk Priority and bulk SLA; 「更多筛选」 adds scan type, workflow
// and discovered. A quick view also picks the columns: overdue / due soon → To do, recently Done → Done.
import { useEffect, useState } from "react";

import { Icon } from "../../components/Icon";
import { PageFilters } from "../../components/PageFilters";
import { useI18n } from "../../i18n";
import { filterDefaults, listActive, type ListFilterState, type PageFilterState } from "../../lib/filters";

const PRESETS = ["all", "ch", "overdue", "due", "done"] as const;
const KINDS = ["dep", "code", "ai", "secret", "config", "dast", "pentest"] as const;

export function FindingsFilterCard({
  filter,
  list,
  onFilter,
  onList,
  onBoth,
  onClear,
  canBulkSla,
  onBulkSla,
  canBulkPriority,
  onBulkPriority,
}: {
  filter: PageFilterState;
  list: ListFilterState;
  onFilter: (next: PageFilterState) => void;
  onList: (next: ListFilterState) => void;
  /** Band and list together in one URL update (two separate updates would each start from the old URL). */
  onBoth: (filter: PageFilterState, list: ListFilterState) => void;
  onClear: () => void;
  canBulkSla: boolean;
  onBulkSla: () => void;
  canBulkPriority: boolean;
  onBulkPriority: () => void;
}) {
  const { t } = useI18n();
  const [more, setMore] = useState(list.scan !== "all" || list.wf !== "all" || list.found !== "all");
  const [q, setQ] = useState(list.q);
  useEffect(() => setQ(list.q), [list.q]);
  useEffect(() => {
    if (q === list.q) return;
    const timer = window.setTimeout(() => onList({ ...list, q }), 250);
    return () => window.clearTimeout(timer);
  }, [q, list, onList]);

  const moreCount = [list.scan, list.wf, list.found].filter((v) => v !== "all").length;
  const active = listActive(list) || JSON.stringify(filter) !== JSON.stringify(filterDefaults("findings"));
  const sel = (id: string, key: "sla" | "scan" | "wf" | "found", label: string, options: Array<[string, string]>) => (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select className="select" id={id} value={list[key]} onChange={(e) => onList({ ...list, [key]: e.target.value, preset: "all" })}>
        {options.map(([v, l]) => (
          <option key={v} value={v}>
            {l}
          </option>
        ))}
      </select>
    </div>
  );

  const field = sel("ffSla", "sla", t("ff.sla"), [
    ["all", t("sla.all")],
    ["overdue", t("sla.overdue")],
    ["due", t("sla.due")],
    ["track", t("sla.track")],
  ]);
  const rows = (
    <>
      <div className="filters__row" role="search">
        <span className="search">
          <Icon name="search" />
          <label className="sr-only" htmlFor="ffQ">
            {t("ff.search")}
          </label>
          <input className="input" id="ffQ" value={q} placeholder={t("ff.search")} onChange={(e) => setQ(e.target.value)} />
        </span>
        <div className="filters__tools">
          <div className="presets" role="group" aria-label={t("ff.presets")}>
            {PRESETS.map((p) => (
              <button
                key={p}
                className="chip"
                type="button"
                aria-pressed={list.preset === p}
                onClick={() =>
                  onBoth({ ...filter, state: p === "done" ? "done" : p === "overdue" || p === "due" ? "to_do" : "all" }, { ...list, preset: p, sla: "all" })
                }
              >
                {t(`preset.${p}`)}
              </button>
            ))}
          </div>
          {active ? (
            <button className="btn btn--ghost" type="button" onClick={onClear}>
              {t("ff.clear")}
            </button>
          ) : null}
          <button className="btn" type="button" aria-expanded={more} aria-controls="ffMore" onClick={() => setMore((m) => !m)}>
            {t("ff.more")}
            {moreCount ? <span className="fbar__badge">{moreCount}</span> : null}
          </button>
          {canBulkPriority ? (
            <button className="btn" type="button" onClick={onBulkPriority}>
              <Icon name="prio" />
              {t("prb.open")}
            </button>
          ) : null}
          {canBulkSla ? (
            <button className="btn" type="button" onClick={onBulkSla}>
              <Icon name="clock" />
              {t("slab.open")}
            </button>
          ) : null}
        </div>
      </div>
      {more ? (
        <div className="filters__more" id="ffMore">
          {sel("ffScan", "scan", t("ff.scan"), [["all", t("ff.allScan")], ...KINDS.map((k): [string, string] => [k, t(`kind.${k}`)])])}
          {sel("ffWf", "wf", t("ff.wf"), [
            ["all", t("ff.allWf")],
            ["ci", "CI"],
            ["uat", "UAT"],
            ["cd", "CD"],
            ["manual", t("src.manual")],
          ])}
          {sel("ffDate", "found", t("ff.date"), [
            ["all", t("ff.d.all")],
            ["30", t("ff.d.30")],
            ["90", t("ff.d.90")],
            ["180", t("ff.d.180")],
          ])}
        </div>
      ) : null}
    </>
  );

  return (
    <PageFilters
      multi
      scopePage="findings"
      value={filter}
      onChange={(next) => (list.preset !== "all" ? onBoth(next, { ...list, preset: "all" }) : onFilter(next))}
      extraField={field}
      extraRows={rows}
    />
  );
}
