// 「上传扫描结果」 (Spec 0016): application first, then a SARIF / JSON file, a PDF / Word report or manual entry.
// Files and reports become a pending draft that is checked row by row; manual entry is checked in the form. Both
// list 「确认后将转为已完成的问题（n）」 before 「确认入库」 - the only guard against a partial retest closing
// the rest of its series. Drafts never reach any list, statistic or reminder until confirmed.
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { ApiError } from "../../api/client";
import {
  useClosingPreview,
  useConfirmUpload,
  useCreateUpload,
  useDiscardUpload,
  useDraft,
  useEditDraftItem,
  type UploadMetaInput,
} from "../../api/hooks";
import type { AnySeverity, ClosingFinding, DraftItem, ItemInput, ManualDraft, TestType, UploadMethod } from "../../api/types";
import { SEVERITIES, TEST_TYPES } from "../../api/types";
import { useMeRequired } from "../../auth/context";
import { Icon } from "../../components/Icon";
import { Modal } from "../../components/Overlays";
import { useToast } from "../../components/toast";
import { Seg, SevBadge } from "../../components/ui";
import { useI18n, type MessageKey } from "../../i18n";
import { hkToday } from "../../lib/format";
import { BLANK, itemToRow, rowChanges, rowToItem, type Row } from "../../lib/manualRows";
import { useSevLabel } from "../../lib/labels";
import { can } from "../../lib/permissions";

const filled = (r: Row) => Boolean(r.title.trim() && r.loc.trim());
const touched = (r: Row) => Boolean(r.title.trim() || r.rule.trim() || r.loc.trim() || r.description.trim() || r.recommendation.trim());

function errorKey(e: unknown): MessageKey | null {
  if (!(e instanceof ApiError)) return null;
  const map: Record<string, MessageKey> = {
    unsupported_format: "up.e.format",
    file_too_large: "up.e.size",
    unsafe_archive: "up.e.archive",
    metadata_invalid: "up.e.required",
    file_required: "up.e.file",
    draft_empty: "up.e.none",
    closing_changed: "up.e.changed",
    item_title_required: "up.e.rows",
    row_version_conflict: "own.conflict",
  };
  return map[e.detail] ?? (e.status === 404 ? "up.e.app" : null);
}

function errorText(t: (key: MessageKey) => string, e: unknown): string {
  const key = errorKey(e);
  return key ? t(key) : e instanceof Error ? e.message : String(e);
}

