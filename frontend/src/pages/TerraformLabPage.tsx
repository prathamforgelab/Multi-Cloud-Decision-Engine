import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CheckCircle2, Copy, Download, FileCode2, ShieldCheck, XCircle } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { useWorkspace } from "../context/WorkspaceContext";
import { ProjectWorkflowBar } from "../components/ProjectWorkflowBar";
import { EmptyState, NoticeBanner, PanelSkeleton, ProviderBadge, StatusBadge } from "../components/ui";
import type { ArtifactBundle } from "../types/domain";

export function TerraformLabPage() {
  const { id, archId } = useParams<{ id?: string; archId?: string }>();
  const {
    activeProject,
    selectedArchitectureId,
    latestArtifact,
    setSelectedArchitectureId,
    setLatestArtifact,
    selectProject,
    pushToast,
  } = useWorkspace();

  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [projectSlug, setProjectSlug] = useState("multicloud-demo-api");
  const [activeFile, setActiveFile] = useState<string>("main.tf");
  const [artifact, setArtifact] = useState<ArtifactBundle | null>(latestArtifact);

  useEffect(() => {
    if (id && activeProject?.projectId !== id) {
      setLoading(true);
      void selectProject(id).finally(() => setLoading(false));
    }
  }, [id, activeProject?.projectId, selectProject]);

  const feasible = (activeProject?.architectures || []).filter((a) => a.feasible);
  const effectiveArchId = archId || selectedArchitectureId || feasible[0]?.architectureId || null;
  const selectedCandidate = feasible.find((a) => a.architectureId === effectiveArchId) || null;

  useEffect(() => {
    if (effectiveArchId) {
      setSelectedArchitectureId(effectiveArchId);
    }
  }, [effectiveArchId, setSelectedArchitectureId]);

  useEffect(() => {
    if (latestArtifact && latestArtifact.architectureId === effectiveArchId) {
      setArtifact(latestArtifact);
    } else {
      setArtifact(null);
    }
  }, [effectiveArchId, latestArtifact]);

  const handleDownloadZip = async () => {
    if (!artifact || downloading) return;
    setDownloading(true);
    try {
      await api.downloadArtifactZip(artifact.artifactId, `${projectSlug}-terraform-review-only.zip`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Could not download Terraform ZIP bundle.";
      pushToast({ tone: "error", title: "Download failed", detail: msg });
    } finally {
      setDownloading(false);
    }
  };

  const handleGenerate = async () => {
    if (!effectiveArchId) return;
    if (!/^[a-z][a-z0-9-]{2,32}$/.test(projectSlug)) {
      pushToast({
        tone: "error",
        title: "Invalid project slug",
        detail: "Use 3–33 lowercase letters, digits, or hyphens starting with a letter.",
      });
      return;
    }
    setGenerating(true);
    try {
      const generated = await api.generateTerraform(effectiveArchId, projectSlug);
      setArtifact(generated);
      setLatestArtifact(generated);
      const firstFile = Object.keys(generated.files)[0] || "main.tf";
      setActiveFile(generated.files["main.tf"] ? "main.tf" : firstFile);
      pushToast({
        tone: generated.supported ? "success" : "warning",
        title: generated.supported ? "Review-only Terraform generated" : "Unsupported pattern",
        detail: generated.validationReport.cliStatusMessage,
      });
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Terraform generation failed.";
      pushToast({ tone: "error", title: "Generation error", detail: msg });
    } finally {
      setGenerating(false);
    }
  };

  if (loading) {
    return <PanelSkeleton lines={6} />;
  }

  if (!activeProject || feasible.length === 0) {
    return (
      <div className="space-y-6">
        {activeProject && <ProjectWorkflowBar project={activeProject} activeStep="terraform" />}
        <EmptyState
          icon={<FileCode2 className="h-5 w-5" aria-hidden="true" />}
          title="No candidate architecture selected for Terraform Lab"
          description="Load the Sample REST API Platform, confirm requirements, and generate candidate recommendations first."
          action={
            <Link to={activeProject ? `/projects/${activeProject.projectId}/results` : "/"} className="btn-primary">
              {activeProject ? "Go to Recommendations" : "Go to Overview"}
            </Link>
          }
        />
      </div>
    );
  }

  const fileNames = artifact ? Object.keys(artifact.files) : [];
  const activeContent = artifact?.files[activeFile] || "";

  return (
    <div className="space-y-6">
      <ProjectWorkflowBar project={activeProject} activeStep="terraform" />

      <NoticeBanner tone="warning" title="Review only — no plan/apply/deployment.">
        Generated HCL uses allowlisted templates and strictly validated variables only. Cloud
        credentials are never accepted, and <code>terraform plan</code> / <code>apply</code> are
        never executed. Valid syntax is not proof of production readiness.
      </NoticeBanner>

      {/* Controls */}
      <section className="panel-surface p-5 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-4 items-end">
          <div className="md:col-span-5">
            <label htmlFor="tf-arch-select" className="block text-xs font-medium text-ink mb-1">
              Selected Feasible Architecture
            </label>
            <select
              id="tf-arch-select"
              className="control-input"
              value={effectiveArchId || ""}
              onChange={(e) => {
                setSelectedArchitectureId(e.target.value);
                setArtifact(null);
              }}
            >
              {feasible.map((a) => (
                <option key={a.architectureId} value={a.architectureId}>
                  #{a.rankPosition} {a.name} ({a.patternId || "unsupported"})
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-4">
            <label htmlFor="tf-slug" className="block text-xs font-medium text-ink mb-1">
              Validated Project Slug (<code>^[a-z][a-z0-9-]&#123;2,32&#125;$</code>)
            </label>
            <input
              id="tf-slug"
              type="text"
              className="control-input font-mono"
              value={projectSlug}
              onChange={(e) => setProjectSlug(e.target.value.toLowerCase())}
            />
          </div>

          <div className="md:col-span-3 flex gap-2">
            <button
              type="button"
              className="btn-primary w-full"
              disabled={generating || !effectiveArchId}
              onClick={() => void handleGenerate()}
            >
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              {generating ? "Generating..." : "Generate & Validate"}
            </button>
          </div>
        </div>

        {selectedCandidate && (
          <div className="flex flex-wrap items-center gap-2 text-xs pt-2 border-t border-line">
            {selectedCandidate.providers.map((p) => (
              <ProviderBadge key={p} provider={p} />
            ))}
            <StatusBadge tone={selectedCandidate.patternId ? "teal" : "amber"}>
              Pattern ID: {selectedCandidate.patternId || "Unsupported in curated subset v1"}
            </StatusBadge>
          </div>
        )}
      </section>

      {artifact && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* File Tree & Preview */}
          <div className="lg:col-span-8 panel-surface overflow-hidden">
            {!artifact.supported ? (
              <div className="p-6 space-y-3">
                <StatusBadge tone="amber">Unsupported Pattern</StatusBadge>
                <h2 className="text-base font-semibold text-ink">
                  No Terraform files generated for {artifact.patternId}
                </h2>
                <ul className="list-disc pl-5 text-sm text-muted space-y-1">
                  {artifact.unsupportedReasons.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-12">
                {/* File Tree */}
                <div className="md:col-span-4 border-b md:border-b-0 md:border-r border-line bg-slate-50/70 p-3 space-y-2">
                  <p className="text-xs font-semibold uppercase tracking-wider text-muted px-2">
                    Bundle Files
                  </p>
                  <ul className="space-y-1">
                    {fileNames.map((fname) => (
                      <li key={fname}>
                        <button
                          type="button"
                          onClick={() => setActiveFile(fname)}
                          className={`w-full text-left rounded-control px-3 py-2 text-xs font-mono transition-colors ${
                            activeFile === fname
                              ? "bg-cobalt-600 text-white font-semibold"
                              : "text-ink hover:bg-slate-200/60"
                          }`}
                        >
                          {fname}
                        </button>
                      </li>
                    ))}
                  </ul>
                  <div className="pt-3 border-t border-line px-2 space-y-2">
                    <a
                      href={api.getArtifactDownloadUrl(artifact.artifactId)}
                      download={`${projectSlug}-terraform-review-only.zip`}
                      aria-disabled={downloading}
                      onClick={(e) => {
                        e.preventDefault();
                        void handleDownloadZip();
                      }}
                      className="btn-primary w-full !py-2 text-xs"
                    >
                      <Download className="h-3.5 w-3.5" aria-hidden="true" />
                      {downloading ? "Downloading ZIP..." : "Download ZIP Bundle"}
                    </a>
                    <p className="text-[10px] font-mono text-muted break-all">
                      SHA-256: {artifact.checksum.slice(0, 20)}...
                    </p>
                  </div>
                </div>

                {/* Code Viewer */}
                <div className="md:col-span-8 flex flex-col min-w-0">
                  <div className="flex items-center justify-between px-4 py-2.5 border-b border-line bg-white">
                    <span className="font-mono text-xs font-semibold text-ink">{activeFile}</span>
                    <button
                      type="button"
                      className="btn-secondary !px-2.5 !py-1 text-xs"
                      onClick={() => {
                        void navigator.clipboard?.writeText(activeContent);
                        pushToast({ tone: "info", title: `Copied ${activeFile}` });
                      }}
                    >
                      <Copy className="h-3 w-3" aria-hidden="true" />
                      Copy
                    </button>
                  </div>
                  <pre className="bg-slate-950 text-slate-100 p-4 text-xs font-mono overflow-x-auto max-h-[460px] leading-relaxed">
                    {activeContent}
                  </pre>
                </div>
              </div>
            )}
          </div>

          {/* Validation Report */}
          <aside className="lg:col-span-4 panel-surface p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-ink">Validation Report</h2>
              <StatusBadge
                tone={
                  artifact.validationReport.result.startsWith("passed")
                    ? "teal"
                    : artifact.validationReport.result === "unsupported"
                      ? "amber"
                      : "crimson"
                }
              >
                {artifact.validationReport.result}
              </StatusBadge>
            </div>

            <NoticeBanner
              tone={artifact.validationReport.cliExecuted ? "success" : "info"}
              title={
                artifact.validationReport.cliExecuted
                  ? "Terraform CLI Check Ran (fmt only)"
                  : "Static Template Checks Only"
              }
            >
              {artifact.validationReport.cliStatusMessage}
            </NoticeBanner>

            <ul className="space-y-2.5">
              {artifact.validationReport.checks.map((chk) => (
                <li key={chk.checkId} className="flex items-start gap-2 text-xs">
                  {chk.status === "passed" ? (
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-teal-600 mt-0.5" aria-hidden="true" />
                  ) : chk.status === "failed" ? (
                    <XCircle className="h-4 w-4 shrink-0 text-crimson-600 mt-0.5" aria-hidden="true" />
                  ) : (
                    <ShieldCheck className="h-4 w-4 shrink-0 text-amber-600 mt-0.5" aria-hidden="true" />
                  )}
                  <div>
                    <p className="font-semibold text-ink">{chk.name}</p>
                    <p className="text-muted leading-relaxed">{chk.detail}</p>
                  </div>
                </li>
              ))}
            </ul>

            <p className="text-[11px] font-mono text-muted border-t border-line pt-3">
              Validator: {artifact.validationReport.toolVersion}
            </p>
          </aside>
        </div>
      )}
    </div>
  );
}
