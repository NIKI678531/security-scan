import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, type QueryParams } from "../api/client";
import ApplicationsPage from "../pages/ApplicationsPage";
import { DANIEL, finding, KEN, me, mutation, portfolioItem, PRIYA, query } from "./fixtures";

const state = vi.hoisted(() => ({
  admin: true,
  ownersError: null as unknown,
  setOwners: null as null | { mutate: (...args: unknown[]) => void },
  boardParams: null as QueryParams | null,
}));

const apps = [
  portfolioItem({ id: "datafabric2", name: "DataFabric 2", owners: [DANIEL, PRIYA], open_critical: 1 }),
  portfolioItem({ id: "payments-portal", name: "Payments Portal", owners: [], owner_migration_required: true, open_critical: 0 }),
];

const boards = [
  {
    application: apps[0],
    to_do: {
      items: [
        finding({ id: 1, key: "F-000001", title: "Critical exposed secret", status: "new", effective_priority: "critical", business_priority: null, scanner_severity: "critical", fix_due_at: "2026-11-06T15:59:59Z", sla_state: "due_soon" }),
        finding({ id: 2, key: "F-000002", title: "Overdue SQL injection", status: "triage", effective_priority: "high", business_priority: "high", fix_due_at: "2026-11-03T15:59:59Z", sla_state: "overdue", overdue_days: 1 }),
      ],
      total: 2,
    },
    in_progress: { items: [finding({ id: 3, key: "F-000003", title: "Unsafe package", status: "in_remediation", effective_priority: "medium", business_priority: "medium" })], total: 1 },
    done: { items: [finding({ id: 4, key: "F-000004", title: "Closed debug endpoint", status: "closed", effective_priority: "low", business_priority: "low", sla_state: "met" })], total: 1 },
  },
  {
    application: apps[1],
    to_do: { items: [], total: 0 },
    in_progress: { items: [], total: 0 },
    done: { items: [], total: 0 },
  },
];

vi.mock("../api/hooks", () => ({
  useMe: () => query(me(state.admin ? "security_admin" : "auditor")),
  useApplications: () => query(apps),
  useRemediationBoard: (params: QueryParams) => {
    state.boardParams = params;
    return query({ items: boards, total: boards.length, page: 1, page_size: 25 });
  },
  useSetOwners: () => {
    const m = mutation(state.ownersError);
    state.setOwners = m;
    return m;
  },
  usePeople: () => query([DANIEL, PRIYA, KEN]),
}));

function renderPage(path = "/applications") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <ApplicationsPage />
    </MemoryRouter>,
  );
}

describe("Applications remediation board (spec 0003)", () => {
  beforeEach(() => {
    state.admin = true;
    state.ownersError = null;
    state.setOwners = null;
    state.boardParams = null;
  });

  it("shows one three-lane board per Application and removes the duplicate workload table", () => {
    renderPage();
    expect(screen.queryByText("Owner remediation workload")).toBeNull();
    const board = screen.getByRole("region", { name: "DataFabric 2 remediation board" });
    expect(within(board).getByRole("heading", { name: "To do 2" })).toBeInTheDocument();
    expect(within(board).getByRole("heading", { name: "In progress 1" })).toBeInTheDocument();
    expect(within(board).getByRole("heading", { name: "Done 1" })).toBeInTheDocument();
    expect(within(board).getByText("Daniel Chan")).toBeInTheDocument();
    expect(within(board).getByText("Priya Nair")).toBeInTheDocument();
  });

  it("keeps findings in risk order and shows due and overdue states", () => {
    renderPage();
    const lane = within(screen.getByRole("region", { name: "DataFabric 2 remediation board" })).getByRole("region", { name: "To do" });
    const cards = within(lane).getAllByRole("article");
    if (!cards[0] || !cards[1]) throw new Error("expected two finding cards");
    expect(cards.map((card) => within(card).getByRole("link").textContent)).toEqual(["Critical exposed secret", "Overdue SQL injection"]);
    expect(within(cards[0]).getByText("Due 2026-11-06")).toBeInTheDocument();
    expect(within(cards[1]).getByText("Overdue 1 d")).toBeInTheDocument();
  });

  it("writes board filters to the URL-backed API query", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.selectOptions(screen.getByRole("combobox", { name: "Priority" }), "high");
    await waitFor(() => expect(state.boardParams?.priority).toBe("high"));
  });

  it("lets a Security Admin replace owners: max two, explicit Save", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByRole("button", { name: "Edit owners for DataFabric 2" }));
    const dialog = screen.getByRole("dialog");
    const picker = within(dialog).getByRole("combobox", { name: "Add owner" });
    expect(picker).toBeDisabled();
    expect(within(dialog).getByText("Max 2 owners")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Save" })).toBeDisabled();

    await user.click(within(dialog).getByRole("button", { name: "Remove Priya Nair" }));
    const enabled = within(dialog).getByRole("combobox", { name: "Add owner" });
    expect(enabled).toBeEnabled();
    await user.click(enabled);
    const ken = within(dialog).getByRole("option", { name: /Ken Wong/ });
    expect(within(dialog).queryByRole("option", { name: /Daniel Chan/ })).toBeNull();
    await user.click(ken);
    expect(within(dialog).getByText("Max 2 owners")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(state.setOwners?.mutate).toHaveBeenCalledWith({ row_version: 7, owner_oids: ["oid-daniel", "oid-ken"] }, expect.anything());
  });

  it("explains a concurrent change (409)", async () => {
    state.ownersError = new ApiError(409, "This application changed since you opened it.");
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByRole("button", { name: "Edit owners for DataFabric 2" }));
    expect(within(screen.getByRole("dialog")).getByRole("alert")).toHaveTextContent("Application changed. Reload and retry.");
  });

  it("flags applications without owners and shows no editor to non-admins", () => {
    state.admin = false;
    renderPage();
    expect(screen.queryByRole("button", { name: /Edit owners/ })).toBeNull();
    const board = screen.getByRole("region", { name: "Payments Portal remediation board" });
    expect(within(board).getByText("Owners required")).toBeInTheDocument();
  });
});
