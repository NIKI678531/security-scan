// Findings dialogs: Owner editor (Dashboard Admin), bulk SLA (Dashboard Admin / IT Head / Security Admin) and
// bulk planning fields. None of them can touch To do / Done.
import { useMemo, useState } from "react";

import { ApiError } from "../../api/client";
import { useBulkUpdate, useFindingGroups, usePeople, usePutOwners, usePutSla, useSlaPreview } from "../../api/hooks";
import type { AppHeader, BulkItem, FindingGroup, Owner, Severity } from "../../api/types";
import { SEVERITIES } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Modal } from "../../components/Overlays";
import { useToast } from "../../components/toast";
import { Avatar, SevBadge } from "../../components/ui";
import { useI18n } from "../../i18n";
import { hkToday } from "../../lib/format";
import { useSlaText } from "../../lib/labels";

export function OwnerModal({ app, onClose }: { app: AppHeader; onClose: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const [list, setList] = useState<Owner[]>(app.owners);
  const [q, setQ] = useState("");
  const [error, setError] = useState<string | null>(null);
  const full = list.length >= 2;
  const people = usePeople(q.trim(), !full && q.trim().length > 0);
  const save = usePutOwners(app.id);
  const before = app.owners.map((o) => o.oid);
  const after = list.map((o) => o.oid);
  const added = list.filter((o) => !before.includes(o.oid));
  const removed = app.owners.filter((o) => !after.includes(o.oid));
  const changed = added.length > 0 || removed.length > 0;
  const results = (people.data ?? []).filter((p) => !after.includes(p.oid)).slice(0, 6);

  async function submit() {
    setError(null);
    try {
      await save.mutateAsync({ row_version: app.row_version, owner_oids: after });
      toast(t("own.saved"), app.name);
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
      title={t("own.title", { app: app.name })}
      onClose={onClose}
      foot={
        <>
          <div className="own-diff" aria-live="polite">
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
          <button className="btn btn--primary" type="button" disabled={!changed || list.length < 1 || list.length > 2 || save.isPending} onClick={() => void submit()}>
            {t("save")}
          </button>
        </>
      }
    >
      <div className="field">
        <span className="field__label">{t("own.current")}</span>
        <div className="ochips">
          {list.map((o) => (
            <span className="ochip" key={o.oid}>
              <Avatar name={o.name} />
              {o.name}
              <button className="ochip__x" type="button" aria-label={t("own.remove", { name: o.name })} onClick={() => setList((l) => l.filter((x) => x.oid !== o.oid))}>
                <Icon name="close" />
              </button>
            </span>
          ))}
        </div>
        <span className="field__error" role="alert">
          {error ?? (list.length ? "" : t("own.min"))}
        </span>
      </div>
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
    </Modal>
  );
}

type Days = Record<Severity, number>;

/** Opens with the Applications of the current Findings filter ticked; the list holds every onboarded one. */
export function SlaBulkModal({ matchedIds, onClose }: { matchedIds: string[]; onClose: () => void }) {
  const everything = useFindingGroups({ state: "to_do" });
  if (!everything.data) return null;
  return <SlaBulkForm groups={[...everything.data.groups, ...everything.data.rest]} matchedIds={matchedIds} onClose={onClose} />;
}

function SlaBulkForm({ groups, matchedIds, onClose }: { groups: FindingGroup[]; matchedIds: string[]; onClose: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const text = useSlaText();
  const apps = groups.map((g) => g.application);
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
  const pickPressed = (k: keyof typeof sets) => k !== "none" && sets[k].length > 0 && sets[k].length === sel.size && sets[k].every((id) => sel.has(id));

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
      <div className="field">
        <div className="toolbar toolbar--split">
          <span className="field__label">
            {t("slab.apps")} · <span className="num">{t("slab.count", { n: chosen.length })}</span>
          </span>
          <div className="toolbar__group" role="group" aria-label={t("slab.apps")}>
            {(["match", "all", "adjusted", "none"] as const).map((k) =>
              k === "adjusted" && !sets.adjusted.length ? null : (
                <button key={k} className="chip" type="button" aria-pressed={pickPressed(k)} onClick={() => setSel(new Set(sets[k]))}>
                  {k === "none" ? t("slab.pick.none") : t(`slab.pick.${k}`, { n: sets[k].length })}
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
                onChange={(e) =>
                  setSel((s) => {
                    const next = new Set(s);
                    if (e.target.checked) next.add(a.id);
                    else next.delete(a.id);
                    return next;
                  })
                }
              />
              <span className="scope-name">{a.name}</span>
              <span className="scope-meta">{t("slab.meta", { sla: text(a.sla_policy), n: a.counts.to_do })}</span>
            </label>
          ))}
        </div>
      </div>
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

export function BatchModal({ items, onClose, onDone }: { items: BulkItem[]; onClose: () => void; onDone: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const bulk = useBulkUpdate();
  const [prio, setPrio] = useState("");
  const [eta, setEta] = useState("");
  const [note, setNote] = useState("");
  const [proc, setProc] = useState<"" | "on" | "off">("");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    const body: { items: BulkItem[]; business_priority?: string; expected_completion?: string; work_note?: string; processing?: boolean } = { items };
    if (prio) body.business_priority = prio;
    if (eta) body.expected_completion = eta;
    if (note.trim()) body.work_note = note.trim();
    if (proc) body.processing = proc === "on";
    if (Object.keys(body).length === 1) return onClose();
    try {
      const r = await bulk.mutateAsync(body);
      toast(t("toast.batch", { n: r.updated }), t("toast.batchSub"));
      onDone();
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? t("own.conflict") : e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <Modal
      title={t("batch.title")}
      sub={t("batch.sub", { n: items.length })}
      onClose={onClose}
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={bulk.isPending} onClick={() => void submit()}>
            {t("save")}
          </button>
        </>
      }
    >
      <div className="field">
        <label htmlFor="bPrio">{t("fd.priority")}</label>
        <select className="select" id="bPrio" value={prio} onChange={(e) => setPrio(e.target.value)}>
          <option value="">{t("batch.keep")}</option>
          {["P0", "P1", "P2", "P3"].map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label htmlFor="bEta">{t("fd.eta")}</label>
        <input className="input" type="date" id="bEta" value={eta} onChange={(e) => setEta(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="bNote">{t("fd.note")}</label>
        <textarea className="textarea" id="bNote" value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="bProc">{t("fd.processing")}</label>
        <select className="select" id="bProc" value={proc} onChange={(e) => setProc(e.target.value as "" | "on" | "off")}>
          <option value="">{t("batch.keep")}</option>
          <option value="on">{t("batch.procOn")}</option>
          <option value="off">{t("batch.procOff")}</option>
        </select>
        <span className="muted">{t("fd.processingHint")}</span>
      </div>
      {error ? (
        <span className="field__error" role="alert">
          {error}
        </span>
      ) : null}
    </Modal>
  );
}
