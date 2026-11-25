// 管理后台 (Spec 0015, ADR 0031 / 0033 / 0035; Spec 0012 「添加用户」, Spec 0013 账号与密码): 人员 — accounts, roles,
// Admin data scope, owned Applications and personal adjustments, saved at once and audited; 应用 — Applications in the
// viewer's maintain scope; 角色与权限 — each role's permission set. Tabs follow /api/me (an Admin with
// maintain_application / maintain_owners sees only 应用). A password is never readable here: only its status (ADR 0029 D2).
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { ApiError } from "../api/client";
import { useGateway, useGatewayAccount, useGatewayAdd, useGatewayPassword, useGatewayStatus } from "../api/hooks";
import type { ConsoleTab, GatewayUser } from "../api/types";
import { useAuth, useMeRequired } from "../auth/context";
import { Icon } from "../components/Icon";
import { Modal } from "../components/Overlays";
import { PasswordField } from "../components/PasswordField";
import { SecretReveal } from "../components/SecretReveal";
import { useToast } from "../components/toast";
import { Fact, PageHead, Seg } from "../components/ui";
import { useI18n, type MessageKey } from "../i18n";
import { fmtDateTime, initials } from "../lib/format";
import { accountErrorKey } from "../lib/account";
import { clientRule, DEFAULT_MIN_LENGTH, generatePassword, isPasswordRule, ruleText } from "../lib/password";
import { AccessEditor } from "./console/Access";
import { AppsTab } from "./console/Apps";
import { RolesTab } from "./console/Roles";

const DOMAIN = "csopasset.com";
const TAB_ORDER: ConsoleTab[] = ["people", "applications", "roles"];
const TAB_LABEL = { people: "gw.tab.people", applications: "gw.tab.apps", roles: "gw.tab.roles" } as const;

type Dialog = "add" | "edit" | "status" | "password" | null;

function nameFromEmail(email: string): string {
  return email
    .split("@")[0]
    ?.split(/[._-]+/)
    .filter(Boolean)
    .map((p) => p.charAt(0).toUpperCase() + p.slice(1))
    .join(" ") ?? "";
}

export default function GatewayPage() {
  const { t } = useI18n();
  const me = useMeRequired();
  const [params, setParams] = useSearchParams();
  const tabs = TAB_ORDER.filter((x) => me.admin_console.includes(x));
  const asked = params.get("tab");
  const tab = tabs.find((x) => x === asked) ?? tabs[0] ?? "applications";
  const setTab = (next: ConsoleTab) => {
    const p = new URLSearchParams(params);
    if (next === tabs[0]) p.delete("tab");
    else p.set("tab", next);
    setParams(p);
  };
  return (
    <div className="page">
      <PageHead
        title={t("gw.title")}
        actions={
          <>
            {tabs.length > 1 ? (
              <Seg<ConsoleTab> label={t("gw.title")} size="lg" value={tab} onChange={setTab} options={tabs.map((x) => ({ value: x, label: t(TAB_LABEL[x]) }))} />
            ) : null}
            <Link className="btn" to="/">
              <Icon name="back" />
              {t("gw.back")}
            </Link>
          </>
        }
      />
      {tab === "people" ? <PeopleTab /> : tab === "roles" ? <RolesTab /> : <AppsTab />}
    </div>
  );
}

function roleSummary(t: (key: MessageKey, vars?: Record<string, string | number>) => string, lang: string, u: GatewayUser): string {
  const [lp, rp] = lang === "zh-CN" ? ["（", "）"] : [" (", ")"];
  const parts: string[] = [];
  if (u.roles.some((r) => r.role === "dashboard_admin")) parts.push(t("role.dashboard_admin"));
  const admin = u.roles.find((r) => r.role === "admin");
  if (admin) parts.push(`${t("role.admin")}${lp}${t(`scope.${admin.scope_rule}`)}${rp}`);
  if (u.owned_application_ids.length) parts.push(t("role.owner"));
  return parts.join(" + ") || t("gw.noRole");
}

