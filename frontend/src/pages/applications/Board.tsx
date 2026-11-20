// 整改看板 (Spec 0011 §Applications, round 6): one section per applied Application, highest risk first and not
// onboarded last; each section has its AI line, To do / Done lanes (folded to one card) and its own package
// button - a package never spans Applications (ADR 0023). Dragging never changes state.
import { useState } from "react";
import { Link } from "react-router-dom";

import type { QueryParams } from "../../api/client";
import { useBoard } from "../../api/hooks";
import type { AppHeader, BoardCard, BoardSection as Section, Severity } from "../../api/types";
import { SEVERITIES } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Cites, Segments } from "../../components/Narrative";
import { CveLink, EmptyState, Glyph, OwnerChips, ProcTag, SevBadge, SlaTag } from "../../components/ui";
import { useI18n } from "../../i18n";
import { fmtDate } from "../../lib/format";
import { shortRule, useSevLabel } from "../../lib/labels";

export interface BoardFilter {
  sevs: Record<Severity, boolean>;
  overdue: boolean;
}

function TodoCard({ f, checked, onCheck, onPackage }: { f: BoardCard; checked: boolean; onCheck: (on: boolean) => void; onPackage: () => void }) {
  const { t, lang } = useI18n();
  const ex = f.explanation;
  return (
    <article className={`fcard${checked ? " is-selected" : ""}`}>
      <span className="fcard__check">
        <input className="checkbox" type="checkbox" checked={checked} aria-label={t("board.select", { id: f.key })} onChange={(e) => onCheck(e.target.checked)} />
      </span>
      <div className="fcard__body">
        <div className="fcard__top">
          <SevBadge sev={f.severity} />
          {f.cve ? <CveLink cve={f.cve} /> : <span className="mono faint">{shortRule(f.rule_id)}</span>}
          <SlaTag sla={f.sla_state} overdueDays={f.overdue_days} daysLeft={f.days_left} />
          <ProcTag processing={f.processing} state={f.state} />
          <span className="fcard__due">
            {t("th.due")} {fmtDate(f.due_date, lang)}
          </span>
        </div>
        <Link className="fcard__name" to={`/findings/${f.id}`} state={{ from: "applications" }}>
          {f.name}
        </Link>
        <p className="fcard__explain">{ex.summary ? `${ex.summary}${lang === "zh-CN" ? "" : " "}${ex.risk ?? ""}` : <span className="muted">{t("board.noKb")}</span>}</p>
        {ex.fix ? (
          <p className="fcard__fix">
            <b>{t("board.fix")}</b>
            <span>{ex.fix}</span>
          </p>
        ) : null}
        <div className="fcard__raw" title={f.title}>
          <Icon name={f.kind === "dep" ? "package" : "file"} />
          <span>{f.location}</span>
        </div>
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
            <Link className="btn btn--sm btn--ghost" to={`/findings/${f.id}`} state={{ from: "applications" }}>
              {t("board.detail")}
            </Link>
            <button className="btn btn--sm" type="button" onClick={onPackage}>
              <Icon name="package" />
              {t("board.pkgOne")}
            </button>
          </span>
        </div>
      </div>
    </article>
  );
}

function DoneCard({ f }: { f: BoardCard }) {
  const { t, lang } = useI18n();
  return (
    <article className="dcard">
      <div className="dcard__top">
        <SevBadge sev={f.severity} />
        {f.cve ? <CveLink cve={f.cve} /> : null}
      </div>
      <Link className="dcard__name" to={`/findings/${f.id}`} state={{ from: "applications" }}>
        {f.name}
      </Link>
      <span className="dcard__meta">
        <Icon name="check" />
        <span>{t("board.doneBy", { run: f.run?.label ?? "—", d: fmtDate(f.done_at, lang) })}</span>
      </span>
    </article>
  );
}

function LaneFold({ open, total, onToggle, controls, head }: { open: boolean; total: number; onToggle: () => void; controls: string; head: boolean }) {
  const { t } = useI18n();
  if (total < 2) return null;
  if (head)
    return (
      <button className="btn btn--sm btn--ghost lane__toggle" type="button" aria-expanded={open} aria-controls={controls} onClick={onToggle}>
        {open ? t("board.collapse") : t("board.expand", { n: total })}
        <Icon name="chevron" />
      </button>
    );
  if (open) return null;
  return (
    <button className="lane__fold" type="button" aria-expanded={open} aria-controls={controls} onClick={onToggle}>
      <Icon name="chevron" />
      {t("board.foldMore", { n: total - 1 })}
    </button>
  );
}

