// Board state helpers (Spec 0011 §Applications): severity chip defaults and which sections open first.
import { useEffect, useState } from "react";

import type { BoardSection as Section, Severity } from "../../api/types";

export function allSevs(on: boolean): Record<Severity, boolean> {
  return { critical: on, high: on, medium: on, low: on };
}

/** Default open sections: all when ≤ 3 are applied, otherwise the first (Spec 0011 round 6). */
export function useDefaultOpen(sections: Section[], fixed: boolean): [Record<string, boolean>, (next: Record<string, boolean>) => void] {
  const key = sections.map((s) => s.application.id).join(",");
  const [state, setState] = useState<{ key: string; open: Record<string, boolean> }>({ key: "", open: {} });
  useEffect(() => {
    if (state.key === key) return;
    const onb = sections.filter((s) => s.onboarded);
    setState({ key, open: Object.fromEntries(onb.map((s, i) => [s.application.id, fixed || sections.length <= 3 || i === 0])) });
  }, [key, sections, fixed, state.key]);
  return [state.open, (open) => setState({ key, open })];
}
