import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { OverviewOut } from "../api/types";
import { OverviewPage } from "../pages/OverviewPage";
import { healthRun, me, pendingQuery, portfolioItem, query, runHealthItem } from "./fixtures";

const state = vi.hoisted(() => ({ overview: null as OverviewOut | null }));

vi.mock("../api/hooks", () => ({
  useMe: () => query(me("security_admin")),
  useOverview: () => (state.overview ? query(state.overview) : pendingQuery()),
  useApplications: () => query([]),
  useSyncHealth: () => query({ last_sync_at: null, health: "never" }),
}));

function overview(overrides: Partial<OverviewOut> = {}): OverviewOut {
  return {
    generated_at: "2026-11-04T02:00:00Z",
    scope_application_ids: ["a", "b", "c"],
    kpis: { open_critical: 4, open_high: 6, overdue: 3, due_soon: 1 },
    applications: [
      portfolioItem({ id: "a", name: "Alpha", open_critical: 0, open_high: 5, overdue: 9 }),
      portfolioItem({ id: "b", name: "Bravo", open_critical: 2, open_high: 0, overdue: 0 }),
      portfolioItem({ id: "c", name: "Charlie", open_critical: 2, open_high: 1, overdue: 0 }),
    ],
    run_health: [runHealthItem()],
    ...overrides,
  };
}

function renderPage(path = "/") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <OverviewPage />
    </MemoryRouter>,
  );
}

describe("Overview (spec 0002)", () => {
  beforeEach(() => {
    state.overview = overview();
  });

  it("shows exactly three modules: KPIs, Application remediation and Run health", () => {
    renderPage();
    expect(screen.getByRole("region", { name: "Key indicators" })).toBeInTheDocument();
    const sections = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    expect(sections).toEqual(["Application remediation", "Run health"]);
    for (const label of ["Open critical", "Open high", "Overdue", "Due soon"]) {
      expect(screen.getByText(label, { selector: ".stat__label" })).toBeInTheDocument();
    }
    expect(screen.queryByText(/Finding activity|Scan coverage|Recent problem runs|Pending exceptions/)).toBeNull();
  });

  it("sorts application progress cards Critical, then High, then Overdue, descending", () => {
    renderPage();
    const region = screen.getByRole("region", { name: "Application remediation" });
    const names = within(region).getAllByRole("article").map((card) => within(card).getAllByRole("link")[0]?.textContent);
    expect(names).toEqual(["Charlie", "Bravo", "Alpha"]);
    expect(within(region).getByRole("img", { name: "Charlie 30 day progress: 25%, 3 of 12 completed" })).toBeInTheDocument();
  });

  it("drills down into the Applications board with the application expanded", () => {
    renderPage();
    const region = screen.getByRole("region", { name: "Application remediation" });
    const card = within(region).getByText("Charlie").closest("article");
    if (!card) throw new Error("card missing");
    const critical = within(card).getByRole("link", { name: "Critical: 2" });
    const href = critical.getAttribute("href") ?? "";
    expect(href).toContain("/applications?");
    expect(href).toContain("application_id=c");
    expect(href).toContain("expand=c");
    expect(href).toContain("priority=critical");
    expect(within(card).getByRole("link", { name: "Overdue: 0" }).getAttribute("href")).toContain("sla_state=overdue");
  });

  it("shows a status, not zero, when no official application is in scope", () => {
    state.overview = overview({ kpis: null });
    renderPage();
    const values = screen.getAllByText("—", { selector: ".stat__value" });
    expect(values).toHaveLength(4);
  });

  it("never shows a quarantined run's result as zero", () => {
    state.overview = overview({
      run_health: [
        runHealthItem({
          latest: healthRun({
            dq_status: "partial_import",
            ingest_status: "quarantined",
            progress: { workflow: "done", artifact: "done", ingest: "failed", dq: "failed" },
            result: null,
            result_status: "not_counted",
          }),
        }),
      ],
    });
    renderPage();
    const table = screen.getByRole("table", { name: "Run health" });
    expect(screen.getByText("Not counted")).toBeInTheDocument();
    expect(within(table).queryByLabelText(/^Critical:/)).toBeNull();
  });

  it("the refresh badge is a status, not a link", () => {
    renderPage();
    const badge = screen.getByText(/Last refreshed/);
    expect(badge).toHaveTextContent("Last refreshed — · Never synced");
    expect(badge.closest("a")).toBeNull();
  });
});
