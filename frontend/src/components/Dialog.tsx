import { useEffect, useId, useRef, type FormEvent, type ReactNode } from "react";

import { InlineError } from "./States";

interface FormDialogProps {
  open: boolean;
  title: string;
  description?: ReactNode;
  onClose: () => void;
  onSubmit: () => void;
  submitLabel: string;
  submitDisabled?: boolean;
  busy?: boolean;
  danger?: boolean;
  wide?: boolean;
  error?: unknown;
  /** Replaces the default 409 text (which talks about findings). */
  conflictMessage?: string;
  children: ReactNode;
}

/** Modal form on the native <dialog> element: focus trap, Esc-to-close and inert background for free. */
export function FormDialog({
  open,
  title,
  description,
  onClose,
  onSubmit,
  submitLabel,
  submitDisabled,
  busy,
  danger,
  wide,
  error,
  conflictMessage,
  children,
}: FormDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const descId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      if (typeof dialog.showModal === "function") dialog.showModal();
      else dialog.setAttribute("open", "");
    } else if (!open && dialog.open) {
      if (typeof dialog.close === "function") dialog.close();
      else dialog.removeAttribute("open");
    }
  }, [open]);

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!submitDisabled && !busy) onSubmit();
  };

  if (!open) return null;

  return (
    <dialog
      ref={ref}
      className={`dialog${wide ? " dialog--wide" : ""}`}
      aria-labelledby={titleId}
      aria-describedby={description ? descId : undefined}
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
    >
      <form className="dialog__form" onSubmit={handleSubmit} noValidate>
        <div className="dialog__header">
          <div className="dialog__heading">
            <h2 className="dialog__title" id={titleId}>
              {title}
            </h2>
            {description && (
              <div className="dialog__desc" id={descId}>
                {description}
              </div>
            )}
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close dialog" disabled={busy}>
            <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
              <path d="M3 3l8 8M11 3l-8 8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
          </button>
        </div>
        <div className="dialog__body">
          {children}
          {Boolean(error) && <InlineError error={error} conflictMessage={conflictMessage} />}
        </div>
        <div className="dialog__footer">
          <button type="button" className="btn" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button
            type="submit"
            className={`btn ${danger ? "btn--danger" : "btn--primary"}`}
            disabled={submitDisabled || busy}
          >
            {busy && <span className="spinner spinner--sm" aria-hidden="true" />}
            {submitLabel}
          </button>
        </div>
      </form>
    </dialog>
  );
}

/** The explicit confirmation step required for retest, exceptions, invalidation and closure (plan 12.7). */
export function ConfirmCheck({
  checked,
  onChange,
  children,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <div className="confirm-box">
      <input id={id} type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <label htmlFor={id}>{children}</label>
    </div>
  );
}