function ClosingList({ items }: { items: ClosingFinding[] }) {
  const { t } = useI18n();
  if (!items.length) return null;
  return (
    <div className="field field--wide">
      <span className="field__label">{t("up.closing", { n: items.length })}</span>
      <div className="up-picks">
        {items.map((f) => (
          <div className="check-row" key={f.id}>
            <span className="mono faint">{f.key}</span>
            <SevBadge sev={f.severity} />
            <span className="scope-name">{f.title}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function SevSelect({ value, onChange, label }: { value: AnySeverity; onChange: (v: AnySeverity) => void; label: string }) {
  const sevLabel = useSevLabel();
  return (
    <select className="select" aria-label={label} value={value} onChange={(e) => onChange(e.target.value as AnySeverity)}>
      {[...SEVERITIES, "info" as const].map((s) => (
        <option key={s} value={s}>
          {sevLabel(s)}
        </option>
      ))}
    </select>
  );
}

interface FormState {
  app: string;
  method: "report" | "file" | "manual";
  type: TestType;
  vendor: string;
  date: string;
  version: string;
  note: string;
  file: File | null;
  rows: Row[];
}

export function UploadModal({ appId, uploadId, onClose }: { appId?: string; uploadId?: number; onClose: () => void }) {
  const { t } = useI18n();
  const me = useMeRequired();
  const toast = useToast();
  const navigate = useNavigate();
  const apps = useMemo(() => me.applications.filter((a) => can(me, "upload_scan_results", a.id)), [me]);
  const [form, setForm] = useState<FormState>({
    app: appId && apps.some((a) => a.id === appId) ? appId : apps.length === 1 ? (apps[0]?.id ?? "") : "",
    method: "report",
    type: "pentest",
    vendor: "",
    date: "",
    version: "",
    note: "",
    file: null,
    rows: [{ ...BLANK }],
  });
  const [draftId, setDraftId] = useState<number | null>(uploadId ?? null);
  const [manualDraft, setManualDraft] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [manualError, setManualError] = useState<string | null>(null);
  const create = useCreateUpload();
  const confirmUpload = useConfirmUpload();
  const draft = useDraft(draftId ?? manualDraft);
  const closing = useManualClosing({ app: form.app, type: form.type, date: form.date, rows: form.rows }, form.method === "manual");
  const confirmNow = (id: number, rowVersion: number, ids: number[]) =>
    confirmUpload.mutateAsync({ id, row_version: rowVersion, closing_finding_ids: ids });
  const set = (patch: Partial<FormState>) => {
    setError(null);
    setForm((f) => ({ ...f, ...patch }));
  };

  const meta = (): UploadMetaInput => ({
    application_id: form.app,
    method: (form.method === "manual" ? "manual_entry" : form.method) as UploadMethod,
    test_type: form.type,
    test_completed_on: form.date,
    tool_vendor: form.vendor.trim() || undefined,
    version_ref: form.version.trim() || undefined,
    notes: form.note.trim() || undefined,
  });

  function check(): MessageKey | null {
    if (!form.app) return "up.e.app";
    if (!form.date) return "up.e.required";
    if (form.method !== "manual" && !form.file) return "up.e.file";
    if (form.method === "manual" && form.rows.some((r) => touched(r) && !filled(r))) return "up.e.rows";
    return null;
  }

  async function parse() {
    const problem = check();
    if (problem) return setError(t(problem));
    try {
      const created = await create.mutateAsync({ meta: meta(), file: form.file ?? undefined });
      setDraftId(created.id);
    } catch (e) {
      setError(errorText(t, e));
    }
  }

  async function importManual() {
    const problem = check() ?? (!form.rows.some(filled) && !closing.length ? "up.e.none" : null);
    if (problem) return setError(t(problem));
    const items = form.rows.filter(filled).map(rowToItem);
    let created: ManualDraft;
    try {
      created = await create.mutateAsync({ meta: meta(), items });
    } catch (e) {
      return setError(errorText(t, e));
    }
    const shown = closing.map((f) => f.id).sort().join(",");
    const now = created.closing_findings.map((f) => f.id).sort().join(",");
    if (shown !== now) {
      setManualDraft(created.id); // the list changed since it was shown: confirm it once more
      return;
    }
    try {
      const r = await confirmNow(created.id, created.row_version, created.closing_findings.map((f) => f.id));
      finished(r.run_label, r.scan_run_id);
    } catch (e) {
      // The draft exists now: retry that one, never create a second.
      setManualError(errorText(t, e));
      setManualDraft(created.id);
    }
  }

  const finished = (label: string, scanRunId: number) => {
    onClose();
    navigate(`/findings/runs/${scanRunId}`);
    toast(t("up.done"), t("up.doneSub2", { app: apps.find((a) => a.id === form.app)?.name ?? form.app, run: label }));
  };

  if (manualDraft !== null && draft.data) return <ManualConfirm draft={draft.data} initialError={manualError} onClose={onClose} onDone={finished} />;
  if (draftId !== null && draft.data)
    return (
      <DraftStep
        draft={draft.data}
        onClose={(saved) => {
          if (saved) toast(t("up.drafted"), t("up.draftedSub", { app: draft.data?.application.name ?? "" }));
          onClose();
        }}
        onBack={uploadId ? null : () => setDraftId(null)}
        onDone={finished}
      />
    );
  if (draftId !== null || manualDraft !== null)
    return (
      <Modal title={t("up.draft")} onClose={onClose} foot={null}>
        <div aria-busy="true">…</div>
      </Modal>
    );

  return (
    <Modal
      title={t("up.open")}
      onClose={onClose}
      wide
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          {form.method === "manual" ? (
            <button className="btn btn--primary" type="button" disabled={create.isPending || confirmUpload.isPending} onClick={() => void importManual()}>
              {t("up.confirm", { n: form.rows.filter(filled).length })}
            </button>
          ) : (
            <button className="btn btn--primary" type="button" disabled={create.isPending} onClick={() => void parse()}>
              {form.method === "file" ? <Icon name="upload" /> : null}
              {t(form.method === "file" ? "up.upload" : "up.parse")}
            </button>
          )}
        </>
      }
    >
      <div className="up-grid">
        <div className="field">
          <label htmlFor="upApp">{t("up.app")} *</label>
          <select className="select" id="upApp" value={form.app} onChange={(e) => set({ app: e.target.value })}>
            <option value="">{t("up.pickApp")}</option>
            {apps.map((a) => (
              <option key={a.id} value={a.id}>
                {a.onboarding_status === "onboarded" ? a.name : `${a.name} · ${t("al.pending")}`}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <span className="field__label">{t("up.method")} *</span>
          <Seg<FormState["method"]>
            label={t("up.method")}
            value={form.method}
            onChange={(m) => set({ method: m, file: null })}
            options={[
              { value: "report", label: t("up.m.pdf") },
              { value: "file", label: t("up.m.file") },
              { value: "manual", label: t("up.m.manual") },
            ]}
          />
        </div>
        <div className="field">
          <label htmlFor="upType">{t("up.type")} *</label>
          <select className="select" id="upType" value={form.type} onChange={(e) => set({ type: e.target.value as TestType })}>
            {TEST_TYPES.map((x) => (
              <option key={x} value={x}>
                {t(`up.t.${x}`)}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="upVendor">{t("up.vendorOpt")}</label>
          <input className="input" id="upVendor" autoComplete="off" value={form.vendor} onChange={(e) => set({ vendor: e.target.value })} />
        </div>
        <div className="field">
          <label htmlFor="upDate">{t("up.date")} *</label>
          <input className="input" type="date" id="upDate" max={hkToday()} value={form.date} onChange={(e) => set({ date: e.target.value })} />
        </div>
        <div className="field">
          <label htmlFor="upVersion">{t("up.version")}</label>
          <input className="input" id="upVersion" autoComplete="off" value={form.version} onChange={(e) => set({ version: e.target.value })} />
        </div>
        <div className="field field--wide">
          <label htmlFor="upNote">{t("up.note")}</label>
          <input className="input" id="upNote" autoComplete="off" value={form.note} onChange={(e) => set({ note: e.target.value })} />
        </div>
        {form.method === "manual" ? (
          <>
            <ManualRows rows={form.rows} onChange={(rows) => set({ rows })} />
            <ClosingList items={closing} />
          </>
        ) : (
          <div className="field field--wide">
            <label htmlFor="upFile">{t("up.file")} *</label>
            <div className="up-file">
              <input
                type="file"
                id="upFile"
                accept={form.method === "report" ? ".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document" : ".sarif,.json,.zip,application/json"}
                onChange={(e) => set({ file: e.target.files?.[0] ?? null })}
              />
              {form.file ? <span className="up-file__meta">{`${form.file.name} · ${Math.max(1, Math.round(form.file.size / 1024))} KB`}</span> : null}
            </div>
          </div>
        )}
      </div>
      <span className="field__error" role="alert">
        {error ?? ""}
      </span>
    </Modal>
  );
}

function ManualRows({ rows, onChange }: { rows: Row[]; onChange: (rows: Row[]) => void }) {
  const { t } = useI18n();
  const edit = (i: number, patch: Partial<Row>) => onChange(rows.map((r, k) => (k === i ? { ...r, ...patch } : r)));
  const input = (i: number, key: "title" | "rule" | "loc" | "description" | "recommendation", label: MessageKey) => (
    <td className={key === "title" || key === "loc" ? "c-wide" : undefined}>
      <input className="input" aria-label={t(label)} autoComplete="off" value={rows[i]?.[key] ?? ""} onChange={(e) => edit(i, { [key]: e.target.value })} />
    </td>
  );
  return (
    <div className="field field--wide">
      <span className="field__label">{t("up.m.manual")} *</span>
      <div className="up-rows">
        <table className="table">
          <thead>
            <tr>
              <th>{t("up.f.title")}</th>
              <th>{t("up.f.sev")}</th>
              <th>{t("up.f.rule")}</th>
              <th>{t("up.f.loc")}</th>
              <th>{t("up.f.desc")}</th>
              <th>{t("up.f.fix")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                {input(i, "title", "up.f.title")}
                <td>
                  <SevSelect label={t("up.f.sev")} value={r.severity} onChange={(severity) => edit(i, { severity })} />
                </td>
                {input(i, "rule", "up.f.rule")}
                {input(i, "loc", "up.f.loc")}
                {input(i, "description", "up.f.desc")}
                {input(i, "recommendation", "up.f.fix")}
                <td>
                  <button className="icon-btn icon-btn--sm" type="button" aria-label={t("up.remove")} onClick={() => onChange(rows.length > 1 ? rows.filter((_, k) => k !== i) : [{ ...BLANK }])}>
                    <Icon name="close" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div>
        <button className="btn btn--sm" type="button" onClick={() => onChange([...rows, { ...BLANK }])}>
          <Icon name="plus" />
          {t("up.add")}
        </button>
      </div>
    </div>
  );
}

/** Manual entry after it was saved as a draft: show the closing list once more and confirm. */
function ManualConfirm({
  draft,
  initialError,
  onClose,
  onDone,
}: {
  draft: ManualDraft;
  initialError: string | null;
  onClose: () => void;
  onDone: (label: string, runId: number) => void;
}) {
  const { t } = useI18n();
  const confirm = useConfirmUpload();
  const [error, setError] = useState<string | null>(initialError);
  async function submit() {
    setError(null);
    try {
      const r = await confirm.mutateAsync({ id: draft.id, row_version: draft.row_version, closing_finding_ids: draft.closing_findings.map((f) => f.id) });
      onDone(r.run_label, r.scan_run_id);
    } catch (e) {
      setError(errorText(t, e));
    }
  }
  return (
    <Modal
      title={t("up.draft")}
      sub={draft.application.name}
      onClose={onClose}
      wide
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={confirm.isPending || !draft.can_confirm} onClick={() => void submit()}>
            {t("up.confirm", { n: draft.counts.included })}
          </button>
        </>
      }
    >
      <DraftRowsView draft={draft} editable={false} />
      <ClosingList items={draft.closing_findings} />
      <span className="field__error" role="alert">
        {error ?? (draft.can_confirm ? "" : t("up.e.none"))}
      </span>
    </Modal>
  );
}

function DraftRowsView({ draft, editable }: { draft: ManualDraft; editable: boolean }) {
  const { t } = useI18n();
  const edit = useEditDraftItem(draft.id);
  const [error, setError] = useState<string | null>(null);
  const version = useRef(draft.row_version);
  useEffect(() => {
    version.current = draft.row_version;
  }, [draft.row_version]);

  async function change(seq: number | null, changes: Partial<ItemInput>) {
    setError(null);
    try {
      const next = await edit.mutateAsync({ seq, row_version: version.current, changes });
      version.current = next.row_version;
    } catch (e) {
      setError(errorText(t, e));
    }
  }

  return (
    <>
      <div className="up-rows">
        <table className="table">
          <thead>
            <tr>
              <th>{t("up.include")}</th>
              <th>{t("up.f.title")}</th>
              <th>{t("up.f.sev")}</th>
              <th>{t("up.f.rule")}</th>
              <th>{t("up.f.loc")}</th>
              <th>{t("up.page")}</th>
            </tr>
          </thead>
          <tbody>
            {draft.items.map((item) => (
              <DraftRow key={item.seq} item={item} editable={editable} onChange={(changes) => void change(item.seq, changes)} />
            ))}
          </tbody>
        </table>
      </div>
      {editable ? (
        <div>
          <button className="btn btn--sm" type="button" onClick={() => void change(null, { title: t("up.newTitle"), severity: "high" })}>
            <Icon name="plus" />
            {t("up.add")}
          </button>
        </div>
      ) : null}
      {error ? (
        <span className="field__error" role="alert">
          {error}
        </span>
      ) : null}
    </>
  );
}

function DraftRow({ item, editable, onChange }: { item: DraftItem; editable: boolean; onChange: (changes: Partial<ItemInput>) => void }) {
  const { t } = useI18n();
  const [row, setRow] = useState<Row>(() => itemToRow(item));
  // Re-read the row only when this item changed on the server: a save of another row bumps the draft version but
  // must not throw away what is being typed here.
  const itemKey = JSON.stringify(item);
  const [seen, setSeen] = useState(itemKey);
  if (seen !== itemKey) {
    setSeen(itemKey);
    setRow(itemToRow(item));
  }
  const commit = (patch: Partial<Row>) => {
    const next = { ...row, ...patch };
    setRow(next);
    const changes = rowChanges(item, itemToRow(item), next);
    if (Object.keys(changes).length) onChange(changes);
  };
  const text = (key: "title" | "rule" | "loc" | "page", label: MessageKey) => (
    <td className={key === "title" || key === "loc" ? "c-wide" : undefined}>
      {editable ? (
        <input
          className={`input${key === "page" ? " input--page" : ""}`}
          aria-label={t(label)}
          autoComplete="off"
          value={row[key]}
          onChange={(e) => setRow((r) => ({ ...r, [key]: e.target.value }))}
          onBlur={(e) => {
            if (e.target.value !== itemToRow(item)[key]) commit({ [key]: e.target.value });
          }}
        />
      ) : (
        <span className={key === "rule" || key === "loc" ? "mono" : undefined}>{row[key] || "—"}</span>
      )}
    </td>
  );
  return (
    <tr>
      <td>
        <input className="checkbox" type="checkbox" checked={row.included} disabled={!editable} aria-label={t("up.include")} onChange={(e) => commit({ included: e.target.checked })} />
      </td>
      {text("title", "up.f.title")}
      <td>{editable ? <SevSelect label={t("up.f.sev")} value={row.severity} onChange={(severity) => commit({ severity })} /> : <SevBadge sev={row.severity} />}</td>
      {text("rule", "up.f.rule")}
      {text("loc", "up.f.loc")}
      {text("page", "up.page")}
    </tr>
  );
}

/** The pending draft of a file or report: rows can be edited, excluded and added; the closing list follows. */
export function DraftStep({
  draft,
  onClose,
  onBack,
  onDone,
}: {
  draft: ManualDraft;
  onClose: (saved: boolean) => void;
  onBack: (() => void) | null;
  onDone: (label: string, runId: number) => void;
}) {
  const { t } = useI18n();
  const confirm = useConfirmUpload();
  const discard = useDiscardUpload(draft.id);
  const [error, setError] = useState<string | null>(null);
  const file = draft.files[0];
  const unrecognised = draft.parse_status === "unrecognised";

  async function submit() {
    setError(null);
    try {
      const r = await confirm.mutateAsync({ id: draft.id, row_version: draft.row_version, closing_finding_ids: draft.closing_findings.map((f) => f.id) });
      onDone(r.run_label, r.scan_run_id);
    } catch (e) {
      setError(errorText(t, e));
    }
  }

  return (
    <Modal
      title={t("up.draft")}
      sub={`${draft.application.name} · ${draft.run_label ?? ""}`}
      onClose={() => onClose(true)}
      wide
      foot={
        <>
          {onBack ? (
            <button
              className="btn btn--ghost push-left"
              type="button"
              onClick={() => {
                void discard.mutateAsync({ row_version: draft.row_version }).finally(onBack);
              }}
            >
              <Icon name="back" />
              {t("up.back")}
            </button>
          ) : null}
          <button className="btn" type="button" onClick={() => onClose(true)}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={confirm.isPending || !draft.can_confirm} onClick={() => void submit()}>
            {t("up.confirm", { n: draft.counts.included })}
          </button>
        </>
      }
    >
      <div className="lock-note">
        <Icon name="file" />
        <span>{t("up.draftSub", { file: file?.name ?? "—", n: draft.counts.total })}</span>
      </div>
      {unrecognised ? (
        <div className="lock-note">
          <Icon name="info" />
          <span>{t("up.unrecognised")}</span>
        </div>
      ) : null}
      <DraftRowsView draft={draft} editable />
      <ClosingList items={draft.closing_findings} />
      <span className="field__error" role="alert">
        {error ?? (draft.can_confirm ? "" : t("up.e.none"))}
      </span>
    </Modal>
  );
}

/** Closing preview for the manual-entry form, refreshed as rows change (nothing is saved). */
function useManualClosing(form: { app: string; type: TestType; date: string; rows: Row[] }, enabled: boolean): ClosingFinding[] {
  const { mutateAsync } = useClosingPreview();
  const [list, setList] = useState<ClosingFinding[]>([]);
  const body = useMemo(
    () => ({ application_id: form.app, test_type: form.type, test_completed_on: form.date || hkToday(), items: form.rows.filter(filled).map(rowToItem) }),
    [form.app, form.type, form.date, form.rows],
  );
  useEffect(() => {
    if (!enabled || !body.application_id) return;
    let live = true;
    const timer = window.setTimeout(() => {
      mutateAsync(body)
        .then((r) => {
          if (live) setList(r.closing_findings);
        })
        .catch(() => {
          if (live) setList([]);
        });
    }, 350);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [enabled, body, mutateAsync]);
  return enabled && form.app ? list : [];
}
