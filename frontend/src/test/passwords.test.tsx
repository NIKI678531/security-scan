// Spec 0013 / ADR 0029: password helpers, the two-step sign-in card, "change password", and the Auth Gateway's
// one-time display of an initial password (the plaintext is gone once the dialog closes).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import type { Gateway, GatewayUser, Permission } from "../api/types";
import { AuthContext, type AuthValue } from "../auth/context";
import { ChangePasswordModal } from "../components/ChangePasswordModal";
import { I18nProvider } from "../i18n/Provider";
import { ALPHABET, clientRule, generatePassword, GENERATED_LENGTH } from "../lib/password";
import GatewayPage from "../pages/GatewayPage";
import LoginPage from "../pages/LoginPage";
import { auth, me, mutation } from "./fixtures";

const api = vi.hoisted(() => ({ apiPost: vi.fn() }));
vi.mock("../api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api/client")>();
  return { ...actual, apiPost: api.apiPost };
});

const hooks = vi.hoisted(() => ({
  gateway: { data: undefined as Gateway | undefined },
  add: { mutateAsync: vi.fn() },
  password: { mutateAsync: vi.fn() },
  change: { mutateAsync: vi.fn() },
  access: { mutateAsync: vi.fn() },
  permissions: { mutateAsync: vi.fn() },
}));
vi.mock("../api/hooks", () => ({
  useGateway: () => ({ ...hooks.gateway, isPending: false, isError: false, dataUpdatedAt: Date.now() }),
  useGatewayAccess: () => ({ ...mutation(), mutateAsync: hooks.access.mutateAsync }),
  useGatewayPermissions: () => ({ ...mutation(), mutateAsync: hooks.permissions.mutateAsync }),
  useRefreshAll: () => () => Promise.resolve(),
  useGatewayAccount: () => mutation(),
  useGatewayStatus: () => mutation(),
  useGatewayAdd: () => ({ ...mutation(), mutateAsync: hooks.add.mutateAsync }),
  useGatewayPassword: () => ({ ...mutation(), mutateAsync: hooks.password.mutateAsync }),
  useChangePassword: () => ({ ...mutation(), mutateAsync: hooks.change.mutateAsync }),
}));

function wrap(node: ReactNode, value: AuthValue = auth(null)) {
  return render(
    <I18nProvider initial="zh-CN">
      <QueryClientProvider client={new QueryClient()}>
        <AuthContext.Provider value={value}>
          <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>{node}</MemoryRouter>
        </AuthContext.Provider>
      </QueryClientProvider>
    </I18nProvider>,
  );
}

function gatewayUser(extra: Partial<GatewayUser> = {}): GatewayUser {
  return {
    oid: "gateway:kelvin",
    name: "Kelvin Wong",
    email: "kelvin.wong@csopasset.com",
    source: "gateway",
    roles: [{ role: "admin", scope_rule: "all", application_ids: [] }],
    owned_application_ids: [],
    adjustments: {},
    has_adjustments: false,
    adjustable_roles: ["admin"],
    no_role: false,
    status: "active",
    disabled_at: null,
    disabled_by: null,
    password_status: "user_set",
    password_set_at: "2026-11-20T02:00:00Z",
    password_set_by: "Kelvin Wong",
    password_expires_at: null,
    credential_row_version: 3,
    last_sign_in_at: "2026-11-22T01:00:00Z",
    row_version: 2,
    ...extra,
  };
}

beforeEach(() => {
  api.apiPost.mockReset();
  hooks.add.mutateAsync.mockReset();
  hooks.password.mutateAsync.mockReset();
  hooks.change.mutateAsync.mockReset();
  hooks.access.mutateAsync.mockReset();
  hooks.permissions.mutateAsync.mockReset();
});
afterEach(() => vi.restoreAllMocks());

describe("password helpers (ADR 0029 D3 / D8)", () => {
  it("generates 16 characters from the unambiguous alphabet", () => {
    const seen = new Set(Array.from({ length: 40 }, () => generatePassword()));
    expect(seen.size).toBe(40);
    for (const pw of seen) {
      expect(pw).toHaveLength(GENERATED_LENGTH);
      expect([...pw].every((c) => ALPHABET.includes(c))).toBe(true);
      expect(/[0Oo1lI]/.test(pw)).toBe(false);
    }
  });

  it("mirrors the length and account-name rules", () => {
    expect(clientRule("short", "niki.li@csopasset.com", 12)).toBe("too_short");
    expect(clientRule("x".repeat(129), "niki.li@csopasset.com", 12)).toBe("too_long");
    expect(clientRule("my-NIKI-password", "niki.li@csopasset.com", 12)).toBe("contains_account");
    expect(clientRule("li-likes-long-walks", "niki.li@csopasset.com", 12)).toBeNull();
  });
});

