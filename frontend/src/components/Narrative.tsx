// Evidence-cited sentences (Spec 0011 签名元素): a conclusion with inline links and citation chips. The
// server returns typed segments, so nothing here renders HTML from data.
import { createContext, useContext, type ReactNode } from "react";
import { Link } from "react-router-dom";

import type { Citation, Segment, Sentence } from "../api/types";

export interface NarrativeActions {
  openApp: (id: string) => void;
  drill: (segment: Extract<Segment, { t: "query" }>) => void;
  /** Where Finding Detail links come from (its breadcrumb goes back there). */
  from?: string;
}

const NarrativeContext = createContext<NarrativeActions>({ openApp: () => undefined, drill: () => undefined });

export function NarrativeProvider({ value, children }: { value: NarrativeActions; children: ReactNode }) {
  return <NarrativeContext.Provider value={value}>{children}</NarrativeContext.Provider>;
}

function SegmentView({ seg }: { seg: Segment }) {
  const actions = useContext(NarrativeContext);
  switch (seg.t) {
    case "text":
      return <>{seg.v}</>;
    case "num":
      return <span className={`num${seg.tone ? ` em-${seg.tone}` : ""}`}>{seg.v}</span>;
    case "strong":
      return <strong>{seg.v}</strong>;
    case "code":
      return <code className="mono">{seg.v}</code>;
    case "app":
      return (
        <button className="link" type="button" onClick={() => actions.openApp(seg.id)}>
          {seg.label}
        </button>
      );
    case "finding":
      return (
        <Link className="mono" to={`/findings/${seg.id}`} state={actions.from ? { from: actions.from } : undefined}>
          {seg.label}
        </Link>
      );
    case "run":
      return (
        <Link className="mono" to={`/findings/runs/${seg.id}`}>
          {seg.label}
        </Link>
      );
    case "query":
      return (
        <button className="link" type="button" onClick={() => actions.drill(seg)}>
          {seg.label}
        </button>
      );
  }
}

export function Segments({ segments }: { segments: Segment[] }) {
  return (
    <>
      {segments.map((seg, i) => (
        <SegmentView key={i} seg={seg} />
      ))}
    </>
  );
}

export function Cites({ citations }: { citations: Citation[] }) {
  const actions = useContext(NarrativeContext);
  if (!citations.length) return null;
  return (
    <span className="cites">
      {citations.map((c) => {
        const key = `${c.type}:${c.id}`;
        if (c.type === "finding")
          return (
            <Link key={key} className="cite" to={`/findings/${c.id}`} state={actions.from ? { from: actions.from } : undefined} data-tip={c.tip ?? c.label}>
              {c.label}
            </Link>
          );
        if (c.type === "run")
          return (
            <Link key={key} className="cite" to={`/findings/runs/${c.id}`} data-tip={c.tip ?? c.label}>
              {c.label}
            </Link>
          );
        return (
          <button key={key} className="cite cite--app" type="button" onClick={() => actions.openApp(String(c.id))}>
            {c.label}
          </button>
        );
      })}
    </span>
  );
}

export function SentenceView({ sentence }: { sentence: Sentence }) {
  return (
    <>
      <Segments segments={sentence.segments} /> <Cites citations={sentence.citations} />
    </>
  );
}
