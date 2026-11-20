// Applications page parts: the remediation-package dialog, the Application list and 集中整改机会.
import { useState } from "react";
import { Link } from "react-router-dom";

import { apiDownload } from "../../api/client";
import { useCreatePackage } from "../../api/hooks";
import type { AppHeader, AppRow, BoardCard, Opportunity, Pipeline } from "../../api/types";
import { PIPELINES, SEVERITIES } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Cites, Segments } from "../../components/Narrative";
import { Modal } from "../../components/Overlays";
import { useToast } from "../../components/toast";
import { CveLink, EmptyState, Glyph, SevBadge } from "../../components/ui";
import { useI18n } from "../../i18n";
import { fmtDateTime, fmtPct } from "../../lib/format";
import { shortRule, useSevLabel } from "../../lib/labels";

const PKG_FILES = ["README.md", "findings.json", "findings.csv", "report-evidence/", "remediation-guide.md", "AI_PROMPT.md", "manifest.json"];

export function PackageModal({
  app,
  items,
  filters,
  onClose,
  onDone,
}: {
  app: AppHeader;
  items: BoardCard[];
  filters: Record<string, string | string[]>;
  onClose: () => void;
  onDone: () => void;
}) {
  const { t } = useI18n();
  const toast = useToast();
  const create = useCreatePackage(app.id);
  const [error, setError] = useState<string | null>(null);

  async function confirm() {
    setError(null);
    try {
      const pkg = await create.mutateAsync({ finding_ids: items.map((f) => f.id), filters });
      await apiDownload(pkg.download_url, undefined, pkg.file_name);
      toast(t("pkg.done"), t("pkg.doneSub", { id: pkg.audit_event }));
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <Modal
      title={t("pkg.title")}
      sub={t("pkg.sub", { app: app.name, n: items.length })}
      onClose={onClose}
      foot={
        <>
          <button className="btn" type="button" onClick={onClose}>
            {t("cancel")}
          </button>
          <button className="btn btn--primary" type="button" disabled={create.isPending} onClick={() => void confirm()}>
            <Icon name="download" />
            {t("pkg.confirm")}
          </button>
        </>
      }
    >
      <div className="lock-note">
        <Icon name="lock" />
        <span>{t("pkg.scope")}</span>
      </div>
      <div className="field">
        <span className="field__label">{t("pkg.items")}</span>
        <div className="pkg-list">
          {items.map((f) => (
            <div className="pkg-item" key={f.id}>
              <SevBadge sev={f.severity} />
              <span className="mono faint">{f.key}</span>
              <span className="truncate">{f.name}</span>
            </div>
          ))}
        </div>
      </div>
      <div className="field">
        <span className="field__label">{t("pkg.files")}</span>
        <ul className="files">
          {PKG_FILES.map((x) => (
            <li key={x}>
              <Icon name={x.endsWith("/") ? "folder" : "file"} />
              {x}
            </li>
          ))}
        </ul>
      </div>
      <div className="lock-note">
        <Icon name="info" />
        <span>{t("pkg.ai")}</span>
      </div>
      {error ? (
        <span className="field__error" role="alert">
          {error}
        </span>
      ) : null}
    </Modal>
  );
}

function PipeTags({ row }: { row: AppRow }) {
  const { lang } = useI18n();
  if (!row.pipelines) return null;
  return (
    <>
      {PIPELINES.map((p: Pipeline) => {
        const cell = row.pipelines?.[p];
        if (!cell) return null;
        const cls = cell.status === "ok" ? " tag--good" : cell.status === "failed" || cell.status === "not_counted" ? " tag--bad" : "";
        const label = p.toUpperCase();
        return cell.run_id ? (
          <Link key={p} to={`/findings/runs/${cell.run_id}`} className={`tag${cls}`} title={`${label} · ${fmtDateTime(cell.completed_at, lang)}`}>
            {label}
          </Link>
        ) : (
          <span key={p} className="tag" title={label}>
            {label}
          </span>
        );
      })}
    </>
  );
}

export function AppsTable({ rows, onFocus }: { rows: AppRow[]; onFocus: (id: string) => void }) {
  const { t, lang } = useI18n();
  const sevLabel = useSevLabel();
  return (
    <section className="card" aria-labelledby="aplTitle">
      <div className="card__head">
        <h2 id="aplTitle">{t("apl.title")}</h2>
      </div>
      {rows.length ? (
        <div className="card__body card__body--flush">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>{t("al.appOwner")}</th>
                  <th>{t("apl.latest")}</th>
                  <th>{t("apl.pipes")}</th>
                  <th className="r">{t("al.todo")}</th>
                  {SEVERITIES.map((s) => (
                    <th className="r" key={s}>
                      {sevLabel(s)}
                    </th>
                  ))}
                  <th className="r">{t("kpi.overdue")}</th>
                  <th className="r">{t("al.rate")}</th>
                  <th className="r">{t("apl.time")}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((a) => {
                  const m = a.metrics;
                  const owners = a.owners.map((o) => o.name).join(", ");
                  if (!m)
                    return (
                      <tr key={a.id}>
                        <td>
                          <div className="app-cell">
                            <strong>{a.name}</strong>
                            <span>
                              <span className="tag">
                                <Icon name="plug" />
                                {t("al.pending")}
                              </span>{" "}
                              {owners}
                            </span>
                          </div>
                        </td>
                        {Array.from({ length: 2 }, (_, k) => (
                          <td key={`a${k}`} className="num muted">
                            —
                          </td>
                        ))}
                        {Array.from({ length: 8 }, (_, k) => (
                          <td key={`b${k}`} className="r num muted">
                            —
                          </td>
                        ))}
                        <td />
                      </tr>
                    );
                  return (
                    <tr
                      key={a.id}
                      className="is-click"
                      tabIndex={0}
                      onClick={(e) => {
                        if ((e.target as HTMLElement).closest("a")) return;
                        onFocus(a.id);
                      }}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          onFocus(a.id);
                        }
                      }}
                    >
                      <td>
                        <div className="app-cell">
                          <strong>{a.name}</strong>
                          <span>{owners}</span>
                        </div>
                      </td>
                      <td className="num muted">{fmtDateTime(a.latest_scan_at, lang)}</td>
                      <td>
                        <span className="pipe-tags">
                          <PipeTags row={a} />
                        </span>
                      </td>
                      <td className="r num">{m.to_do}</td>
                      {SEVERITIES.map((s) => (
                        <td className="r num" key={s}>
                          {m[s]}
                        </td>
                      ))}
                      <td className="r num">{m.overdue}</td>
                      <td className="r num">{fmtPct(m.remediation_rate.rate)}</td>
                      <td className="r num">{m.remediation_time_per_owner.per_owner_days === null ? "—" : `${m.remediation_time_per_owner.per_owner_days} ${t("kpi.days")}`}</td>
                      <td className="r">
                        <Link className="link" to={`/applications/${encodeURIComponent(a.id)}`}>
                          {t("apl.open")}
                          <Icon name="chevron" />
                        </Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <EmptyState title={t("al.empty")} />
      )}
    </section>
  );
}

export function OpportunitiesCard({ items }: { items: Opportunity[] }) {
  const { t } = useI18n();
  return (
    <section className="card" aria-labelledby="oppTitle">
      <div className="card__head">
        <h2 id="oppTitle">{t("opp.title")}</h2>
      </div>
      {items.length ? (
        <div className="ilist">
          {items.map((g) => (
            <div className="ilist__item" key={g.key}>
              <span className="ilist__mark">
                <Glyph sev={g.severity} />
              </span>
              <div className="ilist__body">
                <span className="ilist__title">
                  {g.name}
                  {g.cve ? <CveLink cve={g.cve} /> : <span className="mono faint">{shortRule(g.key)}</span>}
                </span>
                <p className="ilist__text">
                  <Segments segments={g.segments} /> <Cites citations={g.citations} />
                </p>
              </div>
              <span />
            </div>
          ))}
        </div>
      ) : (
        <EmptyState title={t("opp.empty")} />
      )}
    </section>
  );
}
