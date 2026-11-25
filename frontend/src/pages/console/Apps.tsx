// 管理后台 › 应用 (Spec 0015 / 0016, ADR 0035 D3): the Applications in the viewer's maintain scope with importance,
// Owners and onboarding state; 「负责人与重要程度」, add and remove here or from Findings › 扫描运行. A Dashboard
// Admin also sees removed Applications and restores them.
import { useState } from "react";
import { Link } from "react-router-dom";

import { useConsoleApps, useRemovedApps, useRestoreApp } from "../../api/hooks";
import type { ConsoleApp, RemovedApp } from "../../api/types";
import { Icon } from "../../components/Icon";
import { useToast } from "../../components/toast";
import { EmptyState } from "../../components/ui";
import { useI18n } from "../../i18n";
import { fmtDateTime } from "../../lib/format";
import { NewAppModal, RemoveAppModal } from "../findings/AppDialogs";
import { OwnerModal } from "../findings/Modals";

export function AppsTab() {
  const { t } = useI18n();
  const apps = useConsoleApps(true);
  const data = apps.data;
  const removed = useRemovedApps(Boolean(data?.permissions.restore));
  const [editing, setEditing] = useState<ConsoleApp | null>(null);
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);
  const items = data?.items ?? [];
  const gone = removed.data?.items ?? [];

  return (
    <div className="stack">
      <section className="card" aria-labelledby="gappTitle">
        <div className="card__head">
          <div className="card__title">
            <h2 id="gappTitle">{t("gw.tab.apps")}</h2>
            <span className="card__meta">{t("al.count", { n: items.length })}</span>
          </div>
          {data?.permissions.add ? (
            <button className="btn btn--sm" type="button" onClick={() => setAdding(true)}>
              <Icon name="plus" />
              {t("al.add")}
            </button>
          ) : null}
        </div>
        {items.length ? (
          <div className="card__body card__body--flush">
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>{t("th.app")}</th>
                    <th>{t("ad.importance")}</th>
                    <th>{t("al.owner")}</th>
                    <th>{t("gapp.status")}</th>
                    <th className="r">{t("gapp.actions")}</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((a) => (
                    <tr key={a.id}>
                      <td>
                        <Link className="link" to={`/applications/${encodeURIComponent(a.id)}`}>
                          {a.name}
                        </Link>
                      </td>
                      <td>{t(`imp.${a.importance}`)}</td>
                      <td>{a.owners.map((o) => o.name).join(", ") || "—"}</td>
                      <td>
                        {a.onboarding_status !== "onboarded" ? (
                          <span className="tag">
                            <Icon name="plug" />
                            {t("al.pending")}
                          </span>
                        ) : a.onboarding_source === "manual" ? (
                          <span className="tag tag--manual">{t("al.manual")}</span>
                        ) : (
                          <span className="tag tag--good">{t("gapp.onb")}</span>
                        )}
                      </td>
                      <td className="r">
                        <span className="toolbar__group gapp__acts">
                          {a.permissions.maintain_owners || a.permissions.maintain_application ? (
                            <button className="btn btn--sm" type="button" onClick={() => setEditing(a)}>
                              <Icon name="users" />
                              {t("gapp.ownImp")}
                            </button>
                          ) : null}
                          {a.permissions.maintain_application ? (
                            <button className="btn btn--sm btn--ghost" type="button" onClick={() => setRemoving(a.id)}>
                              <Icon name="trash" />
                              {t("del.title")}
                            </button>
                          ) : null}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : (
          <EmptyState title={t("al.empty")} />
        )}
      </section>
      {gone.length ? <RemovedCard items={gone} /> : null}
      {editing ? (
        <OwnerModal
          app={{ ...editing, owners: editing.owners.map((o) => ({ ...o, email: null })) }}
          importance={{ canEdit: editing.permissions.maintain_application }}
          canOwners={editing.permissions.maintain_owners}
          onClose={() => setEditing(null)}
        />
      ) : null}
      {adding ? <NewAppModal onClose={() => setAdding(false)} /> : null}
      {removing ? <RemoveAppModal appId={removing} onClose={() => setRemoving(null)} /> : null}
    </div>
  );
}

function RemovedCard({ items }: { items: RemovedApp[] }) {
  const { t, lang } = useI18n();
  const toast = useToast();
  const restore = useRestoreApp();
  return (
    <section className="card" aria-labelledby="gdelTitle">
      <div className="card__head">
        <div className="card__title">
          <h2 id="gdelTitle">{t("gapp.removed")}</h2>
          <span className="card__meta">{items.length}</span>
        </div>
      </div>
      <div className="card__body card__body--flush">
        <div className="table-wrap">
          <table className="table">
            <tbody>
              {items.map((a) => (
                <tr key={a.id}>
                  <td>{a.name}</td>
                  <td className="muted">{t("gapp.removedBy", { who: a.removed_by ?? "—", when: fmtDateTime(a.removed_at, lang) })}</td>
                  <td className="r">
                    <button
                      className="btn btn--sm"
                      type="button"
                      disabled={restore.isPending}
                      onClick={() =>
                        void restore
                          .mutateAsync({ id: a.id, row_version: a.row_version })
                          .then((r) => toast(t("gapp.restored", { app: a.name }), t("del.doneSub", { id: r.audit_event })))
                          .catch((e: unknown) => toast(e instanceof Error ? e.message : String(e)))
                      }
                    >
                      {t("gapp.restore")}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
