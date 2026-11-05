import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { FindingGroupOut } from "../api/types";
import FindingsPage from "../pages/FindingsPage";
import { finding, me, mutation, portfolioItem, query, runHealthItem } from "./fixtures";

const groups: FindingGroupOut[] = [
  { application: portfolioItem({ id: "datafabric2", name: "DataFabric 2" }), matched: 12 },
  { application: portfolioItem({ id: "payments-portal", name: "Payments Portal", tracking_mode: "dry_run", owners: [] }), matched: 3 },
];

const page = <T,>(items: T[]) => ({ items, total: items.length, page: 1, page_size: 20 });

vi.mock("../api/hooks", () => ({
  useMe: () => query(me("security_admin")),
  useApplications: () => query(groups.map((g) => g.application)),
  useFindingGroups: () => query(page(groups)),
  useFindings: () => query(page([finding()])),
  useRunHealth: () => query([runHealthItem()]),
  useScanRuns: () => query(page([])),
  useSavedViews: () => query([]),
  useCreateSavedView: () => mutation(),
  useDeleteSavedView: () => mutation(),
  useBulkAction: () => mutation(),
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

describe("Findings (spec 0002)", () => {
  it("defaults a bare URL to open findings", async () => {
    renderAt("/findings");
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/findings?open_only=true"));
  });

  it("groups findings by application with owners, progress and match count", () => {
    renderAt("/findings?open_only=true");
    const df2 = screen.getByRole("listitem", { name: "DataFabric 2" });
    expect(within(df2).getByText("Daniel Chan, Priya Nair")).toBeInTheDocument();
    expect(within(df2).getByText("25%")).toBeInTheDocument();
    expect(within(df2).getByText("12")).toBeInTheDocument();
    const pay = screen.getByRole("listitem", { name: "Payments Portal" });
    expect(within(pay).getByText("Owners required")).toBeInTheDocument();
    expect(within(pay).getByText("DRY RUN")).toBeInTheDocument();
  });

  it("has no assignment UI anywhere", async () => {
    renderAt("/findings?open_only=true&expand=datafabric2");
    expect(await screen.findByText("Formatted SQL query")).toBeInTheDocument();
    expect(screen.queryByText(/assign/i)).toBeNull();
    expect(screen.queryByRole("button", { name: /assign/i })).toBeNull();
    expect(screen.queryByRole("columnheader", { name: /assignee/i })).toBeNull();
    expect(screen.queryByRole("group", { name: "Quick views" })).toBeNull();
  });

  it("expanding a group shows its findings, then Run health, then the run history toggle", async () => {
    const user = userEvent.setup();
    renderAt("/findings?open_only=true&page=1");
    expect(screen.queryByText("Formatted SQL query")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Expand DataFabric 2" }));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("expand=datafabric2"));
    expect(screen.getByTestId("location")).toHaveTextContent("page=1");
    const group = screen.getByRole("listitem", { name: "DataFabric 2" });
    expect(within(group).getByText("Formatted SQL query")).toBeInTheDocument();
    expect(within(group).getByRole("heading", { name: "Run health" })).toBeInTheDocument();
    expect(within(group).getByRole("table", { name: "Run health" })).toBeInTheDocument();
    await user.click(within(group).getByRole("button", { name: "View all runs" }));
    expect(within(group).getByText("No runs in the last 30 days")).toBeInTheDocument();
  });
});
