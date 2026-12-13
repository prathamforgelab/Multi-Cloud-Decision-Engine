import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { WorkspaceProvider } from "./context/WorkspaceContext";
import { AppShell } from "./components/AppShell";
import { AuthGate } from "./components/AuthGate";
import { PanelSkeleton } from "./components/ui";
import { OverviewPage } from "./pages/OverviewPage";
import { AuthPage } from "./pages/AuthPage";

const ProjectsPage = lazy(() =>
  import("./pages/ProjectsPage").then((m) => ({ default: m.ProjectsPage }))
);
const ProjectIntakePage = lazy(() =>
  import("./pages/ProjectIntakePage").then((m) => ({ default: m.ProjectIntakePage }))
);
const StaticAnalysisPage = lazy(() =>
  import("./pages/StaticAnalysisPage").then((m) => ({ default: m.StaticAnalysisPage }))
);
const RequirementReviewPage = lazy(() =>
  import("./pages/RequirementReviewPage").then((m) => ({ default: m.RequirementReviewPage }))
);
const RecommendationResultsPage = lazy(() =>
  import("./pages/RecommendationResultsPage").then((m) => ({ default: m.RecommendationResultsPage }))
);
const CompareArchitecturesPage = lazy(() =>
  import("./pages/CompareArchitecturesPage").then((m) => ({ default: m.CompareArchitecturesPage }))
);
const ArchitectureStudioPage = lazy(() =>
  import("./pages/ArchitectureStudioPage").then((m) => ({ default: m.ArchitectureStudioPage }))
);
const TerraformLabPage = lazy(() =>
  import("./pages/TerraformLabPage").then((m) => ({ default: m.TerraformLabPage }))
);
const ServiceCataloguePage = lazy(() =>
  import("./pages/ServiceCataloguePage").then((m) => ({ default: m.ServiceCataloguePage }))
);
const ResearchAboutPage = lazy(() =>
  import("./pages/ResearchAboutPage").then((m) => ({ default: m.ResearchAboutPage }))
);

export function AppRoutes() {
  return (
    <AppShell>
      <Suspense fallback={<PanelSkeleton lines={6} />}>
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/auth" element={<AuthPage />} />
          <Route path="/catalogue" element={<ServiceCataloguePage />} />
          <Route path="/about" element={<ResearchAboutPage />} />
          <Route
            path="/projects"
            element={
              <AuthGate>
                <ProjectsPage />
              </AuthGate>
            }
          />
          <Route
            path="/projects/:id/intake"
            element={
              <AuthGate>
                <ProjectIntakePage />
              </AuthGate>
            }
          />
          <Route
            path="/projects/:id/analysis"
            element={
              <AuthGate>
                <StaticAnalysisPage />
              </AuthGate>
            }
          />
          <Route
            path="/projects/:id/requirements"
            element={
              <AuthGate>
                <RequirementReviewPage />
              </AuthGate>
            }
          />
          <Route
            path="/projects/:id/results"
            element={
              <AuthGate>
                <RecommendationResultsPage />
              </AuthGate>
            }
          />
          <Route
            path="/projects/:id/compare"
            element={
              <AuthGate>
                <CompareArchitecturesPage />
              </AuthGate>
            }
          />
          <Route
            path="/projects/:id/studio/:archId?"
            element={
              <AuthGate>
                <ArchitectureStudioPage />
              </AuthGate>
            }
          />
          <Route
            path="/projects/:id/terraform/:archId?"
            element={
              <AuthGate>
                <TerraformLabPage />
              </AuthGate>
            }
          />
          <Route
            path="/studio"
            element={
              <AuthGate>
                <ArchitectureStudioPage />
              </AuthGate>
            }
          />
          <Route
            path="/terraform"
            element={
              <AuthGate>
                <TerraformLabPage />
              </AuthGate>
            }
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </AppShell>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <WorkspaceProvider>
        <AppRoutes />
      </WorkspaceProvider>
    </BrowserRouter>
  );
}
