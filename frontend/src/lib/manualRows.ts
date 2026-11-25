// Manual entry rows (Spec 0016): the upload dialogs show one rule field and one location field per Finding; these
// turn them into the API's item fields and back. The Fingerprint takes CVE → CWE → vendor issue ID (ADR 0032 D8).
import type { AnySeverity, DraftItem, ItemInput } from "../api/types";

/** One editable row as the dialogs show it: a single rule field and a single location field. */
export interface Row {
  title: string;
  severity: AnySeverity;
  rule: string;
  loc: string;
  description: string;
  recommendation: string;
  page: string;
  included: boolean;
}

export const BLANK: Row = { title: "", severity: "high", rule: "", loc: "", description: "", recommendation: "", page: "", included: true };
const URL_LOC = /^(?:([A-Za-z]+)\s+)?(https?:\/\/\S+)$/;

/** Rule text → CVE / CWE / vendor issue ID (the Fingerprint takes the first that exists, ADR 0032 D8). */
export function ruleFields(rule: string): Pick<ItemInput, "cve" | "cwe" | "vendor_issue_id"> {
  const text = rule.trim();
  if (/^cve[-_ ]\d{4}[-_ ]\d{4,}$/i.test(text)) return { cve: text.toUpperCase(), cwe: null, vendor_issue_id: null };
  if (/^cwe[-_ ]?\d+$/i.test(text)) return { cve: null, cwe: text.toUpperCase().replace(/^CWE[-_ ]?/, "CWE-"), vendor_issue_id: null };
  return { cve: null, cwe: null, vendor_issue_id: text || null };
}

/** Location text → endpoint (+ method) or repository-relative path (+ line, evidence only). */
export function locationFields(loc: string): Pick<ItemInput, "endpoint" | "http_method" | "file_path" | "line"> {
  const text = loc.trim();
  const url = URL_LOC.exec(text);
  if (url) return { endpoint: url[2], http_method: (url[1] ?? "GET").toUpperCase(), file_path: null, line: null };
  const path = /^(.*?):(\d+)$/.exec(text);
  if (path) return { endpoint: null, http_method: null, file_path: path[1] ?? text, line: Number(path[2]) };
  return { endpoint: null, http_method: null, file_path: text || null, line: null };
}

function pageOf(text: string): number | null {
  const page = Number(text);
  return Number.isInteger(page) && page > 0 ? page : null;
}

export function rowToItem(row: Row): ItemInput {
  return {
    title: row.title.trim(),
    severity: row.severity,
    ...ruleFields(row.rule),
    ...locationFields(row.loc),
    description: row.description.trim() || null,
    recommendation: row.recommendation.trim() || null,
    evidence_page: pageOf(row.page),
    included: row.included,
  };
}

const RULE_KEYS = ["cve", "cwe", "vendor_issue_id"] as const;

/** A draft edit as a PATCH: only the fields the person changed. The rule text replaces only the identifier it showed
 * (a parser's rule ID stays, a CWE next to a CVE stays), so fixing a title or severity never changes which Finding
 * the row matches. */
export function rowChanges(item: DraftItem, before: Row, after: Row): Partial<ItemInput> {
  const out: Partial<ItemInput> = {};
  if (after.title !== before.title) out.title = after.title.trim();
  if (after.severity !== before.severity) out.severity = after.severity;
  if (after.rule !== before.rule) {
    const shown = RULE_KEYS.find((k) => item[k]) ?? null;
    const next = ruleFields(after.rule);
    const key = RULE_KEYS.find((k) => next[k]) ?? null;
    if (shown && shown !== key) out[shown] = null;
    if (key) out[key] = next[key];
  }
  if (after.loc !== before.loc) Object.assign(out, locationFields(after.loc));
  if (after.description !== before.description) out.description = after.description.trim() || null;
  if (after.recommendation !== before.recommendation) out.recommendation = after.recommendation.trim() || null;
  if (after.page !== before.page) out.evidence_page = pageOf(after.page);
  if (after.included !== before.included) out.included = after.included;
  return out;
}

export function itemToRow(item: DraftItem): Row {
  const loc = item.endpoint ? `${item.http_method ?? "GET"} ${item.endpoint}` : item.file_path ? `${item.file_path}${item.line ? `:${item.line}` : ""}` : "";
  return {
    title: item.title,
    severity: item.severity,
    rule: item.cve ?? item.cwe ?? item.vendor_issue_id ?? item.rule_id ?? "",
    loc,
    description: item.description ?? "",
    recommendation: item.recommendation ?? "",
    page: item.evidence_page ? String(item.evidence_page) : "",
    included: item.included,
  };
}
