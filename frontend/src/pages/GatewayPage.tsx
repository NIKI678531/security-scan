// Auth Gateway (Spec 0010 §角色与权限, Spec 0012 「添加用户」, Spec 0013 账号与密码): Dashboard Admin grants roles,
// page bundles and Application Scope, previews the change and applies it (audited), and manages accounts — initial
// password (shown once), e-mail / name, disabled. Application Owner comes from the Application's Owners and is shown
// read-only. A password is never readable here: only its status (ADR 0029 D2).
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { ApiError } from "../api/client";
import { useGateway, useGatewayAccess, useGatewayAccount, useGatewayAdd, useGatewayPassword, useGatewayStatus } from "../api/hooks";
import type { GatewayUser, PageKey, Role } from "../api/types";
import { useAuth, useMeRequired } from "../auth/context";
import { Icon } from "../components/Icon";
import { Modal } from "../components/Overlays";
import { PasswordField } from "../components/PasswordField";
import { SecretReveal } from "../components/SecretReveal";
import { useToast } from "../components/toast";
import { DataUpdated, Fact, PageHead } from "../components/ui";
import { useI18n } from "../i18n";
import { fmtDate, fmtDateTime, initials } from "../lib/format";
import { roleKey } from "../lib/labels";
import { accountErrorKey } from "../lib/account";
import { clientRule, DEFAULT_MIN_LENGTH, generatePassword, isPasswordRule, ruleText } from "../lib/password";

const DOMAIN = "csopasset.com";

interface Draft {
  roles: Role[];
  pages: PageKey[];
  scopeAll: boolean;
  apps: string[];
}

type Dialog = "add" | "review" | "edit" | "status" | "password" | null;

function draftOf(u: GatewayUser, allPages: PageKey[]): Draft {
  return { roles: [...u.granted_roles], pages: u.pages ?? allPages, scopeAll: u.scope_all, apps: [...u.application_ids] };
}

function nameFromEmail(email: string): string {
  return email
    .split("@")[0]
    ?.split(/[._-]+/)
    .filter(Boolean)
    .map((p) => p.charAt(0).toUpperCase() + p.slice(1))
    .join(" ") ?? "";
}

export default function GatewayPage() {
  const { t, lang } = useI18n();
  const me = useMeRequired();
  const { config } = useAuth();
  const toast = useToast();
  const [q, setQ] = useState("");
  const gateway = useGateway(q.trim());
  const data = gateway.data;
  const [selectedOid, setSelectedOid] = useState<string | null>(null);
  const user = data?.users.find((u) => u.oid === selectedOid) ?? data?.users[0] ?? null;
  const allPages = useMemo(() => data?.pages ?? (["overview", "findings", "applications", "reports"] as PageKey[]), [data]);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [dialog, setDialog] = useState<Dialog>(null);
  const passwords = config?.mode !== "entra";
  const minLength = config?.password_min_length ?? DEFAULT_MIN_LENGTH;
  useEffect(() => {
    if (user) setDraft(draftOf(user, allPages));
  }, [user, allPages]);

  if (!data || !user || !draft)
    return (
      <div className="page">
        <PageHead title={t("gw.title")} />
      </div>
    );

  const toggle = <T extends string>(list: T[], value: T, on: boolean): T[] => (on ? [...list.filter((x) => x !== value), value] : list.filter((x) => x !== value));
  const appName = (id: string) => data.applications.find((a) => a.id === id)?.name ?? id;
  const self = user.oid === me.oid;
  const close = () => setDialog(null);

  return (
    <div className="page">
      <PageHead
        title={t("gw.title")}
        actions={
          <>
            <DataUpdated at={new Date(gateway.dataUpdatedAt || Date.now()).toISOString()} />
            <Link className="btn" to="/">
              <Icon name="back" />
              {t("gw.back")}
            </Link>
          </>
        }
      />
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
              </span>
            </button>
          ))}
        </section>
        <section className="card" aria-labelledby="geTitle">
          <div className="card__head">
            <h2 id="geTitle">{user.name}</h2>
            <span className="card__meta">{user.email}</span>
          </div>
          <AccountSection user={user} self={self} passwords={passwords} onOpen={setDialog} />
          <form
            className="form"
            onSubmit={(e) => {
              e.preventDefault();
              setDialog("review");
            }}
          >
            <div className="field">
              <span className="field__label">{t("gw.roles")}</span>
              <div className="checks">
                {(["dashboard_admin", "it_head", "security_admin"] as const).map((r) => (
                  <label className="check-row" key={r}>
                    <input className="checkbox" type="checkbox" checked={draft.roles.includes(r)} onChange={(e) => setDraft({ ...draft, roles: toggle(draft.roles, r, e.target.checked) })} />
                    <span className="scope-name">{t(`role.${roleKey(r)}`)}</span>
                  </label>
                ))}
                <label className="check-row">
                  <input className="checkbox" type="checkbox" checked={user.owned_applications.length > 0} disabled />
                  <span className="scope-name">{t("role.owner")}</span>
                  <span className="scope-meta">{user.owned_applications.length ? user.owned_applications.map(appName).join(", ") : t("gw.ownerHint")}</span>
                </label>
              </div>
            </div>
            <div className="field">
              <span className="field__label">{t("gw.pages")}</span>
              <div className="checks">
                {allPages.map((p) => (
                  <label className="check-row" key={p}>
                    <input className="checkbox" type="checkbox" checked={draft.pages.includes(p)} onChange={(e) => setDraft({ ...draft, pages: toggle(draft.pages, p, e.target.checked) })} />
                    <span className="scope-name">{t(`nav.${p}`)}</span>
                  </label>
                ))}
              </div>
            </div>
            <div className="field">
              <span className="field__label">{t("gw.scope")}</span>
              <div className="checks">
                <label className="check-row">
                  <input className="checkbox" type="checkbox" checked={draft.scopeAll} onChange={(e) => setDraft({ ...draft, scopeAll: e.target.checked })} />
                  <span className="scope-name">{t("gw.scopeAll")}</span>
                </label>
                {data.applications.map((a) => (
                  <label className="check-row" key={a.id}>
                    <input className="checkbox" type="checkbox" disabled={draft.scopeAll} checked={draft.scopeAll || draft.apps.includes(a.id)} onChange={(e) => setDraft({ ...draft, apps: toggle(draft.apps, a.id, e.target.checked) })} />
                    <span className="scope-name">{a.name}</span>
                    <span className="scope-meta">{a.onboarding_status === "onboarded" ? t("gw.onb", { d: fmtDate(a.onboarded_at, lang) }) : t("gw.notOnb")}</span>
                  </label>
                ))}
              </div>
            </div>
            <button className="btn btn--primary" type="submit">
              {t("gw.review")}
            </button>
          </form>
        </section>
      </div>
      {dialog === "review" ? (
        <ReviewModal
          user={user}
          draft={draft}
          allPages={allPages}
          appName={appName}
          onClose={close}
          onApplied={() => {
            close();
            toast(t("gw.applied"), t("gw.appliedSub"));
          }}
        />
      ) : null}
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
    </div>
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

