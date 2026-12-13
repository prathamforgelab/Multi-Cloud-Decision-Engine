import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { WorkspaceProvider } from "./context/WorkspaceContext";
import { AppShell } from "./components/AppShell";
import { AuthGate } from "./components/AuthGate";
import { OverviewPage } from "./pages/OverviewPage";
import { AuthPage } from "./pages/AuthPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { ProjectIntakePage } from "./pages/ProjectIntakePage";
import { StaticAnalysisPage } from "./pages/StaticAnalysisPage";
import { RequirementReviewPage } from "./pages/RequirementReviewPage";
import { RecommendationResultsPage } from "./pages/RecommendationResultsPage";
import { CompareArchitecturesPage } from "./pages/CompareArchitecturesPage";
import { ArchitectureStudioPage } from "./pages/ArchitectureStudioPage";
import { TerraformLabPage } from "./pages/TerraformLabPage";
import { ServiceCataloguePage } from "./pages/ServiceCataloguePage";
import { ResearchAboutPage } from "./pages/ResearchAboutPage";

export function AppRoutes() {
  return (
    <AppShell>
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
