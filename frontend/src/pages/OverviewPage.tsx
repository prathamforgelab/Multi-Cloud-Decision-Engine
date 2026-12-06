import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Boxes,
  CheckCircle2,
  Cloud,
  FileCode2,
  FolderPlus,
  GitBranch,
  Play,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { useWorkspace } from "../context/WorkspaceContext";
import { NoticeBanner, ProviderBadge, StatusBadge } from "../components/ui";

export function OverviewPage() {
  const navigate = useNavigate();
  const { projects, loadDemoProject, busyAction, health } = useWorkspace();
  const [creating, setCreating] = useState(false);

  const handleLoadDemo = async () => {
    setCreating(true);
    const loaded = await loadDemoProject();
    setCreating(false);
    if (loaded) {
      navigate(`/projects/${loaded.projectId}/intake`);
    }
  };

  const steps = [
    {
      num: "01",
      title: "Import",
      desc: "Inspect sample repo, read-only GitHub, ZIP archive, or manual workload without executing code.",
    },
    {
      num: "02",
      title: "Confirm",
      desc: "Verify evidence-backed static findings, redact secrets, and lock a versioned requirement profile.",
    },
    {
      num: "03",
      title: "Compare",
      desc: "Filter candidates via hard constraints, score feasible single & pairwise designs, and view 2D/3D graphs.",
    },
    {
      num: "04",
      title: "Review IaC",
      desc: "Generate allowlisted Terraform files, run static checks, and export a review-only bundle.",
    },
  ];

  return (
    <div className="space-y-6">
      {/* Hero Panel */}
      <section className="panel-surface p-6 sm:p-8">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <div className="lg:col-span-8 space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge tone="cobalt">B.Tech Major Project · 28_CSAI_4A_14</StatusBadge>
              <StatusBadge tone="teal">
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                No Deployment · Review Only
              </StatusBadge>
            </div>

            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-ink leading-tight">
              Multi-Cloud Decision Engine: An Explainable Cloud Architecture Recommendation and
              Optimization Platform
            </h1>

            <p className="text-sm sm:text-base text-muted leading-relaxed max-w-3xl">
              An explainable rule-based decision-support workspace that translates static application
              evidence and user-confirmed workload requirements into feasible AWS, Microsoft Azure,
              and Google Cloud architectures, synchronized 2D/3D graphs, and review-only Terraform
              bundles.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button
                type="button"
                className="btn-primary"
                onClick={() => void handleLoadDemo()}
                disabled={creating || busyAction === "loading_demo"}
              >
                <Play className="h-4 w-4" aria-hidden="true" />
                {creating || busyAction === "loading_demo"
                  ? "Loading Demo Project..."
                  : "Load Demo Project"}
              </button>

              <Link to="/projects?create=1" className="btn-secondary">
                <FolderPlus className="h-4 w-4" aria-hidden="true" />
                Create Project
              </Link>

              <Link
                to="/about"
                className="inline-flex items-center gap-1.5 text-sm font-medium text-cobalt-700 hover:underline px-2 py-2"
              >
                Research &amp; Methodology
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
          </div>

          {/* Sample Project Card */}
          <div className="lg:col-span-4 rounded-panel border border-line bg-slate-50/70 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-muted">
                Bundled Offline Fixture
              </span>
              <StatusBadge tone="neutral">No credentials needed</StatusBadge>
            </div>
            <div>
              <h2 className="text-sm font-semibold text-ink">Sample REST API Platform</h2>
              <p className="mt-1 text-xs text-muted leading-relaxed">
                50 req/s peak · 100 GB storage · 200 GB monthly egress · India residency · ₹15,000/mo
                illustrative budget.
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <ProviderBadge provider="aws" />
              <ProviderBadge provider="azure" />
              <ProviderBadge provider="gcp" />
            </div>
            <div className="pt-1 border-t border-line/70 flex items-center justify-between text-xs text-muted">
              <span>6 curated capability roles</span>
              <span>Max 2 providers</span>
            </div>
          </div>
        </div>
      </section>

      {/* Four-step Workflow Strip */}
      <section aria-label="Workflow steps" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {steps.map((step) => (
          <div key={step.num} className="panel-surface p-4 space-y-2">
            <div className="flex items-center justify-between">
              <span className="font-mono text-xs font-semibold text-cobalt-600">{step.num}</span>
              <ArrowRight className="h-3.5 w-3.5 text-muted" aria-hidden="true" />
            </div>
            <h3 className="text-sm font-semibold text-ink">{step.title}</h3>
            <p className="text-xs text-muted leading-relaxed">{step.desc}</p>
          </div>
        ))}
      </section>

      {/* Capability Summary + Workspace Activity */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 panel-surface p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-ink flex items-center gap-2">
              <Cloud className="h-4 w-4 text-cobalt-600" aria-hidden="true" />
              Supported Providers &amp; Curated Scope
            </h2>
            <Link to="/catalogue" className="text-xs font-medium text-cobalt-700 hover:underline">
              Browse Service Catalogue →
            </Link>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {[
              {
                provider: "aws" as const,
                region: "ap-south-1 (Mumbai)",
                services: "App Runner, RDS PostgreSQL, S3, API Gateway, IAM, CloudWatch",
              },
              {
                provider: "azure" as const,
                region: "centralindia (Pune)",
                services: "Container Apps, PostgreSQL Flex, Blob Storage, App Gateway, Key Vault, Monitor",
              },
              {
                provider: "gcp" as const,
                region: "asia-south1 (Mumbai)",
                services: "Cloud Run, Cloud SQL PostgreSQL, Cloud Storage, Cloud LB, Secret Manager, Logging",
              },
            ].map((item) => (
              <div key={item.provider} className="rounded-control border border-line p-3.5 space-y-2 bg-slate-50/40">
                <ProviderBadge provider={item.provider} />
                <p className="text-xs font-mono text-ink">{item.region}</p>
                <p className="text-xs text-muted leading-relaxed">{item.services}</p>
              </div>
            ))}
          </div>

          <NoticeBanner tone="info" title="Transparent Decision-Support Guardrails">
            Rule-based filtering and editable proposed weights — never machine-learning black boxes.
            Unknown attributes never silently pass hard constraints, and Terraform output is a
            review-only artifact (never runs <code>terraform plan</code> or <code>apply</code>).
          </NoticeBanner>
        </div>

        <div className="lg:col-span-5 panel-surface p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-ink flex items-center gap-2">
              <GitBranch className="h-4 w-4 text-cobalt-600" aria-hidden="true" />
              Workspace Projects
            </h2>
            <Link to="/projects" className="text-xs font-medium text-cobalt-700 hover:underline">
              Manage all →
            </Link>
          </div>

          {projects.length === 0 ? (
            <div className="rounded-control border border-dashed border-line p-6 text-center space-y-2.5">
              <Sparkles className="h-6 w-6 text-cobalt-600 mx-auto" aria-hidden="true" />
              <p className="text-sm font-medium text-ink">No projects loaded yet</p>
              <p className="text-xs text-muted">
                Click <strong>Load Demo Project</strong> to seed the sample REST API platform offline.
              </p>
            </div>
          ) : (
            <ul className="divide-y divide-line">
              {projects.slice(0, 5).map((p) => (
                <li key={p.projectId} className="py-3 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <Link
                      to={`/projects/${p.projectId}/analysis`}
                      className="text-sm font-medium text-ink hover:text-cobalt-700 truncate block"
                    >
                      {p.name}
                    </Link>
                    <div className="flex items-center gap-2 mt-0.5 text-xs text-muted">
                      <span className="font-mono">{p.inputType}</span>
                      <span>·</span>
                      <span>{p.latestProfileConfirmed ? "Profile confirmed" : "Draft profile"}</span>
                      {p.feasibleCandidateCount > 0 && (
                        <>
                          <span>·</span>
                          <span className="text-teal-700 font-medium">
                            {p.feasibleCandidateCount} feasible
                          </span>
                        </>
                      )}
                    </div>
                  </div>
                  <Link
                    to={`/projects/${p.projectId}/results`}
                    className="btn-secondary !px-2.5 !py-1.5 text-xs shrink-0"
                  >
                    Open
                  </Link>
                </li>
              ))}
            </ul>
          )}

          <div className="pt-2 border-t border-line grid grid-cols-2 gap-2 text-xs text-muted">
            <div className="flex items-center gap-1.5">
              <Boxes className="h-3.5 w-3.5 text-cobalt-600" aria-hidden="true" />
              <span>Persistence: {health?.database.dialect || "local"}</span>
            </div>
            <div className="flex items-center gap-1.5">
              <FileCode2 className="h-3.5 w-3.5 text-cobalt-600" aria-hidden="true" />
              <span>
                IaC CLI: {health?.capabilities.terraformCliAvailable ? "fmt available" : "static checks"}
              </span>
            </div>
            <div className="flex items-center gap-1.5 col-span-2">
              <CheckCircle2 className="h-3.5 w-3.5 text-teal-600" aria-hidden="true" />
              <span>Cloud deployment disabled (decision-support demo only)</span>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
