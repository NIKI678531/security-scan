// Applications (Spec 0010 §Applications, Spec 0011 §Applications): page filter (multi-select Applications),
// KPI band summing the applied Applications, the remediation board, the Application list and 集中整改机会.
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { useDashboard, useScope } from "../api/hooks";
import type { AppHeader, BoardCard, Segment, Severity } from "../api/types";
import { SEVERITIES } from "../api/types";
import { useMeRequired } from "../auth/context";
import { KpiBand, type KpiKey } from "../components/KpiBand";
import { NarrativeProvider } from "../components/Narrative";
import { PageFilters } from "../components/PageFilters";
import { DataUpdated, PageHead } from "../components/ui";
import { useI18n } from "../i18n";
import { filterQuery, findingsDrillHref, readPageFilter, rememberSearch, writePageFilter, type PageFilterState } from "../lib/filters";
import { useRefreshState } from "../lib/useRefreshState";
import { BoardCardView, type BoardFilter } from "./applications/Board";
import { AppsTable, OpportunitiesCard, PackageModal } from "./applications/Parts";
import { allSevs, useDefaultOpen } from "./applications/boardState";

export default function ApplicationsPage() {
  const { t, lang } = useI18n();
  const me = useMeRequired();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const filter = readPageFilter("applications", params);
  const query = filterQuery("applications", filter);
  const dash = useDashboard(query);
  const scope = useScope();
  const refresh = useRefreshState(dash);
  const [boardFilter, setBoardFilter] = useState<BoardFilter>({ sevs: allSevs(true), overdue: false });
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [todoOpen, setTodoOpen] = useState<Record<string, boolean>>({});
  const [pkg, setPkg] = useState<{ app: AppHeader; cards: BoardCard[] } | null>(null);
  const data = dash.data;
  const sections = data?.sections ?? [];
  const [open, setOpen] = useDefaultOpen(sections, false);

  useEffect(() => rememberSearch("applications", params.toString()), [params]);
  const setFilter = (next: PageFilterState) => {
    setParams(writePageFilter("applications", next, new URLSearchParams(params)));
    setSelected(new Set());
    setTodoOpen({});
  };

  const actions = {
    openApp: (id: string) => navigate(`/applications/${encodeURIComponent(id)}`),
    drill: (seg: Extract<Segment, { t: "query" }>) => {
      if (me.pages.includes("findings")) navigate(seg.kind ? findingsDrillHref(filter, {}, { scan: seg.kind }) : findingsDrillHref(filter, {}, { q: seg.q }));
    },
  };

  const applied = data?.applied;
  const sep = lang === "zh-CN" ? "、" : ", ";
  const suffix =
    applied && applied.count === 1 && applied.names[0]
      ? ` · ${applied.names[0]}`
      : applied && applied.count < applied.scope_total
        ? ` · ${t("ms.n", { n: applied.count })}`
        : "";
  const label = `${t(me.active_role === "application_owner" ? "ov.titleOwner" : "ov.title")}${suffix}`;

  const drill = (key: KpiKey) => {
    if (SEVERITIES.includes(key as Severity)) setBoardFilter({ sevs: { ...allSevs(false), [key]: true }, overdue: false });
    else if (key === "overdue") setBoardFilter({ sevs: allSevs(true), overdue: true });
    else setBoardFilter({ sevs: allSevs(true), overdue: false });
    setTodoOpen(Object.fromEntries(sections.map((s) => [s.application.id, true])));
    if (SEVERITIES.includes(key as Severity)) setOpen(Object.fromEntries(sections.filter((s) => s.onboarded).map((s) => [s.application.id, true])));
    window.setTimeout(() => document.getElementById("board")?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
  };

  const pkgFilters: Record<string, string | string[]> = {
    period: filter.period,
    application_id: filter.apps,
    severity: filter.sev,
    state: filter.state,
    names: (scope.data?.applications ?? []).filter((a) => filter.apps.includes(a.id)).map((a) => a.name).join(sep),
  };

  return (
    <NarrativeProvider value={actions}>
      <div className="page">
        <PageHead title={t("page.applications")} actions={<DataUpdated at={data?.data_updated_at} failedSince={refresh.failedSince} />} />
        <PageFilters multi value={filter} onChange={setFilter} />
        <KpiBand
          kpis={data?.kpis ?? null}
          label={label}
          withDueSoon
          drillable={(k) => k === "todo" || k === "overdue" || SEVERITIES.includes(k as Severity)}
          onDrill={drill}
        />
        <BoardCardView
          sections={sections}
          sevCounts={data?.board_severity_counts ?? { critical: 0, high: 0, medium: 0, low: 0 }}
          fixed={false}
          params={query}
          state={filter.state}
          filter={boardFilter}
          onFilter={setBoardFilter}
          selected={selected}
          onSelect={(ids, on) =>
            setSelected((s) => {
              const next = new Set(s);
              ids.forEach((id) => (on ? next.add(id) : next.delete(id)));
              return next;
            })
          }
          onPackage={(app, cards) => setPkg({ app, cards })}
          open={open}
          onOpen={setOpen}
          todoOpen={todoOpen}
          onTodoOpen={(id, on) => setTodoOpen((v) => ({ ...v, [id]: on }))}
          scopedPeriod
        />
        <AppsTable
          rows={data?.applications ?? []}
          onFocus={(id) => {
            setOpen({ ...open, [id]: true });
            window.setTimeout(() => document.getElementById(`bapp-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
          }}
        />
        <OpportunitiesCard items={data?.opportunities ?? []} />
      </div>
      {pkg ? (
        <PackageModal
          app={pkg.app}
          items={pkg.cards}
          filters={pkgFilters}
          onClose={() => setPkg(null)}
          onDone={() => {
            setSelected((s) => {
              const next = new Set(s);
              pkg.cards.forEach((c) => next.delete(c.id));
              return next;
            });
            setPkg(null);
          }}
        />
      ) : null}
    </NarrativeProvider>
  );
}
