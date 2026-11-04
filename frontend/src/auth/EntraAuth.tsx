import {
  InteractionRequiredAuthError,
  InteractionStatus,
  PublicClientApplication,
  type AccountInfo,
} from "@azure/msal-browser";
import { MsalProvider, useMsal } from "@azure/msal-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";

import { setAuthHeaderProvider } from "../api/client";
import type { ClientConfigOut } from "../api/types";
import { FullPageMessage } from "../components/States";
import { AuthContext, type AuthContextValue } from "./context";

// ------------------------------------------------------------------ Microsoft Entra ID (MSAL)

export default function EntraAuth({ config, children }: { config: ClientConfigOut; children: ReactNode }) {
  const [instance, setInstance] = useState<PublicClientApplication | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!config.entra_client_id || !config.entra_tenant_id) {
      setError("Entra sign-in is not configured for this environment.");
      return;
    }
    const pca = new PublicClientApplication({
      auth: {
        clientId: config.entra_client_id,
        authority: `https://login.microsoftonline.com/${config.entra_tenant_id}`,
        redirectUri: window.location.origin,
        postLogoutRedirectUri: window.location.origin,
        navigateToLoginRequestUrl: true,
      },
      cache: { cacheLocation: "sessionStorage" },
    });
    let cancelled = false;
    pca
      .initialize()
      .then(() => pca.handleRedirectPromise())
      .then((result) => {
        if (result?.account) pca.setActiveAccount(result.account);
        else if (!pca.getActiveAccount() && pca.getAllAccounts()[0]) pca.setActiveAccount(pca.getAllAccounts()[0]!);
        if (!cancelled) setInstance(pca);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Sign-in failed.");
      });
    return () => {
      cancelled = true;
    };
  }, [config.entra_client_id, config.entra_tenant_id]);

  if (error) return <FullPageMessage title="Sign-in problem" detail={error} />;
  if (!instance) return <FullPageMessage title="Signing in…" busy />;
  return (
    <MsalProvider instance={instance}>
      <EntraGate config={config}>{children}</EntraGate>
    </MsalProvider>
  );
}

function EntraGate({ config, children }: { config: ClientConfigOut; children: ReactNode }) {
  const { instance, accounts, inProgress } = useMsal();
  const scopes = useMemo(() => (config.entra_api_scope ? [config.entra_api_scope] : []), [config.entra_api_scope]);
  const account: AccountInfo | null = instance.getActiveAccount() ?? accounts[0] ?? null;

  useEffect(() => {
    if (!account && inProgress === InteractionStatus.None) {
      void instance.loginRedirect({ scopes });
    }
  }, [account, inProgress, instance, scopes]);

  // Installed during render (not in an effect): child queries subscribe before parent effects run.
  if (account) {
    setAuthHeaderProvider(async () => {
      try {
        const result = await instance.acquireTokenSilent({ scopes, account });
        return { Authorization: `Bearer ${result.accessToken}` };
      } catch (err) {
        if (err instanceof InteractionRequiredAuthError) {
          await instance.acquireTokenRedirect({ scopes, account });
        }
        throw err;
      }
    });
  }

  const value = useMemo<AuthContextValue>(
    () => ({
      config,
      persona: null,
      setPersona: () => undefined,
      signOut: () => void instance.logoutRedirect({ account: account ?? undefined }),
    }),
    [config, instance, account],
  );

  if (!account) return <FullPageMessage title="Redirecting to Microsoft sign-in…" busy />;
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
