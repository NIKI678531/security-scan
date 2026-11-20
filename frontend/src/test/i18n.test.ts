import { describe, expect, it } from "vitest";

import { translate } from "../i18n";
import { en } from "../i18n/en";
import { zhCN } from "../i18n/zh-CN";

describe("i18n dictionaries (ADR 0024 D1)", () => {
  it("has the same keys in Chinese and English", () => {
    expect(Object.keys(en).sort()).toEqual(Object.keys(zhCN).sort());
  });

  it("has no empty strings apart from deliberate blanks", () => {
    const blank = new Set(["date.weekPrefix"]);
    for (const dict of [zhCN, en]) {
      for (const [key, value] of Object.entries(dict)) if (!blank.has(key)) expect(value.trim(), key).not.toBe("");
    }
  });

  it("uses the same {placeholders} in both languages", () => {
    const names = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
    for (const key of Object.keys(zhCN) as Array<keyof typeof zhCN>) expect(names(en[key]), key).toEqual(names(zhCN[key]));
  });

  it("interpolates parameters and leaves unknown ones visible", () => {
    expect(translate("zh-CN", "rd.counts.blocked", { raw: 2 })).toBe("原始 2 条 · 导入 ⊘ 不计数");
    expect(translate("en", "rd.counts.blocked", {})).toBe("{raw} raw · ⊘ not counted");
  });

  it("states SLA in working days (PRD §SLA)", () => {
    expect(zhCN["sla.unit"]).toContain("工作日");
    expect(en["sla.unit"].toLowerCase()).toContain("working day");
  });
});
