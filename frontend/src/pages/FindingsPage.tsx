// Findings (Spec 0010 §Findings, Spec 0014): one filter card, 「集中问题 / 隐患」 summary, the list heading and the
// Application groups with their To do | Done columns; 「扫描运行」 is the second view with 「上传扫描结果」 in the page
// head (Spec 0016). Remediation packages are per Application from the group header (ADR 0035 D5).
import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { apiDownload } from "../api/client";
import { useFindingGroups, useFindingsSummary, useRunGroups } from "../api/hooks";
import type { AppHeader } from "../api/types";
import { useMeRequired } from "../auth/context";
import { Icon } from "../components/Icon";
import { useToast } from "../components/toast";
import { DataUpdated, EmptyState, PageHead, Seg } from "../components/ui";
import { useI18n } from "../i18n";
import {
  CARD_SORTS,
  clearedList,
  filterDefaults,
  filterQuery,
  listActive,
  listQuery,
  readListFilter,
  readPageFilter,
  rememberSearch,
  writeListFilter,
  writePageFilter,
  type CardSort,
  type ListFilterState,
  type PageFilterState,
} from "../lib/filters";
import { hkToday } from "../lib/format";
import { can } from "../lib/permissions";
import { useRefreshState } from "../lib/useRefreshState";
import { FindingsFilterCard } from "./findings/FilterCard";
import { GroupCard, PendingGroup, type GroupActions } from "./findings/Groups";
import { OwnerModal, PackageModal, PriorityBulkModal, SlaBulkModal } from "./findings/Modals";
import { RunsCard } from "./findings/RunsCard";
import { FindingsSummaryCard } from "./findings/Summary";
import { UploadModal } from "./findings/Upload";

type View = "list" | "runs";

const CARD_SORT_KEY = { urgency: "csort.urgency", due: "csort.due", found: "csort.found", severity: "csort.sev", priority: "csort.prio" } as const;

