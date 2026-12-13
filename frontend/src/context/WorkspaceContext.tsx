import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import {
  api,
  ApiError,
  getStoredAuthToken,
  setStoredAuthToken,
  setUnauthorizedListener,
} from "../lib/api";
import type {
  ArtifactBundle,
  AuthSession,
  AuthUser,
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
  authUser: AuthUser | null;
  sessionKind: "user" | "demo" | null;
  authExpiresAt: string | null;
  authChecked: boolean;
  isAuthenticated: boolean;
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
  login: (email: string, password: string) => Promise<boolean>;
  register: (name: string, email: string, password: string) => Promise<boolean>;
  startDemoSession: () => Promise<AuthSession | null>;
  logout: () => Promise<void>;
  refreshHealthAndProjects: () => Promise<void>;
  selectProject: (projectId: string) => Promise<ProjectDetail | null>;
  loadDemoProject: () => Promise<ProjectDetail | null>;
  deleteActiveOrTargetProject: (projectId: string) => Promise<boolean>;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [authUser, setAuthUser] = useState<AuthUser | null>(null);
  const [sessionKind, setSessionKind] = useState<"user" | "demo" | null>(null);
  const [authExpiresAt, setAuthExpiresAt] = useState<string | null>(null);
  const [authChecked, setAuthChecked] = useState(false);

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

  const clearWorkspaceState = useCallback(() => {
    setAuthUser(null);
    setSessionKind(null);
    setAuthExpiresAt(null);
    setProjects([]);
    setActiveProject(null);
    setLatestRecommendation(null);
    setSelectedArchitectureId(null);
    setSelectedNodeId(null);
    setSelectedEdgeId(null);
    setLatestArtifact(null);
  }, []);

  useEffect(() => {
    setUnauthorizedListener(() => {
      clearWorkspaceState();
      pushToast({
        tone: "warning",
        title: "Session expired or signed out",
        detail: "Sign in or start an isolated demo session to continue.",
      });
    });
    return () => setUnauthorizedListener(null);
  }, [clearWorkspaceState, pushToast]);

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

  const applyAuthenticatedSession = useCallback(
    async (session: AuthSession) => {
      setStoredAuthToken(session.accessToken);
      setAuthUser(session.user);
      setSessionKind(session.sessionKind);
      setAuthExpiresAt(session.expiresAt);
      setActiveProject(null);
      setLatestRecommendation(null);
      setLatestArtifact(null);
      setSelectedArchitectureId(null);
      const list = await api.listProjects();
      setProjects(list);
      if (list.length > 0) {
        await selectProject(list[0].projectId);
      }
    },
    [selectProject]
  );

  const refreshHealthAndProjects = useCallback(async () => {
    try {
      const h = await api.getHealth();
      setHealth(h);
    } catch (err) {
      if (err instanceof ApiError) {
        pushToast({ tone: "warning", title: "Backend status", detail: err.message });
      }
    }

    const token = getStoredAuthToken();
    if (!token) {
      setAuthChecked(true);
      return;
    }

    try {
      const me = await api.getMe();
      setAuthUser({
        userId: me.userId,
        email: me.email,
        name: me.name,
        isDemo: me.isDemo,
      });
      setSessionKind(me.sessionKind);
      setAuthExpiresAt(me.expiresAt);
      const list = await api.listProjects();
      setProjects(list);
      if (list.length > 0 && !activeProject) {
        await selectProject(list[0].projectId);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setStoredAuthToken(null);
        clearWorkspaceState();
      }
    } finally {
      setAuthChecked(true);
    }
  }, [activeProject, clearWorkspaceState, pushToast, selectProject]);

  useEffect(() => {
    void refreshHealthAndProjects();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const login = useCallback(
    async (email: string, password: string): Promise<boolean> => {
      setBusyAction("auth_login");
      try {
        const session = await api.login({ email, password });
        await applyAuthenticatedSession(session);
        pushToast({
          tone: "success",
          title: `Signed in as ${session.user.name}`,
          detail: "Your workspace projects are isolated to your account.",
        });
        return true;
      } catch (err) {
        const message = err instanceof ApiError ? err.message : "Sign-in failed.";
        pushToast({ tone: "error", title: "Sign-in failed", detail: message });
        return false;
      } finally {
        setBusyAction(null);
      }
    },
    [applyAuthenticatedSession, pushToast]
  );

  const register = useCallback(
    async (name: string, email: string, password: string): Promise<boolean> => {
      setBusyAction("auth_register");
      try {
        const session = await api.register({ name, email, password });
        await applyAuthenticatedSession(session);
        pushToast({
          tone: "success",
          title: "Account created",
          detail: `Signed in as ${session.user.name}.`,
        });
        return true;
      } catch (err) {
        const message = err instanceof ApiError ? err.message : "Registration failed.";
        pushToast({ tone: "error", title: "Registration failed", detail: message });
        return false;
      } finally {
        setBusyAction(null);
      }
    },
    [applyAuthenticatedSession, pushToast]
  );

  const startDemoSession = useCallback(async (): Promise<AuthSession | null> => {
    setBusyAction("auth_demo");
    try {
      const session = await api.startDemoSession();
      setStoredAuthToken(session.accessToken);
      setAuthUser(session.user);
      setSessionKind(session.sessionKind);
      setAuthExpiresAt(session.expiresAt);
      setProjects([]);
      setActiveProject(null);
      setLatestRecommendation(null);
      setLatestArtifact(null);
      setSelectedArchitectureId(null);
      return session;
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not initialize isolated demo session.";
      pushToast({ tone: "error", title: "Demo session error", detail: message });
      return null;
    } finally {
      setBusyAction(null);
    }
  }, [pushToast]);

  const logout = useCallback(async () => {
    setBusyAction("auth_logout");
    try {
      if (getStoredAuthToken()) {
        await api.logout();
      }
    } catch {
      // Clear local session state even if token already expired server-side
    } finally {
      setStoredAuthToken(null);
      clearWorkspaceState();
      setBusyAction(null);
      pushToast({
        tone: "info",
        title: "Signed out",
        detail: "Active session token revoked and local workspace cleared.",
      });
    }
  }, [clearWorkspaceState, pushToast]);

  const loadDemoProject = useCallback(async (): Promise<ProjectDetail | null> => {
    setBusyAction("loading_demo");
    try {
      if (!getStoredAuthToken() || !authUser) {
        const session = await api.startDemoSession();
        setStoredAuthToken(session.accessToken);
        setAuthUser(session.user);
        setSessionKind(session.sessionKind);
        setAuthExpiresAt(session.expiresAt);
      }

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
        detail: "Isolated demo session created; synthetic repository inspected safely without execution.",
      });
      return detail;
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Failed to seed demo project.";
      pushToast({ tone: "error", title: "Demo load failed", detail: message });
      return null;
    } finally {
      setBusyAction(null);
    }
  }, [authUser, pushToast]);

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

  const contextValue = useMemo<WorkspaceContextValue>(
    () => ({
      health,
      authUser,
      sessionKind,
      authExpiresAt,
      authChecked,
      isAuthenticated: Boolean(authUser),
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
      login,
      register,
      startDemoSession,
      logout,
      refreshHealthAndProjects,
      selectProject,
      loadDemoProject,
      deleteActiveOrTargetProject,
    }),
    [
      activeProject,
      authChecked,
      authExpiresAt,
      authUser,
      busyAction,
      deleteActiveOrTargetProject,
      dismissToast,
      health,
      latestArtifact,
      latestRecommendation,
      loadDemoProject,
      login,
      logout,
      projects,
      pushToast,
      refreshHealthAndProjects,
      register,
      selectProject,
      selectedArchitectureId,
      selectedEdgeId,
      selectedNodeId,
      sessionKind,
      startDemoSession,
      toasts,
    ]
  );

  return <WorkspaceContext.Provider value={contextValue}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error("useWorkspace must be used within WorkspaceProvider");
  }
  return ctx;
}
