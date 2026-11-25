import { describe, expect, it } from "vitest";

import type { DraftItem } from "../api/types";
import { BLANK, itemToRow, locationFields, ruleFields, rowChanges, rowToItem } from "../lib/manualRows";

describe("manual entry rows (Spec 0016, ADR 0032 D8)", () => {
  it("reads the rule field as CVE, then CWE, then a vendor issue ID", () => {
    expect(ruleFields("cve-2024-28219")).toEqual({ cve: "CVE-2024-28219", cwe: null, vendor_issue_id: null });
    expect(ruleFields("cwe 79")).toEqual({ cve: null, cwe: "CWE-79", vendor_issue_id: null });
    expect(ruleFields("ACME-INFO-03")).toEqual({ cve: null, cwe: null, vendor_issue_id: "ACME-INFO-03" });
    expect(ruleFields("  ")).toEqual({ cve: null, cwe: null, vendor_issue_id: null });
  });

  it("reads the location as an endpoint with its method, or a path with a line", () => {
    expect(locationFields("POST https://app.example.com/api/login")).toEqual({
      endpoint: "https://app.example.com/api/login",
      http_method: "POST",
      file_path: null,
      line: null,
    });
    expect(locationFields("https://app.example.com/")).toMatchObject({ http_method: "GET" });
    expect(locationFields("src/a.py:12")).toEqual({ endpoint: null, http_method: null, file_path: "src/a.py", line: 12 });
  });

  it("round-trips a row through the API item", () => {
    const row = { ...BLANK, title: " Stored XSS ", rule: "CWE-79", loc: "POST https://app.example.com/api/messages", page: "4" };
    const item = rowToItem(row);
    expect(item).toMatchObject({ title: "Stored XSS", cwe: "CWE-79", http_method: "POST", evidence_page: 4, description: null });
    expect(
      itemToRow({
        seq: 1,
        title: "Stored XSS",
        severity: "high",
        cve: null,
        cwe: "CWE-79",
        vendor_issue_id: null,
        rule_id: null,
        endpoint: "https://app.example.com/api/messages",
        http_method: "POST",
        parameter: null,
        file_path: null,
        symbol: null,
        line: null,
        location: null,
        description: null,
        recommendation: null,
        evidence_page: 4,
        extracted_by: "user",
        edited: false,
        included: true,
      }),
    ).toEqual({ ...row, title: "Stored XSS" });
  });

  it("drops a page number that is not a positive whole number", () => {
    expect(rowToItem({ ...BLANK, title: "x", loc: "y", page: "-1" }).evidence_page).toBeNull();
  });
});

describe("draft edits send only what changed (the row keeps the Finding it matches)", () => {
  const parsed: DraftItem = {
    seq: 1,
    title: "SQL injection",
    severity: "high",
    cve: null,
    cwe: null,
    vendor_issue_id: null,
    rule_id: "python.lang.sqli",
    endpoint: null,
    http_method: null,
    parameter: null,
    file_path: "src/db.py",
    symbol: null,
    line: 12,
    location: null,
    description: null,
    recommendation: null,
    evidence_page: null,
    extracted_by: "parser:semgrep@1",
    edited: false,
    included: true,
  };

  it("a title fix never touches the rule identifiers or the location", () => {
    const before = itemToRow(parsed);
    expect(rowChanges(parsed, before, { ...before, title: " SQL injection in loader " })).toEqual({ title: "SQL injection in loader" });
    expect(rowChanges(parsed, before, { ...before, severity: "critical" })).toEqual({ severity: "critical" });
  });

  it("the rule text replaces only the identifier it showed", () => {
    const both = { ...parsed, cve: "CVE-2021-44228", cwe: "CWE-502" };
    const before = itemToRow(both);
    expect(before.rule).toBe("CVE-2021-44228");
    expect(rowChanges(both, before, { ...before, rule: "CVE-2021-45046" })).toEqual({ cve: "CVE-2021-45046" });
    expect(rowChanges(both, before, { ...before, rule: "ACME-7" })).toEqual({ cve: null, vendor_issue_id: "ACME-7" });
    const plain = itemToRow(parsed);
    expect(rowChanges(parsed, plain, { ...plain, rule: "CWE-89" })).toEqual({ cwe: "CWE-89" });
  });

  it("a location edit sends the location fields and keeps the rest", () => {
    const before = itemToRow(parsed);
    expect(rowChanges(parsed, before, { ...before, loc: "src/db.py:40", page: "3" })).toEqual({
      endpoint: null,
      http_method: null,
      file_path: "src/db.py",
      line: 40,
      evidence_page: 3,
    });
  });
});
