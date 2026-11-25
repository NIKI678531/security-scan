// Label helpers shared by pages: role dictionary keys, severity / DQ labels, rule short names, SLA policy text.
import type { AnySeverity, Role, RunSummary, SlaPolicy } from "../api/types";
import { SEVERITIES } from "../api/types";
import { useI18n, type MessageKey } from "../i18n";
import { fmtDate } from "./format";

const DQ_KEYS: Record<string, MessageKey> = {
  passed: "dq.passed",
  passed_with_warnings: "dq.passed_with_warnings",
  failed: "dq.failed",
  unsupported_schema: "dq.unsupported_schema",
  partial_import: "dq.partial_import",
  missing_artifact: "dq.missing_artifact",
  not_applicable: "dq.not_applicable",
};

/** Dictionary keys of the three roles (prototype: role.dashboard_admin / admin / owner). */
export function roleKey(role: Role): "dashboard_admin" | "admin" | "owner" {
  return role === "application_owner" ? "owner" : role;
}

export function useSevLabel(): (sev: AnySeverity) => string {
  const { t } = useI18n();
  return (sev) => (sev === "info" ? "Info" : t(`sev.${sev}` as MessageKey));
}

/** Semgrep registry IDs repeat the rule name; the last segment is what people recognise. */
export function shortRule(rule: string | null): string {
  if (!rule) return "—";
  const parts = rule.split(".");
  return parts.length > 3 ? parts.slice(-1)[0] ?? rule : rule;
}

export function dqLabel(t: (k: MessageKey) => string, status: string): string {
  const key = DQ_KEYS[status];
  return key ? t(key) : status;
}

export function useSlaText(): (p: SlaPolicy) => string {
  const { t, lang } = useI18n();
  const sevLabel = useSevLabel();
  return (p) =>
    p.adjusted
      ? `${SEVERITIES.map((s) => `${sevLabel(s)} ${p.days[s]}`).join(" / ")} ${t("sla.unit")}${p.clock_start ? ` · ${t("sla.from", { d: fmtDate(p.clock_start, lang) })}` : ""}`
      : t("sla.default");
}

/** 「手动上传 · 渗透测试 · Acme」 for manual runs, 「CI · workflow」 for GitHub ones. */
export function useRunName(): (run: RunSummary) => string {
  const { t } = useI18n();
  return (run) =>
    run.manual
      ? [t("src.manual"), t(`up.t.${run.manual.test_type}`), run.manual.tool_vendor].filter(Boolean).join(" · ")
      : `${(run.pipeline ?? "").toUpperCase()} · ${run.workflow ?? ""}`;
}
