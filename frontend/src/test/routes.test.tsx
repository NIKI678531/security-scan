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
  const queries = [
    "useAuthConfig",
    "useMe",
    "useScope",
    "useOverview",
    "useRiskSeries",
    "useFindingGroups",
    "useLane",
    "useFindingsSummary",
    "useFinding",
    "useRunGroups",
    "useManualRuns",
    "useRun",
    "useAppDetail",
    "useConsoleApps",
    "useRemovedApps",
    "usePeople",
    "useReports",
    "useGateway",
    "useRoles",
    "useSlaPreview",
    "useDraft",
  ];
  const mutations = [
    "usePutOwners",
    "usePutSla",
    "usePutPriority",
    "useCreatePackage",
    "useReplay",
    "useGate",
    "usePatchApp",
    "useCreateApp",
    "useRemoveApp",
    "useRestoreApp",
    "useCreateUpload",
    "useClosingPreview",
    "useEditDraftItem",
    "useConfirmUpload",
    "useDiscardUpload",
    "useVoidUpload",
    "useGatewayAdd",
    "useGatewayAccess",
    "useGatewayPermissions",
    "useRolePermissions",
    "useGatewayPassword",
    "useGatewayAccount",
    "useGatewayStatus",
    "useChangePassword",
  ];
  return {
    ...Object.fromEntries(queries.map((name) => [name, q])),
    ...Object.fromEntries(mutations.map((name) => [name, m])),
    useRefreshAll: () => vi.fn(),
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
const navLinks = async () => within(await screen.findByRole("navigation", { name: "打开导航" })).getAllByRole("link").map((a) => a.textContent);

describe("sign-in gate (Spec 0012)", () => {
  it("sends a signed-out visitor to /login and remembers the address", async () => {
    renderAt("/findings?state=done", null);
    await waitFor(() => expect(where()).toBe("/login?next=%2Ffindings%3Fstate%3Ddone"));
  });
});

describe("pages from view permissions (Spec 0015, ADR 0030)", () => {
  it("Dashboard Admin has the three pages and the Admin console", async () => {
    renderAt("/", me("dashboard_admin"));
    expect(await navLinks()).toEqual(["总览", "安全问题", "报告"]);
    expect(screen.getByRole("link", { name: /管理后台/ })).toBeInTheDocument();
  });

  it("Admin reaches the Admin console for its Applications tab", async () => {
    renderAt("/", me("admin"));
    expect(await navLinks()).toEqual(["总览", "安全问题", "报告"]);
    expect(screen.getByRole("link", { name: /管理后台/ })).toBeInTheDocument();
  });

  it("Application Owner has the same pages for their own Applications and no Admin console", async () => {
    renderAt("/", me("application_owner"));
    expect(await navLinks()).toEqual(["总览", "安全问题", "报告"]);
    expect(screen.queryByRole("link", { name: /管理后台/ })).toBeNull();
  });

  it("a page whose view permission was taken away goes home instead of rendering", async () => {
    renderAt("/findings", me("application_owner", { pages: ["reports"], home: "reports" }));
    await waitFor(() => expect(where()).toBe("/reports"));
  });

  it("the Admin console does not exist without a console tab", async () => {
    renderAt("/gateway", me("application_owner"));
    expect(await screen.findByRole("heading", { name: "未找到" })).toBeInTheDocument();
  });

  it("the former Applications page opens Findings with the same Application filter", async () => {
    renderAt("/applications?application_id=datafabric2", me("dashboard_admin"));
    await waitFor(() => expect(where()).toBe("/findings?application_id=datafabric2"));
  });
});