describe("sign-in card (Spec 0013 §页面)", () => {
  it("asks for a new password after an initial one and sends both", async () => {
    const user = userEvent.setup();
    const value = auth(null);
    api.apiPost.mockRejectedValueOnce(new ApiError(403, "password_change_required", { detail: "password_change_required" })).mockResolvedValueOnce(undefined);
    wrap(<LoginPage />, value);
    await user.type(screen.getByLabelText("用户名 / 邮箱"), "kelvin.wong");
    await user.type(screen.getByLabelText("密码"), "Harbour-Lamp-2947");
    await user.click(screen.getByRole("button", { name: "登录" }));
    expect(await screen.findByText("首次登录，请设置新密码")).toBeInTheDocument();
    expect(screen.getByLabelText("用户名 / 邮箱")).toHaveValue("kelvin.wong@csopasset.com");
    await waitFor(() => expect(screen.getByLabelText("新密码")).toHaveFocus());

    await user.type(screen.getByLabelText("新密码"), "short");
    await user.click(screen.getByRole("button", { name: "设置并登录" }));
    expect(screen.getByText("至少 12 个字符")).toBeInTheDocument();

    await user.clear(screen.getByLabelText("新密码"));
    await user.type(screen.getByLabelText("新密码"), "maple-river-lantern");
    await user.type(screen.getByLabelText("确认新密码"), "maple-river-lantern!");
    await user.click(screen.getByRole("button", { name: "设置并登录" }));
    expect(screen.getByText("两次输入不一致")).toBeInTheDocument();

    await user.clear(screen.getByLabelText("确认新密码"));
    await user.type(screen.getByLabelText("确认新密码"), "maple-river-lantern");
    await user.click(screen.getByRole("button", { name: "设置并登录" }));
    await waitFor(() => expect(value.refresh).toHaveBeenCalled());
    expect(api.apiPost).toHaveBeenLastCalledWith("/api/auth/login", {
      account: "kelvin.wong",
      password: "Harbour-Lamp-2947",
      new_password: "maple-river-lantern",
    });
  });

  it("shows the server's rule and the expired / disabled notices", async () => {
    const user = userEvent.setup();
    api.apiPost
      .mockRejectedValueOnce(new ApiError(403, "password_change_required", { detail: "password_change_required" }))
      .mockRejectedValueOnce(new ApiError(422, "password_policy", { detail: "password_policy", rule: "common" }))
      .mockRejectedValueOnce(new ApiError(403, "password_expired", { detail: "password_expired" }))
      .mockRejectedValueOnce(new ApiError(403, "account_disabled", { detail: "account_disabled" }));
    wrap(<LoginPage />);
    await user.type(screen.getByLabelText("用户名 / 邮箱"), "kelvin.wong");
    await user.type(screen.getByLabelText("密码"), "Harbour-Lamp-2947");
    await user.click(screen.getByRole("button", { name: "登录" }));
    await user.type(await screen.findByLabelText("新密码"), "Sunshine-2026!");
    await user.type(screen.getByLabelText("确认新密码"), "Sunshine-2026!");
    await user.click(screen.getByRole("button", { name: "设置并登录" }));
    expect(await screen.findByText("这个密码太常见，请换一个")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "设置并登录" }));
    expect(await screen.findByText("初始密码已过期，请联系平台管理员重置。")).toBeInTheDocument();
    expect(screen.getByLabelText("密码")).toHaveValue("");
    await user.type(screen.getByLabelText("密码"), "maple-river-lantern");
    await user.click(screen.getByRole("button", { name: "登录" }));
    expect(await screen.findByText("账号已停用，请联系平台管理员。")).toBeInTheDocument();
  });

  it("marks the test environment only in dev / test", () => {
    const prod = auth(null);
    wrap(<LoginPage />, { ...prod, config: prod.config ? { ...prod.config, environment: "production" } : null });
    expect(screen.queryByText("测试环境")).not.toBeInTheDocument();
  });
});

