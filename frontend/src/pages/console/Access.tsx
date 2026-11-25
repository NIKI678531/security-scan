// 管理后台 › 人员 › access (Spec 0015, ADR 0031 / 0033): one row per role — Dashboard Admin, Admin with its data scope
// (all / selected Applications) and Application Owner with the Applications this person owns (the same Owners as the
// Findings group header) — then personal adjustments per held role, the Applications this person would see and one
// save. Saving applies at once; before and after go to the audit trail. The server re-checks everything.
import { useEffect, useState } from "react";

import { ApiError, detailFields } from "../../api/client";
import { useGatewayAccess, useGatewayPermissions, useRefreshAll } from "../../api/hooks";
import type { Adjustments, ConfigurableRole, Gateway, GatewayUser, GrantedRole, Permission } from "../../api/types";
import { Icon } from "../../components/Icon";
import { useToast } from "../../components/toast";
import { useI18n } from "../../i18n";
import { adjustmentKey, effective, lockOf, PERM_GROUPS, VIEW_PERMISSIONS, type PermGroup } from "./perms";

interface Draft {
  da: boolean;
  admin: boolean;
  rule: "all" | "selected";
  apps: string[];
  owner: boolean;
  own: string[];
  adj: Adjustments;
}

function draftOf(u: GatewayUser): Draft {
  const admin = u.roles.find((r) => r.role === "admin");
  return {
    da: u.roles.some((r) => r.role === "dashboard_admin"),
    admin: Boolean(admin),
    rule: admin?.scope_rule ?? "all",
    apps: admin?.application_ids ?? [],
    owner: u.owned_application_ids.length > 0,
    own: [...u.owned_application_ids],
    adj: { admin: { ...u.adjustments.admin }, application_owner: { ...u.adjustments.application_owner } },
  };
}

const sameSet = (a: string[], b: string[]) => [...a].sort().join() === [...b].sort().join();

/** Adjustments only for roles the draft still holds (the server refuses the rest). */
function heldAdjustments(d: Draft): Adjustments {
  const out: Adjustments = {};
  if (d.admin && Object.keys(d.adj.admin ?? {}).length) out.admin = d.adj.admin;
  if (d.owner && d.own.length && Object.keys(d.adj.application_owner ?? {}).length) out.application_owner = d.adj.application_owner;
  return out;
}

function grantedRoles(d: Draft): GrantedRole[] {
  return [
    ...(d.da ? [{ role: "dashboard_admin" as const, scope_rule: "all" as const, application_ids: [] }] : []),
    ...(d.admin ? [{ role: "admin" as const, scope_rule: d.rule, application_ids: d.rule === "selected" ? d.apps : [] }] : []),
  ];
}

