import React, { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { FolderKanban, FolderPlus, Play, Trash2 } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { useWorkspace } from "../context/WorkspaceContext";
import { ConfirmModal } from "../components/ConfirmModal";
import { EmptyState, StatusBadge } from "../components/ui";
import type { InputType, ProjectSummary } from "../types/domain";

export function ProjectsPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const {
    projects,
    loadDemoProject,
    refreshHealthAndProjects,
    selectProject,
    deleteActiveOrTargetProject,
    pushToast,
    busyAction,
  } = useWorkspace();

  const [showCreate, setShowCreate] = useState(searchParams.get("create") === "1");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [inputType, setInputType] = useState<InputType>("zip");
  const [submitting, setSubmitting] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<ProjectSummary | null>(null);

  useEffect(() => {
    if (searchParams.get("create") === "1") {
      setShowCreate(true);
    }
  }, [searchParams]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (name.trim().length < 2) {
      pushToast({ tone: "warning", title: "Invalid name", detail: "Enter at least 2 characters." });
      return;
    }
    setSubmitting(true);
    try {
      const created = await api.createProject({
        name: name.trim(),
        description: description.trim(),
        inputType,
      });
      await refreshHealthAndProjects();
      await selectProject(created.projectId);
      setShowCreate(false);
      setSearchParams({});
      pushToast({ tone: "success", title: "Project created", detail: created.name });
      navigate(
        inputType === "manual"
          ? `/projects/${created.projectId}/requirements`
          : `/projects/${created.projectId}/intake`
      );
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to create project.";
      pushToast({ tone: "error", title: "Creation failed", detail: msg });
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    const ok = await deleteActiveOrTargetProject(deleteTarget.projectId);
    if (ok) {
      setDeleteTarget(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-ink">Projects</h1>
          <p className="text-sm text-muted">
            Manage analysis workspaces, load the offline sample project, or create a new intake.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            className="btn-secondary"
            onClick={async () => {
              const p = await loadDemoProject();
              if (p) navigate(`/projects/${p.projectId}/intake`);
            }}
            disabled={busyAction === "loading_demo"}
          >
            <Play className="h-4 w-4" aria-hidden="true" />
            Load Demo Project
          </button>
          <button
            type="button"
            className="btn-primary"
            onClick={() => setShowCreate((v) => !v)}
          >
            <FolderPlus className="h-4 w-4" aria-hidden="true" />
            {showCreate ? "Hide Form" : "New Project"}
          </button>
        </div>
      </div>

      {showCreate && (
        <form onSubmit={(e) => void handleCreate(e)} className="panel-surface p-5 space-y-4">
          <h2 className="text-base font-semibold text-ink">Create Decision-Support Project</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label htmlFor="new-project-name" className="block text-xs font-medium text-ink mb-1">
                Project Name *
              </label>
              <input
                id="new-project-name"
                type="text"
                required
                minLength={2}
                maxLength={160}
                className="control-input"
                placeholder="e.g., Campus Orders API"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="new-project-input" className="block text-xs font-medium text-ink mb-1">
                Intake Mode
              </label>
              <select
                id="new-project-input"
                className="control-input"
                value={inputType}
                onChange={(e) => setInputType(e.target.value as InputType)}
              >
                <option value="sample">Bundled Sample Repository</option>
                <option value="zip">ZIP Archive Upload (static inspection)</option>
                <option value="github">Read-Only GitHub Repository</option>
                <option value="manual">Manual Requirements Only</option>
              </select>
            </div>
            <div className="md:col-span-2">
              <label htmlFor="new-project-desc" className="block text-xs font-medium text-ink mb-1">
                Description
              </label>
              <textarea
                id="new-project-desc"
                rows={2}
                className="control-input"
                placeholder="Describe workload purpose or architecture goals..."
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>
          </div>
          <div className="flex items-center justify-end gap-2.5">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => {
                setShowCreate(false);
                setSearchParams({});
              }}
            >
              Cancel
            </button>
            <button type="submit" className="btn-primary" disabled={submitting}>
              {submitting ? "Creating..." : "Create & Continue"}
            </button>
          </div>
        </form>
      )}

      {projects.length === 0 ? (
        <EmptyState
          icon={<FolderKanban className="h-5 w-5" aria-hidden="true" />}
          title="No projects in workspace"
          description="Load the seeded Sample REST API Platform or create a new project to analyze a ZIP archive, read-only GitHub repository, or manual requirements."
          action={
            <button
              type="button"
              className="btn-primary"
              onClick={async () => {
                const p = await loadDemoProject();
                if (p) navigate(`/projects/${p.projectId}/intake`);
              }}
            >
              <Play className="h-4 w-4" aria-hidden="true" />
              Load Demo Project
            </button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4">
          {projects.map((proj) => (
            <article
              key={proj.projectId}
              className="panel-surface p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
            >
              <div className="space-y-1.5 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-base font-semibold text-ink">{proj.name}</h2>
                  <StatusBadge tone="neutral">{proj.inputType}</StatusBadge>
                  <StatusBadge tone={proj.latestProfileConfirmed ? "teal" : "amber"}>
                    {proj.latestProfileConfirmed
                      ? `Profile v${proj.latestProfileVersion ?? 1} Confirmed`
                      : "Profile Pending Confirmation"}
                  </StatusBadge>
                  {proj.feasibleCandidateCount > 0 && (
                    <StatusBadge tone="cobalt">
                      {proj.feasibleCandidateCount} Feasible / {proj.excludedCandidateCount} Excluded
                    </StatusBadge>
                  )}
                </div>
                <p className="text-xs text-muted">
                  {proj.description || "No description provided."}
                </p>
                <p className="text-[11px] text-muted font-mono">
                  ID: {proj.projectId} · Retention window until{" "}
                  {new Date(proj.retentionUntil).toLocaleString()}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2 shrink-0">
                <Link
                  to={`/projects/${proj.projectId}/intake`}
                  onClick={() => void selectProject(proj.projectId)}
                  className="btn-secondary !px-3 !py-1.5 text-xs"
                >
                  Intake
                </Link>
                <Link
                  to={`/projects/${proj.projectId}/analysis`}
                  onClick={() => void selectProject(proj.projectId)}
                  className="btn-secondary !px-3 !py-1.5 text-xs"
                >
                  Findings
                </Link>
                <Link
                  to={`/projects/${proj.projectId}/requirements`}
                  onClick={() => void selectProject(proj.projectId)}
                  className="btn-secondary !px-3 !py-1.5 text-xs"
                >
                  Requirements
                </Link>
                <Link
                  to={`/projects/${proj.projectId}/results`}
                  onClick={() => void selectProject(proj.projectId)}
                  className="btn-primary !px-3 !py-1.5 text-xs"
                >
                  Recommendations
                </Link>
                <button
                  type="button"
                  aria-label={`Delete ${proj.name}`}
                  className="btn-danger !px-2.5 !py-1.5 text-xs"
                  onClick={() => setDeleteTarget(proj)}
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Delete
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      <ConfirmModal
        open={Boolean(deleteTarget)}
        title={`Delete "${deleteTarget?.name || ""}"?`}
        description="This permanently removes source metadata, static findings, requirement profile versions, generated candidate graphs, and Terraform review artifacts from persistence."
        busy={busyAction === "deleting_project"}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => void handleConfirmDelete()}
      />
    </div>
  );
}