function PeopleTab() {
  const { t, lang } = useI18n();
  const me = useMeRequired();
  const { config } = useAuth();
  const toast = useToast();
  const [q, setQ] = useState("");
  const gateway = useGateway(q.trim());
  const data = gateway.data;
  const [selectedOid, setSelectedOid] = useState<string | null>(null);
  const user = data?.users.find((u) => u.oid === selectedOid) ?? data?.users[0] ?? null;
  const [dialog, setDialog] = useState<Dialog>(null);
  const passwords = config?.mode !== "entra";
  const minLength = config?.password_min_length ?? DEFAULT_MIN_LENGTH;

  if (!data || !user) return <div className="gateway" aria-busy="true" />;

  const self = user.oid === me.oid;
  const close = () => setDialog(null);

  return (
    <>
      <div className="gateway">
        <section className="card" aria-labelledby="guTitle">
          <div className="card__head">
            <h2 id="guTitle">{t("gw.users")}</h2>
            <button className="btn btn--sm" type="button" onClick={() => setDialog("add")}>
              <Icon name="userplus" />
              {t("gw.add")}
            </button>
          </div>
          <div className="card__body">
            <label className="search">
              <Icon name="search" />
              <span className="sr-only">{t("gw.search")}</span>
              <input className="input" value={q} placeholder={t("gw.search")} onChange={(e) => setQ(e.target.value)} />
            </label>
          </div>
          {data.users.map((u) => (
            <button key={u.oid} className="user-row" type="button" aria-selected={u.oid === user.oid} onClick={() => setSelectedOid(u.oid)}>
              <span className="avatar">{initials(u.name)}</span>
              <span className="cell-title">
                <strong>{u.name}</strong>
                <span>{u.email}</span>
              </span>
              <span className="user-row__tags">
                {u.status === "disabled" ? <span className="tag">{t("gw.tag.disabled")}</span> : null}
                {passwords && u.password_status === "none" ? <span className="tag">{t("gw.tag.noPassword")}</span> : null}
                {passwords && u.password_status === "initial_expired" ? <span className="tag tag--warn">{t("gw.tag.expired")}</span> : null}
                {u.no_role ? <span className="tag">{t("gw.noRole")}</span> : null}
                {u.has_adjustments ? <span className="tag tag--adj">{t("gw.tag.adj")}</span> : null}
              </span>
            </button>
          ))}
        </section>
        <section className="card" aria-labelledby="geTitle">
          <div className="card__head">
            <h2 id="geTitle">{user.name}</h2>
            <span className="card__meta">{roleSummary(t, lang, user)}</span>
          </div>
          <AccountSection user={user} self={self} passwords={passwords} onOpen={setDialog} />
          <AccessEditor user={user} data={data} self={self} />
        </section>
      </div>
      {dialog === "add" ? (
        <AddUserModal
          passwords={passwords}
          minLength={minLength}
          onClose={close}
          onAdded={(u) => {
            close();
            setSelectedOid(u.oid);
            toast(t("gw.added", { name: u.name }), t("gw.addedSub"));
          }}
        />
      ) : null}
      {dialog === "edit" ? (
        <EditAccountModal
          user={user}
          onClose={close}
          onSaved={(emailChanged) => {
            close();
            toast(t("gw.updated"), emailChanged ? t("gw.updatedSub") : undefined);
          }}
        />
      ) : null}
      {dialog === "status" ? (
        <StatusModal
          user={user}
          onClose={close}
          onDone={(u) => {
            close();
            toast(t(u.status === "disabled" ? "gw.disabledToast" : "gw.enabledToast", { name: u.name }));
          }}
        />
      ) : null}
      {dialog === "password" ? <PasswordModal user={user} minLength={minLength} onClose={close} /> : null}
    </>
  );
}