export function AccessEditor({ user, data, self }: { user: GatewayUser; data: Gateway; self: boolean }) {
  const { t, lang } = useI18n();
  const toast = useToast();
  const refresh = useRefreshAll();
  const access = useGatewayAccess(user.oid);
  const perms = useGatewayPermissions(user.oid);
  const [d, setD] = useState<Draft>(() => draftOf(user));
  const [error, setError] = useState("");
  useEffect(() => {
    setD(draftOf(user));
    setError("");
  }, [user]);
  const sep = lang === "zh-CN" ? "、" : ", ";
  const appName = (id: string) => data.applications.find((a) => a.id === id)?.name ?? id;
  const set = (patch: Partial<Draft>) => setD((x) => ({ ...x, ...patch }));
  const toggle = (list: string[], id: string, on: boolean) => (on ? [...list.filter((x) => x !== id), id] : list.filter((x) => x !== id));

  const saved = draftOf(user);
  const accessChanged =
    d.da !== saved.da ||
    d.admin !== saved.admin ||
    (d.admin && (d.rule !== saved.rule || (d.rule === "selected" && !sameSet(d.apps, saved.apps)))) ||
    !sameSet(d.owner ? d.own : [], saved.own);
  const adjChanged = adjustmentKey(heldAdjustments(d)) !== adjustmentKey(user.adjustments);
  const changed = accessChanged || adjChanged;

  // Applications this person would see: every view permission's scope, with the draft's roles and adjustments.
  const all = data.applications.map((a) => a.id);
  const sees = (role: ConfigurableRole) => VIEW_PERMISSIONS.some((p) => effective(data.role_defaults[role], d.adj, role, p));
  const visibleIds = new Set<string>([
    ...(d.da ? all : []),
    ...(d.admin && sees("admin") ? (d.rule === "all" ? all : d.apps) : []),
    ...(d.owner && sees("application_owner") ? d.own : []),
  ]);
  const visible = data.applications.filter((a) => visibleIds.has(a.id));

  async function save() {
    setError("");
    const own0 = saved.own;
    const own1 = d.owner ? d.own : [];
    const full = data.applications.find((a) => own1.includes(a.id) && !own0.includes(a.id) && a.owners.filter((o) => o.oid !== user.oid).length >= 2);
    const orphan = data.applications.find((a) => own0.includes(a.id) && !own1.includes(a.id) && a.owners.length <= 1);
    if (self && saved.da && !d.da) return setError(t("gw.selfAdmin"));
    if ((d.admin && d.rule === "selected" && !d.apps.length) || (d.owner && !d.own.length)) return setError(t("gw.e.noApps"));
    if (full) return setError(t("gw.e.ownFull", { app: full.name, names: full.owners.map((o) => o.name).join(sep) }));
    if (orphan) return setError(t("gw.e.ownMin", { app: orphan.name }));
    try {
      let version = user.row_version;
      if (accessChanged) version = (await access.mutateAsync({ row_version: version, roles: grantedRoles(d), owned_application_ids: own1 })).row_version;
      if (adjChanged) {
        const held = heldAdjustments(d);
        const adjustments = (Object.entries(held) as Array<[ConfigurableRole, Partial<Record<Permission, boolean>>]>).flatMap(([role, items]) =>
          (Object.entries(items) as Array<[Permission, boolean]>).map(([permission, granted]) => ({ role, permission, granted })),
        );
        await perms.mutateAsync({ row_version: version, adjustments });
      }
      await refresh();
      toast(t("gw.saved"), t("gw.savedSub"));
    } catch (e) {
      await refresh();
      setError(errorText(e));
    }
  }

  function errorText(e: unknown): string {
    if (!(e instanceof ApiError)) return e instanceof Error ? e.message : String(e);
    if (e.status === 409) return t("own.conflict");
    const fields = detailFields(e);
    const code = typeof fields.code === "string" ? fields.code : e.detail;
    const app = typeof fields.application_name === "string" ? fields.application_name : "";
    const names = Array.isArray(fields.owners) ? fields.owners.map(String).join(sep) : "";
    if (code === "cannot_remove_own_admin_role") return t("gw.selfAdmin");
    if (code === "last_admin") return t("gw.e.lastAdmin");
    if (code === "selected_requires_applications") return t("gw.e.noApps");
    if (code === "owners_full") return t("gw.e.ownFull", { app, names });
    if (code === "owners_empty") return t("gw.e.ownMin", { app });
    return e.message;
  }

  const picks = (list: string[], key: "apps" | "own", meta: (id: string) => string | null) => (
    <div className="app-picks">
      {data.applications.map((a) => {
        const m = meta(a.id);
        return (
          <label className="check-row" key={a.id}>
            <input className="checkbox" type="checkbox" checked={list.includes(a.id)} onChange={(e) => set({ [key]: toggle(list, a.id, e.target.checked) })} />
            <span className="scope-name">{a.name}</span>
            {m ? (
              <span className="scope-meta" title={m}>
                {m}
              </span>
            ) : null}
          </label>
        );
      })}
    </div>
  );
  const others = (id: string) =>
    data.applications
      .find((a) => a.id === id)
      ?.owners.filter((o) => o.oid !== user.oid)
      .map((o) => o.name)
      .join(", ") ?? null;

  return (
    <div className="access">
      <div className="field">
        <span className="field__label">{t("gw.roles")}</span>
        <div className="checks">
          <div className={`role-row${d.da ? " is-on" : ""}`}>
            <label className="role-row__head">
              <input className="checkbox" type="checkbox" checked={d.da} onChange={(e) => set({ da: e.target.checked })} />
              <strong>{t("role.dashboard_admin")}</strong>
              <span className="scope-meta">{t("pm.scope.dashboard_admin")}</span>
            </label>
          </div>
          <div className={`role-row${d.admin ? " is-on" : ""}`}>
            <label className="role-row__head">
              <input className="checkbox" type="checkbox" checked={d.admin} onChange={(e) => set({ admin: e.target.checked })} />
              <strong>{t("role.admin")}</strong>
              {d.admin ? null : <span className="scope-meta">{t("pm.scope.admin")}</span>}
            </label>
            {d.admin ? (
              <div className="role-row__body">
                <div className="field">
                  <label htmlFor="gwRule">{t("gw.scopeRule")}</label>
                  <select className="select" id="gwRule" value={d.rule} onChange={(e) => set({ rule: e.target.value === "selected" ? "selected" : "all" })}>
                    <option value="all">{t("scope.all")}</option>
                    <option value="selected">{t("scope.selected")}</option>
                  </select>
                </div>
                {d.rule === "selected" ? picks(d.apps, "apps", () => null) : null}
              </div>
            ) : null}
          </div>
          <div className={`role-row${d.owner ? " is-on" : ""}`}>
            <label className="role-row__head">
              <input className="checkbox" type="checkbox" checked={d.owner} onChange={(e) => set({ owner: e.target.checked })} />
              <strong>{t("role.owner")}</strong>
              {d.owner ? null : <span className="scope-meta">{t("pm.scope.owner")}</span>}
            </label>
            {d.owner ? (
              <div className="role-row__body">
                <span className="field__label">{t("gw.ownApps")}</span>
                {picks(d.own, "own", others)}
              </div>
            ) : null}
          </div>
        </div>
      </div>
      <PermsArea d={d} data={data} appName={appName} onAdj={(adj) => set({ adj })} />
      <div className="field">
        <span className="field__label">{`${t("gw.visible")} · ${t("gw.visibleN", { n: visible.length })}`}</span>
        <div className="visible">
          {visible.length ? (
            <>
              {visible.slice(0, 10).map((a) => (
                <span className="tag" key={a.id}>
                  {a.name}
                </span>
              ))}
              {visible.length > 10 ? <span className="tag">{t("gw.more", { n: visible.length - 10 })}</span> : null}
            </>
          ) : (
            <span className="muted">—</span>
          )}
        </div>
      </div>
      <div className="access__foot">
        <span className="field__error" role="alert">
          {error}
        </span>
        <button className="btn btn--primary" type="button" disabled={!changed || access.isPending || perms.isPending} onClick={() => void save()}>
          {t("gw.save")}
        </button>
      </div>
    </div>
  );
}

