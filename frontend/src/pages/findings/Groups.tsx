// Findings grouped by Application (Spec 0011 §Findings): header counts, Owner chips (editable by Dashboard
// Admin), read-only 「SLA 已调整」, anomaly tags, and the first rows with 「显示其余 n 个」 in place.
import { useState } from "react";
import { Link } from "react-router-dom";

import type { QueryParams } from "../../api/client";
import { useFindingList } from "../../api/hooks";
import type { AppHeader, FindingGroup, FindingRow, SlaPolicy } from "../../api/types";
import { SEVERITIES } from "../../api/types";
import { Icon } from "../../components/Icon";
import { OwnerChips, Ring, RuleCell, SevBadge, SlaTag, Spill, StateTag } from "../../components/ui";
import { useI18n } from "../../i18n";
import { fmtDate, fmtDateTime } from "../../lib/format";
import { useSlaText } from "../../lib/labels";

const GROUP_ROWS = 5;

export function SlaAdjustedTag({ policy }: { policy: SlaPolicy }) {
  const { t, lang } = useI18n();
  const text = useSlaText();
  if (!policy.adjusted) return null;
  const colon = lang === "zh-CN" ? "：" : ": ";
  const tip = [t("sla.adjusted"), text(policy), `${t("rd.reason")}${colon}${policy.reason ?? "—"}`, `${policy.changed_by ?? "—"} · ${fmtDateTime(policy.changed_at, lang)}`].join("\n");
  return (
    <span className="tag tag--sla" tabIndex={0} data-tip={tip} aria-label={tip.replace(/\n/g, " · ")}>
      <Icon name="clock" />
      {t("sla.adjusted")}
    </span>
  );
}

function SortHead({ label, value, sort, dir, onSort }: { label: string; value: string; sort: string; dir: string; onSort: (key: string) => void }) {
  const on = sort === value;
  return (
    <button className="sort" type="button" aria-pressed={on} onClick={() => onSort(value)}>
      {label}
      {on ? <Icon name={dir === "asc" ? "down" : "up"} /> : null}
    </button>
  );
}

function RowView({ f, checked, onCheck }: { f: FindingRow; checked: boolean; onCheck: (on: boolean) => void }) {
  const { t, lang } = useI18n();
  const left =
    f.sla_state === "done" ? "—" : f.sla_state === "overdue" || f.sla_state === "due_soon" ? <SlaTag sla={f.sla_state} overdueDays={f.overdue_days} daysLeft={f.days_left} /> : <span className="num">{f.days_left ?? "—"}</span>;
  return (
    <tr>
      <td>
        <input className="checkbox" type="checkbox" checked={checked} aria-label={t("board.select", { id: f.key })} onChange={(e) => onCheck(e.target.checked)} />
      </td>
      <td>
        <div className="ftitle">
          <Link className="link" to={`/findings/${f.id}`} title={f.title}>
            {f.name}
          </Link>
          <span>
            {f.key}
            {f.processing && f.state === "to_do" ? ` · ${t("lbl.processing")}` : ""}
          </span>
        </div>
      </td>
      <td>
        <RuleCell cve={f.cve} rule={f.rule_id} />
      </td>
      <td>
        <SevBadge sev={f.severity} />
      </td>
      <td>
        <StateTag state={f.state} />
      </td>
      <td className="num muted">{fmtDate(f.first_seen_at, lang)}</td>
      <td className="num muted">
        {f.state === "done" ? "—" : fmtDate(f.due_date, lang)}
        {f.sla_adjusted && f.state === "to_do" ? <span className="due-mark" title={t("sla.adjusted")}>*</span> : null}
      </td>
      <td>{left}</td>
      <td>
        {f.source_run ? (
          <Link className="mono" to={`/findings/runs/${f.source_run.id}`}>
            {f.source_run.label}
          </Link>
        ) : (
          "—"
        )}
      </td>
    </tr>
  );
}