function AccountSection({ user, self, passwords, onOpen }: { user: GatewayUser; self: boolean; passwords: boolean; onOpen: (d: Dialog) => void }) {
  const { t, lang } = useI18n();
  const when = (value: string | null) => (value ? fmtDateTime(value, lang) : "—");
  const who = user.password_set_by ?? "—";
  const password =
    user.password_status === "none"
      ? t("gw.pw.none")
      : user.password_status === "user_set"
        ? t("gw.pw.user_set", { when: when(user.password_set_at) })
        : t(`gw.pw.${user.password_status}`, { who, when: when(user.password_set_at), until: when(user.password_expires_at) });
  return (
    <div className="account" aria-labelledby="gaTitle">
      <div className="account__head">
        <span className="field__label" id="gaTitle">
          {t("gw.account")}
        </span>
        <div className="account__actions">
          <button className="btn btn--sm" type="button" onClick={() => onOpen("edit")}>
            <Icon name="pencil" />
            {t("gw.edit")}
          </button>
          {passwords && !self ? (
            <button className="btn btn--sm" type="button" onClick={() => onOpen("password")}>
              <Icon name="key" />
              {t(user.password_status === "none" ? "gw.setPassword" : "gw.resetPassword")}
            </button>
          ) : null}
          {!self ? (
            <button className="btn btn--sm" type="button" onClick={() => onOpen("status")}>
              <Icon name={user.status === "disabled" ? "check" : "lock"} />
              {t(user.status === "disabled" ? "gw.enable" : "gw.disable")}
            </button>
          ) : null}
        </div>
      </div>
      <dl className="facts facts--flat">
        <Fact label={t("gw.email")}>{user.email ?? "—"}</Fact>
        <Fact label={t("gw.name")}>{user.name}</Fact>
        <Fact label={t("gw.status")}>{user.status === "disabled" ? t("gw.disabledBy", { who: user.disabled_by ?? "—", when: when(user.disabled_at) }) : t("gw.active")}</Fact>
        {passwords ? <Fact label={t("gw.password")}>{password}</Fact> : null}
        <Fact label={t("gw.lastSignIn")}>{when(user.last_sign_in_at)}</Fact>
      </dl>
    </div>
  );
}

function AccountInput({ id, value, onChange, error, disabled = false }: { id: string; value: string; onChange: (v: string) => void; error: string | null; disabled?: boolean }) {
  const { t } = useI18n();
  return (
    <div className="field">
      <label htmlFor={id}>{t("gw.addAccount")}</label>
      <div className={`input-group${error ? " is-invalid" : ""}`}>
        <input className="input" id={id} autoComplete="off" autoCapitalize="none" spellCheck={false} placeholder={t("auth.accountPh")} aria-describedby={`${id}Err`} disabled={disabled} value={value} onChange={(e) => onChange(e.target.value)} />
        <span className="input-group__suffix">@{DOMAIN}</span>
      </div>
      <span className="field__error" id={`${id}Err`} role="alert">
        {error ?? ""}
      </span>
    </div>
  );
}