describe("change password (ADR 0029 D5)", () => {
  it("checks the form, sends the change and reports the wrong current password", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    hooks.change.mutateAsync.mockRejectedValueOnce(new ApiError(401, "invalid_credentials", { detail: "invalid_credentials", attempts_left: 2 })).mockResolvedValueOnce(undefined);
    wrap(<ChangePasswordModal email="niki.li@csopasset.com" onClose={onClose} />, auth(me("dashboard_admin")));
    await user.click(screen.getByRole("button", { name: "保存" }));
    expect(screen.getByText("请输入当前密码")).toBeInTheDocument();
    await user.type(screen.getByLabelText("当前密码"), "wrong-one-123");
    await user.type(screen.getByLabelText("新密码"), "niki-new-password");
    await user.type(screen.getByLabelText("确认新密码"), "niki-new-password");
    await user.click(screen.getByRole("button", { name: "保存" }));
    expect(screen.getByText("不能包含账号名")).toBeInTheDocument();
    await user.clear(screen.getByLabelText("新密码"));
    await user.clear(screen.getByLabelText("确认新密码"));
    await user.type(screen.getByLabelText("新密码"), "maple-river-lantern");
    await user.type(screen.getByLabelText("确认新密码"), "maple-river-lantern");
    await user.click(screen.getByRole("button", { name: "保存" }));
    expect(await screen.findByText("当前密码不正确。 再失败 2 次，账号将锁定 15 分钟。")).toBeInTheDocument();
    await user.type(screen.getByLabelText("当前密码"), "correct horse battery");
    await user.click(screen.getByRole("button", { name: "保存" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(hooks.change.mutateAsync).toHaveBeenLastCalledWith({ current_password: "correct horse battery", new_password: "maple-river-lantern" });
  });
});

const OWNER_DEFAULTS: Permission[] = ["view_overview", "view_findings", "view_scan_runs", "view_reports", "download_remediation_package", "upload_scan_results", "void_manual_upload"];

function gatewayData(users: GatewayUser[]): Gateway {
  return {
    users,
    applications: [
      { id: "datafabric2", name: "Datafabric2", onboarding_status: "onboarded", onboarded_at: "2026-03-04", owners: [{ oid: "oid-a", name: "Amy Li" }] },
      { id: "oms", name: "OMS", onboarding_status: "onboarded", onboarded_at: "2026-03-04", owners: [{ oid: "oid-a", name: "Amy Li" }, { oid: "oid-b", name: "Ben Ho" }] },
    ],
    roles: ["dashboard_admin", "admin", "application_owner"],
    permissions: [...OWNER_DEFAULTS, "set_priority", "set_application_sla", "replay", "decide_security_gate", "maintain_application", "maintain_owners", "manage_access"],
    role_defaults: {
      admin: [...OWNER_DEFAULTS, "set_priority", "set_application_sla", "maintain_application", "maintain_owners"],
      application_owner: OWNER_DEFAULTS,
    },
    locked: { admin: ["manage_access"], application_owner: ["manage_access", "maintain_application", "maintain_owners"] },
  };
}

describe("Admin console › people (Spec 0015)", () => {
  it("saves roles and owned Applications in one go, then the personal adjustments", async () => {
    const user = userEvent.setup();
    hooks.gateway.data = gatewayData([gatewayUser()]);
    hooks.access.mutateAsync.mockResolvedValue(gatewayUser({ row_version: 3 }));
    hooks.permissions.mutateAsync.mockResolvedValue(gatewayUser({ row_version: 4 }));
    wrap(<GatewayPage />, auth(me("dashboard_admin")));
    const save = screen.getByRole("button", { name: "保存" });
    expect(save).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /^应用负责人/ }));
    await user.click(screen.getByRole("checkbox", { name: /Datafabric2/ }));
    await user.click(screen.getByRole("checkbox", { name: "管理员（全部应用） · 下载整改包" }));
    expect(screen.getAllByText("个人调整").length).toBeGreaterThan(0);
    await user.click(save);
    await waitFor(() => expect(hooks.permissions.mutateAsync).toHaveBeenCalled());
    expect(hooks.access.mutateAsync).toHaveBeenCalledWith({
      row_version: 2,
      roles: [{ role: "admin", scope_rule: "all", application_ids: [] }],
      owned_application_ids: ["datafabric2"],
    });
    expect(hooks.permissions.mutateAsync).toHaveBeenCalledWith({
      row_version: 3,
      adjustments: [{ role: "admin", permission: "download_remediation_package", granted: false }],
    });
  });

  it("names the Application whose two Owners are taken instead of saving", async () => {
    const user = userEvent.setup();
    hooks.gateway.data = gatewayData([gatewayUser()]);
    wrap(<GatewayPage />, auth(me("dashboard_admin")));
    await user.click(screen.getByRole("checkbox", { name: /^应用负责人/ }));
    await user.click(screen.getByRole("checkbox", { name: /OMS/ }));
    await user.click(screen.getByRole("button", { name: "保存" }));
    expect(screen.getByRole("alert")).toHaveTextContent("OMS 已有 2 位负责人（Amy Li、Ben Ho），请先移除一位");
    expect(hooks.access.mutateAsync).not.toHaveBeenCalled();
  });

  it("locks the Admin-console permissions in the adjustment table", async () => {
    hooks.gateway.data = gatewayData([gatewayUser()]);
    wrap(<GatewayPage />, auth(me("dashboard_admin")));
    expect(screen.getByRole("checkbox", { name: "管理员（全部应用） · 权限管理（人员、角色、数据范围、角色功能）" })).toBeDisabled();
  });
});

