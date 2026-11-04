import { describe, expect, it } from "vitest";

import { toQueryString, describeDetail } from "../api/client";
import { fmtDate, fmtDateTime, fmtPct, parseFindingRef, safeHttpUrl } from "../lib/format";
import { nextSort } from "../lib/url";

describe("HKT formatting", () => {
  it("renders UTC instants in Asia/Hong_Kong", () => {
    // 2026-11-03 16:30 UTC is 2026-11-04 00:30 in Hong Kong (UTC+8).
    expect(fmtDateTime("2026-11-03T16:30:00Z")).toBe("2026-11-04 00:30");
    expect(fmtDate("2026-11-03T16:30:00Z")).toBe("2026-11-04");
  });

  it("keeps plain calendar dates unshifted", () => {
    expect(fmtDate("2026-11-03")).toBe("2026-11-03");
  });

  it("renders missing values as an em dash, never as zero", () => {
    expect(fmtDateTime(null)).toBe("—");
    expect(fmtPct(null)).toBe("—");
    expect(fmtPct(0.923)).toBe("92.3%");
  });
});

describe("untrusted links", () => {
  it("only allows http(s)", () => {
    expect(safeHttpUrl("https://github.com/csop-ai/datafabric2/pull/1")).toBe("https://github.com/csop-ai/datafabric2/pull/1");
    expect(safeHttpUrl("javascript:alert(1)")).toBeNull();
    expect(safeHttpUrl("data:text/html,hi")).toBeNull();
    expect(safeHttpUrl("not a url")).toBeNull();
  });
});

describe("helpers", () => {
  it("parses finding references", () => {
    expect(parseFindingRef("F-000123")).toBe(123);
    expect(parseFindingRef(" 42 ")).toBe(42);
    expect(parseFindingRef("F-abc")).toBeNull();
    expect(parseFindingRef("0")).toBeNull();
  });

  it("builds query strings, joining lists and skipping blanks", () => {
    expect(toQueryString({ status: ["new", "triage"], q: "", page: 2, open_only: false, x: undefined })).toBe(
      "?status=new%2Ctriage&page=2&open_only=false",
    );
  });

  it("cycles sort direction desc -> asc -> none", () => {
    expect(nextSort("", "priority")).toBe("-priority");
    expect(nextSort("-priority", "priority")).toBe("priority");
    expect(nextSort("priority", "priority")).toBe("");
  });

  it("flattens FastAPI validation errors", () => {
    expect(describeDetail({ detail: [{ loc: ["body", "reason"], msg: "too short" }] }, "x")).toBe("reason: too short");
    expect(describeDetail({ detail: "Forbidden" }, "x")).toBe("Forbidden");
    expect(describeDetail(null, "fallback")).toBe("fallback");
  });
});