function AddUserModal({ passwords, minLength, onClose, onAdded }: { passwords: boolean; minLength: number; onClose: () => void; onAdded: (u: GatewayUser) => void }) {
  const { t } = useI18n();
  const add = useGatewayAdd();
  const [account, setAccount] = useState("");
  const [name, setName] = useState("");
  const [touched, setTouched] = useState(false);
  const [password, setPassword] = useState(() => generatePassword(minLength));
  const [error, setError] = useState<string | null>(null);
  const [pwError, setPwError] = useState<string | null>(null);
  const [added, setAdded] = useState<{ user: GatewayUser; secret: string } | null>(null);
  const email = account.includes("@") ? account.trim().toLowerCase() : account.trim() ? `${account.trim().toLowerCase()}@${DOMAIN}` : "";

  async function save() {
    setError(null);
    setPwError(null);
    const rule = passwords ? clientRule(password, email, minLength) : null;
    if (rule) {
      setPwError(ruleText(t, rule, minLength));
      return;
    }
    try {
      const u = await add.mutateAsync({ account: account.trim(), display_name: name.trim() || undefined, password: passwords ? password : undefined });
      if (passwords) {
        setAdded({ user: u, secret: password });
        setPassword("");
      } else onAdded(u);
    } catch (e) {
      const code = e instanceof ApiError ? e.body?.rule : undefined;
      if (e instanceof ApiError && e.status === 409) setError(t("gw.addExists"));
      else if (e instanceof ApiError && e.status === 422 && isPasswordRule(code)) setPwError(ruleText(t, code, minLength));
      else if (e instanceof ApiError && e.status === 422) setError(t(accountErrorKey(e.detail)));
      else setError(e instanceof Error ? e.message : String(e));
    }
  }

  if (added)
    return (
      <Modal
        title={t("gw.passwordSet", { name: added.user.name })}
        onClose={() => onAdded(added.user)}
        foot={
          <button className="btn btn--primary" type="button" onClick={() => onAdded(added.user)}>
            {t("reveal.done")}
          </button>
        }
      >
        <SecretReveal account={added.user.email ?? email} secret={added.secret} />
      </Modal>
    );

  return (
    <Modal
      title={t("gw.add")}
      onClose={onClose}
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={add.isPending} onClick={() => void save()}>
            <Icon name="userplus" />
            {t("gw.addSave")}
          </button>
        </>
      }
    >
      <AccountInput
        id="gaAcc"
        value={account}
        error={error}
        onChange={(value) => {
          setAccount(value);
          setError(null);
          const next = value.includes("@") ? value : `${value}@${DOMAIN}`;
          if (!touched) setName(value.trim() ? nameFromEmail(next) : "");
        }}
      />
      <div className="field">
        <label htmlFor="gaName">{t("gw.addName")}</label>
        <input
          className="input"
          id="gaName"
          autoComplete="off"
          value={name}
          placeholder={email ? nameFromEmail(email) : ""}
          onChange={(e) => {
            setTouched(true);
            setName(e.target.value);
          }}
        />
      </div>
      {passwords ? (
        <PasswordField
          id="gaPass"
          label={t("gw.initialPassword")}
          value={password}
          onChange={(value) => {
            setPassword(value);
            setPwError(null);
          }}
          autoComplete="new-password"
          error={pwError}
          onGenerate={() => {
            setPassword(generatePassword(minLength));
            setPwError(null);
          }}
          initiallyShown
        />
      ) : null}
    </Modal>
  );
}

function EditAccountModal({ user, onClose, onSaved }: { user: GatewayUser; onClose: () => void; onSaved: (emailChanged: boolean) => void }) {
  const { t } = useI18n();
  const save = useGatewayAccount(user.oid);
  const initial = user.email?.endsWith(`@${DOMAIN}`) ? user.email.slice(0, -DOMAIN.length - 1) : (user.email ?? "");
  const [account, setAccount] = useState(initial);
  const [name, setName] = useState(user.name);
  const [accountErr, setAccountErr] = useState<string | null>(null);
  const [nameErr, setNameErr] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const sso = user.source === "entra";

  async function submit() {
    setAccountErr(null);
    setNameErr(null);
    setError(null);
    if (!name.trim()) {
      setNameErr(t("gw.e.name"));
      return;
    }
    const emailChanged = !sso && account.trim() !== initial;
    try {
      await save.mutateAsync({ row_version: user.row_version, display_name: name.trim(), email: emailChanged ? account.trim() : undefined });
      onSaved(emailChanged);
    } catch (e) {
      if (!(e instanceof ApiError)) setError(e instanceof Error ? e.message : String(e));
      else if (e.status === 409 && e.detail === "user_exists") setAccountErr(t("gw.addExists"));
      else if (e.status === 409) setError(t("own.conflict"));
      else if (e.detail === "email_managed_by_entra") setAccountErr(t("gw.e.entraEmail"));
      else if (e.detail === "name_required") setNameErr(t("gw.e.name"));
      else if (e.status === 422) setAccountErr(t(accountErrorKey(e.detail)));
      else setError(e.message);
    }
  }

  return (
    <Modal
      title={t("gw.editTitle")}
      sub={user.name}
      onClose={onClose}
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={save.isPending} onClick={() => void submit()}>
            {t("gw.save")}
          </button>
        </>
      }
    >
      <AccountInput id="geAcc" value={account} onChange={setAccount} error={sso ? t("gw.e.entraEmail") : accountErr} disabled={sso} />
      <div className="field">
        <label htmlFor="geName">{t("gw.addName")}</label>
        <input className="input" id="geName" autoComplete="off" aria-describedby="geNameErr" value={name} onChange={(e) => setName(e.target.value)} />
        <span className="field__error" id="geNameErr">
          {nameErr ?? ""}
        </span>
      </div>
      {error ? (
        <span className="field__error" role="alert">
          {error}
        </span>
      ) : null}
    </Modal>
  );
}

