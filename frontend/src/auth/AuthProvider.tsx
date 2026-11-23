// Session handling (ADR 0026 / Spec 0012): every page needs a signed-in user; the requested address is
// restored after sign-in; an expired session returns to /login with a notice. The active role of a
// multi-role user travels as a header and is validated by the server (Spec 0010).
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { apiPost, setHeaderProvider, setUnauthorizedHandler } from "../api/client";
import { useAuthConfig, useMe } from "../api/hooks";
import type { Me, Role } from "../api/types";
import { AuthContext, type AuthValue } from "./context";

const ROLE_KEY = "sscc-role";
const DEV_KEY = "sscc-dev-persona";

function readSession(key: string): string | null {
  try {
    return window.sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeSession(key: string, value: string | null): void {
  try {
    if (value === null) window.sessionStorage.removeItem(key);
    else window.sessionStorage.setItem(key, value);
  } catch {
    // storage unavailable: the role lasts for this page only
  }
}


export function AuthProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const config = useAuthConfig();
  const [role, setRole] = useState<string | null>(readSession(ROLE_KEY));
  const onLogin = location.pathname === "/login";

  useEffect(() => {
    setHeaderProvider(() => {
      const headers: Record<string, string> = {};
      const active = readSession(ROLE_KEY);
      if (active) headers["X-SSCC-Role"] = active;
      if (config.data?.raw_mode === "dev") headers["X-SSCC-Dev-User"] = readSession(DEV_KEY) ?? "dashboard-admin";
      return headers;
    });
  }, [config.data]);

  const me = useMe(config.isSuccess && !onLogin, role);

  useEffect(() => {
    setUnauthorizedHandler((detail) => {
      if (window.location.pathname === "/login") return;
      client.removeQueries({ predicate: (q) => q.queryKey[0] !== "auth-config" });
      const next = `${window.location.pathname}${window.location.search}`;
      const notice = detail === "session_expired" ? "&notice=expired" : detail === "account_disabled" ? "&notice=disabled" : "";
      navigate(`/login?next=${encodeURIComponent(next)}${notice}`, { replace: true });
    });
    return () => setUnauthorizedHandler(null);
  }, [client, navigate]);

  const switchRole = useCallback(
    async (next: Role) => {
      await apiPost<Me>("/api/me/active-role", { role: next });
      writeSession(ROLE_KEY, next);
      setRole(next);
      client.removeQueries({ predicate: (q) => !["auth-config"].includes(String(q.queryKey[0])) });
    },
    [client],
  );

  const signOut = useCallback(async () => {
    try {
      await apiPost("/api/auth/logout");
    } finally {
      writeSession(ROLE_KEY, null);
      setRole(null);
      client.clear();
      navigate("/login?notice=out", { replace: true });
    }
  }, [client, navigate]);

  const refresh = useCallback(async () => {
    await client.invalidateQueries({ queryKey: ["me"] });
  }, [client]);

  const value = useMemo<AuthValue>(
    () => ({
      config: config.data ?? null,
      me: me.data ?? null,
      loading: config.isPending || (me.isPending && me.fetchStatus !== "idle"),
      signedOut: me.isError,
      unavailable: config.isError ? config.error.message : null,
      switchRole,
      signOut,
      refresh,
    }),
    [config.data, config.isPending, config.isError, config.error, me.data, me.isPending, me.fetchStatus, me.isError, switchRole, signOut, refresh],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
