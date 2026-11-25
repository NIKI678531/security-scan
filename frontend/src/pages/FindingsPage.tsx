// Findings (Spec 0010 §Findings, Spec 0011 §Findings): one filter card, 「集中问题 / 隐患」 summary, the list
// heading and the Application groups; 「扫描运行」 is the second view. No remediation package entry here.
import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { apiDownload } from "../api/client";
import { useFindingGroups, useFindingsSummary } from "../api/hooks";
import type { AppHeader, FindingRow } from "../api/types";
import { useMeRequired } from "../auth/context";
import { Icon } from "../components/Icon";
import { useToast } from "../components/toast";
import { DataUpdated, EmptyState, PageHead, Seg } from "../components/ui";
import { useI18n } from "../i18n";
import {
  filterDefaults,
  filterQuery,
  listActive,
  listQuery,
  readListFilter,
  readPageFilter,
  rememberSearch,
  writeListFilter,
  writePageFilter,
  type ListFilterState,
  type PageFilterState,
} from "../lib/filters";
import { clearedList } from "../lib/filters";
import { hkToday } from "../lib/format";
import { useRefreshState } from "../lib/useRefreshState";
import { FindingsFilterCard } from "./findings/FilterCard";
import { GroupCard, PendingGroup } from "./findings/Groups";
import { BatchModal, OwnerModal, SlaBulkModal } from "./findings/Modals";
import { RunsCard } from "./findings/RunsCard";
import { FindingsSummaryCard } from "./findings/Summary";

type View = "list" | "runs";

export default function FindingsPage() {
  const { t } = useI18n();
  const me = useMeRequired();
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const view: View = params.get("view") === "runs" ? "runs" : "list";
  const filter = readPageFilter("findings", params);
  const list = readListFilter(params);
  const listParams = { ...filterQuery("findings", filter), ...listQuery(list) };
  const groups = useFindingGroups(listParams);
  const summary = useFindingsSummary(filterQuery("findings", filter));
  const refresh = useRefreshState(groups);
  // Finding id → the row_version seen when it was ticked; the bulk save sends it back (409 when stale).
  const [selected, setSelected] = useState<Map<number, number>>(new Map());
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [restOpen, setRestOpen] = useState(false);
  const [ownerApp, setOwnerApp] = useState<AppHeader | null>(null);
  const [slaOpen, setSlaOpen] = useState(false);
  const [batchOpen, setBatchOpen] = useState(false);
  const autoKey = useRef<string | null>(null);
  const filterKey = JSON.stringify([filter, { ...list, sort: "", dir: "", groupSort: "" }]);

  useEffect(() => rememberSearch("findings", params.toString()), [params]);
  useEffect(() => {
    if (view !== "runs") return;
    const hash = window.location.hash.slice(1);
    if (hash) window.setTimeout(() => document.getElementById(hash)?.scrollIntoView({ block: "center" }), 200);
  }, [view]);

  const data = groups.data;
  // Groups open by default: the riskiest one; after a filter change the first three with matches.
  useEffect(() => {
    if (!data || autoKey.current === filterKey) return;
    const first = autoKey.current === null;
    autoKey.current = filterKey;
    const targets = (first ? data.groups.slice(0, 1) : data.groups.filter((g) => g.matched).slice(0, 3)).map((g) => g.application.id);
    setOpen(Object.fromEntries(targets.map((id) => [id, true])));
  }, [data, filterKey]);

  const update = (nextFilter: PageFilterState, nextList: ListFilterState) =>
    setParams(writeListFilter(nextList, writePageFilter("findings", nextFilter, new URLSearchParams(params))));
  const setView = (v: View) => {
    const next = new URLSearchParams(params);
    if (v === "runs") next.set("view", "runs");
    else next.delete("view");
    setParams(next);
  };
  const filtered = Boolean(data?.filtered);
  const shown = useMemo(() => data?.groups ?? [], [data]);
  const allOpen = shown.length > 0 && shown.every((g) => open[g.application.id]);
  const canSla = me.capabilities.includes("set_application_sla");
  const canOwners = me.capabilities.includes("maintain_application");
  const matchedIds = useMemo(() => shown.map((g) => g.application.id), [shown]);

  const select = (rows: FindingRow[], on: boolean) =>
    setSelected((s) => {
      const next = new Map(s);
      rows.forEach((f) => (on ? next.set(f.id, f.row_version) : next.delete(f.id)));
      return next;
    });
  const onSort = (key: string) => update(filter, { ...list, sort: key, dir: list.sort === key && list.dir === "asc" ? "desc" : "asc" });

  async function exportCsv() {
    await apiDownload("/api/findings/export", listParams, `sscc-findings-${hkToday()}.csv`);
    toast(t("toast.exported"), t("toast.exportedSub", { n: data?.total ?? 0 }));
  }

  const seg = (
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
  );

  return (
    <div className="page">
      <PageHead
        title={t("page.findings")}
        actions={
          <>
            <DataUpdated at={data?.data_updated_at} failedSince={refresh.failedSince} />
            {seg}
          </>
        }
      />
      {view === "runs" ? (
        <RunsCard />
      ) : (
        <>
          <FindingsFilterCard
            filter={filter}
            list={list}
            onFilter={(next) => update(next, list)}
            onList={(next) => update(filter, next)}
            onClear={() => update(filterDefaults("findings"), clearedList(list))}
            canBulkSla={canSla}
            onBulkSla={() => setSlaOpen(true)}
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
            {selected.size ? (
              <div className="batch batch--strip">
                <strong>{t("batch.selected", { n: selected.size })}</strong>
                <div className="toolbar__group">
                  <button className="btn btn--sm" type="button" onClick={() => setBatchOpen(true)}>
                    {t("batch.edit")}
                  </button>
                  <button className="btn btn--sm" type="button" onClick={() => setSelected(new Map())}>
                    {t("batch.clear")}
                  </button>
                </div>
              </div>
            ) : null}
            {shown.map((g) => (
              <GroupCard
                key={g.application.id}
                group={g}
                open={Boolean(open[g.application.id])}
                onToggle={() => setOpen((o) => ({ ...o, [g.application.id]: !o[g.application.id] }))}
                filtered={filtered}
                selected={selected}
                onSelect={select}
                sort={list.sort}
                dir={list.dir}
                onSort={onSort}
                listParams={listParams}
                onEditOwners={canOwners ? setOwnerApp : null}
              />
            ))}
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
                  ? data.rest.map((g) => (
                      <GroupCard
                        key={g.application.id}
                        group={g}
                        open={false}
                        onToggle={() => undefined}
                        filtered={filtered}
                        selected={selected}
                        onSelect={select}
                        sort={list.sort}
                        dir={list.dir}
                        onSort={onSort}
                        listParams={listParams}
                        onEditOwners={canOwners ? setOwnerApp : null}
                      />
                    ))
                  : null}
              </>
            ) : null}
            {(data?.not_onboarded ?? []).map((a) => (
              <PendingGroup key={a.id} app={a} onEditOwners={canOwners ? setOwnerApp : null} />
            ))}
          </div>
        </>
      )}
      {ownerApp ? <OwnerModal app={ownerApp} onClose={() => setOwnerApp(null)} /> : null}
      {slaOpen ? <SlaBulkModal matchedIds={matchedIds} onClose={() => setSlaOpen(false)} /> : null}
      {batchOpen ? (
        <BatchModal
          items={[...selected].map(([id, row_version]) => ({ id, row_version }))}
          onClose={() => setBatchOpen(false)}
          onDone={() => {
            setBatchOpen(false);
            setSelected(new Map());
          }}
        />
      ) : null}
    </div>
  );
}
