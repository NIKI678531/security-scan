// "Change password" from the sidebar identity area (ADR 0029 D5 / D9): current password required; on success
// every other session of this person ends and this one stays.
import { useState, type FormEvent } from "react";

import { ApiError } from "../api/client";
import { useChangePassword } from "../api/hooks";
import { useAuth } from "../auth/context";
import { useI18n } from "../i18n";
import { clientRule, DEFAULT_MIN_LENGTH, isPasswordRule, ruleText } from "../lib/password";
import { Modal } from "./Overlays";
import { PasswordField } from "./PasswordField";
import { useToast } from "./toast";

export function ChangePasswordModal({ email, onClose }: { email: string; onClose: () => void }) {
  const { t } = useI18n();
  const { config } = useAuth();
  const toast = useToast();
  const change = useChangePassword();
  const minLength = config?.password_min_length ?? DEFAULT_MIN_LENGTH;
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<{ current?: string; next?: string; confirm?: string }>({});
  const [alert, setAlert] = useState<string | null>(null);

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    setAlert(null);
    const rule = clientRule(next, email, minLength);
    const found = {
      current: current ? undefined : t("pw.e.current"),
      next: next ? (rule ? ruleText(t, rule, minLength) : undefined) : t("auth.e.newPassword"),
      confirm: confirm === next ? undefined : t("auth.e.mismatch"),
    };
    setErrors(found);
    if (found.current || found.next || found.confirm) return;
    try {
      await change.mutateAsync({ current_password: current, new_password: next });
      toast(t("pw.changed"), t("pw.changedSub"));
      onClose();
    } catch (error) {
      setCurrent("");
      const rule = error instanceof ApiError ? error.body?.rule : undefined;
      if (!(error instanceof ApiError)) setAlert(error instanceof Error ? error.message : String(error));
      else if (error.status === 422 && isPasswordRule(rule)) setErrors({ next: ruleText(t, rule, minLength) });
      else if (error.status === 429) {
        const seconds = typeof error.body?.retry_after === "number" ? error.body.retry_after : 900;
        setAlert(t("auth.e.locked", { m: Math.max(1, Math.ceil(seconds / 60)) }));
      } else if (error.status === 401) {
        const left = typeof error.body?.attempts_left === "number" ? error.body.attempts_left : null;
        setErrors({ current: `${t("pw.e.wrongCurrent")}${left !== null ? ` ${t("auth.e.left", { n: left })}` : ""}` });
      } else setAlert(error.message);
    }
  }

  return (
    <Modal
      title={t("pw.change")}
      onClose={onClose}
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="submit" form="pwForm" disabled={change.isPending}>
            {t("pw.save")}
          </button>
        </>
      }
    >
      <form id="pwForm" className="form form--flat" noValidate onSubmit={(e) => void submit(e)}>
        <input className="sr-only" type="text" name="username" autoComplete="username" value={email} readOnly tabIndex={-1} aria-hidden="true" />
        <PasswordField id="pwCurrent" label={t("pw.current")} value={current} onChange={setCurrent} autoComplete="current-password" error={errors.current} />
        <PasswordField id="pwNew" label={t("auth.newPassword")} value={next} onChange={setNext} autoComplete="new-password" error={errors.next} />
        <PasswordField id="pwConfirm" label={t("auth.confirmPassword")} value={confirm} onChange={setConfirm} autoComplete="new-password" error={errors.confirm} />
        {alert ? (
          <span className="field__error" role="alert">
            {alert}
          </span>
        ) : null}
      </form>
    </Modal>
  );
}
