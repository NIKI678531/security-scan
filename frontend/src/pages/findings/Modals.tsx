// Findings dialogs: Owners (maintain_owners; with importance in Admin console › 应用), bulk SLA and bulk Priority
// (per Application × severity, ADR 0034 D3) and the per-Application remediation package (ADR 0035 D5). None of
// them can touch To do / Done.
import { useMemo, useState } from "react";

import { ApiError, apiDownload } from "../../api/client";
import {
  useCreatePackage,
  useFindingGroups,
  useLane,
  usePatchApp,
  usePeople,
  usePutOwners,
  usePutPriority,
  usePutSla,
  useSlaPreview,
} from "../../api/hooks";
import type { AppHeader, FindingGroup, Importance, Owner, Priority, PriorityPolicy, Severity } from "../../api/types";
import { IMPORTANCES, PRIORITIES, SEVERITIES } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Modal } from "../../components/Overlays";
import { useToast } from "../../components/toast";
import { Avatar, SevBadge } from "../../components/ui";
import { useI18n } from "../../i18n";
import { hkToday } from "../../lib/format";
import { useSevLabel, useSlaText } from "../../lib/labels";

const DEFAULT_PRIORITY: PriorityPolicy = { critical: "P0", high: "P1", medium: "P2", low: "P3" };

export interface OwnerTarget {
  id: string;
  name: string;
  owners: Owner[];
  row_version: number;
  importance: string;
}

/** Owners (1–2, maintain_owners). With ``importance`` (Admin console › 应用) the importance that orders the
 * Overview list is edited too; each part without its permission is read-only (ADR 0035 D3). */
