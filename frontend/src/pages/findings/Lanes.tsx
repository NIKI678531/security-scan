// To do | Done columns of one Application (Spec 0014): the Findings list group body and Application Detail share
// them. Five cards per column, then 「展开其余 n 条」; To do cards carry the Application's Priority (read-only) and
// severity sections under the urgency / severity orders. No ticks, no work fields and no package per card.
import { useState } from "react";
import { Link, useLocation } from "react-router-dom";

import type { QueryParams } from "../../api/client";
import { useLane } from "../../api/hooks";
import type { AiLine, Lane, LaneCard, LanePage } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Cites, Segments } from "../../components/Narrative";
import { CveLink, Glyph, SevBadge, SlaTag } from "../../components/ui";
import { useI18n, type MessageKey } from "../../i18n";
import type { CardSort } from "../../lib/filters";
import { fmtDate } from "../../lib/format";
import { shortRule, useSevLabel } from "../../lib/labels";

export const LANE_SIZE = 5;

/** Finding Detail opened from Application Detail keeps the trail through Overview (prototype round 9). */
function useFrom(): { from: string } | undefined {
  return useLocation().pathname.startsWith("/applications/") ? { from: "app" } : undefined;
}

export function PriorityTag({ priority }: { priority: string | null }) {
  const { t } = useI18n();
  if (!priority) return null;
  return (
    <span className="tag" title={t("fd.priority")}>
      {priority}
    </span>
  );
}

function TodoCard({ f }: { f: LaneCard }) {
  const { t, lang } = useI18n();
  const [fix, setFix] = useState(false);
  const from = useFrom();
  const ex = f.explanation;
  const left =
    f.sla_state === "on_track" && f.days_left !== null ? (
      <span className="tag">{t("card.left", { n: f.days_left })}</span>
    ) : (
      <SlaTag sla={f.sla_state} overdueDays={f.overdue_days} daysLeft={f.days_left} />
    );
  return (
    <article className="fcard fcard--compact">
      <div className="fcard__body">
        <div className="fcard__top">
          <SevBadge sev={f.severity} />
          <PriorityTag priority={f.business_priority} />
          {f.cve ? <CveLink cve={f.cve} /> : <span className="mono faint">{shortRule(f.rule_id)}</span>}
          {left}
          <span className="fcard__due">
            {t("th.due")} {fmtDate(f.due_date, lang)}
          </span>
        </div>
        <Link className="fcard__name" to={`/findings/${f.id}`} state={from}>
          {f.name}
        </Link>
        <p className="fcard__explain fcard__explain--clamp">{ex.summary ?? <span className="muted">{t("board.noKb")}</span>}</p>
        {f.location ? (
          <div className="fcard__raw" title={f.title}>
            <Icon name={f.kind === "dep" ? "package" : "file"} />
            <span>{f.location}</span>
          </div>
        ) : null}
        {fix && ex.fix ? (
          <p className="fcard__fix">
            <b>{t("board.fix")}</b>
            <span>{ex.fix}</span>
          </p>
        ) : null}
        <div className="fcard__foot">
          <span className="fcard__id">
            {f.key} · {f.scanner}
            {f.run ? (
              <>
                {" · "}
                <Link to={`/findings/runs/${f.run.id}`}>{f.run.label}</Link>
              </>
            ) : null}
          </span>
          <span className="fcard__actions">
            {ex.fix ? (
              <button className="btn btn--sm btn--ghost" type="button" aria-expanded={fix} onClick={() => setFix((v) => !v)}>
                {t("card.fix")}
              </button>
            ) : null}
            <Link className="btn btn--sm btn--ghost" to={`/findings/${f.id}`} state={from}>
              {t("board.detail")}
            </Link>
          </span>
        </div>
      </div>
    </article>
  );
}

function DoneCard({ f }: { f: LaneCard }) {
  const { t, lang } = useI18n();
  const from = useFrom();
  return (
    <article className="dcard">
      <div className="dcard__top">
        <SevBadge sev={f.severity} />
        {f.cve ? <CveLink cve={f.cve} /> : null}
      </div>
      <Link className="dcard__name" to={`/findings/${f.id}`} state={from}>
        {f.name}
      </Link>
      <span className="dcard__meta">
        <Icon name="check" />
        <span>{t("board.doneBy", { run: f.run?.label ?? "—", d: fmtDate(f.done_at, lang) })}</span>
      </span>
    </article>
  );
}

