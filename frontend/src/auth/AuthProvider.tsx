import { useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useCallback, useMemo, useState, type ReactNode } from "react";

import { setAuthHeaderProvider } from "../api/client";
import { useClientConfig } from "../api/hooks";
import type { ClientConfigOut } from "../api/types";
import { FullPageMessage } from "../components/States";
import { AuthContext, type AuthContextValue } from "./context";

// MSAL is only downloaded when the deployment actually uses Entra ID.
const EntraAuth = lazy(() => import("./EntraAuth"));

const PERSONA_STORAGE_KEY = "sscc.devPersona";
export const DEV_HEADER = "X-SSCC-Dev-User";

export function AuthProvider({ children }: { children: ReactNode }) {
  const config = useClientConfig();

  if (config.isPending) return <FullPageMessage title="Loading configuration…" busy />;
  if (config.isError)
    return (
      <FullPageMessage
        title="SSCC is unavailable"
        detail={`The API could not be reached (${config.error.message}). Try again shortly or contact Platform/IT.`}
      />
    );

  if (config.data.auth_mode === "none") {
    return <AnonymousAuth config={config.data}>{children}</AnonymousAuth>;
  }

  return config.data.auth_mode === "entra" ? (
    <Suspense fallback={<FullPageMessage title="Signing in…" busy />}>
      <EntraAuth config={config.data}>{children}</EntraAuth>
    </Suspense>
  ) : (
    <DevAuth config={config.data}>{children}</DevAuth>
  );
}

function AnonymousAuth({ config, children }: { config: ClientConfigOut; children: ReactNode }) {
  setAuthHeaderProvider(async () => ({}));
  const value = useMemo<AuthContextValue>(
    () => ({ config, persona: null, setPersona: () => undefined, signOut: () => undefined }),
    [config],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// ------------------------------------------------------------------ dev personas (dev/test only)

function DevAuth({ config, children }: { config: ClientConfigOut; children: ReactNode }) {
  const client = useQueryClient();
  const initial = useMemo(() => {
    const stored = window.localStorage.getItem(PERSONA_STORAGE_KEY);
    const known = config.dev_personas.map((p) => p.key);
    if (stored && known.includes(stored)) return stored;
    return known[0] ?? null;
  }, [config.dev_personas]);
  const [persona, setPersonaState] = useState<string | null>(initial);

  // Install the header provider synchronously so the very first query already carries the persona.
  setAuthHeaderProvider(async (): Promise<Record<string, string>> => (persona ? { [DEV_HEADER]: persona } : {}));

  const setPersona = useCallback(
    (key: string) => {
      window.localStorage.setItem(PERSONA_STORAGE_KEY, key);
      setPersonaState(key);
      setAuthHeaderProvider(async () => ({ [DEV_HEADER]: key }));
      // Everything visible is scoped by role: drop every cached response.
      client.removeQueries({ predicate: (query) => query.queryKey[0] !== "config" });
    },
    [client],
  );

  const value = useMemo<AuthContextValue>(
    () => ({ config, persona, setPersona, signOut: () => window.localStorage.removeItem(PERSONA_STORAGE_KEY) }),
    [config, persona, setPersona],
  );

  if (!persona)
    return <FullPageMessage title="No dev personas configured" detail="The API returned no dev personas." />;
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

