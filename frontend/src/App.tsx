import { lazy, Suspense } from "react";
import { Navigate, Route, Routes, useLocation, useParams } from "react-router-dom";

import { Layout } from "./components/Layout";
import { BlockSkeleton } from "./components/States";
import { runLink } from "./lib/links";
import { OverviewPage } from "./pages/OverviewPage";

const ScanRunDetailPage = lazy(() => import("./pages/ScanRunDetailPage"));
const FindingsPage = lazy(() => import("./pages/FindingsPage"));
const FindingDetailPage = lazy(() => import("./pages/FindingDetailPage"));
const ApplicationsPage = lazy(() => import("./pages/ApplicationsPage"));
const ApplicationDetailPage = lazy(() => import("./pages/ApplicationDetailPage"));
const ReportsPage = lazy(() => import("./pages/ReportsPage"));
const NotFoundPage = lazy(() => import("./pages/NotFoundPage"));

/** Old Scan Run bookmarks keep working (ADR 0013). */
function LegacyRunRedirect() {
  const { id = "" } = useParams();
  const runId = Number(id);
  return <Navigate to={Number.isSafeInteger(runId) && runId > 0 ? runLink(runId) : "/findings"} replace />;
}

function LegacyRunsRedirect() {
  const { search } = useLocation();
  return <Navigate to={`/findings${search}`} replace />;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<OverviewPage />} />
        <Route path="findings" element={<FindingsPage />} />
        <Route path="findings/runs/:id" element={<ScanRunDetailPage />} />
        <Route path="findings/:id" element={<FindingDetailPage />} />
        <Route path="scan-runs" element={<LegacyRunsRedirect />} />
        <Route path="scan-runs/:id" element={<LegacyRunRedirect />} />
        <Route path="applications" element={<ApplicationsPage />} />
        <Route path="applications/:id" element={<ApplicationDetailPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

export function App() {
  return (
    <Suspense fallback={<BlockSkeleton height={240} />}>
      <AppRoutes />
    </Suspense>
  );
}
