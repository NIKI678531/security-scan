// 管理后台 › 角色与权限 (Spec 0015, ADR 0033): the permission set of each role. Dashboard Admin's column is fixed;
// manage_access is locked to it; maintain_application / maintain_owners can't go to Application Owner. Saving applies
// at once to everyone holding the role (personal adjustments stay); before and after go to the audit trail.
import { useEffect, useState } from "react";

import { ApiError } from "../../api/client";
import { useRolePermissions, useRoles } from "../../api/hooks";
import type { ConfigurableRole, Permission, RoleRow } from "../../api/types";
import { useToast } from "../../components/toast";
import { useI18n } from "../../i18n";
import { roleKey } from "../../lib/labels";
import { PermGroupRows } from "./Access";
import { PERM_GROUPS } from "./perms";

type Draft = Record<ConfigurableRole, Permission[]>;

const draftOf = (rows: RoleRow[]): Draft => ({
  admin: rows.find((r) => r.role === "admin")?.permissions ?? [],
  application_owner: rows.find((r) => r.role === "application_owner")?.permissions ?? [],
});

export function RolesTab() {
  const { t } = useI18n();
  const toast = useToast();
  const roles = useRoles(true);
  const save = useRolePermissions();
  const rows = roles.data?.roles ?? [];
  const [d, setD] = useState<Draft | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (roles.data && d === null) setD(draftOf(roles.data.roles));
  }, [roles.data, d]);
  if (!roles.data || !d) return <section className="card" aria-busy="true" />;

  const saved = draftOf(rows);
  const configurable = ["admin", "application_owner"] as const;
  const diff = configurable.reduce((n, r) => n + PERM_GROUPS.flatMap(([, list]) => list).filter((p) => d[r].includes(p) !== saved[r].includes(p)).length, 0);
  const locked: Draft = {
    admin: rows.find((r) => r.role === "admin")?.locked ?? [],
    application_owner: rows.find((r) => r.role === "application_owner")?.locked ?? [],
  };
  const toggle = (role: ConfigurableRole, p: Permission, on: boolean) =>
    setD({ ...d, [role]: on ? [...d[role].filter((x) => x !== p), p] : d[role].filter((x) => x !== p) });

  async function submit() {
    if (!d) return;
    setError("");
    try {
      for (const role of configurable) {
        const row = rows.find((r) => r.role === role);
        const same = [...d[role]].sort().join() === [...saved[role]].sort().join();
        if (row && !same) await save.mutateAsync({ role, row_version: row.row_version, permissions: d[role] });
      }
      setD(null);
      toast(t("pm.saved"), t("gw.savedSub"));
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? t("own.conflict") : e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <section className="card" aria-labelledby="pmTitle">
      <div className="card__head">
        <h2 id="pmTitle">{t("gw.tab.roles")}</h2>
      </div>
      <div className="card__body card__body--flush">
        <div className="table-wrap">
          <table className="table pm">
            <thead>
              <tr>
                <th>{t("pm.perm")}</th>
                {rows.map((r) => (
                  <th className="c" key={r.role}>
                    <span className="pm__role">
                      {t(`role.${roleKey(r.role)}`)}
                      <span>{t("pm.people", { n: r.holders })}</span>
                      {r.role !== "dashboard_admin" ? <span className="pm__adj">{t("pm.adjN", { n: r.adjusted })}</span> : null}
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {PERM_GROUPS.map(([group, list]) => (
                <PermGroupRows key={group} group={group} list={list} cols={rows.length} locked={locked}>
                  {(p) =>
                    rows.map((r) =>
                      r.role === "dashboard_admin" ? (
                        <td className="c" key={r.role}>
                          <input className="checkbox" type="checkbox" checked disabled aria-label={`${t("role.dashboard_admin")} · ${t(`perm.${p}`)}`} />
                        </td>
                      ) : (
                        <td className="c" key={r.role}>
                          <input
                            className="checkbox"
                            type="checkbox"
                            checked={d[r.role].includes(p)}
                            disabled={!r.editable || r.locked.includes(p)}
                            aria-label={`${t(`role.${roleKey(r.role)}`)} · ${t(`perm.${p}`)}`}
                            onChange={(e) => toggle(r.role as ConfigurableRole, p, e.target.checked)}
                          />
                        </td>
                      ),
                    )
                  }
                </PermGroupRows>
              ))}
              <tr className="pm__scope">
                <td>{t("pm.scope")}</td>
                {rows.map((r) => (
                  <td className="c" key={r.role}>
                    {t(r.role === "dashboard_admin" ? "pm.scope.dashboard_admin" : r.role === "admin" ? "pm.scope.admin" : "pm.scope.owner")}
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <div className="pm-foot">
        <span className="field__error" role="alert">
          {error}
        </span>
        <span className="own-diff">{diff ? t("pm.changes", { n: diff }) : ""}</span>
        {diff ? (
          <button className="btn" type="button" onClick={() => setD(saved)}>
            {t("pm.reset")}
          </button>
        ) : null}
        <button className="btn btn--primary" type="button" disabled={!diff || save.isPending} onClick={() => void submit()}>
          {t("pm.save")}
        </button>
      </div>
    </section>
  );
}
