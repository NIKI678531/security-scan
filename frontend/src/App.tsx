// Routes (Spec 0010 / 0011 / 0012 / 0014 / 0015). Every page needs a session; pages come from the view
// permissions in /api/me; detail pages rely on the server's 404 for out-of-scope objects. The former
// Applications page lands on Findings with the same Application filter.
import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation, useSearchParams } from "react-router-dom";

import type { PageKey } from "./api/types";
import { useAuth } from "./auth/context";
import { Shell } from "./components/Shell";
import { useI18n } from "./i18n";
import LoginPage from "./pages/LoginPage";

const OverviewPage = lazy(() => import("./pages/OverviewPage"));
const FindingsPage = lazy(() => import("./pages/FindingsPage"));
const FindingDetailPage = lazy(() => import("./pages/FindingDetailPage"));
const RunDetailPage = lazy(() => import("./pages/RunDetailPage"));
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

function homePath(home: PageKey | null): string {
  return !home || home === "overview" ? "/" : `/${home}`;
}

function RequirePage({ page, children }: { page: PageKey; children: ReactNode }) {
  const { me } = useAuth();
  if (me && !me.pages.includes(page)) return me.pages.length ? <Navigate to={homePath(me.home)} replace /> : <NotFoundPage />;
  return <>{children}</>;
}

function Home() {
  const { me } = useAuth();
  if (me && !me.pages.includes("overview")) {
    if (me.pages.length) return <Navigate to={homePath(me.home)} replace />;
    if (me.admin_console.length) return <Navigate to="/gateway" replace />;
  }
  return <OverviewPage />;
}

/** Admin console: Dashboard Admin and Admin only; without any tab it does not exist (404 page). */
function RequireConsole({ children }: { children: ReactNode }) {
  const { me } = useAuth();
  if (me && !me.admin_console.length) return <NotFoundPage />;
  return <>{children}</>;
}

/** /applications?application_id=… → /findings with the same Application filter (Spec 0014). */
function ApplicationsRedirect() {
  const [params] = useSearchParams();
  const next = new URLSearchParams();
  params.getAll("application_id").forEach((id) => next.append("application_id", id));
  const qs = next.toString();
  return <Navigate to={qs ? `/findings?${qs}` : "/findings"} replace />;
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
          <Route path="applications" element={<ApplicationsRedirect />} />
          <Route path="applications/:id" element={<ApplicationDetailPage />} />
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
              <RequireConsole>
                <GatewayPage />
              </RequireConsole>
            }
          />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
