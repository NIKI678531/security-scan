import { useState } from "react";

import type { FindingDetailOut, PersonOut, Priority } from "../../api/types";
import { PriorityBadge } from "../../components/Badges";
import { ConfirmCheck, FormDialog } from "../../components/Dialog";
import { PersonPicker } from "../../components/PersonPicker";
import { hkToday, parseFindingRef } from "../../lib/format";
import { EXCEPTION_LABEL, PRIORITIES, PRIORITY_META, statusMeta } from "../../lib/vocab";

export interface DialogCommon {
  finding: FindingDetailOut;
  busy: boolean;
  error: unknown;
  onClose: () => void;
  /** Sends the write; the page handles success, 409 refresh and toasts. */
  submit: (action: string, body: Record<string, unknown>, success: string) => void;
}

function Reason({
  id,
  label = "Reason",
  value,
  onChange,
  required,
  min,
  hint,
  placeholder,
}: {
  id: string;
  label?: string;
  value: string;
  onChange: (value: string) => void;
  required?: boolean;
  min?: number;
  hint?: string;
  placeholder?: string;
}) {
  return (
    <div className="field">
      <label htmlFor={id} className={required ? "req" : undefined}>
        {label}
      </label>
      <textarea id={id} className="textarea" value={value} maxLength={4000} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
      {(hint || min) && <div className="field__hint">{hint ?? `At least ${min} characters.`}</div>}
    </div>
  );
}

// ------------------------------------------------------------------ assign

export function AssignDialog({ finding, busy, error, onClose, submit }: DialogCommon) {
  const [person, setPerson] = useState<PersonOut | null>(null);
  const [comment, setComment] = useState("");
  return (
    <FormDialog
      open
      title={`Assign ${finding.key}`}
      description={finding.assignee_name ? `Currently assigned to ${finding.assignee_name}.` : "Currently unassigned."}
      onClose={onClose}
      onSubmit={() =>
        person &&
        submit(
          "assign",
          { row_version: finding.row_version, assignee_oid: person.oid, assignee_name: person.name, comment: comment.trim() || null },
          `Assigned to ${person.name}`,
        )
      }
      submitLabel="Assign"
      submitDisabled={!person}
      busy={busy}
      error={error}
    >
      <PersonPicker applicationId={finding.application_id} value={person} onChange={setPerson} autoFocus />
      <Reason id="assign-comment" label="Comment" value={comment} onChange={setComment} hint="Optional. Visible in the timeline." />
    </FormDialog>
  );
}

// ------------------------------------------------------------------ priority

export function PriorityDialog({ finding, busy, error, onClose, submit }: DialogCommon) {
  const [priority, setPriority] = useState<Priority | "">(finding.business_priority ?? "");
  const [reason, setReason] = useState("");
  const current = finding.business_priority;
  const lowering = current && priority && PRIORITY_META[priority].rank < PRIORITY_META[current].rank;
  return (
    <FormDialog
      open
      title="Set business priority"
      description={
        <>
          Scanner severity stays <PriorityBadge value={finding.scanner_severity} /> — only the business priority changes. The original value, new
          value, reason, actor and time are recorded.
        </>
      }
      onClose={onClose}
      onSubmit={() =>
        priority && submit("priority", { row_version: finding.row_version, priority, reason: reason.trim() }, `Priority set to ${PRIORITY_META[priority].label}`)
      }
      submitLabel="Set priority"
      submitDisabled={!priority || priority === current || reason.trim().length < 5}
      busy={busy}
      error={error}
    >
      <fieldset className="field" style={{ border: 0, padding: 0, margin: 0 }}>
        <legend className="field__label req">Business priority</legend>
        <div className="row-wrap" style={{ marginTop: 4 }}>
          {PRIORITIES.map((p) => (
            <label key={p} className="checkbox" style={{ padding: "4px 6px", borderRadius: 4, background: priority === p ? "var(--surface-selected)" : undefined }}>
              <input type="radio" name="priority" value={p} checked={priority === p} onChange={() => setPriority(p)} />
              <PriorityBadge value={p} />
            </label>
          ))}
        </div>
      </fieldset>
      {lowering && (
        <div className="alert alert--warn">
          <span className="alert__icon" aria-hidden="true">
            !
          </span>
          <div>Lowering priority does not extend the existing SLA due date.</div>
        </div>
      )}
      <Reason id="priority-reason" value={reason} onChange={setReason} required min={5} />
    </FormDialog>
  );
}