function StatusModal({ user, onClose, onDone }: { user: GatewayUser; onClose: () => void; onDone: (u: GatewayUser) => void }) {
  const { t } = useI18n();
  const save = useGatewayStatus(user.oid);
  const [error, setError] = useState<string | null>(null);
  const disabling = user.status === "active";

  async function apply() {
    setError(null);
    try {
      onDone(await save.mutateAsync({ row_version: user.row_version, enabled: !disabling }));
    } catch (e) {
      if (!(e instanceof ApiError)) setError(e instanceof Error ? e.message : String(e));
      else if (e.status === 409) setError(t("own.conflict"));
      else if (e.detail === "cannot_disable_self") setError(t("gw.e.selfDisable"));
      else if (e.detail === "last_admin") setError(t("gw.e.lastAdmin"));
      else setError(e.message);
    }
  }

  return (
    <Modal
      title={t(disabling ? "gw.disableTitle" : "gw.enableTitle")}
      sub={user.name}
      onClose={onClose}
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={save.isPending} onClick={() => void apply()}>
            {t(disabling ? "gw.disable" : "gw.enable")}
          </button>
        </>
      }
    >
      <p className="modal__text">{t(disabling ? "gw.disableBody" : "gw.enableBody", { name: user.name })}</p>
      {error ? (
        <span className="field__error" role="alert">
          {error}
        </span>
      ) : null}
    </Modal>
  );
}

function PasswordModal({ user, minLength, onClose }: { user: GatewayUser; minLength: number; onClose: () => void }) {
  const { t } = useI18n();
  const save = useGatewayPassword(user.oid);
  const [password, setPassword] = useState(() => generatePassword(minLength));
  const [error, setError] = useState<string | null>(null);
  const [revealed, setRevealed] = useState<string | null>(null);
  const email = user.email ?? "";

  async function apply() {
    setError(null);
    const rule = clientRule(password, email, minLength);
    if (rule) {
      setError(ruleText(t, rule, minLength));
      return;
    }
    try {
      await save.mutateAsync({ row_version: user.credential_row_version, password });
      setRevealed(password);
      setPassword("");
    } catch (e) {
      const code = e instanceof ApiError ? e.body?.rule : undefined;
      if (!(e instanceof ApiError)) setError(e instanceof Error ? e.message : String(e));
      else if (e.status === 422 && isPasswordRule(code)) setError(ruleText(t, code, minLength));
      else if (e.status === 409) setError(t("own.conflict"));
      else if (e.detail === "email_required") setError(t("gw.e.emailRequired"));
      else setError(e.message);
    }
  }

  if (revealed !== null)
    return (
      <Modal
        title={t("gw.passwordSet", { name: user.name })}
        onClose={onClose}
        foot={
          <button className="btn btn--primary" type="button" onClick={onClose}>
            {t("reveal.done")}
          </button>
        }
      >
        <SecretReveal account={email} secret={revealed} />
      </Modal>
    );

  return (
    <Modal
      title={t(user.password_status === "none" ? "gw.setPassword" : "gw.resetPassword")}
      sub={user.name}
      onClose={onClose}
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={save.isPending} onClick={() => void apply()}>
            <Icon name="key" />
            {t(user.password_status === "none" ? "gw.setPassword" : "gw.resetPassword")}
          </button>
        </>
      }
    >
      <PasswordField
        id="gpPass"
        label={t("gw.initialPassword")}
        value={password}
        onChange={(value) => {
          setPassword(value);
          setError(null);
        }}
        autoComplete="new-password"
        error={error}
        onGenerate={() => {
          setPassword(generatePassword(minLength));
          setError(null);
        }}
        initiallyShown
      />
      {user.password_status === "none" ? null : <p className="modal__text">{t("gw.resetNote", { name: user.name })}</p>}
    </Modal>
  );
}
