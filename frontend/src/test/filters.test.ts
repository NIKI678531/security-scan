import { describe, expect, it } from "vitest";

import {
  filterDefaults,
  filterQuery,
  findingsDrillHref,
  listDefaults,
  pageHref,
  readListFilter,
  readPageFilter,
  rememberSearch,
  writeListFilter,
  writePageFilter,
} from "../lib/filters";

describe("page filters (ADR 0024 D14)", () => {
  it("defaults: this month; Findings shows To do, other pages To do and Done", () => {
    expect(filterDefaults("findings").state).toBe("to_do");
    expect(filterDefaults("overview").state).toBe("all");
    expect(filterDefaults("applications").period).toBe("month");
  });

  it("writes only non-default values and reads them back", () => {
    const f = { ...filterDefaults("overview"), period: "custom" as const, from: "2026-11-01", to: "2026-11-14", app: "datafabric2", sev: "critical" };
    const search = writePageFilter("overview", f);
    expect(search.toString()).toBe("period=custom&from=2026-11-01&to=2026-11-14&application_id=datafabric2&severity=critical");
    expect(readPageFilter("overview", search)).toEqual(f);
    expect(writePageFilter("overview", filterDefaults("overview")).toString()).toBe("");
  });

  it("Applications takes several Applications, the other pages one", () => {
    const search = new URLSearchParams("application_id=a&application_id=b");
    expect(readPageFilter("applications", search).apps).toEqual(["a", "b"]);
    expect(readPageFilter("findings", search).app).toBe("a");
    expect(filterQuery("applications", readPageFilter("applications", search)).application_id).toEqual(["a", "b"]);
  });

  it("ignores unknown period and state values", () => {
    const f = readPageFilter("findings", new URLSearchParams("period=year&state=maybe"));
    expect(f.period).toBe("month");
    expect(f.state).toBe("to_do");
  });

  it("keeps the page's other parameters when the band changes", () => {
    const search = writePageFilter("findings", filterDefaults("findings"), new URLSearchParams("view=runs&state=done"));
    expect(search.toString()).toBe("view=runs");
  });
});

describe("Findings list filters", () => {
  it("round-trips through the URL", () => {
    const l = { ...listDefaults(), sla: "overdue", q: "pillow", dir: "desc" as const };
    expect(readListFilter(writeListFilter(l, new URLSearchParams()))).toEqual(l);
  });
});

describe("drill-down into Findings", () => {
  it("seeds time, Application, Owner and severity from the source page once", () => {
    const source = { ...filterDefaults("overview"), period: "14d" as const, app: "oms", owner: "oid-1" };
    expect(findingsDrillHref(source, { sev: "critical" }, { sla: "overdue" })).toBe(
      "/findings?period=14d&application_id=oms&owner=oid-1&severity=critical&sla=overdue",
    );
  });

  it("narrows to the one applied Application on Applications, otherwise all", () => {
    expect(findingsDrillHref({ ...filterDefaults("applications"), apps: ["gold-bar"] })).toBe("/findings?application_id=gold-bar");
    expect(findingsDrillHref({ ...filterDefaults("applications"), apps: ["a", "b"] })).toBe("/findings");
  });
});

describe("remembered page URLs", () => {
  it("returns each page to its own last filters", () => {
    rememberSearch("reports", "period=week");
    expect(pageHref("reports")).toBe("/reports?period=week");
    expect(pageHref("overview")).toBe("/");
  });
});
