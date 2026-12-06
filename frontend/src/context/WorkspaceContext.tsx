import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, ApiError } from "../lib/api";
import type {
  ArtifactBundle,
  HealthStatus,
  ProjectDetail,
  ProjectSummary,
  RecommendationSet,
} from "../types/domain";

export interface ToastMessage {
  id: string;
  tone: "info" | "success" | "warning" | "error";
  title: string;
  detail?: string;
}

interface WorkspaceContextValue {
  health: HealthStatus | null;
  projects: ProjectSummary[];
  activeProject: ProjectDetail | null;
  latestRecommendation: RecommendationSet | null;
  selectedArchitectureId: string | null;
  selectedNodeId: string | null;
  selectedEdgeId: string | null;
  latestArtifact: ArtifactBundle | null;
  busyAction: string | null;
  toasts: ToastMessage[];
  setSelectedArchitectureId: (id: string | null) => void;
  setSelectedNodeId: React.Dispatch<React.SetStateAction<string | null>>;
  setSelectedEdgeId: React.Dispatch<React.SetStateAction<string | null>>;
  setLatestRecommendation: (rec: RecommendationSet | null) => void;
  setLatestArtifact: (art: ArtifactBundle | null) => void;
  pushToast: (toast: Omit<ToastMessage, "id">) => void;
  dismissToast: (id: string) => void;
  refreshHealthAndProjects: () => Promise<void>;
  selectProject: (projectId: string) => Promise<ProjectDetail | null>;
  loadDemoProject: () => Promise<ProjectDetail | null>;
  deleteActiveOrTargetProject: (projectId: string) => Promise<boolean>;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [activeProject, setActiveProject] = useState<ProjectDetail | null>(null);
  const [latestRecommendation, setLatestRecommendation] = useState<RecommendationSet | null>(null);
  const [selectedArchitectureId, setSelectedArchitectureId] = useState<string | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);
  const [latestArtifact, setLatestArtifact] = useState<ArtifactBundle | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const pushToast = useCallback((toast: Omit<ToastMessage, "id">) => {
    const id = `toast_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [...prev.slice(-3), { ...toast, id }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
    }, 5200);
  }, []);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const selectProject = useCallback(
    async (projectId: string): Promise<ProjectDetail | null> => {
      setBusyAction("loading_project");
      try {
        const detail = await api.getProject(projectId);
        setActiveProject(detail);
        const firstFeasible = detail.architectures.find((a) => a.feasible);
        setSelectedArchitectureId((prev) => {
          if (prev && detail.architectures.some((a) => a.architectureId === prev && a.feasible)) {
            return prev;
          }
          return firstFeasible?.architectureId || null;
        });
        setSelectedNodeId(null);
        setSelectedEdgeId(null);
        return detail;
      } catch (err) {
        const message = err instanceof ApiError ? err.message : "Failed to load project details.";
        pushToast({ tone: "error", title: "Project load failed", detail: message });
        return null;
      } finally {
        setBusyAction(null);
      }
    },
    [pushToast]
  );

  const refreshHealthAndProjects = useCallback(async () => {
    try {
      const [h, list] = await Promise.all([api.getHealth(), api.listProjects()]);
      setHealth(h);
      setProjects(list);
      if (list.length > 0 && !activeProject) {
        await selectProject(list[0].projectId);
      }
    } catch (err) {
      if (err instanceof ApiError) {
        pushToast({ tone: "warning", title: "Backend status", detail: err.message });
      }
    }
  }, [activeProject, pushToast, selectProject]);

  useEffect(() => {
    void refreshHealthAndProjects();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const loadDemoProject = useCallback(async (): Promise<ProjectDetail | null> => {
    setBusyAction("loading_demo");
    try {
      const detail = await api.loadDemoProject();
      setActiveProject(detail);
      setLatestRecommendation(null);
      setLatestArtifact(null);
      setSelectedArchitectureId(null);
      setSelectedNodeId(null);
      setSelectedEdgeId(null);
      const list = await api.listProjects();
      setProjects(list);
      pushToast({
        tone: "success",
        title: "Sample REST API Platform loaded",
        detail: "Offline synthetic repository inspected safely without code execution.",
      });
      return detail;
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Failed to seed demo project.";
      pushToast({ tone: "error", title: "Demo load failed", detail: message });
      return null;
    } finally {
      setBusyAction(null);
    }
  }, [pushToast]);

  const deleteActiveOrTargetProject = useCallback(
    async (projectId: string): Promise<boolean> => {
      setBusyAction("deleting_project");
      try {
        await api.deleteProject(projectId);
        const list = await api.listProjects();
        setProjects(list);
        if (activeProject?.projectId === projectId) {
          setActiveProject(null);
          setLatestRecommendation(null);
          setLatestArtifact(null);
          setSelectedArchitectureId(null);
          if (list.length > 0) {
            await selectProject(list[0].projectId);
          }
        }
        pushToast({
          tone: "success",
          title: "Project deleted",
          detail: "Source metadata, findings, profiles, architectures, and artifacts were removed.",
        });
        return true;
      } catch (err) {
        const message = err instanceof ApiError ? err.message : "Project deletion failed.";
        pushToast({ tone: "error", title: "Delete failed", detail: message });
        return false;
      } finally {
        setBusyAction(null);
      }
    },
    [activeProject?.projectId, pushToast, selectProject]
  );

  return (
    <WorkspaceContext.Provider
      value={{
        health,
        projects,
        activeProject,
        latestRecommendation,
        selectedArchitectureId,
        selectedNodeId,
        selectedEdgeId,
        latestArtifact,
        busyAction,
        toasts,
        setSelectedArchitectureId,
        setSelectedNodeId,
        setSelectedEdgeId,
        setLatestRecommendation,
        setLatestArtifact,
        pushToast,
        dismissToast,
        refreshHealthAndProjects,
        selectProject,
        loadDemoProject,
        deleteActiveOrTargetProject,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error("useWorkspace must be used within WorkspaceProvider");
  }
  return ctx;
}
