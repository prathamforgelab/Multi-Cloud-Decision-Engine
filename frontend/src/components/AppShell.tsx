import React, { useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  BookOpen,
  Boxes,
  CheckCircle2,
  ChevronRight,
  CloudCog,
  FileCode2,
  FolderKanban,
  LayoutDashboard,
  LogIn,
  LogOut,
  Menu,
  Network,
  ShieldCheck,
  User,
  X,
} from "lucide-react";
import { useWorkspace } from "../context/WorkspaceContext";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard, exact: true },
  { to: "/projects", label: "Projects", icon: FolderKanban, exact: false },
  { to: "/studio", label: "Architecture Studio", icon: Network, exact: false },
  { to: "/catalogue", label: "Service Catalogue", icon: Boxes, exact: false },
  { to: "/terraform", label: "Terraform Lab", icon: FileCode2, exact: false },
  { to: "/about", label: "Research & About", icon: BookOpen, exact: false },
];

function getBreadcrumbs(pathname: string, projectName?: string): Array<{ label: string; to?: string }> {
  if (pathname === "/") return [{ label: "Overview" }];
  if (pathname === "/auth") return [{ label: "Overview", to: "/" }, { label: "Account & Session" }];
  if (pathname === "/projects") return [{ label: "Overview", to: "/" }, { label: "Projects" }];
  if (pathname.startsWith("/projects/")) {
    const parts = pathname.split("/").filter(Boolean);
    const sub = parts[2] || "intake";
    const labels: Record<string, string> = {
      intake: "Project Intake",
      analysis: "Static Analysis",
      requirements: "Requirement Review",
      results: "Recommendations",
      compare: "Compare Architectures",
      studio: "Architecture Studio",
      terraform: "Terraform Lab",
    };
    return [
      { label: "Projects", to: "/projects" },
      { label: projectName || parts[1] },
      { label: labels[sub] || sub },
    ];
  }
  if (pathname.startsWith("/studio")) return [{ label: "Overview", to: "/" }, { label: "Architecture Studio" }];
  if (pathname.startsWith("/catalogue")) return [{ label: "Overview", to: "/" }, { label: "Service Catalogue" }];
  if (pathname.startsWith("/terraform")) return [{ label: "Overview", to: "/" }, { label: "Terraform Lab" }];
  if (pathname.startsWith("/about")) return [{ label: "Overview", to: "/" }, { label: "Research & About" }];
  return [{ label: "Workspace" }];
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const {
    health,
    authUser,
    sessionKind,
    authExpiresAt,
    isAuthenticated,
    logout,
    projects,
    activeProject,
    selectProject,
    toasts,
    dismissToast,
  } = useWorkspace();

  const envBadge = import.meta.env.VITE_APP_ENV || (health?.serverless ? "DEMO / VERCEL" : "DEMO / LOCAL");
  const breadcrumbs = getBreadcrumbs(location.pathname, activeProject?.name);

  const handleProjectSwitch = async (projectId: string) => {
    if (!projectId) return;
    const loaded = await selectProject(projectId);
    if (loaded) {
      navigate(`/projects/${loaded.projectId}/analysis`);
    }
  };

  return (
    <div className="min-h-screen bg-canvas text-ink flex flex-col lg:flex-row">
      {/* Mobile Sidebar Backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/35 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Left Navigation Sidebar (clean light surface per UX spec) */}
      <aside
        aria-label="Primary navigation"
        className={`fixed inset-y-0 left-0 z-50 w-64 bg-white border-r border-line flex flex-col transition-transform duration-200 lg:static lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between px-4 py-4 border-b border-line">
          <Link to="/" className="flex items-center gap-2.5 min-w-0" onClick={() => setMobileOpen(false)}>
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-control bg-cobalt-600 text-white">
              <CloudCog className="h-5 w-5" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <p className="text-xs font-bold tracking-tight text-ink truncate">Multi-Cloud Engine</p>
              <p className="text-[11px] text-muted truncate">Explainable Decision MVP</p>
            </div>
          </Link>
          <button
            type="button"
            className="rounded-md p-1.5 text-muted hover:bg-slate-100 lg:hidden"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.exact}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-control px-3 py-2 text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-cobalt-50 text-cobalt-700 border border-cobalt-100"
                      : "text-slate-700 hover:bg-slate-100 border border-transparent"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span className="truncate">{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-line p-4 space-y-2.5 bg-slate-50/70">
          <div className="flex items-center gap-2 text-xs font-medium text-teal-700">
            <ShieldCheck className="h-4 w-4 shrink-0 text-teal-600" aria-hidden="true" />
            <span>No Deployment Mode</span>
          </div>
          <p className="text-[11px] text-muted leading-relaxed">
            Decision-support demo. No cloud resources are deployed and no imported code is executed.
          </p>
          <div className="text-[11px] text-muted font-mono pt-1 border-t border-line/70 flex items-center justify-between">
            <span>API</span>
            <span className={health?.status === "ok" ? "text-teal-700" : "text-amber-700"}>
              {health ? `${health.status.toUpperCase()} (${health.database.dialect})` : "checking..."}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Bar */}
        <header className="sticky top-0 z-30 bg-white/95 backdrop-blur border-b border-line px-4 sm:px-6 py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <button
                type="button"
                className="rounded-control border border-line p-2 text-ink hover:bg-slate-50 lg:hidden"
                onClick={() => setMobileOpen(true)}
                aria-label="Open navigation menu"
              >
                <Menu className="h-4 w-4" />
              </button>

              <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-xs sm:text-sm min-w-0">
                {breadcrumbs.map((crumb, idx) => (
                  <React.Fragment key={`${crumb.label}-${idx}`}>
                    {idx > 0 && <ChevronRight className="h-3.5 w-3.5 text-muted shrink-0" aria-hidden="true" />}
                    {crumb.to ? (
                      <Link to={crumb.to} className="text-muted hover:text-ink truncate">
                        {crumb.label}
                      </Link>
                    ) : (
                      <span className="font-semibold text-ink truncate">{crumb.label}</span>
                    )}
                  </React.Fragment>
                ))}
              </nav>
            </div>

            <div className="flex items-center gap-2.5 flex-wrap">
              {/* Project Selector */}
              <label htmlFor="top-project-select" className="sr-only">
                Active project
              </label>
              <select
                id="top-project-select"
                disabled={!isAuthenticated}
                className="rounded-control border border-line bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-ink focus:border-cobalt-600 focus:outline-none max-w-[200px] disabled:opacity-60"
                value={activeProject?.projectId || ""}
                onChange={(e) => void handleProjectSwitch(e.target.value)}
              >
                <option value="" disabled>
                  {!isAuthenticated
                    ? "Sign in to load projects"
                    : projects.length === 0
                      ? "No project loaded"
                      : "Select project..."}
                </option>
                {projects.map((p) => (
                  <option key={p.projectId} value={p.projectId}>
                    {p.name}
                  </option>
                ))}
              </select>

              <span className="inline-flex items-center gap-1.5 rounded-md border border-cobalt-100 bg-cobalt-50 px-2.5 py-1 text-[11px] font-semibold tracking-wide text-cobalt-700 font-mono">
                {envBadge}
              </span>

              {isAuthenticated && authUser ? (
                <div className="relative">
                  <button
                    type="button"
                    onClick={() => setProfileOpen((v) => !v)}
                    className="inline-flex items-center gap-1.5 rounded-control border border-line bg-white px-2.5 py-1.5 text-xs font-medium text-ink hover:bg-slate-50"
                    aria-label={authUser.isDemo ? "Demo Session" : authUser.name}
                    aria-expanded={profileOpen}
                  >
                    <User className="h-3.5 w-3.5 text-cobalt-600" aria-hidden="true" />
                    <span className="hidden sm:inline max-w-[140px] truncate">
                      {authUser.isDemo ? "Demo Session" : authUser.name}
                    </span>
                  </button>
                  {profileOpen && (
                    <div className="absolute right-0 mt-2 w-72 panel-surface p-3.5 text-xs space-y-2.5 z-50">
                      <div className="space-y-0.5">
                        <p className="font-semibold text-ink truncate">{authUser.name}</p>
                        <p className="text-muted font-mono truncate">{authUser.email}</p>
                        <p className="text-[11px] text-cobalt-700 font-medium">
                          {sessionKind === "demo" ? "Isolated Demo Workspace" : "Authenticated Account"}
                        </p>
                        {authExpiresAt && (
                          <p className="text-[11px] text-muted">
                            Session expires {new Date(authExpiresAt).toLocaleString()}
                          </p>
                        )}
                      </div>
                      <p className="text-[11px] text-muted border-t border-line pt-2">
                        Project ID: 28_CSAI_4A_14 · PSIT Kanpur. Decision-support only; no live
                        cloud deployments enabled.
                      </p>
                      <button
                        type="button"
                        onClick={() => {
                          setProfileOpen(false);
                          void logout().then(() => navigate("/"));
                        }}
                        className="btn-secondary w-full !py-1.5 text-xs"
                      >
                        <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                        Sign Out
                      </button>
                    </div>
                  )}
                </div>
              ) : (
                <Link
                  to="/auth"
                  className="inline-flex items-center gap-1.5 rounded-control border border-cobalt-200 bg-cobalt-50 px-2.5 py-1.5 text-xs font-semibold text-cobalt-700 hover:bg-cobalt-100"
                >
                  <LogIn className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Sign In</span>
                </Link>
              )}
            </div>
          </div>

          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted border-t border-line/60 pt-2">
            <span>Decision-support demo. No cloud resources are deployed.</span>
            <span>All pricing estimates are illustrative demo fixtures (effective 2026-01-15), not provider quotes.</span>
          </div>
        </header>

        {/* Main View */}
        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto space-y-6">{children}</main>
      </div>

      {/* Toast Stack */}
      <div
        aria-live="polite"
        className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-sm w-full pointer-events-none px-4 sm:px-0"
      >
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`pointer-events-auto panel-surface p-3.5 border-l-4 flex items-start justify-between gap-2 ${
              t.tone === "success"
                ? "border-l-teal-600"
                : t.tone === "error"
                  ? "border-l-crimson-600"
                  : t.tone === "warning"
                    ? "border-l-amber-600"
                    : "border-l-cobalt-600"
            }`}
          >
            <div className="flex items-start gap-2 min-w-0">
              <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5 text-cobalt-600" aria-hidden="true" />
              <div className="min-w-0">
                <p className="text-xs font-semibold text-ink">{t.title}</p>
                {t.detail && <p className="text-xs text-muted mt-0.5 break-words">{t.detail}</p>}
              </div>
            </div>
            <button
              type="button"
              onClick={() => dismissToast(t.id)}
              className="text-muted hover:text-ink p-0.5"
              aria-label="Dismiss notification"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