export function OwnerModal({
  app,
  onClose,
  importance,
  canOwners = true,
}: {
  app: OwnerTarget;
  onClose: () => void;
  importance?: { canEdit: boolean };
  canOwners?: boolean;
}) {
  const { t } = useI18n();
  const toast = useToast();
  const [list, setList] = useState<Owner[]>(app.owners);
  const [imp, setImp] = useState(app.importance);
  const [q, setQ] = useState("");
  const [error, setError] = useState<string | null>(null);
  const full = list.length >= 2;
  const people = usePeople(q.trim(), canOwners && !full && q.trim().length > 0);
  const saveOwners = usePutOwners(app.id);
  const patch = usePatchApp(app.id);
  const before = app.owners.map((o) => o.oid);
  const after = list.map((o) => o.oid);
  const added = list.filter((o) => !before.includes(o.oid));
  const removed = app.owners.filter((o) => !after.includes(o.oid));
  const ownersChanged = added.length > 0 || removed.length > 0;
  const impChanged = Boolean(importance) && imp !== app.importance;
  const results = (people.data ?? []).filter((p) => !after.includes(p.oid)).slice(0, 6);
  const impLabel = (x: string) => t(`imp.${x as Importance}`);

  async function submit() {
    setError(null);
    let version = app.row_version;
    try {
      if (impChanged) version = (await patch.mutateAsync({ row_version: version, importance: imp })).row_version;
      if (ownersChanged) await saveOwners.mutateAsync({ row_version: version, owner_oids: after });
      toast(t(importance ? "own.savedImp" : "own.saved"), app.name);
      onClose();
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) setError(t("own.conflict"));
      else if (e instanceof ApiError && e.status === 404) {
        toast(t("nf.title"), t("nf.text"));
        onClose();
      } else setError(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <Modal
      title={t(importance ? "own.titleImp" : "own.title", { app: app.name })}
      onClose={onClose}
      foot={
        <>
          <div className="own-diff" aria-live="polite">
            {impChanged ? <span className="add">{`${t("ad.importance")}: ${impLabel(app.importance)} → ${impLabel(imp)}`}</span> : null}
            {added.map((o) => (
              <span className="add" key={o.oid}>
                + {o.name}
              </span>
            ))}
            {removed.map((o) => (
              <span className="del" key={o.oid}>
                − {o.name}
              </span>
            ))}
          </div>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button
            className="btn btn--primary"
            type="button"
            disabled={!(ownersChanged || impChanged) || (ownersChanged && (list.length < 1 || list.length > 2)) || saveOwners.isPending || patch.isPending}
            onClick={() => void submit()}
          >
            {t("save")}
          </button>
        </>
      }
    >
      {importance ? (
        <div className="field">
          <label htmlFor="ownImp">{t("ad.importance")}</label>
          <select className="select" id="ownImp" value={imp} disabled={!importance.canEdit} onChange={(e) => setImp(e.target.value)}>
            {IMPORTANCES.map((x) => (
              <option key={x} value={x}>
                {impLabel(x)}
              </option>
            ))}
          </select>
        </div>
      ) : null}
      <div className="field">
        <span className="field__label">{t("own.current")}</span>
        <div className="ochips">
          {list.map((o) => (
            <span className="ochip" key={o.oid}>
              <Avatar name={o.name} />
              {o.name}
              {canOwners ? (
                <button className="ochip__x" type="button" aria-label={t("own.remove", { name: o.name })} onClick={() => setList((l) => l.filter((x) => x.oid !== o.oid))}>
                  <Icon name="close" />
                </button>
              ) : null}
            </span>
          ))}
        </div>
        <span className="field__error" role="alert">
          {error ?? (list.length ? "" : t("own.min"))}
        </span>
      </div>
      {canOwners ? (
        <div className="field">
          <label htmlFor="ownQ">{t("own.add")}</label>
          <span className="search">
            <Icon name="search" />
            <input className="input" id="ownQ" autoComplete="off" disabled={full} placeholder={full ? t("own.max") : t("own.search")} value={full ? "" : q} onChange={(e) => setQ(e.target.value)} />
          </span>
          <div className="own-res">
            {!full && q.trim() && !results.length && !people.isFetching ? <span className="muted">{t("own.none")}</span> : null}
            {results.map((p) => (
              <button
                key={p.oid}
                className="own-opt"
                type="button"
                onClick={() => {
                  setList((l) => (l.length < 2 ? [...l, p] : l));
                  setQ("");
                }}
              >
                <Avatar name={p.name} />
                <span className="cell-title">
                  <strong>{p.name}</strong>
                  <span>{p.email}</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      ) : null}
    </Modal>
  );
}

/** Applications of the bulk dialogs: every onboarded group the caller may change, the filter's ones ticked. */
function useBulkGroups(): FindingGroup[] | null {
  const everything = useFindingGroups({ state: "to_do" });
  return everything.data ? [...everything.data.groups, ...everything.data.rest] : null;
}

function AppPicker({
  apps,
  sel,
  setSel,
  sets,
  meta,
}: {
  apps: FindingGroup["application"][];
  sel: Set<string>;
  setSel: (s: Set<string>) => void;
  sets: Record<string, string[]>;
  meta: (a: FindingGroup["application"]) => string;
}) {
  const { t } = useI18n();
  const pressed = (k: string) => k !== "none" && (sets[k]?.length ?? 0) > 0 && sets[k]?.length === sel.size && (sets[k] ?? []).every((id) => sel.has(id));
  return (
    <div className="field">
      <div className="toolbar toolbar--split">
        <span className="field__label">
          {t("slab.apps")} · <span className="num">{t("slab.count", { n: sel.size })}</span>
        </span>
        <div className="toolbar__group" role="group" aria-label={t("slab.apps")}>
          {Object.keys(sets).map((k) =>
            k === "adjusted" && !sets[k]?.length ? null : (
              <button key={k} className="chip" type="button" aria-pressed={pressed(k)} onClick={() => setSel(new Set(sets[k]))}>
                {k === "none" ? t("slab.pick.none") : t(k === "match" ? "slab.pick.match" : k === "all" ? "slab.pick.all" : "slab.pick.adjusted", { n: sets[k]?.length ?? 0 })}
              </button>
            ),
          )}
        </div>
      </div>
      <div className="sla-apps">
        {apps.map((a) => (
          <label className="check-row" key={a.id}>
            <input
              className="checkbox"
              type="checkbox"
              checked={sel.has(a.id)}
              onChange={(e) => {
                const next = new Set(sel);
                if (e.target.checked) next.add(a.id);
                else next.delete(a.id);
                setSel(next);
              }}
            />
            <span className="scope-name">{a.name}</span>
            <span className="scope-meta">{meta(a)}</span>
          </label>
        ))}
      </div>
    </div>
  );
}

type Days = Record<Severity, number>;

export function SlaBulkModal({ matchedIds, onClose }: { matchedIds: string[]; onClose: () => void }) {
  const groups = useBulkGroups();
  if (!groups) return null;
  return <SlaBulkForm groups={groups.filter((g) => g.permissions.sla)} matchedIds={matchedIds} onClose={onClose} />;
}

function SlaBulkForm({ groups, matchedIds, onClose }: { groups: FindingGroup[]; matchedIds: string[]; onClose: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const text = useSlaText();
  const apps = useMemo(() => groups.map((g) => g.application), [groups]);
  const sets = useMemo(
    () => ({
      match: apps.filter((a) => matchedIds.includes(a.id)).map((a) => a.id),
      all: apps.map((a) => a.id),
      adjusted: apps.filter((a) => a.sla_policy.adjusted).map((a) => a.id),
      none: [] as string[],
    }),
    [apps, matchedIds],
  );
  const [sel, setSel] = useState<Set<string>>(new Set(sets.match));
  const chosen = apps.filter((a) => sel.has(a.id));
  const first = chosen[0];
  const shared = first && chosen.every((a) => JSON.stringify([a.sla_policy.days, a.sla_policy.clock_start]) === JSON.stringify([first.sla_policy.days, first.sla_policy.clock_start])) ? first.sla_policy : null;
  const defaults = (apps[0]?.sla_policy.default_days ?? { critical: 1, high: 5, medium: 15, low: 30 }) as Days;
  const [days, setDays] = useState<Record<Severity, string>>(() => {
    const base = shared?.adjusted ? shared.days : defaults;
    return { critical: String(base.critical), high: String(base.high), medium: String(base.medium), low: String(base.low) };
  });
  const [mode, setMode] = useState<"first_seen" | "date">(shared?.clock_start ? "date" : "first_seen");
  const [date, setDate] = useState(shared?.clock_start ?? hkToday());
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const save = usePutSla();

  const parsed = SEVERITIES.map((s) => Number(days[s]));
  const bad = parsed.some((v) => !Number.isInteger(v) || v < 1 || v > 365);
  const dayObj: Days = { critical: parsed[0] ?? 0, high: parsed[1] ?? 0, medium: parsed[2] ?? 0, low: parsed[3] ?? 0 };
  const preview = useSlaPreview(
    { application_ids: chosen.map((a) => a.id).join(","), ...dayObj, clock_start: mode === "date" ? date : undefined },
    chosen.length > 0 && !bad,
  );
  const sameAsCurrent =
    chosen.length > 0 &&
    chosen.every((a) => JSON.stringify(a.sla_policy.days) === JSON.stringify(dayObj) && (a.sla_policy.clock_start ?? null) === (mode === "date" ? date : null));
  const todoBySev = SEVERITIES.map((s) => chosen.reduce((sum, a) => sum + a.counts[s], 0));

  async function submit() {
    setError(null);
    if (!chosen.length) return setError(t("slab.noApps"));
    if (bad) return setError(t("sla.badDays"));
    if (!reason.trim()) return setError(t("rd.reasonErr"));
    try {
      const r = await save.mutateAsync({
        items: chosen.map((a) => ({ application_id: a.id, row_version: a.row_version })),
        days: dayObj,
        clock_start: mode === "date" ? { mode, date } : { mode },
        reason: reason.trim(),
      });
      const ids = r.audit_events;
      toast(t("slab.saved", { n: chosen.length }), t("slab.savedSub", { ids: ids.length > 1 ? `${ids[0]} – ${ids[ids.length - 1]}` : (ids[0] ?? "") }));
      onClose();
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? t("own.conflict") : e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <Modal
      title={t("slab.open")}
      onClose={onClose}
      wide
      foot={
        <>
          <button
            className="btn btn--ghost push-left"
            type="button"
            onClick={() => {
              setDays({ critical: String(defaults.critical), high: String(defaults.high), medium: String(defaults.medium), low: String(defaults.low) });
              setMode("first_seen");
            }}
          >
            {t("sla.reset")}
          </button>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={!chosen.length || sameAsCurrent || save.isPending} onClick={() => void submit()}>
            {t("slab.save", { n: chosen.length })}
          </button>
        </>
      }
    >
      <AppPicker apps={apps} sel={sel} setSel={setSel} sets={sets} meta={(a) => t("slab.meta", { sla: text(a.sla_policy), n: a.counts.to_do })} />
      <div className="table-wrap">
        <table className="table table--sla">
          <thead>
            <tr>
              <th>{t("f.severity")}</th>
              <th>{t("sla.default")}</th>
              <th>{t("slab.col")}</th>
              <th>{t("sla.affected")}</th>
            </tr>
          </thead>
          <tbody>
            {SEVERITIES.map((s, i) => (
              <tr key={s}>
                <th scope="row">
                  <SevBadge sev={s} />
                </th>
                <td className="num muted">{t("sla.days", { n: defaults[s] })}</td>
                <td>
                  <span className="sla-days">
                    <input className="input input--num" type="number" min={1} max={365} step={1} aria-label={s} value={days[s]} onChange={(e) => setDays((d) => ({ ...d, [s]: e.target.value }))} />
                    <span>{t("sla.unit")}</span>
                  </span>
                </td>
                <td className="num muted">{t("sla.todoN", { n: todoBySev[i] ?? 0 })}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <fieldset className="sla-start">
        <legend className="field__label">{t("sla.start")}</legend>
        <label className="check-row">
          <input type="radio" name="slaStart" checked={mode === "first_seen"} onChange={() => setMode("first_seen")} />
          <span>{t("sla.startFound")}</span>
        </label>
        <label className="check-row">
          <input type="radio" name="slaStart" checked={mode === "date"} onChange={() => setMode("date")} />
          <span>{t("sla.startDate")}</span>
          <input className="input input--date" type="date" aria-label={t("sla.start")} disabled={mode !== "date"} value={date} max={hkToday(365)} onChange={(e) => setDate(e.target.value)} />
        </label>
      </fieldset>
      <div className="sla-preview" aria-live="polite">
        {!chosen.length ? (
          <span className="field__error">{t("slab.noApps")}</span>
        ) : bad ? (
          <span className="field__error">{t("sla.badDays")}</span>
        ) : preview.data ? (
          t("slab.preview", {
            a: chosen.length,
            o1: preview.data.overdue.before,
            o2: preview.data.overdue.after,
            d1: preview.data.due_soon.before,
            d2: preview.data.due_soon.after,
          })
        ) : (
          "…"
        )}
      </div>
      <div className="field">
        <label htmlFor="slaReason">{t("rd.reason")} *</label>
        <textarea className="textarea" id="slaReason" value={reason} aria-invalid={error === t("rd.reasonErr") ? true : undefined} onChange={(e) => setReason(e.target.value)} />
        <span className="field__error" role="alert">
          {error ?? ""}
        </span>
      </div>
    </Modal>
  );
}

/** 「批量调整 Priority」 (ADR 0034 D3): P0–P3 per severity for the ticked Applications; no reason, no confirmation.
 * Priority only labels and orders To do cards: due dates, SLA, KPIs and reminders never read it. */
export function PriorityBulkModal({ matchedIds, onClose }: { matchedIds: string[]; onClose: () => void }) {
  const groups = useBulkGroups();
  if (!groups) return null;
  return <PriorityForm groups={groups.filter((g) => g.permissions.priority)} matchedIds={matchedIds} onClose={onClose} />;
}

function priorityText(policy: PriorityPolicy, sevLabel: (s: Severity) => string): string {
  return SEVERITIES.map((s) => `${sevLabel(s)} ${policy[s]}`).join(" / ");
}

function PriorityForm({ groups, matchedIds, onClose }: { groups: FindingGroup[]; matchedIds: string[]; onClose: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const sevLabel = useSevLabel();
  const apps = useMemo(() => groups.map((g) => g.application), [groups]);
  const sets = useMemo(
    () => ({ match: apps.filter((a) => matchedIds.includes(a.id)).map((a) => a.id), all: apps.map((a) => a.id), none: [] as string[] }),
    [apps, matchedIds],
  );
  const [sel, setSel] = useState<Set<string>>(new Set(sets.match));
  const chosen = apps.filter((a) => sel.has(a.id));
  const first = chosen[0];
  const shared = first && chosen.every((a) => JSON.stringify(a.priority_policy) === JSON.stringify(first.priority_policy)) ? first.priority_policy : null;
  const [values, setValues] = useState<PriorityPolicy>(shared ?? DEFAULT_PRIORITY);
  const [error, setError] = useState<string | null>(null);
  const save = usePutPriority();

  async function submit() {
    setError(null);
    try {
      await save.mutateAsync({ applications: chosen.map((a) => ({ id: a.id, row_version: a.row_version })), priorities: values });
      toast(t("prb.saved", { n: chosen.length }));
      onClose();
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? t("own.conflict") : e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <Modal
      title={t("prb.open")}
      onClose={onClose}
      wide
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={!chosen.length || save.isPending} onClick={() => void submit()}>
            {t("slab.save", { n: chosen.length })}
          </button>
        </>
      }
    >
      <AppPicker
        apps={apps}
        sel={sel}
        setSel={setSel}
        sets={sets}
        meta={(a) => t("slab.meta", { sla: priorityText(a.priority_policy, sevLabel), n: a.counts.to_do })}
      />
      <div className="table-wrap">
        <table className="table table--sla">
          <thead>
            <tr>
              <th>{t("f.severity")}</th>
              <th>{t("prb.default")}</th>
              <th>{t("prb.col")}</th>
            </tr>
          </thead>
          <tbody>
            {SEVERITIES.map((s) => (
              <tr key={s}>
                <th scope="row">
                  <SevBadge sev={s} />
                </th>
                <td className="num muted">{DEFAULT_PRIORITY[s]}</td>
                <td>
                  <label className="sr-only" htmlFor={`prbS-${s}`}>
                    {sevLabel(s)}
                  </label>
                  <select className="select select--inline" id={`prbS-${s}`} value={values[s]} onChange={(e) => setValues((v) => ({ ...v, [s]: e.target.value as Priority }))}>
                    {PRIORITIES.map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {error ? (
        <span className="field__error" role="alert">
          {error}
        </span>
      ) : null}
    </Modal>
  );
}

const PKG_FILES = ["README.md", "findings.json", "findings.csv", "report-evidence/", "remediation-guide.md", "AI_PROMPT.md", "manifest.json"];

/** One package per Application with every current To do Finding, whatever the page filters (ADR 0035 D5). */
export function PackageModal({ app, count, onClose }: { app: Pick<AppHeader, "id" | "name">; count: number; onClose: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const create = useCreatePackage(app.id);
  const list = useLane(app.id, "todo", { offset: 0, limit: 500 }, true);
  const [error, setError] = useState<string | null>(null);

  async function confirm() {
    setError(null);
    try {
      const pkg = await create.mutateAsync();
      await apiDownload(pkg.download_url, undefined, pkg.file_name);
      toast(t("pkg.done"), t("pkg.doneSub", { id: pkg.audit_event }));
      onClose();
    } catch (e) {
      setError(e instanceof ApiError && e.detail === "package_empty" ? t("pkg.none") : e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <Modal
      title={t("pkg.title")}
      sub={t("pkg.sub", { app: app.name, n: list.data?.total ?? count })}
      onClose={onClose}
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={create.isPending} onClick={() => void confirm()}>
            <Icon name="download" />
            {t("pkg.confirm")}
          </button>
        </>
      }
    >
      <div className="lock-note">
        <Icon name="lock" />
        <span>{t("pkg.scope")}</span>
      </div>
      <div className="field">
        <span className="field__label">{t("pkg.items")}</span>
        <div className="pkg-list" aria-busy={list.isPending}>
          {(list.data?.items ?? []).map((f) => (
            <div className="pkg-item" key={f.id}>
              <SevBadge sev={f.severity} />
              <span className="mono faint">{f.key}</span>
              <span className="truncate">{f.name}</span>
            </div>
          ))}
        </div>
      </div>
      <div className="field">
        <span className="field__label">{t("pkg.files")}</span>
        <ul className="files">
          {PKG_FILES.map((x) => (
            <li key={x}>
              <Icon name={x.endsWith("/") ? "folder" : "file"} />
              {x}
            </li>
          ))}
        </ul>
      </div>
      <div className="lock-note">
        <Icon name="info" />
        <span>{t("pkg.ai")}</span>
      </div>
      {error ? (
        <span className="field__error" role="alert">
          {error}
        </span>
      ) : null}
    </Modal>
  );
}