/** Personal adjustments (ADR 0033 D7): one column per held role; items that differ from the role default are tagged
 * and can be restored one by one or per column; locked rows never change. */
function PermsArea({ d, data, appName, onAdj }: { d: Draft; data: Gateway; appName: (id: string) => string; onAdj: (adj: Adjustments) => void }) {
  const { t, lang } = useI18n();
  const zh = lang === "zh-CN";
  const [lp, rp] = zh ? ["（", "）"] : [" (", ")"];
  const cols: Array<{ role: ConfigurableRole; label: string }> = [];
  if (d.admin) {
    const picked = d.rule === "selected" && d.apps.length ? `${zh ? "：" : ": "}${d.apps.map(appName).join(zh ? "、" : ", ")}` : "";
    cols.push({ role: "admin", label: `${t("role.admin")}${lp}${t(`scope.${d.rule}`)}${picked}${rp}` });
  }
  if (d.owner && d.own.length) cols.push({ role: "application_owner", label: `${t("role.owner")}${lp}${t("scope.owned")}${rp}` });
  const note = d.da ? <p className="perms__note">{t("gw.daAll")}</p> : null;
  if (!cols.length)
    return (
      <div className="field">
        <span className="field__label">{t("gw.perms")}</span>
        {note ?? <p className="perms__note">{t("gw.noPerms")}</p>}
      </div>
    );

  const setItem = (role: ConfigurableRole, permission: Permission, value: boolean | null) => {
    const items = { ...(d.adj[role] ?? {}) };
    if (value === null || value === data.role_defaults[role].includes(permission)) delete items[permission];
    else items[permission] = value;
    onAdj({ ...d.adj, [role]: items });
  };

  return (
    <div className="field">
      <span className="field__label">{t("gw.perms")}</span>
      {note}
      <div className="table-wrap">
        <table className="table pm perms">
          <thead>
            <tr>
              <th>{t("pm.perm")}</th>
              {cols.map((c) => (
                <th className="c" key={c.role}>
                  <span className="pm__role">
                    {c.label}
                    {Object.keys(d.adj[c.role] ?? {}).length ? (
                      <button className="link" type="button" onClick={() => onAdj({ ...d.adj, [c.role]: {} })}>
                        {t("gw.adjReset")}
                      </button>
                    ) : null}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {PERM_GROUPS.map(([group, list]) => (
              <PermGroupRows key={group} group={group} list={list} cols={cols.length} locked={data.locked}>
                {(p) =>
                  cols.map((c) => {
                    const lock = lockOf(p, data.locked);
                    const disabled = lock === "locked" || (lock === "noOwner" && c.role === "application_owner");
                    const adjusted = d.adj[c.role]?.[p] !== undefined;
                    return (
                      <td className="c" key={c.role}>
                        <span className="perms__cell">
                          <input
                            className="checkbox"
                            type="checkbox"
                            checked={effective(data.role_defaults[c.role], d.adj, c.role, p)}
                            disabled={disabled}
                            aria-label={`${c.label} · ${t(`perm.${p}`)}`}
                            onChange={(e) => setItem(c.role, p, e.target.checked)}
                          />
                          {adjusted ? (
                            <>
                              <span className="tag tag--adj">{t("gw.adj")}</span>
                              <button className="link" type="button" onClick={() => setItem(c.role, p, null)}>
                                {t("gw.adjRestore")}
                              </button>
                            </>
                          ) : null}
                        </span>
                      </td>
                    );
                  })
                }
              </PermGroupRows>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** A group heading row and one row per permission; ``children`` renders the role cells of a permission. */
export function PermGroupRows({
  group,
  list,
  cols,
  locked,
  children,
}: {
  group: PermGroup;
  list: Permission[];
  cols: number;
  locked: Record<ConfigurableRole, Permission[]>;
  children: (p: Permission) => JSX.Element[];
}) {
  return (
    <>
      <tr className="pm__group">
        <PermGroupHead group={group} span={cols + 1} />
      </tr>
      {list.map((p) => (
        <tr key={p}>
          <td>
            <PermLabel permission={p} lock={lockOf(p, locked)} />
          </td>
          {children(p)}
        </tr>
      ))}
    </>
  );
}

function PermGroupHead({ group, span }: { group: PermGroup; span: number }) {
  const { t } = useI18n();
  return <td colSpan={span}>{t(`pm.g.${group}`)}</td>;
}

function PermLabel({ permission, lock }: { permission: Permission; lock: "locked" | "noOwner" | null }) {
  const { t } = useI18n();
  return (
    <>
      {t(`perm.${permission}`)}
      {lock ? (
        <span className="pm__lock">
          <Icon name="lock" />
          {t(lock === "locked" ? "pm.locked" : "pm.noOwner")}
        </span>
      ) : null}
    </>
  );
}
