// One-time display of a password just set in the Auth Gateway (ADR 0029 D2 / D11, CLAUDE.md iron rule 11).
// The plaintext lives only in the parent's state while this is open; it is never put in a URL, storage or toast.
import { useEffect, useRef, useState } from "react";

import { useI18n } from "../i18n";
import { Icon } from "./Icon";

export function SecretReveal({ account, secret }: { account: string; secret: string }) {
  const { t } = useI18n();
  const [copy, setCopy] = useState<"idle" | "done" | "failed">("idle");
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => button.current?.focus(), []);

  async function copyAll() {
    const text = [
      `${t("reveal.account")}: ${account}`,
      `${t("reveal.password")}: ${secret}`,
      `${t("reveal.url")}: ${window.location.origin}/login`,
    ].join("\n");
    try {
      await navigator.clipboard.writeText(text);
      setCopy("done");
    } catch {
      setCopy("failed");
    }
  }

  return (
    <section className="reveal" aria-labelledby="revealLabel">
      <span className="reveal__label" id="revealLabel">
        <Icon name="lock" />
        {t("reveal.once")}
      </span>
      <dl className="reveal__rows">
        <div>
          <dt>{t("reveal.account")}</dt>
          <dd>{account}</dd>
        </div>
        <div>
          <dt>{t("reveal.password")}</dt>
          <dd className="reveal__secret">{secret}</dd>
        </div>
      </dl>
      <div className="reveal__foot">
        <button ref={button} className="btn btn--sm" type="button" onClick={() => void copyAll()}>
          <Icon name={copy === "done" ? "check" : "copy"} />
          {t(copy === "done" ? "reveal.copied" : "reveal.copy")}
        </button>
        <span className="field__error" role="status">
          {copy === "failed" ? t("reveal.copyFailed") : ""}
        </span>
      </div>
    </section>
  );
}
