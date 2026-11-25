import { describe, expect, it } from "vitest";

import {
  clearedList,
  filterDefaults,
  filterQuery,
  findingsDrillHref,
  listDefaults,
  listQuery,
  pageHref,
  readListFilter,
  readPageFilter,
  rememberSearch,
  writeListFilter,
  writePageFilter,
} from "../lib/filters";

describe("page filters (ADR 0024 D14, Spec 0014)", () => {
  it("defaults: this month with To do and Done on every page", () => {
    for (const page of ["overview", "findings", "reports"] as const) {
      expect(filterDefaults(page).period).toBe("month");
      expect(filterDefaults(page).state).toBe("all");
    }
  });

  it("writes only non-default values and reads them back", () => {
    const f = { ...filterDefaults("reports"), period: "custom" as const, from: "2026-11-01", to: "2026-11-14", app: "datafabric2", sev: "critical" };
    const search = writePageFilter("reports", f);
    expect(search.toString()).toBe("period=custom&from=2026-11-01&to=2026-11-14&application_id=datafabric2&severity=critical");
    expect(readPageFilter("reports", search)).toEqual(f);
    expect(writePageFilter("overview", filterDefaults("overview")).toString()).toBe("");
  });

  it("Overview and Findings take several Applications, Reports one", () => {
    const search = new URLSearchParams("application_id=a&application_id=b");
    expect(readPageFilter("findings", search).apps).toEqual(["a", "b"]);
    expect(readPageFilter("overview", search).apps).toEqual(["a", "b"]);
    expect(readPageFilter("reports", search).app).toBe("a");
    expect(filterQuery("findings", readPageFilter("findings", search)).application_id).toEqual(["a", "b"]);
  });

  it("ignores unknown period and state values", () => {
    const f = readPageFilter("findings", new URLSearchParams("period=year&state=maybe"));
    expect(f.period).toBe("month");
    expect(f.state).toBe("all");
  });

  it("keeps the page's other parameters when the band changes", () => {
    const search = writePageFilter("findings", filterDefaults("findings"), new URLSearchParams("view=runs&state=done"));
    expect(search.toString()).toBe("view=runs");
  });
});

describe("Findings list filters", () => {
  it("round-trips through the URL, card order included", () => {
    const l = { ...listDefaults(), sla: "overdue", q: "pillow", cardSort: "priority" as const };
    const search = writeListFilter(l, new URLSearchParams());
    expect(search.get("card_sort")).toBe("priority");
    expect(readListFilter(search)).toEqual(l);
    expect(listQuery(l).card_sort).toBe("priority");
  });

  it("falls back to the urgency order for an unknown card order", () => {
    expect(readListFilter(new URLSearchParams("card_sort=random")).cardSort).toBe("urgency");
  });

  it("clearing keeps the group and card orders", () => {
    const l = { ...listDefaults(), q: "x", groupSort: "name", cardSort: "due" as const };
    expect(clearedList(l)).toEqual({ ...listDefaults(), groupSort: "name", cardSort: "due" });
  });
});

describe("drill-down into Findings", () => {
  it("seeds time, Applications, Owner and severity from the source page once", () => {
    const source = { ...filterDefaults("overview"), period: "14d" as const, apps: ["oms"], owner: "oid-1" };
    expect(findingsDrillHref(source, { sev: "critical" }, { sla: "overdue" })).toBe(
      "/findings?period=14d&application_id=oms&owner=oid-1&severity=critical&sla=overdue",
    );
  });

  it("a count in the Overview list opens that Application's group with exactly those Findings", () => {
    const href = findingsDrillHref(filterDefaults("overview"), { apps: ["gold-bar"], sev: "high", state: "to_do" }, {}, "gold-bar");
    expect(href).toBe("/findings?application_id=gold-bar&severity=high&state=to_do&open=gold-bar");
  });

  it("carries a single Reports Application over", () => {
    expect(findingsDrillHref({ ...filterDefaults("reports"), app: "gold-bar" })).toBe("/findings?application_id=gold-bar");
  });
});

describe("remembered page URLs", () => {
  it("returns each page to its own last filters", () => {
    rememberSearch("reports", "period=week");
    expect(pageHref("reports")).toBe("/reports?period=week");
    expect(pageHref("overview")).toBe("/");
  });
});