// ------------------------------------------------------------------ evidence

const EVIDENCE_TYPES = [
  { value: "pull_request", label: "Pull request", needsUri: true },
  { value: "commit", label: "Commit", needsUri: true },
  { value: "deployment", label: "Deployment", needsUri: false },
  { value: "configuration", label: "Configuration change", needsUri: false },
  { value: "manual_verification", label: "Manual verification (Security/IT)", needsUri: false },
  { value: "note", label: "Note", needsUri: false },
] as const;

export function EvidenceDialog({ busy, error, onClose, submit }: DialogCommon) {
  const [type, setType] = useState<(typeof EVIDENCE_TYPES)[number]["value"]>("pull_request");
  const [uri, setUri] = useState("");
  const [description, setDescription] = useState("");
  const [result, setResult] = useState<"" | "passed" | "failed">("");
  const [visibility, setVisibility] = useState<"internal" | "restricted">("internal");
  const meta = EVIDENCE_TYPES.find((t) => t.value === type)!;
  const uriValid = !uri || /^https:\/\//i.test(uri.trim());
  const ready = uriValid && (meta.needsUri ? Boolean(uri.trim()) : Boolean(uri.trim() || description.trim())) && (type !== "manual_verification" || result !== "");
  return (
    <FormDialog
      open
      title="Add evidence"
      description="Fix evidence (PR, commit, deployment or configuration) is required before retest and closure."
      onClose={onClose}
      onSubmit={() =>
        submit(
          "evidence",
          {
            type,
            uri: uri.trim() || null,
            description: description.trim() || null,
            result: type === "manual_verification" ? result || null : null,
            visibility,
          },
          "Evidence added",
        )
      }
      submitLabel="Add evidence"
      submitDisabled={!ready}
      busy={busy}
      error={error}
    >
      <div className="grid grid-2">
        <div className="field">
          <label htmlFor="ev-type" className="req">
            Type
          </label>
          <select id="ev-type" className="select" value={type} onChange={(e) => setType(e.target.value as typeof type)}>
            {EVIDENCE_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="ev-vis">Visibility</label>
          <select id="ev-vis" className="select" value={visibility} onChange={(e) => setVisibility(e.target.value as typeof visibility)}>
            <option value="internal">Internal</option>
            <option value="restricted">Restricted (excluded from exports)</option>
          </select>
        </div>
      </div>
      <div className="field">
        <label htmlFor="ev-uri" className={meta.needsUri ? "req" : undefined}>
          Link
        </label>
        <input
          id="ev-uri"
          className="input"
          type="url"
          inputMode="url"
          placeholder="https://github.com/csop-ai/…"
          value={uri}
          maxLength={1000}
          aria-invalid={!uriValid}
          onChange={(e) => setUri(e.target.value)}
        />
        {!uriValid && <div className="field__error">Links must start with https://</div>}
      </div>
      {type === "manual_verification" && (
        <fieldset className="field" style={{ border: 0, padding: 0, margin: 0 }}>
          <legend className="field__label req">Verification result</legend>
          <div className="row" style={{ marginTop: 4, gap: 14 }}>
            {(["passed", "failed"] as const).map((r) => (
              <label key={r} className="checkbox">
                <input type="radio" name="ev-result" checked={result === r} onChange={() => setResult(r)} />
                {r === "passed" ? "Passed — issue no longer present" : "Failed — issue still present"}
              </label>
            ))}
          </div>
        </fieldset>
      )}
      <Reason
        id="ev-desc"
        label="Description"
        value={description}
        onChange={setDescription}
        hint="Do not paste secrets or full source code."
        placeholder="What changed and how it fixes the issue"
      />
    </FormDialog>
  );
}

// ------------------------------------------------------------------ retest

export function RetestDialog({ finding, busy, error, onClose, submit }: DialogCommon) {
  const [comment, setComment] = useState("");
  const [confirm, setConfirm] = useState(false);
  const hasFix = finding.evidence.some((e) => ["pull_request", "commit", "deployment", "configuration"].includes(e.type));
  return (
    <FormDialog
      open
      title="Request retest"
      description="Moves the finding to Ready for retest. Security/IT verifies with a scanner retest or manual verification before closing."
      onClose={onClose}
      onSubmit={() => submit("retest", { row_version: finding.row_version, comment: comment.trim(), confirm: true }, "Retest requested")}
      submitLabel="Request retest"
      submitDisabled={!confirm || comment.trim().length < 5}
      busy={busy}
      error={error}
    >
      {!hasFix && (
        <div className="alert alert--warn">
          <span className="alert__icon" aria-hidden="true">
            !
          </span>
          <div>No fix evidence is recorded yet. Add a PR, commit, deployment or configuration change first — the request will be rejected without it.</div>
        </div>
      )}
      <Reason id="retest-comment" label="What was fixed" value={comment} onChange={setComment} required min={5} />
      <ConfirmCheck checked={confirm} onChange={setConfirm}>
        I confirm the fix is merged/deployed to the scanned branch or environment and is ready for verification.
      </ConfirmCheck>
    </FormDialog>
  );
}

// ------------------------------------------------------------------ close

export function CloseDialog({ finding, busy, error, onClose, submit }: DialogCommon) {
  const [reason, setReason] = useState("");
  const [confirm, setConfirm] = useState(false);
  const blocked = finding.close_blockers.length > 0;
  return (
    <FormDialog
      open
      title={`Close ${finding.key}`}
      description="Security/IT only. Closing requires fix evidence, a retest or manual verification, and a recorded Ready-for-retest step."
      onClose={onClose}
      onSubmit={() => submit("transition", { row_version: finding.row_version, to_status: "closed", reason: reason.trim(), confirm: true }, `${finding.key} closed`)}
      submitLabel="Close finding"
      submitDisabled={blocked || !confirm || reason.trim().length < 5}
      busy={busy}
      error={error}
    >
      {blocked ? (
        <div className="alert alert--bad" role="alert">
          <span className="alert__icon" aria-hidden="true">
            ✕
          </span>
          <div>
            <div className="alert__title">Cannot close yet</div>
            <ul>
              {finding.close_blockers.map((b) => (
                <li key={b}>{b}</li>
              ))}
            </ul>
          </div>
        </div>
      ) : (
        <div className="alert alert--good">
          <span className="alert__icon" aria-hidden="true">
            ✓
          </span>
          <div>All closure conditions are met.</div>
        </div>
      )}
      <Reason id="close-reason" label="Closure reason" value={reason} onChange={setReason} required min={5} />
      <ConfirmCheck checked={confirm} onChange={setConfirm}>
        I verified the fix. If the same issue is observed again, SSCC reopens it automatically.
      </ConfirmCheck>
    </FormDialog>
  );
}

// ------------------------------------------------------------------ generic transition

export function TransitionDialog({ finding, busy, error, onClose, submit, to }: DialogCommon & { to: string }) {
  const [reason, setReason] = useState("");
  const [confirm, setConfirm] = useState(false);
  const target = statusMeta(to).label;
  return (
    <FormDialog
      open
      title={`Move to ${target}`}
      description={`${statusMeta(finding.status).label} → ${target}`}
      onClose={onClose}
      onSubmit={() => submit("transition", { row_version: finding.row_version, to_status: to, reason: reason.trim() || null, confirm: true }, `Moved to ${target}`)}
      submitLabel={`Move to ${target}`}
      submitDisabled={!confirm}
      busy={busy}
      error={error}
    >
      <Reason id="tr-reason" value={reason} onChange={setReason} hint="Recommended. Recorded in the status history." />
      <ConfirmCheck checked={confirm} onChange={setConfirm}>
        Confirm status change to {target}.
      </ConfirmCheck>
    </FormDialog>
  );
}

// ------------------------------------------------------------------ exceptions

const EXCEPTION_COPY: Record<string, string> = {
  false_positive: "Security/IT must approve. The finding stays visible with its full history.",
  risk_accepted: "Needs approval from both the Application Owner and Security/IT. Expiry is mandatory — on expiry the finding returns to Triage.",
  duplicate: "Links this finding to its primary finding. History of both is kept.",
  invalidated: "Data errors only (e.g. parser defect). Administrator reason required.",
};

export function ExceptionDialog({ finding, busy, error, onClose, submit, type }: DialogCommon & { type: string }) {
  const [reason, setReason] = useState("");
  const [expires, setExpires] = useState(hkToday(90));
  const [dupRef, setDupRef] = useState("");
  const [confirm, setConfirm] = useState(false);
  const dupId = parseFindingRef(dupRef);
  const label = EXCEPTION_LABEL[type] ?? type;
  const ready =
    confirm &&
    reason.trim().length >= 10 &&
    (type !== "risk_accepted" || Boolean(expires && expires > hkToday())) &&
    (type !== "duplicate" || (dupId !== null && dupId !== finding.id));
  return (
    <FormDialog
      open
      title={type === "invalidated" ? `Invalidate ${finding.key}` : `Request: ${label}`}
      description={EXCEPTION_COPY[type]}
      onClose={onClose}
      danger={type === "invalidated"}
      onSubmit={() =>
        submit(
          "exceptions",
          {
            row_version: finding.row_version,
            type,
            reason: reason.trim(),
            expires_on: type === "risk_accepted" ? expires : null,
            duplicate_of_id: type === "duplicate" ? dupId : null,
            confirm: true,
          },
          `${label} request submitted`,
        )
      }
      submitLabel={type === "invalidated" ? "Invalidate" : "Submit request"}
      submitDisabled={!ready}
      busy={busy}
      error={error}
    >
      {type === "risk_accepted" && (
        <div className="field">
          <label htmlFor="ex-exp" className="req">
            Expires on (HKT)
          </label>
          <input id="ex-exp" type="date" className="input" min={hkToday(1)} value={expires} onChange={(e) => setExpires(e.target.value)} style={{ width: 180 }} />
        </div>
      )}
      {type === "duplicate" && (
        <div className="field">
          <label htmlFor="ex-dup" className="req">
            Primary finding
          </label>
          <input id="ex-dup" className="input mono" placeholder="F-000123" value={dupRef} maxLength={20} onChange={(e) => setDupRef(e.target.value)} style={{ width: 180 }} />
          {dupRef && dupId === null && <div className="field__error">Enter a finding key like F-000123.</div>}
          {dupId === finding.id && <div className="field__error">A finding cannot duplicate itself.</div>}
        </div>
      )}
      <Reason id="ex-reason" value={reason} onChange={setReason} required min={10} hint="At least 10 characters. Becomes part of the audit record." />
      <ConfirmCheck checked={confirm} onChange={setConfirm}>
        {type === "invalidated"
          ? "I confirm this record is a data error and should be excluded from all metrics."
          : `I confirm this ${label.toLowerCase()} request is accurate.`}
      </ConfirmCheck>
    </FormDialog>
  );
}

// ------------------------------------------------------------------ merge / split

export function MergeDialog({ finding, busy, error, onClose, submit }: DialogCommon) {
  const [ref, setRef] = useState("");
  const [reason, setReason] = useState("");
  const id = parseFindingRef(ref);
  return (
    <FormDialog
      open
      title={`Merge ${finding.key} into another finding`}
      description="This finding becomes a Duplicate of the primary. Observations move to the primary; both histories are preserved."
      onClose={onClose}
      onSubmit={() => id && submit("merge", { row_version: finding.row_version, primary_finding_id: id, reason: reason.trim() }, `Merged into F-${String(id).padStart(6, "0")}`)}
      submitLabel="Merge"
      submitDisabled={!id || id === finding.id || reason.trim().length < 10}
      busy={busy}
      error={error}
    >
      <div className="field">
        <label htmlFor="merge-ref" className="req">
          Primary finding
        </label>
        <input id="merge-ref" className="input mono" placeholder="F-000123" value={ref} maxLength={20} onChange={(e) => setRef(e.target.value)} style={{ width: 180 }} />
      </div>
      <Reason id="merge-reason" value={reason} onChange={setReason} required min={10} />
    </FormDialog>
  );
}

export function SplitDialog({ finding, busy, error, onClose, submit, observationIds }: DialogCommon & { observationIds: number[] }) {
  const [title, setTitle] = useState(finding.title);
  const [reason, setReason] = useState("");
  return (
    <FormDialog
      open
      title={`Split ${observationIds.length} observation(s) into a new finding`}
      description="Creates a new finding from the selected observations. The source and actor are recorded on both findings."
      onClose={onClose}
      onSubmit={() =>
        submit("split", { row_version: finding.row_version, observation_ids: observationIds, title: title.trim(), reason: reason.trim() }, "New finding created from split")
      }
      submitLabel="Split"
      submitDisabled={observationIds.length === 0 || title.trim().length < 3 || reason.trim().length < 10}
      busy={busy}
      error={error}
    >
      <div className="field">
        <label htmlFor="split-title" className="req">
          New finding title
        </label>
        <input id="split-title" className="input" value={title} maxLength={500} onChange={(e) => setTitle(e.target.value)} />
      </div>
      <Reason id="split-reason" value={reason} onChange={setReason} required min={10} />
    </FormDialog>
  );
}
