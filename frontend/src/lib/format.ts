// Formatting helpers. The API speaks UTC; the UI always shows Asia/Hong_Kong (HKT).

export const HK_TZ = "Asia/Hong_Kong";

const partsFormatter = new Intl.DateTimeFormat("en-GB", {
  timeZone: HK_TZ,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

const monthDayFormatter = new Intl.DateTimeFormat("en-GB", { timeZone: HK_TZ, day: "numeric", month: "short" });

function parts(value: string | Date): Record<string, string> {
  const date = typeof value === "string" ? new Date(value) : value;
  const out: Record<string, string> = {};
  for (const part of partsFormatter.formatToParts(date)) out[part.type] = part.value;
  // Some engines render midnight as "24".
  if (out.hour === "24") out.hour = "00";
  return out;
}

function valid(value: string | null | undefined): value is string {
  return Boolean(value) && !Number.isNaN(new Date(value as string).getTime());
}

/** 2026-11-03 14:05 (HKT) */
export function fmtDateTime(value: string | null | undefined): string {
  if (!valid(value)) return "—";
  const p = parts(value);
  return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}`;
}

/** 2026-11-03 (HKT calendar date) */
export function fmtDate(value: string | null | undefined): string {
  if (!valid(value)) return "—";
  // Plain dates ("2026-11-03") are calendar dates already - do not shift them through a timezone.
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
  const p = parts(value);
  return `${p.year}-${p.month}-${p.day}`;
}

/** "3 Nov" - used for chart axes. Plain dates are treated as calendar dates. */
export function fmtMonthDay(value: string): string {
  const date = /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(`${value}T12:00:00+08:00`) : new Date(value);
  return monthDayFormatter.format(date);
}

export function fmtRelative(value: string | null | undefined, now: Date = new Date()): string {
  if (!valid(value)) return "—";
  const diffMs = now.getTime() - new Date(value).getTime();
  const future = diffMs < 0;
  const minutes = Math.round(Math.abs(diffMs) / 60_000);
  let text: string;
  if (minutes < 1) return "just now";
  if (minutes < 60) text = `${minutes}m`;
  else if (minutes < 60 * 48) text = `${Math.round(minutes / 60)}h`;
  else text = `${Math.round(minutes / 1440)}d`;
  return future ? `in ${text}` : `${text} ago`;
}

const integer = new Intl.NumberFormat("en-US");
const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });

export function fmtInt(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : integer.format(value);
}

export function fmtCompact(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return Math.abs(value) < 10_000 ? integer.format(value) : compact.format(value);
}

/** Rates arrive as fractions (0.0 - 1.0). */
export function fmtPct(rate: number | null | undefined, digits = 1): string {
  if (rate === null || rate === undefined || Number.isNaN(rate)) return "—";
  return `${(rate * 100).toFixed(digits)}%`;
}

export function fmtDays(days: number | null | undefined): string {
  if (days === null || days === undefined) return "—";
  return `${days.toFixed(days < 10 ? 1 : 0)} d`;
}

export function fmtBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined) return "—";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(unit === 0 ? 0 : 1)} ${units[unit]}`;
}

export function shortSha(sha: string | null | undefined): string {
  return sha ? sha.slice(0, 7) : "—";
}

/** Only http(s) URLs may become links - scanner/evidence data is untrusted. */
export function safeHttpUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:" ? url.toString() : null;
  } catch {
    return null;
  }
}

/** "F-000123" or "123" -> 123 */
export function parseFindingRef(value: string): number | null {
  const match = /^\s*(?:F-)?0*(\d+)\s*$/i.exec(value);
  if (!match?.[1]) return null;
  const id = Number(match[1]);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

/** Today's date in HKT as YYYY-MM-DD (for date inputs). */
export function hkToday(offsetDays = 0): string {
  const date = new Date(Date.now() + offsetDays * 86_400_000);
  const p = parts(date);
  return `${p.year}-${p.month}-${p.day}`;
}

/** "14:05" when the timestamp is today (HKT), otherwise "2026-11-03 14:05". */
export function fmtTime(value: string | null | undefined, now: Date = new Date()): string {
  if (!valid(value)) return "—";
  const p = parts(value);
  const today = parts(now);
  const sameDay = p.year === today.year && p.month === today.month && p.day === today.day;
  return sameDay ? `${p.hour}:${p.minute}` : `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}`;
}
