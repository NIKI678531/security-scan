// Findings filter card (Spec 0011 round 5): row 1 = page band + SLA state; row 2 = search, quick views, clear,
// more filters, bulk SLA; 「更多筛选」 adds scan type, workflow and discovered.
import { useEffect, useState } from "react";

import { Icon } from "../../components/Icon";
import { PageFilters } from "../../components/PageFilters";
import { useI18n } from "../../i18n";
import { filterDefaults, listActive, type ListFilterState, type PageFilterState } from "../../lib/filters";

const PRESETS = ["all", "ch", "overdue", "due", "done"] as const;
const KINDS = ["dep", "code", "ai", "secret", "config", "dast"] as const;

export function FindingsFilterCard({
  filter,
  list,
  onFilter,
  onList,
  onClear,
  canBulkSla,
  onBulkSla,
}: {
  filter: PageFilterState;
  list: ListFilterState;
  onFilter: (next: PageFilterState) => void;
  onList: (next: ListFilterState) => void;
  onClear: () => void;
  canBulkSla: boolean;
  onBulkSla: () => void;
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
                onClick={() => {
                  onList({ ...list, preset: p, sla: "all" });
                  onFilter({ ...filter, state: p === "done" ? "done" : "to_do" });
                }}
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
      value={filter}
      onChange={(next) => {
        onFilter(next);
        if (list.preset !== "all") onList({ ...list, preset: "all" });
      }}
      extraField={field}
      extraRows={rows}
    />
  );
}
