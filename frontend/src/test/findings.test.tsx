import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { RunApplicationGroupOut } from "../api/types";
import FindingsPage from "../pages/FindingsPage";
import { mutation, portfolioItem, query, runHealthItem } from "./fixtures";

const groups: RunApplicationGroupOut[] = [
  { application: portfolioItem({ id: "datafabric2", name: "DataFabric 2" }), matched: 12 },
  { application: portfolioItem({ id: "payments-portal", name: "Payments Portal", tracking_mode: "dry_run", owners: [] }), matched: 3 },
];
const workflows = [
  runHealthItem(),
  runHealthItem({ workflow_id: 2, workflow_name: "CD Security Scan Release Pipeline" }),
  runHealthItem({ workflow_id: 3, workflow_name: "Daily UAT Security Scan and pentest pipeline", latest: null, freshness: "missing" }),
];
const page = <T,>(items: T[]) => ({ items, total: items.length, page: 1, page_size: 20 });
const state = vi.hoisted(() => ({
  views: [] as Array<{ id: number; name: string; page: string; query: string; created_at: string }>,
}));

vi.mock("../api/hooks", () => ({
  useApplications: () => query(groups.map((group) => group.application)),
  useScanRunGroups: () => query(page(groups)),
  useRunHealth: () => query(workflows),
  useScanRuns: () => query(page([])),
  useSavedViews: () => query(state.views),
  useCreateSavedView: () => mutation(),
  useDeleteSavedView: () => mutation(),
}));

function LocationProbe() {
  const location = useLocation();
  return <output data-testid="location">{`${location.pathname}${location.search}`}</output>;
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <FindingsPage />
      <LocationProbe />
    </MemoryRouter>,
  );
}

describe("Findings workflow/run monitoring (spec 0004)", () => {
  it("defaults a bare URL to the last 30 days", async () => {
    renderAt("/findings");
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/findings?within_days=30"));
  });

  it("keeps the Application summary and shows matching Run counts", () => {
    renderAt("/findings?within_days=30");
    const datafabric = screen.getByRole("listitem", { name: "DataFabric 2" });
    expect(within(datafabric).getByText("Daniel Chan, Priya Nair")).toBeInTheDocument();
    expect(within(datafabric).getByText("25%")).toBeInTheDocument();
    expect(within(datafabric).getByText("12")).toBeInTheDocument();
    const payments = screen.getByRole("listitem", { name: "Payments Portal" });
    expect(within(payments).getByText("Owners required")).toBeInTheDocument();
    expect(within(payments).getByText("DRY RUN")).toBeInTheDocument();
  });

  it("expands an Application into required workflows, not Finding rows", async () => {
    const user = userEvent.setup();
    renderAt("/findings?within_days=30&page=1");
    await user.click(screen.getByRole("button", { name: "Expand DataFabric 2" }));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("expand=datafabric2"));
    const group = screen.getByRole("listitem", { name: "DataFabric 2" });
    expect(within(group).getByRole("table", { name: "Workflow run health" })).toBeInTheDocument();
    expect(within(group).getByText("CI Security Build Pipeline")).toBeInTheDocument();
    expect(within(group).getByText("CD Security Scan Release Pipeline")).toBeInTheDocument();
    expect(within(group).getByText("Daily UAT Security Scan and pentest pipeline")).toBeInTheDocument();
    expect(within(group).queryByText("Formatted SQL query")).toBeNull();
    expect(screen.queryByRole("region", { name: "Bulk actions" })).toBeNull();
  });

  it("writes workflow disclosure to the URL and shows its filtered history state", async () => {
    const user = userEvent.setup();
    renderAt("/findings?within_days=30&expand=datafabric2");
    await user.click(screen.getByRole("button", { name: "Expand CI Security Build Pipeline runs" }));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("expand_workflow=1"));
    expect(screen.getByText("No runs match this workflow")).toBeInTheDocument();
  });

  it("keeps legacy Finding views visible but incompatible", async () => {
    state.views = [{ id: 9, name: "My old findings", page: "findings", query: "priority=high", created_at: "2026-11-01T00:00:00Z" }];
    const user = userEvent.setup();
    renderAt("/findings?within_days=30");
    await user.click(screen.getByRole("button", { name: "Saved views" }));
    expect(screen.getByText("Incompatible")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "My old findings" })).toBeNull();
    state.views = [];
  });
});
