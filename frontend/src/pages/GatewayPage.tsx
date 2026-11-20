// Auth Gateway (Spec 0010 §角色与权限, Spec 0012 「添加用户」): Dashboard Admin grants roles, page bundles and
// Application Scope, previews the change and applies it (audited). Application Owner comes from the
// Application's Owners and is shown read-only.
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { ApiError } from "../api/client";
import { useGateway, useGatewayAccess, useGatewayAdd } from "../api/hooks";
import type { GatewayUser, PageKey, Role } from "../api/types";
import { Icon } from "../components/Icon";
import { Modal } from "../components/Overlays";
import { useToast } from "../components/toast";
import { DataUpdated, Fact, PageHead } from "../components/ui";
import { useI18n } from "../i18n";
import { fmtDate, initials } from "../lib/format";
import { roleKey } from "../lib/labels";

const DOMAIN = "csopasset.com";

interface Draft {
  roles: Role[];
  pages: PageKey[];
  scopeAll: boolean;
  apps: string[];
}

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
  const toast = useToast();
  const [q, setQ] = useState("");
  const gateway = useGateway(q.trim());
  const data = gateway.data;
  const [selectedOid, setSelectedOid] = useState<string | null>(null);
  const user = data?.users.find((u) => u.oid === selectedOid) ?? data?.users[0] ?? null;
  const allPages = useMemo(() => data?.pages ?? (["overview", "findings", "applications", "reports"] as PageKey[]), [data]);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [review, setReview] = useState(false);
  const [adding, setAdding] = useState(false);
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
            <button className="btn btn--sm" type="button" onClick={() => setAdding(true)}>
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
              {u.no_role ? <span className="tag user-row__tag">{t("gw.noRole")}</span> : null}
            </button>
          ))}
        </section>
        <section className="card" aria-labelledby="geTitle">
          <div className="card__head">
            <h2 id="geTitle">{user.name}</h2>
            <span className="card__meta">{user.email}</span>
          </div>
          <form
            className="form"
            onSubmit={(e) => {
              e.preventDefault();
              setReview(true);
            }}
          >
            <div className="field">
              <span className="field__label">{t("gw.roles")}</span>
              <div className="checks">
                {(["dashboard_admin", "it_head", "security_admin"] as const).map((r) => (
                  <label className="check-row" key={r}>
                    <input className="checkbox" type="checkbox" checked={draft.roles.includes(r) || user.bootstrap_roles.includes(r)} disabled={user.bootstrap_roles.includes(r)} onChange={(e) => setDraft({ ...draft, roles: toggle(draft.roles, r, e.target.checked) })} />
                    <span className="scope-name">{t(`role.${roleKey(r)}`)}</span>
                    {user.bootstrap_roles.includes(r) ? <span className="scope-meta">{t("gw.bootstrap")}</span> : null}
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
      {review ? (
        <ReviewModal
          user={user}
          draft={draft}
          allPages={allPages}
          appName={appName}
          onClose={() => setReview(false)}
          onApplied={() => {
            setReview(false);
            toast(t("gw.applied"), t("gw.appliedSub"));
          }}
        />
      ) : null}
      {adding ? (
        <AddUserModal
          onClose={() => setAdding(false)}
          onAdded={(u) => {
            setAdding(false);
            setSelectedOid(u.oid);
            toast(t("gw.added", { name: u.name }), t("gw.addedSub"));
          }}
        />
      ) : null}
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
        row_version: user.row_version,
        roles: draft.roles,
        pages: draft.pages.length === allPages.length ? null : draft.pages,
        scope_all: draft.scopeAll,
        application_ids: draft.scopeAll ? [] : draft.apps,
      });
      onApplied();
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? t("own.conflict") : e instanceof ApiError && e.detail === "cannot_remove_own_admin_role" ? t("gw.selfAdmin") : e instanceof Error ? e.message : String(e));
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

function AddUserModal({ onClose, onAdded }: { onClose: () => void; onAdded: (u: GatewayUser) => void }) {
  const { t } = useI18n();
  const add = useGatewayAdd();
  const [account, setAccount] = useState("");
  const [name, setName] = useState("");
  const [touched, setTouched] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const email = account.includes("@") ? account.trim().toLowerCase() : account.trim() ? `${account.trim().toLowerCase()}@${DOMAIN}` : "";

  async function save() {
    setError(null);
    try {
      const u = await add.mutateAsync({ account: account.trim(), display_name: name.trim() || undefined });
      onAdded(u);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) setError(t("gw.addExists"));
      else if (e instanceof ApiError && e.status === 422) setError(t(e.detail === "domain_not_allowed" ? "auth.e.domain" : e.detail === "account_required" ? "auth.e.account" : "auth.e.format"));
      else setError(e instanceof Error ? e.message : String(e));
    }
  }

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
      <div className="field">
        <label htmlFor="gaAcc">{t("gw.addAccount")}</label>
        <div className={`input-group${error ? " is-invalid" : ""}`}>
          <input
            className="input"
            id="gaAcc"
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            placeholder={t("auth.accountPh")}
            aria-describedby="gaErr"
            value={account}
            onChange={(e) => {
              setAccount(e.target.value);
              setError(null);
              const next = e.target.value.includes("@") ? e.target.value : `${e.target.value}@${DOMAIN}`;
              if (!touched) setName(e.target.value.trim() ? nameFromEmail(next) : "");
            }}
          />
          <span className="input-group__suffix">@{DOMAIN}</span>
        </div>
        <span className="field__error" id="gaErr" role="alert">
          {error ?? ""}
        </span>
      </div>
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
    </Modal>
  );
}
