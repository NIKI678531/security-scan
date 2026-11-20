// Risk-trend series shaping: one row per onboarded Application, summed over the selected severities.
import type { RiskSeries, Severity } from "../../api/types";

export interface SeriesRow {
  id: string;
  name: string;
  slot: number | null;
  values: Array<number | null>;
  latest: number;
}

export function seriesRows(data: RiskSeries | undefined, sevs: Severity[]): SeriesRow[] {
  if (!data) return [];
  const rows = data.series.map((s) => {
    const values = s.values.map((v) => (v ? sevs.reduce((sum, sev) => sum + (v[sev] ?? 0), 0) : null));
    let latest = 0;
    for (let i = values.length - 1; i >= 0; i -= 1) {
      const v = values[i];
      if (v !== null && v !== undefined) {
        latest = v;
        break;
      }
    }
    return { id: s.application_id, name: s.name, slot: s.series_slot, values, latest };
  });
  rows.sort((a, b) => b.latest - a.latest || a.name.localeCompare(b.name));
  return rows;
}

export function slotClass(slot: number | null): { color: string; dash: boolean } {
  if (slot === null) return { color: "", dash: false };
  return { color: `c-${(slot % 6) + 1}`, dash: slot >= 6 };
}
