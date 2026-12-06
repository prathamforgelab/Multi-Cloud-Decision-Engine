import React, { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  CheckCircle2,
  FileArchive,
  GitBranch,
  Lock,
  Play,
  Sliders,
  Upload,
} from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatBytes } from "../lib/format";
import { useWorkspace } from "../context/WorkspaceContext";
import { ProjectWorkflowBar } from "../components/ProjectWorkflowBar";
import { NoticeBanner, PanelSkeleton, StatusBadge } from "../components/ui";
import type { UploadCapabilities } from "../types/domain";

type IntakeTab = "sample" | "github" | "zip" | "manual";

export function ProjectIntakePage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { activeProject, selectProject, loadDemoProject, pushToast } = useWorkspace();

  const [tab, setTab] = useState<IntakeTab>("sample");
  const [loading, setLoading] = useState(false);
  const [uploadCaps, setUploadCaps] = useState<UploadCapabilities | null>(null);

  // GitHub form state
  const [ghMode, setGhMode] = useState<"sample" | "public_repo">("sample");
  const [repoUrl, setRepoUrl] = useState("");
  const [branch, setBranch] = useState("main");
  const [readOnlyToken, setReadOnlyToken] = useState("");

  // ZIP state
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [importing, setImporting] = useState(false);

  useEffect(() => {
    if (id && activeProject?.projectId !== id) {
      setLoading(true);
      void selectProject(id).finally(() => setLoading(false));
    }
  }, [id, activeProject?.projectId, selectProject]);

  useEffect(() => {
    void api.getUploadCapabilities().then(setUploadCaps).catch(() => {});
  }, []);

  useEffect(() => {
    if (activeProject?.inputType && ["sample", "github", "zip", "manual"].includes(activeProject.inputType)) {
      setTab(activeProject.inputType as IntakeTab);
    }
  }, [activeProject?.inputType]);

  if (loading || !activeProject) {
    return <PanelSkeleton lines={5} />;
  }

  const handleGithubSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setImporting(true);
    try {
      await api.importGithub(activeProject.projectId, {
        mode: ghMode,
        repoUrl: ghMode === "public_repo" ? repoUrl : undefined,
        branch,
        readOnlyToken: readOnlyToken.trim() || undefined,
      });
      await selectProject(activeProject.projectId);
      pushToast({
        tone: "success",
        title: "Read-only GitHub intake completed",
        detail: "Static findings extracted without executing repository code.",
      });
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "GitHub import failed.";
      pushToast({ tone: "error", title: "GitHub intake blocked", detail: msg });
    } finally {
      setImporting(false);
    }
  };

  const handleZipUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) {
      pushToast({ tone: "warning", title: "Select a .zip file first" });
      return;
    }
    if (!selectedFile.name.toLowerCase().endsWith(".zip")) {
      pushToast({ tone: "error", title: "Invalid file type", detail: "Only .zip files are allowed." });
      return;
    }
    const maxBytes = (uploadCaps?.maxDirectZipMB || 50) * 1024 * 1024;
    if (selectedFile.size > maxBytes) {
      pushToast({
        tone: "error",
        title: "Archive exceeds direct upload cap",
        detail: `Max direct upload here is ${uploadCaps?.maxDirectZipMB ?? 50} MB.`,
      });
      return;
    }

    setImporting(true);
    try {
      await api.importZip(activeProject.projectId, selectedFile);
      await selectProject(activeProject.projectId);
      pushToast({
        tone: "success",
        title: "ZIP archive inspected safely",
        detail: `${selectedFile.name} analyzed in memory with path-traversal and symlink checks.`,
      });
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "ZIP inspection failed.";
      pushToast({ tone: "error", title: "ZIP upload rejected", detail: msg });
    } finally {
      setImporting(false);
    }
  };

  const source = activeProject.latestSource;

  return (
    <div className="space-y-6">
      <ProjectWorkflowBar project={activeProject} activeStep="intake" />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-ink">Project Intake — {activeProject.name}</h1>
          <p className="text-sm text-muted">
            Import source manifests safely or proceed with manual requirements. Code is never executed.
          </p>
        </div>
        <div className="flex gap-2">
          <Link to={`/projects/${activeProject.projectId}/analysis`} className="btn-primary">
            Review Static Findings →
          </Link>
        </div>
      </div>

      {/* Intake Mode Tabs */}
      <div className="panel-surface p-5 space-y-5">
        <div className="flex flex-wrap gap-2 border-b border-line pb-3" role="tablist">
          {(
            [
              { key: "sample", label: "Sample Project", icon: Play },
              { key: "github", label: "GitHub Repository", icon: GitBranch },
              { key: "zip", label: "ZIP Upload", icon: FileArchive },
              { key: "manual", label: "Manual Requirements", icon: Sliders },
            ] as const
          ).map((item) => {
            const Icon = item.icon;
            const active = tab === item.key;
            return (
              <button
                key={item.key}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setTab(item.key)}
                className={`inline-flex items-center gap-2 rounded-control px-3.5 py-2 text-xs sm:text-sm font-medium transition-colors ${
                  active
                    ? "bg-cobalt-600 text-white"
                    : "bg-slate-100 text-ink hover:bg-slate-200/70"
                }`}
              >
                <Icon className="h-4 w-4" aria-hidden="true" />
                {item.label}
              </button>
            );
          })}
        </div>

        {tab === "sample" && (
          <div className="space-y-4">
            <NoticeBanner tone="success" title="Bundled Offline Sample Path (Always Available)">
              Loads the synthetic <code>Sample REST API Platform</code> repository fixture (Node.js
              Express + PostgreSQL + S3 adapter + Dockerfile + synthetic redacted secret) with zero
              external network calls or cloud credentials.
            </NoticeBanner>
            <button
              type="button"
              className="btn-primary"
              disabled={importing}
              onClick={async () => {
                setImporting(true);
                await loadDemoProject();
                setImporting(false);
              }}
            >
              <Play className="h-4 w-4" aria-hidden="true" />
              {importing ? "Re-seeding Sample..." : "Re-seed Sample Repository Analysis"}
            </button>
          </div>
        )}

        {tab === "github" && (
          <form onSubmit={(e) => void handleGithubSubmit(e)} className="space-y-4">
            <NoticeBanner tone="info" title="Read-Only GitHub Integration">
              Uses read-only repository tree &amp; raw manifest inspection only. No clone scripts or
              build commands are run, and optional tokens are never stored in browser state.
            </NoticeBanner>

            <div className="flex flex-wrap gap-3">
              <label className="inline-flex items-center gap-2 text-sm font-medium cursor-pointer">
                <input
                  type="radio"
                  name="ghMode"
                  checked={ghMode === "sample"}
                  onChange={() => setGhMode("sample")}
                />
                Bundled Sample GitHub Fixture (No token required)
              </label>
              <label className="inline-flex items-center gap-2 text-sm font-medium cursor-pointer">
                <input
                  type="radio"
                  name="ghMode"
                  checked={ghMode === "public_repo"}
                  onChange={() => setGhMode("public_repo")}
                />
                Public GitHub Repository URL
              </label>
            </div>

            {ghMode === "public_repo" && (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div className="md:col-span-2">
                  <label htmlFor="gh-repo-url" className="block text-xs font-medium text-ink mb-1">
                    Repository HTTPS URL
                  </label>
                  <input
                    id="gh-repo-url"
                    type="url"
                    required
                    className="control-input"
                    placeholder="https://github.com/owner/repo"
                    value={repoUrl}
                    onChange={(e) => setRepoUrl(e.target.value)}
                  />
                </div>
                <div>
                  <label htmlFor="gh-branch" className="block text-xs font-medium text-ink mb-1">
                    Branch
                  </label>
                  <input
                    id="gh-branch"
                    type="text"
                    className="control-input"
                    value={branch}
                    onChange={(e) => setBranch(e.target.value)}
                  />
                </div>
                <div className="md:col-span-3">
                  <label htmlFor="gh-token" className="block text-xs font-medium text-ink mb-1">
                    Optional Narrow Read-Only Token (used once per request, never saved)
                  </label>
                  <input
                    id="gh-token"
                    type="password"
                    className="control-input"
                    placeholder="Optional PAT for rate-limit relief"
                    value={readOnlyToken}
                    onChange={(e) => setReadOnlyToken(e.target.value)}
                  />
                </div>
              </div>
            )}

            <button type="submit" className="btn-primary" disabled={importing}>
              <GitBranch className="h-4 w-4" aria-hidden="true" />
              {importing ? "Inspecting Repository..." : "Run Read-Only GitHub Inspection"}
            </button>
          </form>
        )}

        {tab === "zip" && (
          <form onSubmit={(e) => void handleZipUpload(e)} className="space-y-4">
            <NoticeBanner tone="info" title="Bounded ZIP Security Safeguards">
              Enforces path-traversal rejection (<code>..</code> / absolute paths), symlink ignoring,
              no nested archive expansion, 1 MB per-file text cap, 200 MB expanded cap, and{" "}
              <strong>{uploadCaps ? `${uploadCaps.maxDirectZipMB} MB` : "50 MB"}</strong> direct
              upload cap.{" "}
              {uploadCaps && !uploadCaps.directBlobUploadEnabled && (
                <span>
                  Direct Vercel Blob large-archive upload is currently disabled (
                  <code>BLOB_READ_WRITE_TOKEN</code> not configured).
                </span>
              )}
            </NoticeBanner>

            <div className="rounded-panel border-2 border-dashed border-line bg-slate-50/60 p-6 text-center space-y-3">
              <Upload className="h-6 w-6 text-cobalt-600 mx-auto" aria-hidden="true" />
              <div>
                <label
                  htmlFor="zip-file-input"
                  className="cursor-pointer text-sm font-semibold text-cobalt-700 hover:underline"
                >
                  Choose a .zip archive
                </label>
                <input
                  id="zip-file-input"
                  type="file"
                  accept=".zip,application/zip"
                  className="sr-only"
                  onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                />
                <p className="text-xs text-muted mt-1">
                  {selectedFile
                    ? `Selected: ${selectedFile.name} (${formatBytes(selectedFile.size)})`
                    : "Only allowlisted manifest and text files are inspected in memory."}
                </p>
              </div>
              <button
                type="submit"
                className="btn-primary"
                disabled={importing || !selectedFile}
              >
                {importing ? "Inspecting Archive..." : "Validate & Inspect ZIP"}
              </button>
            </div>
          </form>
        )}

        {tab === "manual" && (
          <div className="space-y-4">
            <NoticeBanner tone="info" title="Manual Requirements Path">
              Skip repository upload and define peak RPS, storage, monthly egress, region residency,
              security requirements, and preference weights directly in the Requirement Review page.
            </NoticeBanner>
            <button
              type="button"
              className="btn-primary"
              onClick={() => navigate(`/projects/${activeProject.projectId}/requirements`)}
            >
              <Sliders className="h-4 w-4" aria-hidden="true" />
              Open Requirement Profile Editor
            </button>
          </div>
        )}
      </div>

      {/* Safety Checks & File Inventory */}
      {source && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <section className="lg:col-span-4 panel-surface p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-ink flex items-center gap-2">
                <Lock className="h-4 w-4 text-teal-600" aria-hidden="true" />
                Safety Checks
              </h2>
              <StatusBadge tone="teal">Verified</StatusBadge>
            </div>
            <div className="text-xs text-muted space-y-1 font-mono">
              <p>Kind: {source.kind}</p>
              {source.repoRef && <p className="truncate">Ref: {source.repoRef}</p>}
              {source.archiveHash && <p className="truncate">SHA-256: {source.archiveHash.slice(0, 16)}...</p>}
              <p>
                Entries: {source.fileCount} · Size: {formatBytes(source.byteSize)}
              </p>
            </div>
            <ul className="space-y-2.5 pt-2 border-t border-line">
              {source.safetyChecks.map((chk) => (
                <li key={chk.check} className="flex items-start gap-2 text-xs">
                  <CheckCircle2
                    className={`h-4 w-4 shrink-0 mt-0.5 ${
                      chk.passed ? "text-teal-600" : "text-crimson-600"
                    }`}
                    aria-hidden="true"
                  />
                  <div>
                    <p className="font-semibold text-ink">{chk.check}</p>
                    <p className="text-muted leading-relaxed">{chk.detail}</p>
                  </div>
                </li>
              ))}
            </ul>
          </section>

          <section className="lg:col-span-8 panel-surface p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-ink">Imported File Inventory</h2>
              <span className="text-xs text-muted">{source.inventory.length} items recorded</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-line text-muted">
                    <th className="py-2 pr-3 font-medium">File Path</th>
                    <th className="py-2 pr-3 font-medium">Size</th>
                    <th className="py-2 pr-3 font-medium">Status</th>
                    <th className="py-2 font-medium">Reason</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/70">
                  {source.inventory.map((item) => (
                    <tr key={item.path}>
                      <td className="py-2 pr-3 font-mono text-ink">{item.path}</td>
                      <td className="py-2 pr-3 text-muted">{formatBytes(item.sizeBytes)}</td>
                      <td className="py-2 pr-3">
                        <StatusBadge
                          tone={
                            item.status === "inspected"
                              ? "teal"
                              : item.status === "ignored"
                                ? "amber"
                                : "crimson"
                          }
                        >
                          {item.status}
                        </StatusBadge>
                      </td>
                      <td className="py-2 text-muted">{item.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
