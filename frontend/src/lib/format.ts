// Formatting helpers. The API speaks UTC; the UI always shows Asia/Hong_Kong (HKT) in the UI language
// (Spec 0011 §语言: zh "2026-11-18 16:00 HKT", en "18 Nov 2026 · 16:00 HKT").
import type { Lang } from "../i18n";

export const HK_TZ = "Asia/Hong_Kong";
const MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const PLAIN_DATE = /^\d{4}-\d{2}-\d{2}$/;

const partsFormatter = new Intl.DateTimeFormat("en-GB", {
  timeZone: HK_TZ,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

interface HktParts {
  year: string;
  month: string;
  day: string;
  hour: string;
  minute: string;
}

export function hktParts(value: string | Date): HktParts | null {
  if (typeof value === "string" && PLAIN_DATE.test(value)) {
    const [year = "", month = "", day = ""] = value.split("-");
    return { year, month, day, hour: "", minute: "" };
  }
  const date = typeof value === "string" ? new Date(value) : value;
  if (Number.isNaN(date.getTime())) return null;
  const out: Record<string, string> = {};
  for (const part of partsFormatter.formatToParts(date)) out[part.type] = part.value;
  return {
    year: out.year ?? "",
    month: out.month ?? "",
    day: out.day ?? "",
    hour: out.hour === "24" ? "00" : (out.hour ?? ""),
    minute: out.minute ?? "",
  };
}

/** HKT calendar date. */
export function fmtDate(value: string | null | undefined, lang: Lang): string {
  if (!value) return "—";
  const p = hktParts(value);
  if (!p) return "—";
  return lang === "zh-CN" ? `${p.year}-${p.month}-${p.day}` : `${Number(p.day)} ${MONTHS_EN[Number(p.month) - 1]} ${p.year}`;
}

/** HKT date and time. */
export function fmtDateTime(value: string | null | undefined, lang: Lang): string {
  if (!value) return "—";
  const p = hktParts(value);
  if (!p) return "—";
  const date = fmtDate(value, lang);
  if (!p.hour) return date;
  return `${date}${lang === "zh-CN" ? " " : " · "}${p.hour}:${p.minute}`;
}

export function fmtTime(value: string | null | undefined): string {
  if (!value) return "—";
  const p = hktParts(value);
  return p && p.hour ? `${p.hour}:${p.minute}` : "—";
}

/** Axis labels: zh "11/18", en "18 Nov". */
export function fmtShort(value: string, lang: Lang): string {
  const p = hktParts(value);
  if (!p) return value;
  return lang === "zh-CN" ? `${Number(p.month)}/${Number(p.day)}` : `${Number(p.day)} ${MONTHS_EN[Number(p.month) - 1]}`;
}

export function fmtMonth(value: string, lang: Lang): string {
  const p = hktParts(value);
  if (!p) return value;
  return lang === "zh-CN" ? `${Number(p.month)}月` : (MONTHS_EN[Number(p.month) - 1] ?? value);
}

/** Rates arrive as fractions; null is shown as — (never 0). */
export function fmtPct(rate: number | null | undefined): string {
  if (rate === null || rate === undefined || Number.isNaN(rate)) return "—";
  return `${(Math.round(rate * 1000) / 10).toFixed(1)}%`;
}

export function fmtNum(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : value.toLocaleString("en-US");
}

/** Today in HKT as YYYY-MM-DD. */
export function hkToday(offsetDays = 0): string {
  const p = hktParts(new Date(Date.now() + offsetDays * 86_400_000));
  return p ? `${p.year}-${p.month}-${p.day}` : "";
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .map((part) => part.charAt(0))
    .join("")
    .slice(0, 2)
    .toUpperCase();
}

/** Stable avatar colour per person (1–6), the same in every list. */
export function personSlot(name: string): number {
  let h = 0;
  for (let i = 0; i < name.length; i += 1) h = (h * 31 + name.charCodeAt(i)) >>> 0;
  return (h % 6) + 1;
}

/** Only http(s) URLs may become links - scanner data is untrusted. */
export function safeHttpUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:" ? url.toString() : null;
  } catch {
    return null;
  }
}

const CVE = /^CVE-\d{4}-\d{4,}$/;
export function nvdUrl(cve: string | null | undefined): string | null {
  return cve && CVE.test(cve) ? `https://nvd.nist.gov/vuln/detail/${encodeURIComponent(cve)}` : null;
}
