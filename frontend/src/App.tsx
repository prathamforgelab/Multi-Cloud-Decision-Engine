import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { WorkspaceProvider } from "./context/WorkspaceContext";
import { AppShell } from "./components/AppShell";
import { OverviewPage } from "./pages/OverviewPage";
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
        <Route path="/projects" element={<ProjectsPage />} />
        <Route path="/projects/:id/intake" element={<ProjectIntakePage />} />
        <Route path="/projects/:id/analysis" element={<StaticAnalysisPage />} />
        <Route path="/projects/:id/requirements" element={<RequirementReviewPage />} />
        <Route path="/projects/:id/results" element={<RecommendationResultsPage />} />
        <Route path="/projects/:id/compare" element={<CompareArchitecturesPage />} />
        <Route path="/projects/:id/studio/:archId?" element={<ArchitectureStudioPage />} />
        <Route path="/projects/:id/terraform/:archId?" element={<TerraformLabPage />} />
        <Route path="/studio" element={<ArchitectureStudioPage />} />
        <Route path="/catalogue" element={<ServiceCataloguePage />} />
        <Route path="/terraform" element={<TerraformLabPage />} />
        <Route path="/about" element={<ResearchAboutPage />} />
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
