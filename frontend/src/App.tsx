// Routes (Spec 0010 / 0011 / 0012). Every page needs a session; pages outside the active role's bundle go
// home; detail pages rely on the server's 404 for out-of-scope objects.
import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";

import type { PageKey } from "./api/types";
import { useAuth } from "./auth/context";
import { Shell } from "./components/Shell";
import { useI18n } from "./i18n";
import LoginPage from "./pages/LoginPage";

const OverviewPage = lazy(() => import("./pages/OverviewPage"));
const FindingsPage = lazy(() => import("./pages/FindingsPage"));
const FindingDetailPage = lazy(() => import("./pages/FindingDetailPage"));
const RunDetailPage = lazy(() => import("./pages/RunDetailPage"));
const ApplicationsPage = lazy(() => import("./pages/ApplicationsPage"));
const ApplicationDetailPage = lazy(() => import("./pages/ApplicationDetailPage"));
const ReportsPage = lazy(() => import("./pages/ReportsPage"));
const GatewayPage = lazy(() => import("./pages/GatewayPage"));
const NotFoundPage = lazy(() => import("./pages/NotFoundPage"));

function Splash({ text }: { text: string }) {
  return (
    <div className="splash" role="status">
      <span>{text}</span>
    </div>
  );
}

function RequireSession({ children }: { children: ReactNode }) {
  const { me, loading, signedOut, unavailable } = useAuth();
  const { t } = useI18n();
  const location = useLocation();
  if (unavailable) return <Splash text={t("app.unavailable")} />;
  if (loading) return <Splash text={t("app.loading")} />;
  if (signedOut || !me) {
    const next = `${location.pathname}${location.search}`;
    return <Navigate to={`/login?next=${encodeURIComponent(next)}`} replace />;
  }
  return <>{children}</>;
}

function RequirePage({ page, children }: { page: PageKey; children: ReactNode }) {
  const { me } = useAuth();
  if (me && !me.pages.includes(page)) return <Navigate to={me.home === "applications" ? "/applications" : "/"} replace />;
  return <>{children}</>;
}

function Home() {
  const { me } = useAuth();
  if (me && !me.pages.includes("overview")) return <Navigate to="/applications" replace />;
  return <OverviewPage />;
}

function RequireGateway({ children }: { children: ReactNode }) {
  const { me } = useAuth();
  if (me && !me.gateway) return <Navigate to="/" replace />;
  return <>{children}</>;
}

export function App() {
  const { t } = useI18n();
  return (
    <Suspense fallback={<Splash text={t("app.loading")} />}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          element={
            <RequireSession>
              <Shell />
            </RequireSession>
          }
        >
          <Route index element={<Home />} />
          <Route
            path="findings"
            element={
              <RequirePage page="findings">
                <FindingsPage />
              </RequirePage>
            }
          />
          <Route path="findings/runs/:id" element={<RunDetailPage />} />
          <Route path="findings/:id" element={<FindingDetailPage />} />
          <Route
            path="applications"
            element={
              <RequirePage page="applications">
                <ApplicationsPage />
              </RequirePage>
            }
          />
          <Route
            path="applications/:id"
            element={
              <RequirePage page="applications">
                <ApplicationDetailPage />
              </RequirePage>
            }
          />
          <Route
            path="reports"
            element={
              <RequirePage page="reports">
                <ReportsPage />
              </RequirePage>
            }
          />
          <Route
            path="gateway"
            element={
              <RequireGateway>
                <GatewayPage />
              </RequireGateway>
            }
          />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
