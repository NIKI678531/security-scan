import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { Me } from "../api/types";
import { App } from "../App";
import { AuthContext } from "../auth/context";
import { I18nProvider } from "../i18n/Provider";
import { auth, me, mutation, pendingQuery } from "./fixtures";

vi.mock("../api/hooks", () => {
  const q = () => pendingQuery();
  const m = () => mutation();
  return {
    useAuthConfig: q,
    useMe: q,
    useScope: q,
    useOverview: q,
    useRiskSeries: q,
    useFindingGroups: q,
    useFindingList: q,
    useFindingsSummary: q,
    useFinding: q,
    useRunGroups: q,
    useRun: q,
    useRunHistory: q,
    useDashboard: q,
    useBoard: q,
    useAppDetail: q,
    usePeople: q,
    useReports: q,
    useAuditEvents: q,
    useGateway: q,
    useSlaPreview: q,
    usePatchFinding: m,
    useBulkUpdate: m,
    usePutOwners: m,
    usePutSla: m,
    useCreatePackage: m,
    useReplay: m,
    useGate: m,
    usePatchApp: m,
    useGatewayAdd: m,
    useGatewayAccess: m,
  };
});

function Where() {
  const location = useLocation();
  return <output data-testid="where">{`${location.pathname}${location.search}`}</output>;
}

function renderAt(path: string, user: Me | null) {
  return render(
    <I18nProvider initial="zh-CN">
      <QueryClientProvider client={new QueryClient()}>
        <AuthContext.Provider value={auth(user)}>
          <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
            <App />
            <Where />
          </MemoryRouter>
        </AuthContext.Provider>
      </QueryClientProvider>
    </I18nProvider>,
  );
}

const where = () => screen.getByTestId("where").textContent;

describe("sign-in gate (Spec 0012)", () => {
  it("sends a signed-out visitor to /login and remembers the address", async () => {
    renderAt("/findings?state=done", null);
    await waitFor(() => expect(where()).toBe("/login?next=%2Ffindings%3Fstate%3Ddone"));
  });
});

describe("role navigation (Spec 0010 / ADR 0022)", () => {
  it("Dashboard Admin sees the four pages and the Auth Gateway", async () => {
    renderAt("/", me("dashboard_admin"));
    const nav = await screen.findByRole("navigation", { name: "打开导航" });
    expect(within(nav).getAllByRole("link").map((a) => a.textContent)).toEqual(["总览", "安全问题", "应用", "报告与审计"]);
    expect(screen.getByRole("link", { name: /权限门户/ })).toBeInTheDocument();
  });

  it("Application Owner lands on Applications and only has Applications and Reports", async () => {
    renderAt("/", me("application_owner"));
    await waitFor(() => expect(where()).toBe("/applications"));
    const nav = await screen.findByRole("navigation", { name: "打开导航" });
    expect(within(nav).getAllByRole("link").map((a) => a.textContent)).toEqual(["应用", "报告与审计"]);
    expect(screen.queryByRole("link", { name: /权限门户/ })).toBeNull();
  });

  it("a page outside the role bundle goes home instead of rendering", async () => {
    renderAt("/findings", me("application_owner"));
    await waitFor(() => expect(where()).toBe("/applications"));
  });

  it("the Auth Gateway is for Dashboard Admin only", async () => {
    renderAt("/gateway", me("it_head"));
    await waitFor(() => expect(where()).toBe("/"));
  });
});