/** One-line AI summary of the Application; 「展开」 shows the more detailed lines. */
export function AiLineView({ line }: { line: AiLine | null }) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  if (!line?.lead) return null;
  return (
    <div className={`ai-line${open ? "" : " ai-line--clamp"}`}>
      <div className="ai-line__text">
        <Segments segments={line.lead.segments} /> <Cites citations={line.lead.citations} />
        {open && line.more.length ? (
          <div className="ai-line__more">
            {line.more.map((m, i) => (
              <p key={i}>
                <b>{m.label === "next" ? t("ai.k.next") : m.label}</b>
                <span>
                  <Segments segments={m.segments} /> <Cites citations={m.citations} />
                </span>
              </p>
            ))}
          </div>
        ) : null}
      </div>
      <button className="btn btn--sm btn--ghost" type="button" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        {t(open ? "ai.less" : "ai.more")}
      </button>
    </div>
  );
}

function LaneColumn({
  appId,
  appName,
  lane,
  page,
  params,
  cardSort,
  empty,
}: {
  appId: string;
  appName: string;
  lane: Lane;
  page: LanePage;
  /** Page filters for fetching the rest; ``null`` when ``page`` already holds every card (Application Detail). */
  params: QueryParams | null;
  cardSort: CardSort;
  empty: MessageKey;
}) {
  const { t } = useI18n();
  const sevLabel = useSevLabel();
  const [more, setMore] = useState(false);
  const rest = useLane(appId, lane, { ...(params ?? {}), offset: LANE_SIZE }, more && params !== null && page.total > page.items.length);
  const all = params === null ? page.items : [...page.items, ...(rest.data?.items ?? [])];
  const cards = more ? all : all.slice(0, LANE_SIZE);
  const heads = lane === "todo" && (cardSort === "urgency" || cardSort === "severity");
  const id = `lane-${appId}-${lane}`;
  let last: string | null = null;
  return (
    <section className="lane" id={id} aria-label={`${appName} · ${t(lane === "todo" ? "board.todo" : "board.done")}`}>
      <div className="lane__head">
        <h3>
          {t(lane === "todo" ? "board.todo" : "board.done")}
          <span className={`lane__count lane__count--${lane}`}>{page.total}</span>
        </h3>
      </div>
      {cards.length ? (
        cards.map((f) => {
          const head =
            heads && f.severity !== last ? (
              <div className="lane__group">
                <Glyph sev={f.severity} />
                {sevLabel(f.severity)}
              </div>
            ) : null;
          last = f.severity;
          return (
            <div className="lane__item" key={f.id}>
              {head}
              {lane === "todo" ? <TodoCard f={f} /> : <DoneCard f={f} />}
            </div>
          );
        })
      ) : (
        <div className="lane__empty">{t(empty)}</div>
      )}
      {page.total > LANE_SIZE ? (
        <button className="lane__fold" type="button" aria-expanded={more} aria-controls={id} aria-busy={more && rest.isFetching} onClick={() => setMore((v) => !v)}>
          <Icon name="chevron" />
          {more ? t("lane.less") : t("lane.more", { n: page.total - LANE_SIZE })}
        </button>
      ) : null}
    </section>
  );
}

export function AppLanes({
  appId,
  appName,
  todo,
  done,
  lanes,
  params,
  cardSort,
  emptyTodo,
  emptyDone,
}: {
  appId: string;
  appName: string;
  todo: LanePage;
  done: LanePage;
  lanes: Lane[];
  params: QueryParams | null;
  cardSort: CardSort;
  emptyTodo: MessageKey;
  emptyDone: MessageKey;
}) {
  const showTodo = lanes.includes("todo");
  const showDone = lanes.includes("done");
  return (
    <div className={`board${showTodo && showDone ? "" : " board--single"}`}>
      {showTodo ? <LaneColumn appId={appId} appName={appName} lane="todo" page={todo} params={params} cardSort={cardSort} empty={emptyTodo} /> : null}
      {showDone ? <LaneColumn appId={appId} appName={appName} lane="done" page={done} params={params} cardSort={cardSort} empty={emptyDone} /> : null}
    </div>
  );
}