export function GroupCard({
  group,
  open,
  onToggle,
  filtered,
  selected,
  onSelect,
  sort,
  dir,
  onSort,
  listParams,
  onEditOwners,
}: {
  group: FindingGroup;
  open: boolean;
  onToggle: () => void;
  filtered: boolean;
  selected: ReadonlyMap<number, number>;
  onSelect: (rows: FindingRow[], on: boolean) => void;
  sort: string;
  dir: string;
  onSort: (key: string) => void;
  listParams: QueryParams;
  onEditOwners: ((app: AppHeader) => void) | null;
}) {
  const { t, lang } = useI18n();
  const [more, setMore] = useState(false);
  const a = group.application;
  const c = a.counts;
  const rest = useFindingList({ ...listParams, application_id: [a.id], limit: 500 }, open && more && group.matched > group.items.length);
  const items = more && rest.data ? rest.data.items : group.items.slice(0, GROUP_ROWS);
  const allRows = rest.data?.items ?? group.items;
  const allOn = allRows.length > 0 && allRows.every((f) => selected.has(f.id));
  const meta: JSX.Element[] = [];
  if (c.overdue)
    meta.push(
      <span className="od" key="od">
        {t("grp.od", { n: c.overdue })}
      </span>,
    );
  if (c.due_soon) meta.push(<span key="due">{t("grp.due", { n: c.due_soon })}</span>);
  if (c.next_due) meta.push(<span key="next">{t("grp.next", { d: fmtDate(c.next_due, lang) })}</span>);
  if (filtered)
    meta.push(
      <span className="match" key="match">
        {t("grp.match", { m: group.matched, n: group.total })}
      </span>,
    );

  return (
    <section className="card agroup" id={`grp-${a.id}`} aria-label={a.name}>
      <div className="agroup__head">
        <div className="agroup__main">
          <div className="agroup__title">
            <h3 className="agroup__h">
              <button className="agroup__toggle" type="button" aria-expanded={open} aria-controls={`grpb-${a.id}`} onClick={onToggle}>
                <Icon name="chevron" />
                <span className="agroup__name">{a.name}</span>
              </button>
            </h3>
            <OwnerChips owners={a.owners} onEdit={onEditOwners ? () => onEditOwners(a) : undefined} editLabel={t("own.edit", { app: a.name })} />
            <SlaAdjustedTag policy={a.sla_policy} />
            {a.anomalies.map((x) => (
              <span key={`${x.pipeline}-${x.kind}`} className={`tag${x.kind === "stale" ? "" : x.kind === "incomplete" ? " tag--warn" : " tag--bad"}`}>
                {x.pipeline.toUpperCase()} · {t(`an.k.${x.kind}`)}
              </span>
            ))}
          </div>
          <div className="agroup__stats">
            {SEVERITIES.map((s) => (
              <Spill key={s} sev={s} n={c[s]} />
            ))}
            {meta.length ? (
              <span className="agroup__meta">
                {meta.map((m, i) => (
                  <span key={i}>
                    {i ? " · " : ""}
                    {m}
                  </span>
                ))}
              </span>
            ) : null}
          </div>
        </div>
        <div className="agroup__rings">
          <Ring kind="todo" n={c.to_do} />
          <Ring kind="done" n={c.done_in_period} />
        </div>
      </div>
      {open ? (
        <div className="agroup__body" id={`grpb-${a.id}`}>
          {group.matched ? (
            <>
              <div className="table-wrap">
                <table className="table table--findings">
                  <thead>
                    <tr>
                      <th>
                        <input className="checkbox" type="checkbox" checked={allOn} aria-label={t("grp.selectAll", { app: a.name })} onChange={(e) => onSelect(allRows, e.target.checked)} />
                      </th>
                      <th>{t("th.title")}</th>
                      <th>{t("th.rule")}</th>
                      <th>
                        <SortHead label={t("th.sev")} value="sev" sort={sort} dir={dir} onSort={onSort} />
                      </th>
                      <th>{t("th.state")}</th>
                      <th>
                        <SortHead label={t("th.found")} value="found" sort={sort} dir={dir} onSort={onSort} />
                      </th>
                      <th>
                        <SortHead label={t("th.due")} value="due" sort={sort} dir={dir} onSort={onSort} />
                      </th>
                      <th>{t("th.left")}</th>
                      <th>{t("th.run")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((f) => (
                      <RowView key={f.id} f={f} checked={selected.has(f.id)} onCheck={(on) => onSelect([f], on)} />
                    ))}
                  </tbody>
                </table>
              </div>
              {group.matched > GROUP_ROWS ? (
                <div className="agroup__more">
                  <button className="btn btn--sm" type="button" onClick={() => setMore((m) => !m)} aria-busy={more && rest.isFetching}>
                    {more ? t("grp.less") : t("grp.more", { n: group.matched - GROUP_ROWS })}
                  </button>
                </div>
              ) : null}
            </>
          ) : (
            <div className="agroup__empty">{t(filtered ? "list.empty" : "grp.empty")}</div>
          )}
        </div>
      ) : null}
    </section>
  );
}

/** Not onboarded (ADR 0025): listed so "no data" never reads as 0; numbers are —, Owners can still be set. */
export function PendingGroup({ app, onEditOwners }: { app: AppHeader; onEditOwners: ((app: AppHeader) => void) | null }) {
  const { t } = useI18n();
  return (
    <section className="card agroup agroup--pending" id={`grp-${app.id}`} aria-label={app.name}>
      <div className="agroup__head">
        <div className="agroup__main">
          <div className="agroup__title">
            <h3 className="agroup__h">
              <span className="agroup__toggle is-static">
                <Icon name="plug" />
                <span className="agroup__name">{app.name}</span>
              </span>
            </h3>
            <span className="tag">{t("al.pending")}</span>
            <OwnerChips owners={app.owners} onEdit={onEditOwners ? () => onEditOwners(app) : undefined} editLabel={t("own.edit", { app: app.name })} />
          </div>
          <div className="agroup__stats">
            {SEVERITIES.map((s) => (
              <Spill key={s} sev={s} n={null} />
            ))}
            <span className="agroup__meta">{t("grp.onboardedAt", { d: "—" })}</span>
          </div>
        </div>
        <div className="agroup__rings">
          <Ring kind="todo" n={null} />
          <Ring kind="done" n={null} />
        </div>
      </div>
    </section>
  );
}