describe("Auth Gateway accounts (Spec 0013)", () => {
  it("shows status, never a password, and offers no reset of one's own password", () => {
    hooks.gateway.data = gatewayData([
      gatewayUser({ oid: "oid-dashboard_admin", name: "Niki Li", email: "niki.li@csopasset.com" }),
      gatewayUser({ oid: "gateway:amy", name: "Amy Li", email: "amy.li@csopasset.com", password_status: "none", status: "disabled", disabled_by: "Niki Li", disabled_at: "2026-11-21T02:00:00Z" }),
    ]);
    wrap(<GatewayPage />, auth(me("dashboard_admin")));
    expect(screen.getByText("未设置密码")).toBeInTheDocument();
    expect(screen.getAllByText("已停用").length).toBeGreaterThan(0);
    expect(screen.getByText(/^用户已于 .* 修改$/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "重置密码" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "停用" })).not.toBeInTheDocument();
  });

  it("adds a user with the generated password and shows it only once", async () => {
    const user = userEvent.setup();
    Object.defineProperty(navigator, "clipboard", { value: { writeText: vi.fn().mockResolvedValue(undefined) }, configurable: true });
    hooks.gateway.data = gatewayData([gatewayUser({ oid: "oid-dashboard_admin", name: "Niki Li", email: "niki.li@csopasset.com" })]);
    hooks.add.mutateAsync.mockImplementation((body: { account: string; password?: string }) =>
      Promise.resolve(gatewayUser({ oid: "gateway:new", name: "Grace Ho", email: `${body.account}@csopasset.com`, password_status: "initial", no_role: true })),
    );
    wrap(<GatewayPage />, auth(me("dashboard_admin")));
    await user.click(screen.getByRole("button", { name: "添加用户" }));
    await user.type(screen.getByLabelText("企业账号"), "grace.ho");
    const generated = (screen.getByLabelText("初始密码") as HTMLInputElement).value;
    expect(generated).toHaveLength(16);
    await user.click(screen.getByRole("button", { name: "添加" }));
    expect(hooks.add.mutateAsync).toHaveBeenCalledWith({ account: "grace.ho", display_name: "Grace Ho", password: generated });
    expect(await screen.findByText("只显示这一次")).toBeInTheDocument();
    expect(screen.getByText(generated)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "复制账号和密码" }));
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(expect.stringContaining(`初始密码: ${generated}`));
    expect(await screen.findByRole("button", { name: "已复制" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "完成" }));
    expect(screen.queryByText(generated)).not.toBeInTheDocument();
    expect(document.body.innerHTML).not.toContain(generated);
  });

  it("resets another user's password and reveals the new one once", async () => {
    const user = userEvent.setup();
    hooks.gateway.data = gatewayData([gatewayUser()]);
    hooks.password.mutateAsync.mockResolvedValue(gatewayUser({ password_status: "initial" }));
    wrap(<GatewayPage />, auth(me("dashboard_admin")));
    await user.click(screen.getByRole("button", { name: "重置密码" }));
    expect(screen.getByText("Kelvin Wong 当前的登录将退出，下次登录必须设置新密码。")).toBeInTheDocument();
    const field = screen.getByLabelText("初始密码");
    await user.clear(field);
    await user.type(field, "kelvin-reset");
    await user.click(screen.getAllByRole("button", { name: "重置密码" }).at(-1) as HTMLElement);
    expect(screen.getByText("不能包含账号名")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "重新生成" }));
    const generated = (screen.getByLabelText("初始密码") as HTMLInputElement).value;
    await user.click(screen.getAllByRole("button", { name: "重置密码" }).at(-1) as HTMLElement);
    expect(hooks.password.mutateAsync).toHaveBeenCalledWith({ row_version: 3, password: generated });
    expect(await screen.findByText(generated)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "完成" }));
    expect(document.body.innerHTML).not.toContain(generated);
  });
});

describe("generated length follows the configured minimum", () => {
  it("never generates fewer characters than the minimum", () => {
    expect(generatePassword(20)).toHaveLength(20);
    expect(generatePassword(8)).toHaveLength(GENERATED_LENGTH);
  });
});
