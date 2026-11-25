// 「新增应用」 and 「删除应用」 (Spec 0016 ticket 5): entries in Findings › 扫描运行 and Admin console › 应用.
// A new Application stays 「未接入」 until its first confirmed upload (or its pipelines via the Registry). Removing
// is not a hard delete: the Application leaves every page, statistic and reminder, collection stops, and its
// Findings, runs, uploads and audit stay; a Dashboard Admin can restore it.
import { useState } from "react";

import { ApiError } from "../../api/client";
import { useAppDetail, useCreateApp, usePeople, useRemoveApp } from "../../api/hooks";
import type { Importance, Person } from "../../api/types";
import { IMPORTANCES } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Modal } from "../../components/Overlays";
import { useToast } from "../../components/toast";
import { useI18n } from "../../i18n";

function PersonPick({ id, label, value, onChange, exclude }: { id: string; label: string; value: Person | null; onChange: (p: Person | null) => void; exclude: string | null }) {
  const { t } = useI18n();
  const [q, setQ] = useState("");
  const people = usePeople(q.trim(), q.trim().length > 0);
  const results = (people.data ?? []).filter((p) => p.oid !== exclude).slice(0, 5);
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {value ? (
        <div className="ochips">
          <span className="ochip">
            {value.name}
            <button className="ochip__x" type="button" aria-label={t("own.remove", { name: value.name })} onClick={() => onChange(null)}>
              <Icon name="close" />
            </button>
          </span>
        </div>
      ) : (
        <>
          <span className="search">
            <Icon name="search" />
            <input className="input" id={id} autoComplete="off" placeholder={t("own.search")} value={q} onChange={(e) => setQ(e.target.value)} />
          </span>
          <div className="own-res">
            {q.trim() && !results.length && !people.isFetching ? <span className="muted">{t("own.none")}</span> : null}
            {results.map((p) => (
              <button
                key={p.oid}
                className="own-opt"
                type="button"
                onClick={() => {
                  onChange(p);
                  setQ("");
                }}
              >
                <span className="cell-title">
                  <strong>{p.name}</strong>
                  <span>{p.email}</span>
                </span>
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

export function NewAppModal({ onClose }: { onClose: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const create = useCreateApp();
  const [name, setName] = useState("");
  const [importance, setImportance] = useState<Importance>("high");
  const [owner1, setOwner1] = useState<Person | null>(null);
  const [owner2, setOwner2] = useState<Person | null>(null);
  const [notify, setNotify] = useState("");
  const [repo, setRepo] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setError(null);
    if (!name.trim()) return setError(t("na.e.name"));
    if (!owner1) return setError(t("na.e.owner"));
    try {
      await create.mutateAsync({
        name: name.trim(),
        importance,
        owner_oids: [owner1.oid, ...(owner2 && owner2.oid !== owner1.oid ? [owner2.oid] : [])],
        notify_emails: notify.split(",").map((x) => x.trim()).filter(Boolean),
        repository: repo.trim() || undefined,
      });
      toast(t("na.added", { name: name.trim() }), t("na.addedSub"));
      onClose();
    } catch (e) {
      setError(e instanceof ApiError && e.detail === "name_taken" ? t("na.e.dup") : e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <Modal
      title={t("na.title")}
      onClose={onClose}
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={create.isPending} onClick={() => void save()}>
            {t("save")}
          </button>
        </>
      }
    >
      <div className="field">
        <label htmlFor="naName">{t("na.name")} *</label>
        <input className="input" id="naName" autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="naImp">{t("na.imp")}</label>
        <select className="select" id="naImp" value={importance} onChange={(e) => setImportance(e.target.value as Importance)}>
          {IMPORTANCES.map((x) => (
            <option key={x} value={x}>
              {t(`imp.${x}`)}
            </option>
          ))}
        </select>
      </div>
      <PersonPick id="naOwner1" label={`${t("na.owner1")} *`} value={owner1} onChange={setOwner1} exclude={owner2?.oid ?? null} />
      <PersonPick id="naOwner2" label={t("na.owner2")} value={owner2} onChange={setOwner2} exclude={owner1?.oid ?? null} />
      <div className="field">
        <label htmlFor="naNotify">{t("na.notify")}</label>
        <input className="input" id="naNotify" autoComplete="off" value={notify} onChange={(e) => setNotify(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="naRepo">{t("na.repo")}</label>
        <input className="input" id="naRepo" autoComplete="off" placeholder="csop-ai/…" value={repo} onChange={(e) => setRepo(e.target.value)} />
      </div>
      <span className="field__error" role="alert">
        {error ?? ""}
      </span>
    </Modal>
  );
}

export function RemoveAppModal({ appId, onClose }: { appId: string; onClose: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const detail = useAppDetail(appId);
  const remove = useRemoveApp();
  const [error, setError] = useState<string | null>(null);
  const a = detail.data;

  async function confirm() {
    if (!a) return;
    setError(null);
    try {
      const r = await remove.mutateAsync({ id: a.id, row_version: a.row_version });
      toast(t("del.done", { app: a.name }), t("del.doneSub", { id: r.audit_event }));
      onClose();
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? t("own.conflict") : e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <Modal
      title={t("del.title")}
      sub={a?.name}
      onClose={onClose}
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={!a || remove.isPending} onClick={() => void confirm()}>
            <Icon name="trash" />
            {t("del.title")}
          </button>
        </>
      }
    >
      <div className="lock-note">
        <Icon name="info" />
        <span>{a ? t("del.body", { app: a.name, n: a.finding_counts.total, todo: a.finding_counts.to_do }) : "…"}</span>
      </div>
      {error ? (
        <span className="field__error" role="alert">
          {error}
        </span>
      ) : null}
    </Modal>
  );
}

/** 「⋯」 on a Scan Runs row: the only entry to remove an Application there. */
export function RowMenu({ label, onRemove }: { label: string; onRemove: () => void }) {
  const { t } = useI18n();
  return (
    <details className="rowmenu">
      <summary className="icon-btn icon-btn--sm" aria-label={`${t("del.more")} · ${label}`}>
        <Icon name="more" />
      </summary>
      <div className="rowmenu__panel">
        <button className="rowmenu__item" type="button" onClick={onRemove}>
          <Icon name="trash" />
          {t("del.title")}
        </button>
      </div>
    </details>
  );
}
