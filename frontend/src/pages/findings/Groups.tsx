// Findings grouped by Application (Spec 0014): header counts, Owner chips (editable with maintain_owners),
// read-only 「SLA 已调整」, anomaly tags, 「下载整改包（n）」 for the whole Application, then the AI line and the
// To do | Done columns. Not onboarded Applications are listed last without numbers and can take a manual upload.
import { Link } from "react-router-dom";

import type { QueryParams } from "../../api/client";
import type { AppHeader, FindingGroup, FindingGroups, GroupPermissions, Lane, SlaPolicy } from "../../api/types";
import { SEVERITIES } from "../../api/types";
import { Icon } from "../../components/Icon";
import { OwnerChips, Ring, Spill } from "../../components/ui";
import { useI18n } from "../../i18n";
import type { CardSort } from "../../lib/filters";
import { fmtDate, fmtDateTime } from "../../lib/format";
import { useSlaText } from "../../lib/labels";
import { AiLineView, AppLanes } from "./Lanes";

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

export interface GroupActions {
  onOwners: (app: AppHeader) => void;
  onPackage: (app: AppHeader, count: number) => void;
  onUpload: (appId: string) => void;
}

export function PackageButton({ app, count, permitted, onPackage }: { app: AppHeader; count: number; permitted: boolean; onPackage: GroupActions["onPackage"] }) {
  const { t } = useI18n();
  if (!permitted || !count) return null;
  return (
    <button className="btn btn--sm" type="button" title={t("board.pkgTitle")} onClick={() => onPackage(app, count)}>
      <Icon name="package" />
      {t("board.packageN", { n: count })}
    </button>
  );
}

export function GroupCard({
  group,
  open,
  onToggle,
  filtered,
  lanes,
  params,
  cardSort,
  actions,
}: {
  group: FindingGroup;
  open: boolean;
  onToggle: () => void;
  filtered: boolean;
  lanes: Lane[];
  params: QueryParams;
  cardSort: CardSort;
  actions: GroupActions;
}) {
  const { t, lang } = useI18n();
  const a = group.application;
  const c = a.counts;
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
        {t("grp.match", { m: group.matched, n: group.todo.total + group.done.total })}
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
            <OwnerChips owners={a.owners} onEdit={group.permissions.owners ? () => actions.onOwners(a) : undefined} editLabel={t("own.edit", { app: a.name })} />
            <SlaAdjustedTag policy={a.sla_policy} />
            {a.anomalies.map((x) => (
              <span key={`${x.pipeline}-${x.kind}`} className={`tag${x.kind === "stale" ? "" : x.kind === "incomplete" ? " tag--warn" : " tag--bad"}`}>
                {x.pipeline.toUpperCase()} · {t(`an.k.${x.kind}`)}
              </span>
            ))}
            <Link className="link agroup__link" to={`/applications/${encodeURIComponent(a.id)}`}>
              {t("grp.appDetail")}
            </Link>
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
        <div className="agroup__side">
          <PackageButton app={a} count={group.package_count} permitted={group.permissions.package} onPackage={actions.onPackage} />
          <div className="agroup__rings">
            <Ring kind="todo" n={c.to_do} />
            <Ring kind="done" n={c.done_in_period} />
          </div>
        </div>
      </div>
      {open ? (
        <div className="agroup__body" id={`grpb-${a.id}`}>
          <div className="agroup__lanes">
            <AiLineView line={group.ai_line} />
            <AppLanes
              appId={a.id}
              appName={a.name}
              todo={group.todo}
              done={group.done}
              lanes={lanes}
              params={params}
              cardSort={cardSort}
              emptyTodo={filtered ? "board.emptyFilter" : "board.emptyTodo"}
              emptyDone="board.emptyDonePeriod"
            />
          </div>
        </div>
      ) : null}
    </section>
  );
}

/** Not onboarded (ADR 0025): listed so "no data" never reads as 0; numbers are —, Owners can still be set and a
 * manual upload onboards an Application without pipelines (Spec 0016). */
export function PendingGroup({ app, permissions, actions }: { app: FindingGroups["not_onboarded"][number]; permissions: GroupPermissions; actions: GroupActions }) {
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
            <OwnerChips owners={app.owners} onEdit={permissions.owners ? () => actions.onOwners(app) : undefined} editLabel={t("own.edit", { app: app.name })} />
          </div>
          <div className="agroup__stats">
            {SEVERITIES.map((s) => (
              <Spill key={s} sev={s} n={null} />
            ))}
            <span className="agroup__meta">{t("grp.onboardedAt", { d: "—" })}</span>
          </div>
        </div>
        <div className="agroup__side">
          {permissions.upload ? (
            <button className="btn btn--sm" type="button" onClick={() => actions.onUpload(app.id)}>
              <Icon name="upload" />
              {t("up.open")}
            </button>
          ) : null}
          <div className="agroup__rings">
            <Ring kind="todo" n={null} />
            <Ring kind="done" n={null} />
          </div>
        </div>
      </div>
    </section>
  );
}
