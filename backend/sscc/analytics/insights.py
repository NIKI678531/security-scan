"""Hotspots, concentrated issues, blind spots, opportunities and the AI risk summaries (Spec 0011).

All functions take the page :class:`Dataset` so every module of a page explains the same numbers.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

from sscc.analytics import narrative as nv
from sscc.analytics.dataset import AppInfo, Dataset, Fact
from sscc.analytics.filters import DateRange
from sscc.analytics.metrics import compute, risk_score
from sscc.analytics.runs import Anomaly, error_summary, run_label
from sscc.domain import SEVERITY_WEIGHT
from sscc.findings.sla import BusinessCalendar
from sscc.knowledge import kb
from sscc.timeutil import HKT

SEV_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


def urgency_key(f: Fact) -> tuple[int, date]:
    return (SEV_ORDER.get(f.severity, 9), f.finding.due_date or date.max)


def finding_name(f: Fact, lang: str) -> str:
    fd = f.finding
    return kb.short_name(
        lang=lang,
        finding_type=fd.finding_type,
        rule_id=fd.rule_id,
        cve=fd.cve,
        package=fd.package_name,
        title=fd.title,
    )


def code_module(path: str | None) -> str | None:
    if not path:
        return None
    parts = path.split(":")[0].split("/")
    return "/".join(parts[:2]) if len(parts) > 2 else parts[0]


def overdue(f: Fact, today: date) -> bool:
    return f.is_todo and f.finding.due_date is not None and f.finding.due_date < today


def overdue_days(f: Fact, today: date) -> int:
    due = f.finding.due_date
    return (today - due).days if f.is_todo and due and due < today else 0


# --------------------------------------------------------------------------- hotspots


@dataclass
class Group:
    key: str
    name: str
    raw_key: str | None
    items: list[Fact] = field(default_factory=list)
    todo: list[Fact] = field(default_factory=list)
    app_ids: list[str] = field(default_factory=list)
    score: int = 0
    hist: list[int] = field(default_factory=list)

    @property
    def delta(self) -> int:
        return self.hist[-1] - self.hist[0] if self.hist else 0


def hotspot_key(f: Fact, dim: str) -> str | None:
    fd = f.finding
    if dim == "rule":
        return None if fd.cve else fd.rule_id
    if dim == "cve":
        return fd.cve
    if dim == "component":
        if f.kind == "dep":
            entry = kb.lookup(cve=fd.cve, rule_id=fd.rule_id, package=fd.package_name)
            return (entry.package if entry and entry.package else None) or fd.package_name or fd.rule_id
        if f.kind == "config":
            return (fd.file_path or "Dockerfile").split("/")[-1].split(":")[0] or "Dockerfile"
        if f.kind in ("code", "ai"):
            return code_module(fd.file_path or fd.location)
        return None
    return f.kind


def week_ends(today: date) -> list[datetime]:
    return [datetime.combine(today - timedelta(days=d), time(23, 59, 59), tzinfo=HKT) for d in (21, 14, 7, 0)]


def hotspots(facts: list[Fact], dim: str, lang: str, today: date) -> list[Group]:
    groups: dict[str, Group] = {}
    for f in facts:
        k = hotspot_key(f, dim)
        if not k:
            continue
        g = groups.get(k)
        if g is None:
            g = Group(k, _label(k, dim, f, lang), k if dim in ("rule", "cve") else None)
            groups[k] = g
        g.items.append(f)
        if f.is_todo:
            g.todo.append(f)
            if f.app_id not in g.app_ids:
                g.app_ids.append(f.app_id)
            g.score += SEVERITY_WEIGHT.get(f.severity, 0)
    ends = week_ends(today)
    out = []
    for g in groups.values():
        g.hist = [sum(1 for f in g.items if f.todo_at(e)) for e in ends]
        if len(g.todo) >= 2:
            out.append(g)
    out.sort(key=lambda g: (-len(g.app_ids), -g.score, -len(g.todo)))
    return out


def _label(key: str, dim: str, f: Fact, lang: str) -> str:
    if dim in ("rule", "cve"):
        return finding_name(f, lang)
    if dim == "type":
        return nv.word(lang, f"kind.{key}")
    return key


def drill(g: Group, dim: str) -> nv.Segment:
    if dim == "type":
        return nv.query("", g.name, dim=dim, kind=g.key)
    return nv.query(g.raw_key or g.key, g.name, dim=dim)


def finding_citation(f: Fact, apps: dict[str, AppInfo], lang: str) -> nv.Citation:
    app = apps.get(f.app_id)
    return nv.Citation(
        "finding", f.id, f"F-{f.id:06d}", f"{finding_name(f, lang)} · {app.name if app else f.app_id}"
    )


def run_citation(a: Anomaly) -> nv.Citation | None:
    if a.run is None:
        return None
    at = a.at.astimezone(HKT).strftime("%Y-%m-%d %H:%M") if a.at else ""
    return nv.Citation("run", a.run.id, run_label(a.run), f"{a.app.name} · {a.pipeline.upper()} · {at}")


def hotspot_card(ds: Dataset, dim: str, lang: str, today: date, state: str) -> dict[str, Any]:
    facts = [f for f in ds.facts if not f.is_todo] if state == "done" else ds.facts
    groups = hotspots(facts, dim, lang, today)
    apps = {a.id: a for a in ds.apps}
    if not groups:
        return {"dimension": dim, "lead": None, "items": []}
    g0 = groups[0]
    if g0.delta > 0:
        trend = nv.render(lang, "hs.trend.up", n=nv.num(g0.delta, "bad"))
    elif g0.delta < 0:
        trend = nv.render(lang, "hs.trend.down", n=nv.num(-g0.delta))
    else:
        trend = nv.render(lang, "hs.trend.flat")
    lead = nv.Sentence(
        nv.render(
            lang,
            "hs.lead",
            name=drill(g0, dim),
            apps=nv.num(len(g0.app_ids)),
            n=nv.num(len(g0.todo)),
            trend=trend,
        ),
        [finding_citation(f, apps, lang) for f in sorted(g0.todo, key=urgency_key)[:3]],
    )
    items = []
    for g in groups[:6]:
        names = [apps[i].name for i in g.app_ids if i in apps]
        items.append(
            {
                "key": g.key,
                "raw_key": g.raw_key,
                "name": g.name,
                "drill": drill(g, dim),
                "severity": sorted(g.todo, key=urgency_key)[0].severity,
                "applications": len(g.app_ids),
                "application_names": names,
                "to_do": len(g.todo),
                "history": g.hist,
                "delta": g.delta,
                "is_new": g.hist[0] == 0,
            }
        )
    return {"dimension": dim, "lead": lead.as_dict(), "items": items, "total": len(groups)}


# --------------------------------------------------------------------------- run anomalies card


def anomaly_text(a: Anomaly, lang: str) -> str:
    if a.kind == "stale":
        if a.run is None:
            return nv.plain(
                nv.render(lang, "an.staleNever", c=nv.cadence_word(lang, a.workflow.expected_cadence_hours))
            )
        return nv.plain(
            nv.render(
                lang,
                "an.staleText",
                d=str(a.days or 0),
                c=nv.cadence_word(lang, a.workflow.expected_cadence_hours),
            )
        )
    assert a.run is not None
    return error_summary(a.run) or a.run.dq_status


def anomaly_item(a: Anomaly, lang: str) -> dict[str, Any]:
    return {
        "kind": a.kind,
        "application": {"id": a.app.id, "name": a.app.name},
        "pipeline": a.pipeline,
        "workflow": a.workflow.name,
        "run": {"id": a.run.id, "label": run_label(a.run), "dq_status": a.run.dq_status} if a.run else None,
        "at": a.at,
        "days": a.days,
        "reason": anomaly_text(a, lang),
    }


def anomalies_card(anoms: list[Anomaly], lang: str) -> dict[str, Any]:
    if not anoms:
        return {"lead": None, "items": [], "total": 0}
    by_kind: dict[str, int] = defaultdict(int)
    app_ids: set[str] = set()
    for a in anoms:
        by_kind[a.kind] += 1
        app_ids.add(a.app.id)
    parts = [
        nv.render(lang, "an.part", n=nv.num(by_kind[k], "bad"), kind=nv.word(lang, f"an.n.{k}"))
        for k in ("failed", "parse", "incomplete", "stale")
        if by_kind.get(k)
    ]
    cites = [c for c in (run_citation(a) for a in anoms[:3]) if c is not None]
    lead = nv.Sentence(
        nv.render(lang, "an.lead", apps=nv.num(len(app_ids)), parts=nv.join(parts, nv.word(lang, "sep"))),
        cites,
    )
    return {"lead": lead.as_dict(), "items": [anomaly_item(a, lang) for a in anoms[:6]], "total": len(anoms)}


# --------------------------------------------------------------------------- AI risk summary (Overview)


def top_kind(facts: list[Fact]) -> str | None:
    counts: dict[str, int] = defaultdict(int)
    for f in facts:
        counts[f.kind] += 1
    return max(counts, key=lambda k: counts[k]) if counts else None


def kind_word(lang: str, kind: str | None) -> str:
    return nv.word(lang, f"kind.{kind}") if kind else ""


def ai_overview(
    ds: Dataset,
    rng: DateRange,
    anoms: list[Anomaly],
    lang: str,
    today: date,
    calendar: BusinessCalendar,
    generated_at: datetime,
) -> dict[str, Any]:
    apps = {a.id: a for a in ds.apps}
    facts = ds.facts
    m = compute(facts, rng, calendar, today=today)
    todo = [f for f in facts if f.is_todo]
    onboarded = ds.onboarded
    cited: dict[str, bool] = {}

    def track(cs: list[nv.Citation]) -> list[nv.Citation]:
        for c in cs:
            cited[f"{c.type}:{c.id}"] = True
        return cs

    def app_seg(a: AppInfo) -> nv.Segment:
        return nv.app_ref(a.id, a.name)

    ranked = sorted(
        ((a, risk_score([f for f in facts if f.app_id == a.id], today)) for a in onboarded),
        key=lambda x: -x[1],
    )
    ranked = [x for x in ranked if x[1] > 0]
    crit = sum(1 for f in todo if f.severity == "critical")
    high = sum(1 for f in todo if f.severity == "high")
    overdue_list = sorted([f for f in todo if overdue(f, today)], key=urgency_key)
    kind = top_kind(todo)
    if not todo:
        lead = nv.Sentence(nv.render(lang, "ai.lead.none"))
    elif len(onboarded) == 1:
        lead = nv.Sentence(
            nv.render(
                lang,
                "ai.lead.one",
                app=app_seg(onboarded[0]),
                todo=nv.num(len(todo)),
                c=nv.num(crit, "bad"),
                h=nv.num(high),
                o=nv.num(len(overdue_list), "overdue"),
                type=kind_word(lang, kind),
            ),
            track([finding_citation(f, apps, lang) for f in overdue_list[:2]]),
        )
    else:
        tops = nv.join([[app_seg(x[0])] for x in ranked[:2]], nv.word(lang, "and"))
        lead = nv.Sentence(
            nv.render(
                lang,
                "ai.lead",
                apps=nv.num(len(onboarded)),
                todo=nv.num(len(todo)),
                c=nv.num(crit, "bad"),
                h=nv.num(high),
                o=nv.num(len(overdue_list), "overdue"),
                top=tops,
                type=kind_word(lang, kind),
            ),
            track([finding_citation(f, apps, lang) for f in overdue_list if f.severity == "critical"][:2]),
        )
    items: list[nv.Sentence] = []
    newest = sorted(
        [f for f in facts if rng.contains(f.first_seen)], key=lambda f: f.first_seen, reverse=True
    )
    done_in = sorted(
        [f for f in facts if any(c.done_at and rng.contains(c.done_at) for c in f.cycles)],
        key=lambda f: max(c.done_at for c in f.cycles if c.done_at),
        reverse=True,
    )
    net = m.to_do - m.opening
    if net > 0:
        direction = nv.render(lang, "ai.dir.up", n=nv.num(net, "bad"))
    elif net < 0:
        direction = nv.render(lang, "ai.dir.down", n=nv.num(-net))
    else:
        direction = nv.render(lang, "ai.dir.flat")
    items.append(
        nv.Sentence(
            nv.render(
                lang, "ai.change", nw=nv.num(m.new), dn=nv.num(m.done), dir=direction, todo=nv.num(m.to_do)
            ),
            track([finding_citation(f, apps, lang) for f in newest[:2] + done_in[:1]]),
            key="change",
            icon="trend",
        )
    )
    if ranked:
        w = ranked[0][0]
        wt = [f for f in todo if f.app_id == w.id]
        wo = sorted([f for f in wt if overdue(f, today)], key=urgency_key)
        maxd = max((overdue_days(f, today) for f in wo), default=0)
        items.append(
            nv.Sentence(
                nv.render(
                    lang,
                    "ai.watch" if wo else "ai.watch.noOverdue",
                    app=app_seg(w),
                    todo=nv.num(len(wt)),
                    c=nv.num(sum(1 for f in wt if f.severity == "critical"), "bad"),
                    o=nv.num(len(wo), "overdue"),
                    d=nv.num(maxd),
                ),
                track([nv.Citation("app", w.id, w.name)] + [finding_citation(f, apps, lang) for f in wo[:2]]),
                key="watch",
                icon="target",
            )
        )
    hs = [
        g
        for g in hotspots(facts, "rule", lang, today) + hotspots(facts, "cve", lang, today)
        if len(g.app_ids) >= 2
    ]
    hs.sort(key=lambda g: -g.score)
    if hs:
        h = hs[0]
        entry = kb.lookup(
            cve=h.key if h.key.upper().startswith("CVE-") else None, rule_id=h.key, package=None
        )
        items.append(
            nv.Sentence(
                nv.render(
                    lang,
                    "ai.concentrate",
                    name=nv.query(h.key, h.name, dim="rule"),
                    apps=nv.num(len(h.app_ids)),
                    n=nv.num(len(h.todo)),
                    fix=entry.fix[lang] if entry else "",
                ),
                track([finding_citation(f, apps, lang) for f in sorted(h.todo, key=urgency_key)[:3]]),
                key="concentrate",
                icon="layers",
            )
        )
    first_an = next((a for a in anoms if a.kind != "stale"), None)
    ohc = [f for f in overdue_list if f.severity in ("critical", "high")]
    if first_an is not None and first_an.run is not None:
        rc = run_citation(first_an)
        items.append(
            nv.Sentence(
                nv.render(
                    lang,
                    "ai.next.anomaly",
                    app=app_seg(first_an.app),
                    kind=nv.word(lang, f"an.n.{first_an.kind}"),
                    n=nv.num(len(ohc), "overdue"),
                ),
                track(([rc] if rc else []) + [finding_citation(f, apps, lang) for f in ohc[:1]]),
                key="next",
                icon="arrow",
            )
        )
    elif ohc:
        items.append(
            nv.Sentence(
                nv.render(lang, "ai.next.plain", n=nv.num(len(ohc), "overdue"), f=nv.finding_ref(ohc[0].id)),
                track([finding_citation(ohc[0], apps, lang)]),
                key="next",
                icon="arrow",
            )
        )
    else:
        items.append(nv.Sentence(nv.render(lang, "ai.next.none"), key="next", icon="arrow"))
    pending = [a for a in ds.apps if not a.onboarded]
    stale = [a for a in anoms if a.kind == "stale"]
    if pending or stale:
        sep = nv.word(lang, "sep")
        stale_apps: list[AppInfo] = []
        for x in stale:
            if x.app not in stale_apps:
                stale_apps.append(x.app)
        pl = nv.join([[nv.strong(a.name)] for a in pending], sep)
        sl = nv.join([[app_seg(a)] for a in stale_apps], sep)
        key = (
            "ai.blind.both"
            if pending and stale_apps
            else ("ai.blind.pendingOnly" if pending else "ai.blind.staleOnly")
        )
        items.append(
            nv.Sentence(
                nv.render(lang, key, pending=pl, stale=sl),
                track([c for c in (run_citation(x) for x in stale) if c is not None]),
                key="blind",
                icon="eyeoff",
            )
        )
    else:
        items.append(nv.Sentence(nv.render(lang, "ai.blind.none"), key="blind", icon="eyeoff"))
    return {
        "lead": lead.as_dict(),
        "items": [s.as_dict() for s in items],
        "citation_count": len(cited),
        "generated_at": generated_at,
    }


# --------------------------------------------------------------------------- AI summary of one Application


def ai_application(app: AppInfo, facts: list[Fact], lang: str, today: date) -> dict[str, Any]:
    apps = {app.id: app}
    todo = sorted([f for f in facts if f.is_todo], key=urgency_key)
    if not todo:
        done = [f for f in facts if not f.is_todo and f.finding.done_at]
        done.sort(key=lambda f: f.finding.done_at or datetime.min.replace(tzinfo=HKT), reverse=True)
        if done:
            lead = nv.Sentence(
                nv.render(lang, "ai.app.none", app=app.name, f=nv.finding_ref(done[0].id)),
                [finding_citation(done[0], apps, lang)],
            )
        else:
            lead = nv.Sentence(nv.render(lang, "ai.app.noneEver", app=app.name))
        return {"lead": lead.as_dict(), "more": []}
    od = [f for f in todo if overdue(f, today)]
    cr = [f for f in todo if f.severity == "critical"]
    crit: list[nv.Segment] = nv.render(lang, "ai.app.crit", c=nv.num(len(cr), "bad")) if cr else []
    cites: list[nv.Citation] = []
    for f in cr[:2] + od[:1]:
        if all(c.id != f.id for c in cites):
            cites.append(finding_citation(f, apps, lang))
    lead = nv.Sentence(
        nv.render(
            lang, "ai.app.lead", app=app.name, todo=nv.num(len(todo)), o=nv.num(len(od), "overdue"), crit=crit
        ),
        cites,
    )
    more: list[dict[str, Any]] = []
    deps = [f for f in todo if f.kind == "dep"]
    if deps:
        pkgs: list[str] = []
        for f in deps:
            entry = kb.lookup(cve=f.finding.cve, rule_id=f.finding.rule_id, package=f.finding.package_name)
            p = (entry.package if entry else None) or f.finding.package_name
            if p and p not in pkgs:
                pkgs.append(p)
        more.append(
            {
                "label": nv.word(lang, "kind.dep"),
                **nv.Sentence(
                    nv.render(
                        lang,
                        "ai.app.dep",
                        n=nv.num(len(deps)),
                        pkgs=nv.join([[nv.code(p)] for p in pkgs], nv.word(lang, "sep")),
                    ),
                    [finding_citation(f, apps, lang) for f in deps[:3]],
                ).as_dict(),
            }
        )
    codes = [f for f in todo if f.kind in ("code", "ai")]
    if codes:
        mods: dict[str, int] = defaultdict(int)
        for f in codes:
            mod = code_module(f.finding.file_path or f.finding.location)
            if mod:
                mods[mod] += 1
        top = max(mods, key=lambda k: mods[k]) if mods else "—"
        more.append(
            {
                "label": nv.word(lang, "kind.code"),
                **nv.Sentence(
                    nv.render(lang, "ai.app.code", n=nv.num(len(codes)), mod=nv.code(top)),
                    [finding_citation(f, apps, lang) for f in codes[:2]],
                ).as_dict(),
            }
        )
    more.append(
        {
            "label": "next",
            **nv.Sentence(
                nv.render(
                    lang, "ai.app.first", f=nv.finding_ref(todo[0].id), name=finding_name(todo[0], lang)
                ),
                [finding_citation(todo[0], apps, lang)],
            ).as_dict(),
        }
    )
    return {"lead": lead.as_dict(), "more": more}


# --------------------------------------------------------------------------- Findings summary


def findings_summary(
    ds: Dataset, facts: list[Fact], anoms: list[Anomaly], lang: str, today: date
) -> dict[str, Any]:
    apps = {a.id: a for a in ds.apps}
    todo = [f for f in facts if f.is_todo]
    groups = [
        g
        for g in hotspots(facts, "rule", lang, today) + hotspots(facts, "cve", lang, today)
        if len(g.app_ids) >= 2
    ]
    groups.sort(key=lambda g: (-len(g.todo), -g.score))
    in_cl = sum(len(g.todo) for g in groups)
    od_cl = sum(1 for g in groups for f in g.todo if overdue(f, today))
    pct = f"{round(in_cl / len(todo) * 100)}%" if todo else "—"
    sep = nv.word(lang, "sep")
    cards = []
    for g in groups:
        entry = kb.lookup(
            cve=g.key if g.key.upper().startswith("CVE-") else None, rule_id=g.key, package=None
        )
        names = [apps[i].name for i in g.app_ids if i in apps]
        cards.append(
            {
                "key": g.key,
                "name": g.name,
                "severity": sorted(g.todo, key=urgency_key)[0].severity,
                "applications": len(g.app_ids),
                "application_names": names,
                "to_do": len(g.todo),
                "overdue": sum(1 for f in g.todo if overdue(f, today)),
                "fix": entry.fix[lang] if entry else None,
                "citations": [
                    finding_citation(f, apps, lang).as_dict() for f in sorted(g.todo, key=urgency_key)[:3]
                ],
            }
        )
    conc_lead = (
        nv.render(
            lang, "fs.concLead", k=nv.num(len(groups)), n=nv.num(in_cl), p=pct, o=nv.num(od_cl, "overdue")
        )
        if groups
        else nv.render(lang, "fs.concNone")
    )
    pending = [a for a in ds.apps if not a.onboarded]
    stale = [a for a in anoms if a.kind == "stale"]
    unc = [a for a in anoms if a.kind != "stale"]
    total = len(pending) + len(stale) + len(unc)
    parts: list[list[nv.Segment]] = []
    if pending:
        parts.append(nv.render(lang, "fs.part.pending", n=nv.num(len(pending))))
    if stale:
        parts.append(nv.render(lang, "fs.part.stale", n=nv.num(len(stale))))
    if unc:
        parts.append(nv.render(lang, "fs.part.uncounted", n=nv.num(len(unc), "bad")))
    blind_lead = (
        nv.render(lang, "fs.blindLead2", parts=nv.join(parts, nv.word(lang, "clause")))
        if total
        else nv.render(lang, "fs.blindNone")
    )
    return {
        "concentrated": {
            "to_do": in_cl,
            "overdue": od_cl,
            "kinds": len(groups),
            "lead": conc_lead,
            "cards": cards,
        },
        "blind_spots": {
            "total": total,
            "lead": blind_lead,
            "not_onboarded": [
                {"id": a.id, "name": a.name, "owners": [o.name for o in a.owners]} for a in pending
            ],
            "stale": [anomaly_item(a, lang) for a in stale],
            "not_counted": [anomaly_item(a, lang) for a in unc],
        },
        "separator": sep,
    }


# --------------------------------------------------------------------------- Applications opportunities


def opportunities(ds: Dataset, lang: str) -> list[dict[str, Any]]:
    apps = {a.id: a for a in ds.apps}
    groups: dict[str, list[Fact]] = defaultdict(list)
    for f in ds.facts:
        if f.is_todo:
            groups[f.finding.cve or f.finding.rule_id or f.finding.title].append(f)
    ranked = [(k, items) for k, items in groups.items() if len(items) >= 2]
    ranked.sort(key=lambda x: -sum(SEVERITY_WEIGHT.get(f.severity, 0) for f in x[1]))
    out = []
    for key, items in ranked[:5]:
        items.sort(key=urgency_key)
        entry = kb.lookup(cve=items[0].finding.cve, rule_id=items[0].finding.rule_id, package=None)
        where_names: list[str] = []
        for f in items:
            name = apps[f.app_id].name if f.app_id in apps else f.app_id
            if name not in where_names:
                where_names.append(name)
        sentence = nv.Sentence(
            nv.render(
                lang,
                "opp.lead",
                where=nv.word(lang, "sep").join(where_names),
                n=nv.num(len(items)),
                fix=entry.fix[lang] if entry else "",
            ),
            [finding_citation(f, apps, lang) for f in items[:4]],
        )
        out.append(
            {
                "key": key,
                "name": finding_name(items[0], lang),
                "cve": kb.safe_cve(items[0].finding.cve),
                "severity": items[0].severity,
                "applications": len(where_names),
                "to_do": len(items),
                **sentence.as_dict(),
            }
        )
    return out
