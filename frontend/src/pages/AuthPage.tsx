import React, { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { Lock, LogIn, Play, ShieldCheck, UserPlus } from "lucide-react";
import { useWorkspace } from "../context/WorkspaceContext";
import { NoticeBanner, StatusBadge } from "../components/ui";

export function AuthPage({ embedded = false }: { embedded?: boolean }) {
  const navigate = useNavigate();
  const location = useLocation();
  const { login, register, loadDemoProject, busyAction, isAuthenticated } = useWorkspace();

  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const targetAfterAuth =
    (location.state as { from?: string } | null)?.from || (embedded ? null : "/projects");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);

    if (mode === "register") {
      if (name.trim().length < 2) {
        setFormError("Enter a full name with at least 2 characters.");
        return;
      }
      if (password.length < 8 || !/[A-Za-z]/.test(password) || !/\d/.test(password)) {
        setFormError("Password must be at least 8 characters and include a letter and a digit.");
        return;
      }
      const ok = await register(name.trim(), email.trim(), password);
      if (ok && targetAfterAuth) {
        navigate(targetAfterAuth, { replace: true });
      }
    } else {
      const ok = await login(email.trim(), password);
      if (ok && targetAfterAuth) {
        navigate(targetAfterAuth, { replace: true });
      }
    }
  };

  const handleStartIsolatedDemo = async () => {
    setFormError(null);
    const loaded = await loadDemoProject();
    if (loaded && !embedded) {
      navigate(`/projects/${loaded.projectId}/intake`, { replace: true });
    }
  };

  const busy =
    busyAction === "auth_login" ||
    busyAction === "auth_register" ||
    busyAction === "loading_demo";

  return (
    <div className="max-w-xl mx-auto space-y-6 py-4">
      <div className="panel-surface p-6 sm:p-8 space-y-5">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge tone="cobalt">
              <Lock className="h-3 w-3" aria-hidden="true" />
              Workspace Access Control
            </StatusBadge>
            <StatusBadge tone="teal">
              <ShieldCheck className="h-3 w-3" aria-hidden="true" />
              User-Isolated Projects
            </StatusBadge>
          </div>
          <h1 className="text-xl font-bold text-ink">
            {mode === "login" ? "Sign In to Decision Engine" : "Create Workspace Account"}
          </h1>
          <p className="text-xs sm:text-sm text-muted leading-relaxed">
            Projects, static analysis findings, requirement profiles, and Terraform artifacts are
            strictly isolated per user account or isolated guest demo session.
          </p>
        </div>

        {isAuthenticated && !embedded && (
          <NoticeBanner tone="success" title="Already Signed In">
            You currently have an active workspace session. Signing in or registering below will
            switch accounts cleanly.
          </NoticeBanner>
        )}

        {/* Mode Switcher */}
        <div className="grid grid-cols-2 gap-2 rounded-control bg-slate-100 p-1" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={mode === "login"}
            onClick={() => {
              setMode("login");
              setFormError(null);
            }}
            className={`rounded-md py-2 text-xs font-semibold transition-colors ${
              mode === "login" ? "bg-white text-ink shadow-sm" : "text-muted hover:text-ink"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "register"}
            onClick={() => {
              setMode("register");
              setFormError(null);
            }}
            className={`rounded-md py-2 text-xs font-semibold transition-colors ${
              mode === "register" ? "bg-white text-ink shadow-sm" : "text-muted hover:text-ink"
            }`}
          >
            Create Account
          </button>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          {mode === "register" && (
            <div>
              <label htmlFor="auth-name" className="block text-xs font-medium text-ink mb-1">
                Full Name
              </label>
              <input
                id="auth-name"
                type="text"
                required
                minLength={2}
                maxLength={120}
                autoComplete="name"
                className="control-input"
                placeholder="e.g., Pratham Gupta"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
          )}

          <div>
            <label htmlFor="auth-email" className="block text-xs font-medium text-ink mb-1">
              Email Address
            </label>
            <input
              id="auth-email"
              type="email"
              required
              autoComplete="email"
              className="control-input"
              placeholder="you@example.edu"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>

          <div>
            <label htmlFor="auth-password" className="block text-xs font-medium text-ink mb-1">
              Password
            </label>
            <input
              id="auth-password"
              type="password"
              required
              minLength={mode === "register" ? 8 : 1}
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              className="control-input"
              placeholder={
                mode === "register" ? "Min 8 chars, include letter and number" : "Enter password"
              }
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          {formError && (
            <NoticeBanner tone="danger" title="Validation Error">
              {formError}
            </NoticeBanner>
          )}

          <button type="submit" className="btn-primary w-full" disabled={busy}>
            {mode === "login" ? (
              <>
                <LogIn className="h-4 w-4" aria-hidden="true" />
                {busyAction === "auth_login" ? "Signing In..." : "Sign In"}
              </>
            ) : (
              <>
                <UserPlus className="h-4 w-4" aria-hidden="true" />
                {busyAction === "auth_register" ? "Creating Account..." : "Create Account"}
              </>
            )}
          </button>
        </form>

        <div className="relative py-1">
          <div className="absolute inset-0 flex items-center" aria-hidden="true">
            <div className="w-full border-t border-line" />
          </div>
          <div className="relative flex justify-center text-[11px] uppercase tracking-wider">
            <span className="bg-surface px-2 text-muted">Or try without registration</span>
          </div>
        </div>

        <div className="rounded-control border border-line bg-slate-50/70 p-4 space-y-2.5">
          <p className="text-xs text-muted leading-relaxed">
            Start a private, isolated guest demo session loaded with the{" "}
            <strong className="text-ink">Sample REST API Platform</strong>. Other visitors cannot
            see or modify your demo workspace.
          </p>
          <button
            type="button"
            className="btn-secondary w-full"
            disabled={busy}
            onClick={() => void handleStartIsolatedDemo()}
          >
            <Play className="h-4 w-4 text-cobalt-600" aria-hidden="true" />
            {busyAction === "loading_demo"
              ? "Starting Isolated Demo..."
              : "Start Isolated Demo Session"}
          </button>
        </div>
      </div>
    </div>
  );
}
