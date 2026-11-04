import { createContext, useContext } from "react";

import type { ClientConfigOut } from "../api/types";

export interface AuthContextValue {
  config: ClientConfigOut;
  persona: string | null;
  setPersona: (key: string) => void;
  signOut: () => void;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside <AuthProvider>");
  return value;
}