export default function FindingsPage() {
  const { t } = useI18n();
  const me = useMeRequired();
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const hasList = can(me, "view_findings");
  const hasRuns = can(me, "view_scan_runs");
  const view: View = (params.get("view") === "runs" && hasRuns) || !hasList ? "runs" : "list";
  const filter = readPageFilter("findings", params);
  const list = readListFilter(params);
  const openParam = params.get("open");
  const listParams = { ...filterQuery("findings", filter), ...listQuery(list) };
  const groups = useFindingGroups(listParams, view === "list");
  const summary = useFindingsSummary(filterQuery("findings", filter), view === "list");
  // The runs view reads the same query as its card (React Query shares it), so the badge follows the shown view.
  const runs = useRunGroups(view === "runs");
  const refresh = useRefreshState(groups);
  const runsRefresh = useRefreshState(runs);
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [restOpen, setRestOpen] = useState(false);
  const [ownerApp, setOwnerApp] = useState<AppHeader | null>(null);
  const [pkg, setPkg] = useState<{ app: AppHeader; count: number } | null>(null);
  const [upload, setUpload] = useState<{ appId?: string } | null>(null);
  const [slaOpen, setSlaOpen] = useState(false);
  const [prioOpen, setPrioOpen] = useState(false);
  const autoKey = useRef<string | null>(null);
  const filterKey = JSON.stringify([filter, { ...list, groupSort: "", cardSort: "" }, openParam]);

  useEffect(() => rememberSearch("findings", params.toString()), [params]);
  useEffect(() => {
    if (view !== "runs") return;
    const hash = window.location.hash.slice(1);
    if (hash) window.setTimeout(() => document.getElementById(hash)?.scrollIntoView({ block: "center" }), 200);
  }, [view]);

  const data = groups.data;
  // Groups open by default: every group with matches when there are at most three, otherwise the first; a drill from
  // Overview (``open``) opens that Application's group.
  useEffect(() => {
    if (!data || autoKey.current === filterKey) return;
    autoKey.current = filterKey;
    const withItems = data.groups.filter((g) => g.todo.total + g.done.total > 0);
    const targets = openParam ? [openParam] : (withItems.length <= 3 ? withItems : withItems.slice(0, 1)).map((g) => g.application.id);
    setOpen(Object.fromEntries(targets.map((id) => [id, true])));
    if (openParam) window.setTimeout(() => document.getElementById(`grp-${openParam}`)?.scrollIntoView({ block: "start" }), 100);
  }, [data, filterKey, openParam]);

  const update = (nextFilter: PageFilterState, nextList: ListFilterState) => {
    const next = writeListFilter(nextList, writePageFilter("findings", nextFilter, new URLSearchParams(params)));
    next.delete("open");
    setParams(next);
  };
  const setView = (v: View) => {
    const next = new URLSearchParams(params);
    if (v === "runs") next.set("view", "runs");
    else next.delete("view");
    setParams(next);
  };
  const filtered = Boolean(data?.filtered);
  const shown = useMemo(() => data?.groups ?? [], [data]);
  const allOpen = shown.length > 0 && shown.every((g) => open[g.application.id]);
  const matchedIds = useMemo(() => shown.map((g) => g.application.id), [shown]);
  const actions: GroupActions = {
    onOwners: setOwnerApp,
    onPackage: (app, count) => setPkg({ app, count }),
    onUpload: (appId) => setUpload({ appId }),
  };
  const lanes = data?.lanes ?? ["todo", "done"];

  async function exportCsv() {
    await apiDownload("/api/findings/export", listParams, `sscc-findings-${hkToday()}.csv`);
    toast(t("toast.exported"), t("toast.exportedSub", { n: data?.total ?? 0 }));
  }

  const seg =
    hasList && hasRuns ? (
      <Seg<View>
        label={t("page.findings")}
        size="lg"
        value={view}
        onChange={setView}
        options={[
          { value: "list", label: t("fv.list") },
          { value: "runs", label: t("fv.runs") },
        ]}
      />
    ) : null;
  const uploadButton =
    view === "runs" && can(me, "upload_scan_results") ? (
      <button className="btn btn--primary" type="button" onClick={() => setUpload({})}>
        <Icon name="upload" />
        {t("up.open")}
      </button>
    ) : null;

  const group = (g: (typeof shown)[number], isOpen: boolean, onToggle: () => void) => (
    <GroupCard
      key={g.application.id}
      group={g}
      open={isOpen}
      onToggle={onToggle}
      filtered={filtered}
      lanes={lanes}
      params={listParams}
      cardSort={list.cardSort}
      actions={actions}
    />
  );

  return (
    <div className="page">
      <PageHead
        title={t("page.findings")}
        actions={
          <>
            {view === "runs" ? (
              <DataUpdated at={runs.data?.data_updated_at} failedSince={runsRefresh.failedSince} />
            ) : (
              <DataUpdated at={data?.data_updated_at} failedSince={refresh.failedSince} />
            )}
            {uploadButton}
            {seg}
          </>
        }
      />
      {view === "runs" ? (
        <RunsCard onUpload={(appId) => setUpload({ appId })} />
      ) : (
        <>
          <FindingsFilterCard
            filter={filter}
            list={list}
            onFilter={(next) => update(next, list)}
            onList={(next) => update(filter, next)}
            onBoth={update}
            onClear={() => update(filterDefaults("findings"), clearedList(list))}
            canBulkSla={can(me, "set_application_sla")}
            onBulkSla={() => setSlaOpen(true)}
            canBulkPriority={can(me, "set_priority")}
            onBulkPriority={() => setPrioOpen(true)}
          />
          <FindingsSummaryCard
            data={summary.data}
            activeQ={list.q}
            onCard={(key) => {
              update(filter, { ...list, q: list.q === key ? "" : key, preset: "all" });
              window.setTimeout(() => document.getElementById("findingList")?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
            }}
            onJump={(id) => document.getElementById(`grp-${id}`)?.scrollIntoView({ behavior: "smooth", block: "center" })}
          />
          <div className="agroups">
            <div className="lhead" id="findingList">
              <div className="lhead__title">
                <h2>{t("fv.list")}</h2>
                <span className="muted num">{t("ff.countApps", { n: data?.total ?? 0, a: data?.applications_with_matches ?? 0 })}</span>
              </div>
              <div className="toolbar__group">
                <label className="toolbar__group">
                  <span className="toolbar__label">{t("grp.sort")}</span>
                  <select className="select select--inline" value={list.groupSort} onChange={(e) => update(filter, { ...list, groupSort: e.target.value })}>
                    {(["risk", "todo", "overdue", "name"] as const).map((k) => (
                      <option key={k} value={k}>
                        {t(`grp.s.${k}`)}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="toolbar__group">
                  <span className="toolbar__label">{t("csort.label")}</span>
                  <select
                    className="select select--inline"
                    value={list.cardSort}
                    onChange={(e) => update(filter, { ...list, cardSort: e.target.value as CardSort })}
                  >
                    {CARD_SORTS.map((k) => (
                      <option key={k} value={k}>
                        {t(CARD_SORT_KEY[k])}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  className="btn btn--sm btn--ghost"
                  type="button"
                  onClick={() => setOpen(Object.fromEntries(shown.map((g) => [g.application.id, !allOpen])))}
                >
                  {t(allOpen ? "grp.collapseAll" : "grp.expandAll")}
                </button>
                <button className="btn btn--sm" type="button" onClick={() => void exportCsv()}>
                  <Icon name="download" />
                  {t("ff.export")}
                </button>
              </div>
            </div>
            {shown.map((g) =>
              group(g, Boolean(open[g.application.id]), () => setOpen((o) => ({ ...o, [g.application.id]: !o[g.application.id] }))),
            )}
            {data && !shown.length && !data.not_onboarded.length ? (
              <section className="card">
                <EmptyState title={t("list.empty")}>
                  {listActive(list) ? (
                    <button className="btn btn--sm" type="button" onClick={() => update(filterDefaults("findings"), clearedList(list))}>
                      {t("ff.clear")}
                    </button>
                  ) : null}
                </EmptyState>
              </section>
            ) : null}
            {data?.rest.length ? (
              <>
                <div className="agroup-rest">
                  <button className="link" type="button" aria-expanded={restOpen} onClick={() => setRestOpen((v) => !v)}>
                    {t(restOpen ? "grp.restHide" : "grp.rest", { n: data.rest.length })}
                  </button>
                </div>
                {restOpen
                  ? data.rest.map((g) =>
                      group(g, Boolean(open[g.application.id]), () => setOpen((o) => ({ ...o, [g.application.id]: !o[g.application.id] }))),
                    )
                  : null}
              </>
            ) : null}
            {(data?.not_onboarded ?? []).map((a) => (
              <PendingGroup key={a.id} app={a} permissions={a.permissions} actions={actions} />
            ))}
          </div>
        </>
      )}
      {ownerApp ? <OwnerModal app={ownerApp} onClose={() => setOwnerApp(null)} /> : null}
      {pkg ? <PackageModal app={pkg.app} count={pkg.count} onClose={() => setPkg(null)} /> : null}
      {upload ? <UploadModal appId={upload.appId} onClose={() => setUpload(null)} /> : null}
      {slaOpen ? <SlaBulkModal matchedIds={matchedIds} onClose={() => setSlaOpen(false)} /> : null}
      {prioOpen ? <PriorityBulkModal matchedIds={matchedIds} onClose={() => setPrioOpen(false)} /> : null}
    </div>
  );
}
