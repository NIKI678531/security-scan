// Session handling (ADR 0026 / Spec 0012): every page needs a signed-in user; the requested address is
// restored after sign-in; an expired session returns to /login with a notice. Roles, permissions and data scope
// come from /api/me on every load; there is no active role to switch (Spec 0015).
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { apiPost, setHeaderProvider, setUnauthorizedHandler } from "../api/client";
import { useAuthConfig, useMe } from "../api/hooks";
import { AuthContext, type AuthValue } from "./context";

const DEV_KEY = "sscc-dev-persona";

function readSession(key: string): string | null {
  try {
    return window.sessionStorage.getItem(key);
  } catch {
    return null;
  }
}


export function AuthProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const config = useAuthConfig();
  const onLogin = location.pathname === "/login";

  useEffect(() => {
    setHeaderProvider(() => {
      const headers: Record<string, string> = {};
      if (config.data?.raw_mode === "dev") headers["X-SSCC-Dev-User"] = readSession(DEV_KEY) ?? "dashboard-admin";
      return headers;
    });
  }, [config.data]);

  const me = useMe(config.isSuccess && !onLogin);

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

  const signOut = useCallback(async () => {
    try {
      await apiPost("/api/auth/logout");
    } finally {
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
      signOut,
      refresh,
    }),
    [config.data, config.isPending, config.isError, config.error, me.data, me.isPending, me.fetchStatus, me.isError, signOut, refresh],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