function ReviewModal({
  user,
  draft,
  allPages,
  appName,
  onClose,
  onApplied,
}: {
  user: GatewayUser;
  draft: Draft;
  allPages: PageKey[];
  appName: (id: string) => string;
  onClose: () => void;
  onApplied: () => void;
}) {
  const { t } = useI18n();
  const save = useGatewayAccess(user.oid);
  const [error, setError] = useState<string | null>(null);
  const sep = ", ";
  const roles = (list: Role[]) => list.map((r) => t(`role.${roleKey(r)}`)).join(sep) || "—";
  const pages = (list: PageKey[] | null) => (list ?? allPages).map((p) => t(`nav.${p}`)).join(sep) || "—";
  const scope = (all: boolean, ids: string[]) => (all ? t("gw.scopeAll") : ids.map(appName).join(sep) || "—");

  async function apply() {
    setError(null);
    try {
      await save.mutateAsync({
        row_version: user.access_row_version,
        roles: draft.roles,
        pages: draft.pages.length === allPages.length ? null : draft.pages,
        scope_all: draft.scopeAll,
        application_ids: draft.scopeAll ? [] : draft.apps,
      });
      onApplied();
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 409
          ? t("own.conflict")
          : e instanceof ApiError && e.detail === "cannot_remove_own_admin_role"
            ? t("gw.selfAdmin")
            : e instanceof ApiError && e.detail === "last_admin"
              ? t("gw.e.lastAdmin")
              : e instanceof Error
                ? e.message
                : String(e),
      );
    }
  }

  return (
    <Modal
      title={t("gw.reviewTitle")}
      sub={user.name}
      onClose={onClose}
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("back")}
          </button>
          <button className="btn btn--primary" type="button" disabled={save.isPending} onClick={() => void apply()}>
            {t("gw.apply")}
          </button>
        </>
      }
    >
      <dl className="facts facts--flat">
        <Fact label={t("gw.roles")}>{`${roles(user.granted_roles)} → ${roles(draft.roles)}`}</Fact>
        <Fact label={t("gw.pages")}>{`${pages(user.pages)} → ${pages(draft.pages)}`}</Fact>
        <Fact label={t("gw.scope")}>{`${scope(user.scope_all, user.application_ids)} → ${scope(draft.scopeAll, draft.apps)}`}</Fact>
      </dl>
      {error ? (
        <span className="field__error" role="alert">
          {error}
        </span>
      ) : null}
    </Modal>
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
