import { Link } from "react-router-dom";
import { Check, CircleDot } from "lucide-react";
import type { ProjectDetail } from "../types/domain";

type WorkflowStepKey = "intake" | "analysis" | "requirements" | "results" | "compare" | "studio" | "terraform";

export function ProjectWorkflowBar({
  project,
  activeStep,
}: {
  project: ProjectDetail;
  activeStep: WorkflowStepKey;
}) {
  const hasSource = Boolean(project.latestSource || project.latestAnalysisRun);
  const confirmed = project.latestProfileConfirmed;
  const hasRecs = project.architectures.some((a) => a.feasible);
  const firstArchId = project.architectures.find((a) => a.feasible)?.architectureId;

  const steps: Array<{
    key: WorkflowStepKey;
    label: string;
    to: string;
    done: boolean;
  }> = [
    {
      key: "intake",
      label: "1. Intake",
      to: `/projects/${project.projectId}/intake`,
      done: hasSource,
    },
    {
      key: "analysis",
      label: "2. Static Analysis",
      to: `/projects/${project.projectId}/analysis`,
      done: Boolean(project.latestAnalysisRun),
    },
    {
      key: "requirements",
      label: "3. Requirements",
      to: `/projects/${project.projectId}/requirements`,
      done: confirmed,
    },
    {
      key: "results",
      label: "4. Recommendations",
      to: `/projects/${project.projectId}/results`,
      done: hasRecs,
    },
    {
      key: "compare",
      label: "5. Compare",
      to: `/projects/${project.projectId}/compare`,
      done: hasRecs,
    },
    {
      key: "studio",
      label: "6. 2D / 3D Studio",
      to: firstArchId
        ? `/projects/${project.projectId}/studio/${firstArchId}`
        : "/studio",
      done: hasRecs,
    },
    {
      key: "terraform",
      label: "7. Terraform Lab",
      to: firstArchId
        ? `/projects/${project.projectId}/terraform/${firstArchId}`
        : "/terraform",
      done: false,
    },
  ];

  return (
    <nav aria-label="Project workflow steps" className="panel-surface p-3 overflow-x-auto">
      <ol className="flex items-center gap-1.5 min-w-max">
        {steps.map((step) => {
          const isActive = step.key === activeStep;
          return (
            <li key={step.key}>
              <Link
                to={step.to}
                className={`inline-flex items-center gap-1.5 rounded-control px-3 py-1.5 text-xs font-medium transition-colors ${
                  isActive
                    ? "bg-cobalt-600 text-white shadow-sm"
                    : step.done
                      ? "bg-teal-50 text-teal-800 hover:bg-teal-100"
                      : "bg-slate-100 text-muted hover:bg-slate-200/70"
                }`}
              >
                {step.done && !isActive ? (
                  <Check className="h-3.5 w-3.5 text-teal-600" aria-hidden="true" />
                ) : (
                  <CircleDot className="h-3 w-3 opacity-80" aria-hidden="true" />
                )}
                {step.label}
              </Link>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
