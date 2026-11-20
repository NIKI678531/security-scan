import { describe, expect, it } from "vitest";

import { fmtDate, fmtDateTime, fmtPct, fmtShort, nvdUrl, safeHttpUrl } from "../lib/format";

describe("time display (store UTC, show HKT)", () => {
  it("converts UTC to Hong Kong time across the date line", () => {
    expect(fmtDateTime("2026-11-18T16:30:00Z", "zh-CN")).toBe("2026-11-19 00:30");
    expect(fmtDateTime("2026-11-18T16:30:00Z", "en")).toBe("19 Nov 2026 · 00:30");
    expect(fmtDate("2026-11-18T16:30:00Z", "zh-CN")).toBe("2026-11-19");
  });

  it("keeps plain calendar dates as they are", () => {
    expect(fmtDate("2026-11-20", "zh-CN")).toBe("2026-11-20");
    expect(fmtDate("2026-11-20", "en")).toBe("20 Nov 2026");
    expect(fmtShort("2026-11-20", "zh-CN")).toBe("11/20");
  });

  it("shows — for missing or invalid values", () => {
    expect(fmtDate(null, "zh-CN")).toBe("—");
    expect(fmtDateTime("not a date", "en")).toBe("—");
  });
});

describe("numbers never fake a zero", () => {
  it("formats rates and keeps unknown as —", () => {
    expect(fmtPct(0.168)).toBe("16.8%");
    expect(fmtPct(0)).toBe("0.0%");
    expect(fmtPct(null)).toBe("—");
    expect(fmtPct(Number.NaN)).toBe("—");
  });
});

describe("untrusted scanner links", () => {
  it("only lets http(s) through", () => {
    expect(safeHttpUrl("https://github.com/x")).toBe("https://github.com/x");
    expect(safeHttpUrl("javascript:alert(1)")).toBeNull();
    expect(safeHttpUrl("data:text/html,hi")).toBeNull();
  });

  it("links only well-formed CVE ids to NVD", () => {
    expect(nvdUrl("CVE-2024-28219")).toBe("https://nvd.nist.gov/vuln/detail/CVE-2024-28219");
    expect(nvdUrl("CVE-2024-1\"><x")).toBeNull();
    expect(nvdUrl(null)).toBeNull();
  });
});
