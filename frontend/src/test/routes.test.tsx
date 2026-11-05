import { render, screen, waitFor, within } from "@testing-library/react";
import { Suspense } from "react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { AppRoutes } from "../App";
import { AuthContext, type AuthContextValue } from "../auth/context";
import { me, mutation, pendingQuery, query } from "./fixtures";

vi.mock("../api/hooks", () => ({
  useMe: () => query(me("security_admin")),
  useOverview: () => pendingQuery(),
  useApplications: () => query([]),
  useSyncHealth: () => query({ last_sync_at: null, health: "never" }),
  useFindingGroups: () => pendingQuery(),
  useFindings: () => pendingQuery(),
  useRunHealth: () => pendingQuery(),
  useScanRunGroups: () => pendingQuery(),
  useScanRuns: () => pendingQuery(),
  useScanRun: () => pendingQuery(),
  useReplayRun: () => mutation(),
  useSavedViews: () => query([]),
  useCreateSavedView: () => mutation(),
  useDeleteSavedView: () => mutation(),
  useBulkAction: () => mutation(),
}));

const auth: AuthContextValue = {
  config: {
    auth_mode: "none",
    environment: "dev",
    entra_tenant_id: null,
    entra_client_id: null,
    entra_api_scope: null,
    dev_personas: [],
  },
  persona: null,
  setPersona: vi.fn(),
  signOut: vi.fn(),
};

function LocationProbe() {
  const location = useLocation();
  return <output data-testid="location">{`${location.pathname}${location.search}`}</output>;
}

function renderAt(path: string) {
  return render(
    <AuthContext.Provider value={auth}>
      <MemoryRouter initialEntries={[path]}>
        <Suspense fallback={<span>Loading</span>}>
          <AppRoutes />
        </Suspense>
        <LocationProbe />
      </MemoryRouter>
    </AuthContext.Provider>,
  );
}

describe("navigation (ADR 0013)", () => {
  it("has exactly Overview, Findings, Applications and Reports & Audit", () => {
    renderAt("/");
    const nav = screen.getByRole("navigation", { name: "Primary" });
    expect(within(nav).getAllByRole("link").map((a) => a.textContent)).toEqual(["Overview", "Findings", "Applications", "Reports & Audit"]);
    expect(within(nav).queryByText("Scan Runs")).toBeNull();
    expect(within(nav).queryByText("System")).toBeNull();
  });

  it("redirects an old scan run link to the run detail under Findings", async () => {
    renderAt("/scan-runs/5");
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent(/^\/findings\/runs\/5$/));
  });

  it("redirects the old Scan Runs list to Findings", async () => {
    renderAt("/scan-runs?dq_status=failed");
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent(/^\/findings/));
    expect(screen.getByTestId("location")).not.toHaveTextContent("scan-runs");
    expect(screen.getByTestId("location")).toHaveTextContent("dq_status=failed");
  });

  it("no longer has a System page", async () => {
    renderAt("/system");
    expect(await screen.findByText("Page not found")).toBeInTheDocument();
  });
});