export function BoardSectionView({
  section,
  open,
  fixed,
  onToggle,
  params,
  filter,
  state,
  selected,
  onSelect,
  onPackage,
  todoOpen,
  onTodoOpen,
  scopedPeriod,
}: {
  section: Section;
  open: boolean;
  fixed: boolean;
  onToggle: () => void;
  params: QueryParams;
  filter: BoardFilter;
  state: "all" | "to_do" | "done";
  selected: Set<number>;
  onSelect: (ids: number[], on: boolean) => void;
  onPackage: (app: AppHeader, cards: BoardCard[]) => void;
  todoOpen: boolean;
  onTodoOpen: (on: boolean) => void;
  scopedPeriod: boolean;
}) {
  const { t } = useI18n();
  const sevLabel = useSevLabel();
  const a = section.application;
  const board = useBoard(a.id, { ...params, period_done: scopedPeriod }, open && section.onboarded);
  const [aiOpen, setAiOpen] = useState(false);
  const [doneOpen, setDoneOpen] = useState(false);

  if (!section.onboarded) {
    return (
      <section className="bapp bapp--pending" id={`bapp-${a.id}`} aria-label={a.name}>
        <div className="bapp__head">
          <span className="agroup__toggle is-static">
            <Icon name="plug" />
            <span className="agroup__name">{a.name}</span>
          </span>
          <span className="tag">{t("al.pending")}</span>
          <OwnerChips owners={a.owners} />
          <span className="bapp__stats">{t("board.pending")}</span>
        </div>
      </section>
    );
  }
  const c = section.counts;
  const data = board.data;
  const todoAll = data?.to_do ?? [];
  const todo = todoAll.filter((f) => f.severity !== "info" && filter.sevs[f.severity as Severity] && (!filter.overdue || f.sla_state === "overdue"));
  const done = data?.done ?? [];
  const mine = todoAll.filter((f) => selected.has(f.id));
  const showTodo = state !== "done";
  const showDone = state !== "to_do";
  const title = fixed ? (
    <span className="agroup__name">{a.name}</span>
  ) : (
    <button className="agroup__toggle" type="button" aria-expanded={open} aria-controls={`bappb-${a.id}`} onClick={onToggle}>
      <Icon name="chevron" />
      <span className="agroup__name">{a.name}</span>
    </button>
  );
  const head = (
    <div className="bapp__head">
      {title}
      <OwnerChips owners={a.owners} />
      {c ? (
        <span className="bapp__stats num">
          {t("grp.todo")} <b>{c.to_do}</b>
          {c.overdue ? (
            <>
              {" · "}
              <span className="od">{t("grp.od", { n: c.overdue })}</span>
            </>
          ) : null}
          {" · "}
          {t("grp.done")} <b>{data ? done.length : c.done_in_period}</b>
        </span>
      ) : null}
      <span className="bapp__pkg">
        <button className={`btn btn--sm${mine.length ? " btn--primary" : ""}`} type="button" title={t("board.pkgTitle")} disabled={!mine.length} onClick={() => onPackage(a, mine)}>
          <Icon name="package" />
          {mine.length ? t("board.packageN", { n: mine.length }) : t("board.package")}
        </button>
      </span>
    </div>
  );
  if (!open)
    return (
      <section className="bapp" id={`bapp-${a.id}`} aria-label={a.name}>
        {head}
      </section>
    );

  let lastSev: string | null = null;
  const shownTodo = todoOpen ? todo : todo.slice(0, 1);
  const ai = data?.ai;
  return (
    <section className="bapp is-open" id={`bapp-${a.id}`} aria-label={a.name}>
      {head}
      <div className="bapp__body" id={`bappb-${a.id}`}>
        {ai?.lead ? (
          <div className="ai-line">
            <div className="ai-line__text">
              <Segments segments={ai.lead.segments} /> <Cites citations={ai.lead.citations} />
              {aiOpen && ai.more.length ? (
                <div className="ai-line__more">
                  {ai.more.map((m, i) => (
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
            {ai.more.length ? (
              <button className="btn btn--sm btn--ghost" type="button" aria-expanded={aiOpen} onClick={() => setAiOpen((v) => !v)}>
                {t(aiOpen ? "ai.less" : "ai.more")}
              </button>
            ) : (
              <span />
            )}
          </div>
        ) : null}
        <div className={`board${showTodo && showDone ? "" : " board--single"}`}>
          {showTodo ? (
            <section className="lane" id={`lane-${a.id}-todo`} aria-label={`${a.name} · ${t("board.todo")}`}>
              <div className="lane__head">
                <h3>
                  {t("board.todo")}
                  <span className="lane__count lane__count--todo">{todo.length}</span>
                </h3>
                <LaneFold open={todoOpen} total={todo.length} onToggle={() => onTodoOpen(!todoOpen)} controls={`lane-${a.id}-todo`} head />
              </div>
              {!data ? (
                <div className="lane__empty" aria-busy="true">
                  …
                </div>
              ) : todo.length ? (
                <>
                  {shownTodo.map((f) => {
                    const groupHead =
                      f.severity !== lastSev ? (
                        <div className="lane__group" key={`g-${f.severity}`}>
                          <Glyph sev={f.severity} />
                          {sevLabel(f.severity)} · {todo.filter((x) => x.severity === f.severity).length}
                        </div>
                      ) : null;
                    lastSev = f.severity;
                    return (
                      <div className="lane__item" key={f.id}>
                        {groupHead}
                        <TodoCard f={f} checked={selected.has(f.id)} onCheck={(on) => onSelect([f.id], on)} onPackage={() => onPackage(a, [f])} />
                      </div>
                    );
                  })}
                  <LaneFold open={todoOpen} total={todo.length} onToggle={() => onTodoOpen(!todoOpen)} controls={`lane-${a.id}-todo`} head={false} />
                </>
              ) : (
                <div className="lane__empty">{todoAll.length ? t("board.emptyFilter") : t("board.emptyTodo")}</div>
              )}
            </section>
          ) : null}
          {showDone ? (
            <section className="lane" id={`lane-${a.id}-done`} aria-label={`${a.name} · ${t("board.done")}`}>
              <div className="lane__head">
                <h3>
                  {t("board.done")}
                  <span className="lane__count lane__count--done">{done.length}</span>
                </h3>
                <LaneFold open={doneOpen} total={done.length} onToggle={() => setDoneOpen((v) => !v)} controls={`lane-${a.id}-done`} head />
              </div>
              {done.length ? (
                <>
                  {(doneOpen ? done : done.slice(0, 1)).map((f) => (
                    <DoneCard key={f.id} f={f} />
                  ))}
                  <LaneFold open={doneOpen} total={done.length} onToggle={() => setDoneOpen((v) => !v)} controls={`lane-${a.id}-done`} head={false} />
                </>
              ) : (
                <div className="lane__empty">{t(data?.done_window === "60d" ? "board.emptyDone" : "board.emptyDonePeriod")}</div>
              )}
            </section>
          ) : null}
        </div>
      </div>
    </section>
  );
}

export function BoardCardView({
  sections,
  sevCounts,
  fixed,
  params,
  state,
  filter,
  onFilter,
  selected,
  onSelect,
  onPackage,
  open,
  onOpen,
  todoOpen,
  onTodoOpen,
  scopedPeriod,
}: {
  sections: Section[];
  sevCounts: Record<Severity, number>;
  fixed: boolean;
  params: QueryParams;
  state: "all" | "to_do" | "done";
  filter: BoardFilter;
  onFilter: (f: BoardFilter) => void;
  selected: Set<number>;
  onSelect: (ids: number[], on: boolean) => void;
  onPackage: (app: AppHeader, cards: BoardCard[]) => void;
  open: Record<string, boolean>;
  onOpen: (next: Record<string, boolean>) => void;
  todoOpen: Record<string, boolean>;
  onTodoOpen: (id: string, on: boolean) => void;
  scopedPeriod: boolean;
}) {
  const { t } = useI18n();
  const sevLabel = useSevLabel();
  if (!sections.length)
    return (
      <section className="card" id="board">
        <EmptyState title={t("al.empty")} />
      </section>
    );
  const onb = sections.filter((s) => s.onboarded);
  const allOpen = onb.every((s) => open[s.application.id]);
  return (
    <section className="card" aria-labelledby="boardTitle" id="board">
      <div className="board-head">
        <div className="board-head__row">
          <div className="board-head__title">
            <h2 id="boardTitle">{t("board.title")}</h2>
            {fixed ? null : <span className="card__meta">{t("board.appsN", { n: sections.length })}</span>}
          </div>
          {!fixed && onb.length > 1 ? (
            <button className="btn btn--sm btn--ghost" type="button" onClick={() => onOpen(Object.fromEntries(onb.map((s) => [s.application.id, !allOpen])))}>
              {t(allOpen ? "grp.collapseAll" : "grp.expandAll")}
            </button>
          ) : null}
        </div>
        <div className="board-head__row">
          <div className="toolbar__group">
            {SEVERITIES.map((s) => (
              <button key={s} className={`chip chip--${s}`} type="button" aria-pressed={filter.sevs[s]} onClick={() => onFilter({ ...filter, sevs: { ...filter.sevs, [s]: !filter.sevs[s] } })}>
                <Glyph sev={s} />
                {sevLabel(s)} <span className="num">{sevCounts[s]}</span>
              </button>
            ))}
            <button className="chip" type="button" aria-pressed={filter.overdue} onClick={() => onFilter({ ...filter, overdue: !filter.overdue })}>
              <Icon name="clock" />
              {t("board.onlyOverdue")}
            </button>
          </div>
        </div>
      </div>
      <div className="bapps">
        {sections.map((s) => (
          <BoardSectionView
            key={s.application.id}
            section={s}
            open={fixed || Boolean(open[s.application.id])}
            fixed={fixed}
            onToggle={() => onOpen({ ...open, [s.application.id]: !open[s.application.id] })}
            params={params}
            filter={filter}
            state={state}
            selected={selected}
            onSelect={onSelect}
            onPackage={onPackage}
            todoOpen={Boolean(todoOpen[s.application.id])}
            onTodoOpen={(on) => onTodoOpen(s.application.id, on)}
            scopedPeriod={scopedPeriod}
          />
        ))}
      </div>
    </section>
  );
}
