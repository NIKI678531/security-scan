// Page filter band (ADR 0024 D14): time, Application, Owner, severity, state - the same five fields on every
// business page, each page with its own values and options from that page's data scope. Overview and Findings pick
// several Applications (draft + 「应用」, Spec 0014).
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { useScope } from "../api/hooks";
import type { FilterScope } from "../api/types";
import { SEVERITIES } from "../api/types";
import { useI18n } from "../i18n";
import type { PageFilterState, Period, StateFilter } from "../lib/filters";
import { hkToday } from "../lib/format";
import { useSevLabel } from "../lib/labels";
import { Icon } from "./Icon";

interface Option {
  value: string;
  label: string;
}

function Field({ id, label, value, options, onChange }: { id: string; label: string; value: string; options: Option[]; onChange: (v: string) => void }) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select className="select" id={id} value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </div>
  );
}

export function PageFilters({
  multi = false,
  scopePage,
  value,
  onChange,
  extraField,
  extraRows,
  idPrefix = "pf",
}: {
  multi?: boolean;
  scopePage?: "overview" | "findings" | "reports";
  value: PageFilterState;
  onChange: (next: PageFilterState) => void;
  extraField?: ReactNode;
  extraRows?: ReactNode;
  idPrefix?: string;
}) {
  const { t } = useI18n();
  const sevLabel = useSevLabel();
  const scope = useScope(scopePage);
  const apps = scope.data?.applications ?? [];
  const owners = scope.data?.owners ?? [];
  const set = (patch: Partial<PageFilterState>) => onChange({ ...value, ...patch });
  const today = hkToday();

  return (
    <section className={`filters${extraField ? " filters--6" : ""}`} aria-label={t("pf.label")}>
      <Field
        id={`${idPrefix}-period`}
        label={t("f.time")}
        value={value.period}
        onChange={(v) => set({ period: v as Period, from: v === "custom" ? value.from || `${today.slice(0, 8)}01` : "", to: v === "custom" ? value.to || today : "" })}
        options={(["month", "14d", "week", "custom"] as const).map((p) => ({ value: p, label: t(`period.${p}`) }))}
      />
      {multi ? (
        <AppMultiSelect scope={scope.data} value={value.apps} onApply={(ids) => set({ apps: ids })} />
      ) : (
        <Field
          id={`${idPrefix}-app`}
          label={t("f.app")}
          value={value.app}
          onChange={(v) => set({ app: v })}
          options={[
            { value: "all", label: t("f.allApps") },
            ...apps.map((a) => ({ value: a.id, label: a.onboarding_status === "onboarded" ? a.name : t("grp.pendingOpt", { app: a.name }) })),
          ]}
        />
      )}
      <Field
        id={`${idPrefix}-owner`}
        label={t("f.owner")}
        value={value.owner}
        onChange={(v) => set({ owner: v })}
        options={[{ value: "all", label: t("f.allOwners") }, ...owners.map((o) => ({ value: o.oid, label: o.name }))]}
      />
      <Field
        id={`${idPrefix}-sev`}
        label={t("f.severity")}
        value={value.sev}
        onChange={(v) => set({ sev: v })}
        options={[{ value: "all", label: t("f.allSev") }, ...SEVERITIES.map((s) => ({ value: s, label: sevLabel(s) }))]}
      />
      <Field
        id={`${idPrefix}-state`}
        label={t("f.state")}
        value={value.state}
        onChange={(v) => set({ state: v as StateFilter })}
        options={[
          { value: "all", label: t("state.all") },
          { value: "to_do", label: t("state.todo") },
          { value: "done", label: t("state.done") },
        ]}
      />
      {extraField}
      {value.period === "custom" ? (
        <div className="filters__range">
          <div className="field">
            <label htmlFor={`${idPrefix}-from`}>{t("f.from")}</label>
            <input className="input" type="date" id={`${idPrefix}-from`} value={value.from} max={today} onChange={(e) => set({ from: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor={`${idPrefix}-to`}>{t("f.to")}</label>
            <input className="input" type="date" id={`${idPrefix}-to`} value={value.to} max={today} onChange={(e) => set({ to: e.target.value })} />
          </div>
        </div>
      ) : null}
      {extraRows}
    </section>
  );
}

/** Applications multi-select (Spec 0011 round 6): ticks change a draft; only 「应用」 applies it. */
export function AppMultiSelect({ scope, value, onApply }: { scope: FilterScope | undefined; value: string[]; onApply: (ids: string[]) => void }) {
  const { t, lang } = useI18n();
  const all = useMemo(() => (scope?.applications ?? []).map((a) => a.id), [scope]);
  const current = value.length ? value : all;
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [draft, setDraft] = useState<string[]>(current);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const allBox = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) return;
    function outside(e: MouseEvent) {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false);
    }
    function esc(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setOpen(false);
        button.current?.focus();
      }
    }
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  useEffect(() => {
    if (allBox.current) allBox.current.indeterminate = draft.length > 0 && draft.length < all.length;
  }, [draft, all.length]);

  const names = (scope?.applications ?? []).filter((a) => current.includes(a.id)).map((a) => a.name);
  const sep = lang === "zh-CN" ? "、" : ", ";
  const label = current.length === all.length ? t("ms.all") : current.length <= 2 ? names.join(sep) : t("ms.n", { n: current.length });
  const needle = q.trim().toLowerCase();
  const list = (scope?.applications ?? []).filter((a) => !needle || a.name.toLowerCase().includes(needle));
  const onb = list.filter((a) => a.onboarding_status === "onboarded");
  const pend = list.filter((a) => a.onboarding_status !== "onboarded");
  const allOn = draft.length === all.length;

  const toggle = (id: string, on: boolean) => setDraft((d) => (on ? [...d.filter((x) => x !== id), id] : d.filter((x) => x !== id)));
  const row = (a: (typeof list)[number]) => {
    const on = draft.includes(a.id);
    return (
      <label className={`ms__opt${on ? " is-on" : ""}`} key={a.id}>
        <input className="checkbox" type="checkbox" checked={on} onChange={(e) => toggle(a.id, e.target.checked)} />
        <span className="scope-name">{a.name}</span>
        {a.onboarding_status === "onboarded" ? (
          <span className="scope-meta num">{`${t("grp.todo")} ${a.to_do ?? 0}`}</span>
        ) : (
          <span className="tag">{t("ms.pend")}</span>
        )}
      </label>
    );
  };

  return (
    <div className="field ms" ref={root}>
      <span className="field__label" id="msLbl">
        {t("f.app")}
      </span>
      <button
        ref={button}
        className="ms__btn"
        type="button"
        id="pf-apps"
        aria-haspopup="true"
        aria-expanded={open}
        aria-controls="msPop"
        aria-labelledby="msLbl msVal"
        onClick={() => {
          setDraft(current);
          setQ("");
          setOpen((o) => !o);
        }}
      >
        <span className="ms__label" id="msVal">
          {label}
        </span>
      </button>
      {open ? (
        <div className="ms__pop is-entering" id="msPop" role="group" aria-labelledby="msLbl">
          <span className="search">
            <Icon name="search" />
            <label className="sr-only" htmlFor="msQ">
              {t("ms.search")}
            </label>
            <input className="input" id="msQ" value={q} placeholder={t("ms.search")} autoComplete="off" onChange={(e) => setQ(e.target.value)} autoFocus />
          </span>
          <label className="ms__opt ms__opt--all">
            <input ref={allBox} className="checkbox" type="checkbox" checked={allOn} onChange={() => setDraft(allOn ? [] : all)} />
            <span className="scope-name">{t(allOn ? "ms.unselAll" : "ms.selAll")}</span>
            <span className="scope-meta num">{t("ms.count", { n: draft.length, t: all.length })}</span>
          </label>
          <div className="ms__list">
            {list.length ? (
              <>
                {onb.length ? <span className="ms__group">{t("ms.onb")}</span> : null}
                {onb.map(row)}
                {pend.length ? <span className="ms__group">{t("ms.pend")}</span> : null}
                {pend.map(row)}
              </>
            ) : (
              <span className="muted">{t("ms.none")}</span>
            )}
          </div>
          <div className="ms__foot">
            <span className="field__error" role="status">
              {draft.length ? "" : t("ms.needOne")}
            </span>
            <button className="btn btn--sm" type="button" onClick={() => setOpen(false)}>
              {t("cancel")}
            </button>
            <button
              className="btn btn--sm btn--primary"
              type="button"
              disabled={!draft.length}
              onClick={() => {
                onApply(draft.length === all.length ? [] : draft);
                setOpen(false);
                button.current?.focus();
              }}
            >
              {t("ms.apply", { n: draft.length })}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
