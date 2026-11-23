// Password input shared by the sign-in card, the change-password dialog and the Auth Gateway (Spec 0013 §页面):
// show / hide, and in the Auth Gateway a "generate again" button.
import { useState, type Ref } from "react";

import { useI18n } from "../i18n";
import { Icon } from "./Icon";

export function PasswordField({
  id,
  label,
  value,
  onChange,
  autoComplete,
  error,
  placeholder,
  name,
  inputRef,
  onGenerate,
  initiallyShown = false,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete: "current-password" | "new-password";
  error?: string | null;
  placeholder?: string;
  name?: string;
  inputRef?: Ref<HTMLInputElement>;
  onGenerate?: () => void;
  initiallyShown?: boolean;
}) {
  const { t } = useI18n();
  const [shown, setShown] = useState(initiallyShown);
  const errorId = `${id}Err`;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className={`input-group${error ? " is-invalid" : ""}`}>
        <input
          ref={inputRef}
          className={`input${shown ? " input--secret" : ""}`}
          id={id}
          name={name}
          type={shown ? "text" : "password"}
          autoComplete={autoComplete}
          autoCapitalize="none"
          spellCheck={false}
          placeholder={placeholder}
          aria-describedby={errorId}
          aria-invalid={error ? true : undefined}
          value={value}
          onChange={(e) => onChange(e.target.value)}
        />
        {onGenerate ? (
          <button className="icon-btn icon-btn--sm" type="button" aria-label={t("pw.regenerate")} data-tip={t("pw.regenerate")} onClick={onGenerate}>
            <Icon name="refresh" />
          </button>
        ) : null}
        <button className="icon-btn icon-btn--sm" type="button" aria-pressed={shown} aria-label={t(shown ? "auth.hide" : "auth.show")} onClick={() => setShown((s) => !s)}>
          <Icon name={shown ? "eyeoff" : "eye"} />
        </button>
      </div>
      <span className="field__error" id={errorId}>
        {error ?? ""}
      </span>
    </div>
  );
}
