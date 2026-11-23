// Session context shared by the app; the provider that fills it lives in ./AuthProvider.
import { createContext, useContext } from "react";

import type { AuthConfig, Me, Role } from "../api/types";

export type Notice = "out" | "expired" | "disabled" | null;

export interface AuthValue {
  config: AuthConfig | null;
  me: Me | null;
  loading: boolean;
  signedOut: boolean;
  /** Error text when the API cannot be reached at all. */
  unavailable: string | null;
  switchRole: (role: Role) => Promise<void>;
  signOut: () => Promise<void>;
  refresh: () => Promise<void>;
}

export const AuthContext = createContext<AuthValue | null>(null);

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth outside AuthProvider");
  return value;
}

export function useMeRequired(): Me {
  const { me } = useAuth();
  if (!me) throw new Error("signed-in user expected");
  return me;
}
