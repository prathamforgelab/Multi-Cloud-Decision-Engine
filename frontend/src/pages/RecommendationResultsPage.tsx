import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  Ban,
  Calculator,
  CheckCircle2,
  FileCode2,
  Network,
  RefreshCw,
} from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatINR } from "../lib/format";
import { useWorkspace } from "../context/WorkspaceContext";
import { ProjectWorkflowBar } from "../components/ProjectWorkflowBar";
import { EmptyState, NoticeBanner, PanelSkeleton, ProviderBadge, StatusBadge } from "../components/ui";
import type { ArchitectureCandidate, RecommendationSet, ScoringWeights } from "../types/domain";

export function RecommendationResultsPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const {
    activeProject,
    latestRecommendation,
    selectProject,
    setLatestRecommendation,
    setSelectedArchitectureId,
    pushToast,
  } = useWorkspace();

  const [loading, setLoading] = useState(false);
  const [recalculating, setRecalculating] = useState(false);
  const [weights, setWeights] = useState<ScoringWeights>({
    cost: 30,
    capabilityFit: 25,
    reliability: 15,
    securityAlignment: 15,
    regionalPerformanceFit: 10,
    operationalSimplicity: 5,
  });
  const [expandedBreakdownId, setExpandedBreakdownId] = useState<string | null>(null);

  useEffect(() => {
    if (id && activeProject?.projectId !== id) {
      setLoading(true);
      void selectProject(id).finally(() => setLoading(false));
    }
  }, [id, activeProject?.projectId, selectProject]);

  useEffect(() => {
    const profile = activeProject?.profiles?.[0];
    if (profile) {
      setWeights(profile.weights);
    }
  }, [activeProject]);

  if (loading || !activeProject) {
    return <PanelSkeleton lines={6} />;
  }

  const latestProfile = activeProject.profiles[0];
  const feasibleCandidates: ArchitectureCandidate[] =
    latestRecommendation?.projectId === activeProject.projectId
      ? latestRecommendation.feasibleCandidates
      : activeProject.architectures.filter((a) => a.feasible);
  const excludedCandidates: ArchitectureCandidate[] =
    latestRecommendation?.projectId === activeProject.projectId
      ? latestRecommendation.excludedCandidates
      : activeProject.architectures.filter((a) => !a.feasible);

  const bestCandidate = feasibleCandidates[0] || null;
  const weightSum =
    weights.cost +
    weights.capabilityFit +
    weights.reliability +
    weights.securityAlignment +
    weights.regionalPerformanceFit +
    weights.operationalSimplicity;

  const handleRecalculate = async () => {
    if (!latestProfile?.isConfirmed) {
      pushToast({
        tone: "warning",
        title: "Confirm requirements first",
        detail: "Profile must be confirmed before recalculating recommendations.",
      });
      return;
    }
    if (weightSum <= 0) {
      pushToast({ tone: "error", title: "Invalid weights", detail: "Weight total must exceed zero." });
      return;
    }

    setRecalculating(true);
    try {
      const rec: RecommendationSet = await api.runRecommendations(activeProject.projectId, {
        profileVersion: latestProfile.version,
        weightsOverride: weights,
        previousTopArchitectureName: bestCandidate?.name,
      });
      setLatestRecommendation(rec);
      setSelectedArchitectureId(rec.bestCandidateId || null);
      await selectProject(activeProject.projectId);
      pushToast({
        tone: "success",
        title: rec.rankingChanged ? "Ranking order changed" : "Ranking recalculated",
        detail: rec.rankingSummary,
      });
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Recalculation failed.";
      pushToast({ tone: "error", title: "Recalculation failed", detail: msg });
    } finally {
      setRecalculating(false);
    }
  };

  return (
    <div className="space-y-6">
      <ProjectWorkflowBar project={activeProject} activeStep="results" />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-ink">Recommendation Results</h1>
          <p className="text-sm text-muted">
            Deterministic hard-constraint filtering followed by weighted multi-criteria scoring.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to={`/projects/${activeProject.projectId}/compare`} className="btn-secondary">
            Compare Side-by-Side →
          </Link>
        </div>
      </div>

      {feasibleCandidates.length === 0 && excludedCandidates.length === 0 ? (
        <EmptyState
          icon={<Calculator className="h-5 w-5" aria-hidden="true" />}
          title="No recommendations generated yet"
          description={
            latestProfile?.isConfirmed
              ? "Click Recalculate / Generate below to run hard constraints and weighted scoring."
              : "Confirm your requirements profile first, then run recommendation generation."
          }
          action={
            latestProfile?.isConfirmed ? (
              <button type="button" className="btn-primary" onClick={() => void handleRecalculate()}>
                Generate Recommendations
              </button>
            ) : (
              <Link to={`/projects/${activeProject.projectId}/requirements`} className="btn-primary">
                Go to Requirement Review
              </Link>
            )
          }
        />
      ) : (
        <>
          {/* Top Summary Cards */}
          <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="panel-surface p-4 space-y-1">
              <p className="text-xs font-medium text-muted">Top Ranked Under Current Inputs</p>
              <p className="text-base font-bold text-ink truncate">
                {bestCandidate ? bestCandidate.name : "No feasible candidate"}
              </p>
              {bestCandidate?.totalScore != null && (
                <p className="text-xs font-mono text-cobalt-700">
                  Score: {bestCandidate.totalScore.toFixed(2)} / 100
                </p>
              )}
            </div>

            <div className="panel-surface p-4 space-y-1">
              <p className="text-xs font-medium text-muted">Hard Feasibility Filter</p>
              <p className="text-base font-bold text-ink">
                {feasibleCandidates.length} Feasible · {excludedCandidates.length} Excluded
              </p>
              <p className="text-xs text-muted">Max 2 providers enforced before scoring</p>
            </div>

            <div className="panel-surface p-4 space-y-1">
              <p className="text-xs font-medium text-muted">Estimate Completeness</p>
              <div className="pt-0.5">
                <StatusBadge
                  tone={bestCandidate?.estimateStatus === "complete" ? "teal" : "amber"}
                >
                  {bestCandidate?.estimateStatus === "complete"
                    ? "Primary Fixture Complete"
                    : "Estimate Incomplete"}
                </StatusBadge>
              </div>
              <p className="text-xs text-muted">Illustrative INR demo fixtures only</p>
            </div>

            <div className="panel-surface p-4 space-y-1">
              <p className="text-xs font-medium text-muted">Confirmed Profile Assumptions</p>
              <p className="text-xs font-mono text-ink">
                v{latestProfile?.version ?? 1} · {latestProfile?.workload.peakRequestsPerSecond} RPS ·{" "}
                {latestProfile?.workload.storageGB} GB · {latestProfile?.workload.preferredCountry}
              </p>
              <p className="text-[11px] text-muted">
                Budget: {formatINR(latestProfile?.workload.monthlyBudgetINR)}/mo
              </p>
            </div>
          </section>

          <NoticeBanner tone="info" title="Conditional Ranking & Sensitivity Notice">
            Decision-support output, not production-readiness certification.{" "}
            <strong>Ranking is conditional on the selected inputs and weights.</strong>{" "}
            {latestRecommendation?.rankingChanged === true && (
              <span className="font-semibold text-cobalt-700">
                Top-ranked candidate changed after weight adjustment!
              </span>
            )}
            {latestRecommendation?.rankingChanged === false && (
              <span>Top-ranked candidate stayed the same under the adjusted weights.</span>
            )}
          </NoticeBanner>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Ranked Candidates + Excluded Candidates */}
            <div className="lg:col-span-8 space-y-5">
              {feasibleCandidates.map((cand) => {
                const isExpanded = expandedBreakdownId === cand.architectureId;
                const dimSum = cand.scoreDimensions.reduce(
                  (acc, d) => acc + d.weightedContribution,
                  0
                );
                return (
                  <article key={cand.architectureId} className="panel-surface p-5 space-y-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="inline-flex h-6 items-center rounded-md bg-cobalt-600 px-2 font-mono text-xs font-bold text-white">
                            #{cand.rankPosition}
                          </span>
                          <h2 className="text-base font-bold text-ink">{cand.name}</h2>
                          {cand.providers.map((p) => (
                            <ProviderBadge key={p} provider={p} />
                          ))}
                          <StatusBadge tone={cand.hybrid ? "amber" : "teal"}>
                            {cand.hybrid ? "Pairwise Hybrid" : "Single-Cloud"}
                          </StatusBadge>
                          <StatusBadge tone={cand.estimateStatus === "complete" ? "teal" : "amber"}>
                            {cand.estimateStatus === "complete"
                              ? "Estimate complete"
                              : "Estimate incomplete"}
                          </StatusBadge>
                        </div>

                        <div className="flex flex-wrap items-center gap-3 text-xs text-muted">
                          <span>
                            Illustrative monthly cost:{" "}
                            <strong className="text-ink font-mono">
                              {formatINR(cand.monthlyCostINR)}/mo
                            </strong>{" "}
                            (range {formatINR(cand.monthlyCostMinINR)} –{" "}
                            {formatINR(cand.monthlyCostMaxINR)})
                          </span>
                          <span>·</span>
                          <span>
                            Hard Constraints: <strong className="text-teal-700">Passed</strong>
                          </span>
                        </div>
                      </div>

                      <div className="text-right">
                        <p className="text-[11px] uppercase tracking-wider text-muted font-medium">
                          Weighted Score
                        </p>
                        <p className="text-2xl font-bold font-mono text-cobalt-700">
                          {cand.totalScore?.toFixed(2)}
                          <span className="text-xs font-normal text-muted"> / 100</span>
                        </p>
                      </div>
                    </div>

                    {/* Dimension bars */}
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                      {cand.scoreDimensions.map((dim) => (
                        <div
                          key={dim.dimension}
                          className="rounded-control border border-line bg-slate-50/70 p-2.5 space-y-1"
                        >
                          <div className="flex items-center justify-between text-xs">
                            <span className="font-medium text-ink truncate">{dim.label}</span>
                            <span className="font-mono font-semibold text-ink">
                              {dim.normalizedScore.toFixed(1)}
                            </span>
                          </div>
                          <div className="h-1.5 w-full rounded-full bg-slate-200 overflow-hidden">
                            <div
                              className="h-full bg-cobalt-600 rounded-full"
                              style={{ width: `${Math.min(100, Math.max(0, dim.normalizedScore))}%` }}
                            />
                          </div>
                          <div className="flex items-center justify-between text-[11px] text-muted font-mono">
                            <span>w={(dim.normalizedWeight * 100).toFixed(1)}%</span>
                            <span>+{dim.weightedContribution.toFixed(2)} pts</span>
                          </div>
                        </div>
                      ))}
                    </div>

                    {/* Explainability */}
                    <div className="rounded-control border border-line bg-cobalt-50/40 p-3.5 space-y-1.5 text-xs">
                      {cand.explanations.map((exp, idx) => (
                        <p key={`${exp.reasonCode}-${idx}`} className="text-slate-700 leading-relaxed">
                          <strong className="text-ink">
                            {exp.kind === "ranking"
                              ? "Why this ranked here: "
                              : exp.kind === "sensitivity"
                                ? "What could change the result? "
                                : "Trade-off note: "}
                          </strong>
                          {exp.explanation}
                        </p>
                      ))}
                    </div>

                    {cand.warnings.length > 0 && (
                      <div className="text-xs text-amber-900 bg-amber-50 border border-amber-200 rounded-control p-3 space-y-1">
                        {cand.warnings.map((w, idx) => (
                          <p key={idx} className="flex items-start gap-1.5">
                            <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5 text-amber-600" aria-hidden="true" />
                            <span>{w}</span>
                          </p>
                        ))}
                      </div>
                    )}

                    {/* Expandable reproducible math & cost breakdown */}
                    {isExpanded && (
                      <div className="border-t border-line pt-4 space-y-4">
                        <div>
                          <h3 className="text-xs font-semibold uppercase tracking-wider text-muted mb-2">
                            Reproducible Score Formula Verification (Sum = {dimSum.toFixed(2)} pts)
                          </h3>
                          <div className="overflow-x-auto">
                            <table className="w-full text-left text-xs border-collapse">
                              <thead>
                                <tr className="border-b border-line text-muted">
                                  <th className="py-1.5 pr-2">Dimension</th>
                                  <th className="py-1.5 pr-2">Raw Value</th>
                                  <th className="py-1.5 pr-2">Norm Score</th>
                                  <th className="py-1.5 pr-2">Norm Weight</th>
                                  <th className="py-1.5">Contribution</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-line/60 font-mono">
                                {cand.scoreDimensions.map((d) => (
                                  <tr key={d.dimension}>
                                    <td className="py-1.5 pr-2 font-sans text-ink">{d.label}</td>
                                    <td className="py-1.5 pr-2 text-muted">{d.rawValue}</td>
                                    <td className="py-1.5 pr-2">{d.normalizedScore.toFixed(2)}</td>
                                    <td className="py-1.5 pr-2">{d.normalizedWeight.toFixed(4)}</td>
                                    <td className="py-1.5 font-semibold">
                                      {d.weightedContribution.toFixed(2)}
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </div>

                        <div>
                          <h3 className="text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                            Cost Breakdown — Illustrative Demo Estimate (Not a Provider Quote)
                          </h3>
                          <div className="overflow-x-auto">
                            <table className="w-full text-left text-xs border-collapse">
                              <thead>
                                <tr className="border-b border-line text-muted">
                                  <th className="py-1.5 pr-2">Service</th>
                                  <th className="py-1.5 pr-2">Meter &amp; Assumption</th>
                                  <th className="py-1.5 pr-2">Effective Date</th>
                                  <th className="py-1.5">Monthly (INR)</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-line/60">
                                {cand.costBreakdown.map((li, idx) => (
                                  <tr key={idx}>
                                    <td className="py-1.5 pr-2 font-medium text-ink">
                                      {li.serviceName} ({li.region})
                                    </td>
                                    <td className="py-1.5 pr-2 text-muted">
                                      {li.meter} · {li.quantityAssumption}
                                    </td>
                                    <td className="py-1.5 pr-2 font-mono text-muted">
                                      {li.effectiveDate}
                                    </td>
                                    <td className="py-1.5 font-mono font-semibold">
                                      {li.status === "modeled"
                                        ? formatINR(li.monthlyINR)
                                        : "Not included / unknown"}
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </div>
                      </div>
                    )}

                    <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-line">
                      <button
                        type="button"
                        className="text-xs font-medium text-cobalt-700 hover:underline"
                        onClick={() =>
                          setExpandedBreakdownId(isExpanded ? null : cand.architectureId)
                        }
                      >
                        {isExpanded
                          ? "Hide Reproducible Math & Cost Breakdown"
                          : "Inspect Reproducible Math & Cost Breakdown"}
                      </button>

                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          className="btn-secondary !px-3 !py-1.5 text-xs"
                          onClick={() => {
                            setSelectedArchitectureId(cand.architectureId);
                            navigate(
                              `/projects/${activeProject.projectId}/studio/${cand.architectureId}`
                            );
                          }}
                        >
                          <Network className="h-3.5 w-3.5" aria-hidden="true" />
                          Open 2D / 3D Studio
                        </button>
                        <button
                          type="button"
                          className="btn-primary !px-3 !py-1.5 text-xs"
                          onClick={() => {
                            setSelectedArchitectureId(cand.architectureId);
                            navigate(
                              `/projects/${activeProject.projectId}/terraform/${cand.architectureId}`
                            );
                          }}
                        >
                          <FileCode2 className="h-3.5 w-3.5" aria-hidden="true" />
                          Terraform Lab
                          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      </div>
                    </div>
                  </article>
                );
              })}

              {/* Excluded Candidates Section */}
              {excludedCandidates.length > 0 && (
                <section className="panel-surface p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <h2 className="text-base font-semibold text-ink flex items-center gap-2">
                      <Ban className="h-4 w-4 text-crimson-600" aria-hidden="true" />
                      Excluded Candidates (Hard Constraint Failures)
                    </h2>
                    <StatusBadge tone="crimson">{excludedCandidates.length} Excluded</StatusBadge>
                  </div>
                  <p className="text-xs text-muted">
                    Hard constraints run before weighted scoring. High preference scores never override
                    missing evidence, unsupported residency, or unknown mandatory security fields.
                  </p>
                  <div className="space-y-3">
                    {excludedCandidates.map((ex) => (
                      <div
                        key={ex.architectureId}
                        className="rounded-control border border-red-200 bg-crimson-50/60 p-3.5 space-y-2"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="text-sm font-semibold text-ink">{ex.name}</span>
                            {ex.providers.map((p) => (
                              <ProviderBadge key={p} provider={p} />
                            ))}
                          </div>
                          <StatusBadge tone="crimson">Excluded</StatusBadge>
                        </div>
                        <ul className="space-y-1 text-xs text-red-950">
                          {ex.explanations.map((exp, idx) => (
                            <li key={idx}>
                              <span className="font-mono font-semibold mr-1.5">
                                [{exp.reasonCode}]
                              </span>
                              {exp.explanation}
                            </li>
                          ))}
                        </ul>
                      </div>
                    ))}
                  </div>
                </section>
              )}
            </div>

            {/* Right-side Sensitivity Weight Editor */}
            <aside className="lg:col-span-4 panel-surface p-5 space-y-4 sticky top-28">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold text-ink">Sensitivity Weight Editor</h2>
                <StatusBadge tone={Math.abs(weightSum - 100) < 0.01 ? "teal" : "amber"}>
                  {weightSum.toFixed(0)}%
                </StatusBadge>
              </div>
              <p className="text-xs text-muted leading-relaxed">
                <strong>Proposed parameter — not calibrated.</strong> Adjust weights and click{" "}
                <em>Recalculate</em> to test ranking sensitivity deterministically.
              </p>

              {(
                [
                  { key: "cost", label: "Cost" },
                  { key: "capabilityFit", label: "Capability Fit" },
                  { key: "reliability", label: "Reliability" },
                  { key: "securityAlignment", label: "Security Alignment" },
                  { key: "regionalPerformanceFit", label: "Regional & Performance Fit" },
                  { key: "operationalSimplicity", label: "Operational Simplicity" },
                ] as const
              ).map((item) => (
                <div key={item.key} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <label htmlFor={`sens-${item.key}`} className="font-medium text-ink">
                      {item.label}
                    </label>
                    <span className="font-mono text-cobalt-700 font-semibold">
                      {weights[item.key]}
                    </span>
                  </div>
                  <input
                    id={`sens-${item.key}`}
                    type="range"
                    min={0}
                    max={100}
                    step={1}
                    className="w-full"
                    value={weights[item.key]}
                    onChange={(e) =>
                      setWeights({ ...weights, [item.key]: Number(e.target.value) })
                    }
                  />
                </div>
              ))}

              <button
                type="button"
                className="btn-primary w-full"
                disabled={recalculating || !latestProfile?.isConfirmed}
                onClick={() => void handleRecalculate()}
              >
                <RefreshCw className="h-4 w-4" aria-hidden="true" />
                {recalculating ? "Recalculating..." : "Recalculate"}
              </button>

              <div className="border-t border-line pt-3 text-[11px] text-muted space-y-1">
                <p className="flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-teal-600" aria-hidden="true" />
                  Identical inputs and weights always yield identical scores.
                </p>
              </div>
            </aside>
          </div>
        </>
      )}
    </div>
  );
}
