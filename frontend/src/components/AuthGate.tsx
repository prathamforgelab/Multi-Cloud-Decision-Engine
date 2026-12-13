import React from "react";
import { useWorkspace } from "../context/WorkspaceContext";
import { PanelSkeleton } from "./ui";
import { AuthPage } from "../pages/AuthPage";

export function AuthGate({ children }: { children: React.ReactNode }) {
  const { authChecked, isAuthenticated } = useWorkspace();

  if (!authChecked) {
    return <PanelSkeleton lines={5} />;
  }

  if (!isAuthenticated) {
    return <AuthPage embedded />;
  }

  return <>{children}</>;
}
