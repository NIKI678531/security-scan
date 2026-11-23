// Sign-in page (ADR 0026 D10, Spec 0012 / 0013 §页面): one white card on the brand-blue glyph field, the structure
// of ResearchFlow's login card. Passwords only in ``password`` mode (ADR 0029): an initial password set by a
// Dashboard Admin is replaced in a second step of the same card; Microsoft sign-in stays disabled until Entra.
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";

import { ApiError, apiPost } from "../api/client";
import { useAuth } from "../auth/context";
import { Icon } from "../components/Icon";
import { PasswordField } from "../components/PasswordField";
import { LangSeg } from "../components/Shell";
import { useI18n, type MessageKey } from "../i18n";
import { accountErrorKey } from "../lib/account";
import { clientRule, DEFAULT_MIN_LENGTH, isPasswordRule, ruleText } from "../lib/password";

const DOMAIN = "csopasset.com";
const TEST_ENVIRONMENTS = ["dev", "test"];

function mulberry32(seed: number): () => number {
  let a = seed;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const SHAPES = [
  <path key="c" d="M-6-14.5h12l8.5 8.5v12L6 14.5H-6L-14.5 6V-6Z" />,
  <path key="h" d="M0-14 14 11H-14Z" />,
  <circle key="m" r="13" />,
  <rect key="l" x="-12" y="-12" width="24" height="24" rx="3" />,
];

/** Decorative field: open findings (severity shapes) resolve into checks around the card, once. */
function GlyphField() {
  const cells = useMemo(() => {
    const W = 1600;
    const H = 1000;
    const step = 64;
    const rng = mulberry32(1120);
    const cx = W / 2;
    const cy = H * 0.47;
    const R = 430;
    const out: Array<{ x: number; y: number; shape: number; done: boolean; delay: number }> = [];
    for (let row = 0; row < Math.ceil(H / step); row += 1)
      for (let col = 0; col < Math.ceil(W / step); col += 1) {
        if (rng() < 0.3) continue;
        const x = col * step + step / 2;
        const y = row * step + step / 2;
        const dist = Math.hypot(x - cx, y - cy);
        const shape = Math.floor(rng() * 4);
        const done = dist < R && rng() > 0.42;
        out.push({ x, y, shape, done, delay: Math.min(9, Math.floor((dist / R) * 10)) });
      }
    return out;
  }, []);
  return (
    <svg className="auth__field" viewBox="0 0 1600 1000" preserveAspectRatio="xMidYMid slice" aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id="gfFade" x1="0" y1="0" x2="0" y2="1">
          <stop offset=".82" stopColor="white" />
          <stop offset=".97" stopColor="white" stopOpacity="0" />
        </linearGradient>
        <mask id="gfMask">
          <rect width="1600" height="1000" fill="url(#gfFade)" />
        </mask>
      </defs>
      <g mask="url(#gfMask)">
        {cells.map((c, i) => (
          <g key={i} transform={`translate(${c.x} ${c.y})`} className={c.done ? `is-resolving dl-${c.delay}` : undefined}>
            <g className="g-open">{SHAPES[c.shape]}</g>
            {c.done ? (
              <g className="g-done">
                <circle r="13" />
                <path d="m-6 .5 4 4 8-9" />
              </g>
            ) : null}
          </g>
        ))}
      </g>
    </svg>
  );
}

function MsMark() {
  return (
    <svg viewBox="0 0 21 21" aria-hidden="true">
      <path fill="currentColor" d="M0 0h10v10H0zM11 0h10v10H11zM0 11h10v10H0zM11 11h10v10H11z" />
    </svg>
  );
}

function parseAccount(raw: string): { email?: string; err?: MessageKey } {
  const v = raw.trim().toLowerCase();
  if (!v) return { err: "auth.e.account" };
  let local = v;
  if (v.includes("@")) {
    const [name = "", host] = v.split("@");
    if (host !== DOMAIN) return { err: "auth.e.domain" };
    local = name;
  }
  if (!/^[a-z0-9][a-z0-9._-]*$/.test(local)) return { err: "auth.e.format" };
  return { email: `${local}@${DOMAIN}` };
}

type Alert = { tone: "error" | "info"; text: string } | null;
type Step = "signin" | "set";

export default function LoginPage() {
  const { t } = useI18n();
  const { config, refresh } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [step, setStep] = useState<Step>("signin");
  const [account, setAccount] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [accountErr, setAccountErr] = useState<MessageKey | null>(null);
  const [passErr, setPassErr] = useState<MessageKey | null>(null);
  const [newErr, setNewErr] = useState<string | null>(null);
  const [confirmErr, setConfirmErr] = useState<string | null>(null);
  const [alert, setAlert] = useState<Alert>(null);
  const [busy, setBusy] = useState(false);
  const [lockUntil, setLockUntil] = useState(0);
  const [now, setNow] = useState(Date.now());
  const accountRef = useRef<HTMLInputElement>(null);
  const passRef = useRef<HTMLInputElement>(null);
  const newRef = useRef<HTMLInputElement>(null);
  const notice = params.get("notice");
  const next = params.get("next");
  const minLength = config?.password_min_length ?? DEFAULT_MIN_LENGTH;

  useEffect(() => {
    document.title = `SSCC — ${t("auth.title")}`;
  }, [t]);
  const noticeShown = useRef(false);
  useEffect(() => {
    if (noticeShown.current) return;
    noticeShown.current = true; // the sign-out / expiry notice is shown once per visit
    if (notice === "out") setAlert({ tone: "info", text: t("auth.n.out") });
    else if (notice === "expired") setAlert({ tone: "info", text: t("auth.n.expired") });
    else if (notice === "disabled") setAlert({ tone: "error", text: t("auth.e.disabled") });
    accountRef.current?.focus({ preventScroll: true });
  }, [notice, t]);
  useEffect(() => {
    if (lockUntil <= Date.now()) return;
    const timer = window.setInterval(() => {
      setNow(Date.now());
      if (Date.now() >= lockUntil) {
        setLockUntil(0);
        setAlert(null);
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [lockUntil]);
  useEffect(() => {
    if (step === "set") newRef.current?.focus();
  }, [step]);

  if (config && config.mode === "none") return <Navigate to="/" replace />;
  const locked = lockUntil > now;
  const minutes = Math.max(1, Math.ceil((lockUntil - now) / 60000));
  const passwordMode = config?.mode === "password";
  const testEnv = passwordMode && TEST_ENVIRONMENTS.includes(config?.environment ?? "");
  const email = parseAccount(account).email ?? "";

  function backToSignIn(message: Alert = null) {
    setStep("signin");
    setPassword("");
    setNewPassword("");
    setConfirm("");
    setNewErr(null);
    setConfirmErr(null);
    setAlert(message);
    window.setTimeout(() => passRef.current?.focus(), 0);
  }

  /** Errors shared by both steps; returns true when handled. */
  function handleCommon(error: ApiError): boolean {
    if (error.status === 429) {
      const retry = typeof error.body?.retry_after === "number" ? error.body.retry_after : 900;
      backToSignIn();
      setLockUntil(Date.now() + retry * 1000);
      setNow(Date.now());
      return true;
    }
    if (error.status === 403 && error.detail === "password_expired") {
      backToSignIn({ tone: "error", text: t("auth.e.expired") });
      return true;
    }
    if (error.status === 403 && error.detail === "account_disabled") {
      backToSignIn({ tone: "error", text: t("auth.e.disabled") });
      return true;
    }
    if (error.status === 403 && error.detail === "access_not_granted") {
      backToSignIn({ tone: "error", text: t("auth.e.noAccess") });
      return true;
    }
    return false;
  }

  async function signIn(body: { account: string; password: string; new_password?: string }) {
    await apiPost("/api/auth/login", body);
    await refresh();
    navigate(next && next.startsWith("/") && !next.startsWith("//") ? next : "/", { replace: true });
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (locked || busy) return;
    const parsed = parseAccount(account);
    setAccountErr(parsed.err ?? null);
    setPassErr(password ? null : "auth.e.password");
    setAlert(null);
    if (parsed.err) {
      accountRef.current?.focus();
      return;
    }
    if (!password) {
      passRef.current?.focus();
      return;
    }
    setBusy(true);
    try {
      await signIn({ account, password });
    } catch (error) {
      if (error instanceof ApiError && error.status === 403 && error.detail === "password_change_required") {
        setStep("set"); // keep the initial password: the second step sends it again with the new one
        return;
      }
      setPassword("");
      if (!(error instanceof ApiError)) {
        setAlert({ tone: "error", text: t("auth.e.wrong") });
      } else if (handleCommon(error)) {
        return;
      } else if (error.status === 422) {
        setAccountErr(accountErrorKey(error.detail));
        accountRef.current?.focus();
        return;
      } else {
        const left = typeof error.body?.attempts_left === "number" ? error.body.attempts_left : null;
        setAlert({ tone: "error", text: `${t("auth.e.wrong")}${left !== null ? ` ${t("auth.e.left", { n: left })}` : ""}` });
      }
      passRef.current?.focus();
    } finally {
      setBusy(false);
    }
  }

  async function submitNew(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    const rule = newPassword ? clientRule(newPassword, email, minLength) : null;
    const nextErr = !newPassword ? t("auth.e.newPassword") : rule ? ruleText(t, rule, minLength) : null;
    const nextConfirmErr = confirm === newPassword ? null : t("auth.e.mismatch");
    setNewErr(nextErr);
    setConfirmErr(nextConfirmErr);
    setAlert(null);
    if (nextErr || nextConfirmErr) {
      newRef.current?.focus();
      return;
    }
    setBusy(true);
    try {
      await signIn({ account, password, new_password: newPassword });
    } catch (error) {
      const code = error instanceof ApiError ? error.body?.rule : undefined;
      if (!(error instanceof ApiError)) setAlert({ tone: "error", text: t("auth.e.wrong") });
      else if (error.status === 422 && isPasswordRule(code)) {
        setNewErr(ruleText(t, code, minLength));
        newRef.current?.focus();
      } else if (!handleCommon(error)) backToSignIn({ tone: "error", text: t("auth.e.wrong") });
    } finally {
      setBusy(false);
    }
  }

  const shown: Alert = locked ? { tone: "error", text: t("auth.e.locked", { m: minutes }) } : alert;
  const alertBlock = (
    <div id="lgAlert" aria-live="polite">
      {shown ? (
        <div className={`auth__alert${shown.tone === "info" ? " auth__alert--info" : ""}`} role={shown.tone === "error" ? "alert" : "status"}>
          <Icon name={shown.tone === "info" ? "info" : "warning"} />
          <span>{shown.text}</span>
        </div>
      ) : null}
    </div>
  );

  return (
    <div className="auth">
      <GlyphField />
      <div className="auth__lang">
        <LangSeg />
      </div>
      <section className="auth__card" aria-labelledby="lgTitle">
        {testEnv ? <span className="tag auth__env">{t("auth.env")}</span> : null}
        <div className="auth__head">
          <div className="auth__logo">
            <span className="brand__mark">
              <Icon name="shield" />
            </span>
            <i aria-hidden="true" />
            <h1 id="lgTitle">SSCC</h1>
          </div>
          <p className="auth__welcome">{t(step === "set" ? "auth.setTitle" : "auth.welcome2")}</p>
        </div>
        {step === "set" ? (
          <form className="auth__form" noValidate onSubmit={(e) => void submitNew(e)}>
            <div className="field">
              <label htmlFor="lgAccountRo">{t("auth.account")}</label>
              <input className="input auth__readonly" id="lgAccountRo" name="username" autoComplete="username" value={email} readOnly />
            </div>
            <PasswordField id="lgNew" label={t("auth.newPassword")} value={newPassword} onChange={setNewPassword} autoComplete="new-password" error={newErr} inputRef={newRef} />
            <PasswordField id="lgConfirm" label={t("auth.confirmPassword")} value={confirm} onChange={setConfirm} autoComplete="new-password" error={confirmErr} />
            {alertBlock}
            <button className="btn btn--primary" type="submit" disabled={busy}>
              {busy ? t("auth.setBusy") : t("auth.setSubmit")}
            </button>
            <button className="btn btn--ghost" type="button" onClick={() => backToSignIn()}>
              <Icon name="back" />
              {t("back")}
            </button>
          </form>
        ) : (
          <form className="auth__form" noValidate onSubmit={(e) => void submit(e)}>
            <div className="field">
              <label htmlFor="lgAccount">{t("auth.account")}</label>
              <div className={`input-group${accountErr ? " is-invalid" : ""}`}>
                <input
                  ref={accountRef}
                  className="input"
                  id="lgAccount"
                  name="username"
                  autoComplete="username"
                  autoCapitalize="none"
                  spellCheck={false}
                  placeholder={t("auth.accountPh")}
                  aria-describedby="lgAccountErr"
                  aria-invalid={accountErr ? true : undefined}
                  value={account}
                  onChange={(e) => setAccount(e.target.value)}
                />
              </div>
              <span className="field__error" id="lgAccountErr">
                {accountErr ? t(accountErr) : ""}
              </span>
            </div>
            {passwordMode ? (
              <PasswordField
                id="lgPass"
                name="password"
                label={t("auth.password")}
                placeholder={t("auth.passwordPh")}
                value={password}
                onChange={setPassword}
                autoComplete="current-password"
                error={passErr ? t(passErr) : null}
                inputRef={passRef}
              />
            ) : null}
            {alertBlock}
            <button className="btn btn--primary" type="submit" disabled={busy || locked || !passwordMode}>
              {busy ? t("auth.busy") : t("auth.submit")}
            </button>
          </form>
        )}
        {step === "signin" ? (
          <>
            <div className="auth__or">{t("auth.or")}</div>
            <button className="btn btn--ms" type="button" disabled={!config?.microsoft_enabled} aria-describedby="lgMsSoon">
              <MsMark />
              {t("auth.ms")}
              {config?.microsoft_enabled ? null : (
                <span className="tag" id="lgMsSoon">
                  {t("auth.soon")}
                </span>
              )}
            </button>
          </>
        ) : null}
        <p className="auth__help">{t("auth.help")}</p>
      </section>
      <p className="auth__org">{t("auth.org")}</p>
    </div>
  );
}
