import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { CheckCircle2, Lock, Sparkles } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { ROLE_LABELS } from "../lib/format";
import { useWorkspace } from "../context/WorkspaceContext";
import { ProjectWorkflowBar } from "../components/ProjectWorkflowBar";
import { NoticeBanner, PanelSkeleton, StatusBadge } from "../components/ui";
import type {
  AvailabilityTarget,
  CapabilityRole,
  ProviderCode,
  ScoringWeights,
  WorkloadSpec,
} from "../types/domain";

const DEFAULT_WORKLOAD: WorkloadSpec = {
  peakRequestsPerSecond: 50,
  storageGB: 100,
  monthlyEgressGB: 200,
  preferredCountry: "IN",
  preferredRegionLabel: "India region (where supported by fixture)",
  monthlyBudgetINR: 15000,
  budgetIsHardConstraint: false,
  availabilityPreference: "99.9%",
  availabilityMode: "preference",
  maxProviders: 2,
  allowedProviders: ["aws", "azure", "gcp"],
  hybridMarginThreshold: 5.0,
  security: ["encryption-at-rest", "encryption-in-transit", "managed-identity-or-secrets"],
  requiredCapabilities: [
    "compute",
    "relational-database",
    "object-storage",
    "networking-ingress",
    "identity-access",
    "observability",
  ],
};

const DEFAULT_WEIGHTS: ScoringWeights = {
  cost: 30,
  capabilityFit: 25,
  reliability: 15,
  securityAlignment: 15,
  regionalPerformanceFit: 10,
  operationalSimplicity: 5,
};

export function RequirementReviewPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const {
    activeProject,
    selectProject,
    setLatestRecommendation,
    setSelectedArchitectureId,
    pushToast,
  } = useWorkspace();

  const [loading, setLoading] = useState(false);
  const [workload, setWorkload] = useState<WorkloadSpec>(DEFAULT_WORKLOAD);
  const [weights, setWeights] = useState<ScoringWeights>(DEFAULT_WEIGHTS);
  const [sourcesMap, setSourcesMap] = useState<Record<string, string>>({});
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [runningRecs, setRunningRecs] = useState(false);

  useEffect(() => {
    if (id && activeProject?.projectId !== id) {
      setLoading(true);
      void selectProject(id).finally(() => setLoading(false));
    }
  }, [id, activeProject?.projectId, selectProject]);

  useEffect(() => {
    const latest = activeProject?.profiles?.[0];
    if (latest) {
      setWorkload(latest.workload);
      setWeights(latest.weights);
      setSourcesMap(latest.sourcesMap);
      setNotes(latest.notes || "");
    }
  }, [activeProject]);

  if (loading || !activeProject) {
    return <PanelSkeleton lines={6} />;
  }

  const latestProfile = activeProject.profiles[0];
  const weightSum =
    weights.cost +
    weights.capabilityFit +
    weights.reliability +
    weights.securityAlignment +
    weights.regionalPerformanceFit +
    weights.operationalSimplicity;

  const markEdited = (key: string) => {
    setSourcesMap((prev) => ({ ...prev, [key]: "user-entered" }));
  };

  const sourceBadge = (key: string) => {
    const src = sourcesMap[key] || "demo-fixture";
    const tone = src === "user-entered" ? "cobalt" : src === "inferred" ? "teal" : "neutral";
    return <StatusBadge tone={tone}>{src}</StatusBadge>;
  };

  const toggleProvider = (code: ProviderCode) => {
    markEdited("allowedProviders");
    setWorkload((prev) => {
      const exists = prev.allowedProviders.includes(code);
      if (exists && prev.allowedProviders.length === 1) {
        return prev; // Keep at least 1 allowed provider
      }
      const next = exists
        ? prev.allowedProviders.filter((p) => p !== code)
        : [...prev.allowedProviders, code];
      return { ...prev, allowedProviders: next };
    });
  };

  const toggleCapability = (role: CapabilityRole) => {
    markEdited("requiredCapabilities");
    setWorkload((prev) => {
      const exists = prev.requiredCapabilities.includes(role);
      if (exists && prev.requiredCapabilities.length === 1) {
        return prev;
      }
      const next = exists
        ? prev.requiredCapabilities.filter((r) => r !== role)
        : [...prev.requiredCapabilities, role];
      return { ...prev, requiredCapabilities: next };
    });
  };

  const toggleSecurity = (sec: string) => {
    markEdited("security");
    setWorkload((prev) => {
      const exists = prev.security.includes(sec);
      return {
        ...prev,
        security: exists ? prev.security.filter((s) => s !== sec) : [...prev.security, sec],
      };
    });
  };

  const saveProfile = async (confirm: boolean) => {
    if (weightSum <= 0) {
      pushToast({ tone: "error", title: "Invalid weights", detail: "At least one weight must exceed 0." });
      return;
    }
    setSaving(true);
    try {
      const cleanSources: Record<string, "inferred" | "user-entered" | "demo-fixture"> = {};
      for (const [k, v] of Object.entries(sourcesMap)) {
        cleanSources[k] =
          v === "inferred" || v === "user-entered" || v === "demo-fixture" ? v : "user-entered";
      }
      const saved = await api.upsertRequirementProfile(activeProject.projectId, {
        workload,
        weights,
        sourcesMap: cleanSources,
        notes,
        confirm,
      });
      await selectProject(activeProject.projectId);
      pushToast({
        tone: "success",
        title: confirm ? `Profile v${saved.version} confirmed` : `Draft v${saved.version} saved`,
        detail: confirm
          ? "Recommendation generation is now unlocked for this profile version."
          : "Confirm the profile when ready to generate recommendations.",
      });
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Failed to save requirement profile.";
      pushToast({ tone: "error", title: "Save failed", detail: msg });
    } finally {
      setSaving(false);
    }
  };

  const handleGenerateRecommendations = async () => {
    if (!latestProfile?.isConfirmed) {
      pushToast({
        tone: "warning",
        title: "Profile confirmation required",
        detail: "Confirm the requirement profile before generating architecture recommendations.",
      });
      return;
    }
    setRunningRecs(true);
    try {
      const rec = await api.runRecommendations(activeProject.projectId, {
        profileVersion: latestProfile.version,
      });
      setLatestRecommendation(rec);
      setSelectedArchitectureId(rec.bestCandidateId || null);
      await selectProject(activeProject.projectId);
      pushToast({
        tone: "success",
        title: "Recommendations generated",
        detail: rec.rankingSummary,
      });
      navigate(`/projects/${activeProject.projectId}/results`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Recommendation generation failed.";
      pushToast({ tone: "error", title: "Engine error", detail: msg });
    } finally {
      setRunningRecs(false);
    }
  };

  return (
    <div className="space-y-6">
      <ProjectWorkflowBar project={activeProject} activeStep="requirements" />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-ink">Requirement Review &amp; Confirmation</h1>
          <p className="text-sm text-muted">
            Review workload assumptions, hard constraints, and proposed weights. Each save creates a
            new profile version.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {latestProfile && (
            <StatusBadge tone={latestProfile.isConfirmed ? "teal" : "amber"}>
              v{latestProfile.version} · {latestProfile.isConfirmed ? "Confirmed" : "Unconfirmed Draft"}
            </StatusBadge>
          )}
          <button
            type="button"
            className="btn-primary"
            disabled={!latestProfile?.isConfirmed || runningRecs}
            title={
              latestProfile?.isConfirmed
                ? "Generate deterministic candidate architectures"
                : "Confirm profile first"
            }
            onClick={() => void handleGenerateRecommendations()}
          >
            {!latestProfile?.isConfirmed && <Lock className="h-3.5 w-3.5" aria-hidden="true" />}
            <Sparkles className="h-4 w-4" aria-hidden="true" />
            {runningRecs ? "Generating..." : "Generate Recommendations"}
          </button>
        </div>
      </div>

      {!latestProfile?.isConfirmed && (
        <NoticeBanner tone="warning" title="Confirmation Gate Active">
          Recommendation generation is blocked until you review assumptions and click{" "}
          <strong>Confirm Requirements Profile</strong> below.
        </NoticeBanner>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void saveProfile(true);
        }}
        className="grid grid-cols-1 lg:grid-cols-12 gap-6"
      >
        {/* Left column: Workload & Constraints */}
        <div className="lg:col-span-7 space-y-6">
          <section className="panel-surface p-5 space-y-4">
            <h2 className="text-base font-semibold text-ink">Workload Assumptions &amp; Units</h2>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label htmlFor="req-rps" className="text-xs font-medium text-ink">
                    Peak Requests / sec
                  </label>
                  {sourceBadge("peakRequestsPerSecond")}
                </div>
                <input
                  id="req-rps"
                  type="number"
                  min={1}
                  max={50000}
                  className="control-input"
                  value={workload.peakRequestsPerSecond}
                  onChange={(e) => {
                    markEdited("peakRequestsPerSecond");
                    const parsed = Number(e.target.value);
                    const safe = Number.isFinite(parsed) ? Math.min(50000, Math.max(1, Math.round(parsed))) : 1;
                    setWorkload({ ...workload, peakRequestsPerSecond: safe });
                  }}
                />
              </div>
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label htmlFor="req-storage" className="text-xs font-medium text-ink">
                    Storage (GB)
                  </label>
                  {sourceBadge("storageGB")}
                </div>
                <input
                  id="req-storage"
                  type="number"
                  min={1}
                  max={100000}
                  className="control-input"
                  value={workload.storageGB}
                  onChange={(e) => {
                    markEdited("storageGB");
                    const parsed = Number(e.target.value);
                    const safe = Number.isFinite(parsed) ? Math.min(100000, Math.max(1, Math.round(parsed))) : 1;
                    setWorkload({ ...workload, storageGB: safe });
                  }}
                />
              </div>
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label htmlFor="req-egress" className="text-xs font-medium text-ink">
                    Monthly Egress (GB)
                  </label>
                  {sourceBadge("monthlyEgressGB")}
                </div>
                <input
                  id="req-egress"
                  type="number"
                  min={0}
                  max={500000}
                  className="control-input"
                  value={workload.monthlyEgressGB}
                  onChange={(e) => {
                    markEdited("monthlyEgressGB");
                    const parsed = Number(e.target.value);
                    const safe = Number.isFinite(parsed) ? Math.min(500000, Math.max(0, Math.round(parsed))) : 0;
                    setWorkload({ ...workload, monthlyEgressGB: safe });
                  }}
                />
              </div>
            </div>
          </section>

          <section className="panel-surface p-5 space-y-4">
            <h2 className="text-base font-semibold text-ink">
              Residency, Availability, Budget &amp; Provider Constraints
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label htmlFor="req-country" className="text-xs font-medium text-ink">
                    Region / Residency Preference
                  </label>
                  {sourceBadge("preferredCountry")}
                </div>
                <select
                  id="req-country"
                  className="control-input"
                  value={workload.preferredCountry}
                  onChange={(e) => {
                    markEdited("preferredCountry");
                    const val = e.target.value as "IN" | "US" | "ANY";
                    setWorkload({
                      ...workload,
                      preferredCountry: val,
                      preferredRegionLabel:
                        val === "IN"
                          ? "India region (where supported by fixture)"
                          : val === "US"
                            ? "United States region (fixture)"
                            : "Any supported fixture region",
                    });
                  }}
                >
                  <option value="IN">India (IN — Mumbai / Central India)</option>
                  <option value="US">United States (US — N. Virginia / East US / Iowa)</option>
                  <option value="ANY">Any supported fixture region</option>
                </select>
              </div>

              <div>
                <div className="flex items-center justify-between mb-1">
                  <label htmlFor="req-budget" className="text-xs font-medium text-ink">
                    Illustrative Budget Ceiling (INR/mo)
                  </label>
                  {sourceBadge("monthlyBudgetINR")}
                </div>
                <input
                  id="req-budget"
                  type="number"
                  min={500}
                  max={10000000}
                  className="control-input"
                  value={workload.monthlyBudgetINR}
                  onChange={(e) => {
                    markEdited("monthlyBudgetINR");
                    const parsed = Number(e.target.value);
                    const safe = Number.isFinite(parsed) ? Math.min(10000000, Math.max(500, Math.round(parsed))) : 500;
                    setWorkload({ ...workload, monthlyBudgetINR: safe });
                  }}
                />
                <label className="mt-1.5 inline-flex items-center gap-2 text-xs text-muted cursor-pointer">
                  <input
                    type="checkbox"
                    checked={workload.budgetIsHardConstraint}
                    onChange={(e) =>
                      setWorkload({ ...workload, budgetIsHardConstraint: e.target.checked })
                    }
                  />
                  Enforce budget as a hard exclusion filter
                </label>
              </div>

              <div>
                <div className="flex items-center justify-between mb-1">
                  <label htmlFor="req-avail" className="text-xs font-medium text-ink">
                    Availability Target
                  </label>
                  {sourceBadge("availabilityPreference")}
                </div>
                <select
                  id="req-avail"
                  className="control-input"
                  value={workload.availabilityPreference}
                  onChange={(e) => {
                    markEdited("availabilityPreference");
                    setWorkload({
                      ...workload,
                      availabilityPreference: e.target.value as AvailabilityTarget,
                    });
                  }}
                >
                  <option value="99.0%">99.0%</option>
                  <option value="99.9%">99.9%</option>
                  <option value="99.95%">99.95%</option>
                  <option value="99.99%">99.99%</option>
                </select>
                <div className="mt-1.5 flex gap-3 text-xs text-muted">
                  <label className="inline-flex items-center gap-1 cursor-pointer">
                    <input
                      type="radio"
                      name="availMode"
                      checked={workload.availabilityMode === "preference"}
                      onChange={() => setWorkload({ ...workload, availabilityMode: "preference" })}
                    />
                    Soft preference
                  </label>
                  <label className="inline-flex items-center gap-1 cursor-pointer">
                    <input
                      type="radio"
                      name="availMode"
                      checked={workload.availabilityMode === "hard_requirement"}
                      onChange={() =>
                        setWorkload({ ...workload, availabilityMode: "hard_requirement" })
                      }
                    />
                    Hard requirement
                  </label>
                </div>
              </div>

              <div>
                <label htmlFor="req-max-prov" className="block text-xs font-medium text-ink mb-1">
                  Maximum Providers (Hard Cap 2)
                </label>
                <select
                  id="req-max-prov"
                  className="control-input"
                  value={workload.maxProviders}
                  onChange={(e) =>
                    setWorkload({ ...workload, maxProviders: Number(e.target.value) as 1 | 2 })
                  }
                >
                  <option value={1}>1 (Single-cloud only)</option>
                  <option value={2}>2 (Single-cloud + Pairwise hybrids)</option>
                </select>
                <label htmlFor="req-hybrid-margin" className="block text-[11px] text-muted mt-2">
                  Hybrid recommendation threshold margin: {workload.hybridMarginThreshold.toFixed(1)} pts
                </label>
                <input
                  id="req-hybrid-margin"
                  type="range"
                  min={0}
                  max={20}
                  step={0.5}
                  className="w-full"
                  value={workload.hybridMarginThreshold}
                  onChange={(e) =>
                    setWorkload({ ...workload, hybridMarginThreshold: Number(e.target.value) })
                  }
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 border-t border-line">
              <div>
                <p className="text-xs font-medium text-ink mb-2">Allowed Cloud Providers</p>
                <div className="flex flex-wrap gap-2">
                  {(["aws", "azure", "gcp"] as ProviderCode[]).map((code) => (
                    <label
                      key={code}
                      className="inline-flex items-center gap-1.5 rounded-control border border-line px-3 py-1.5 text-xs font-medium cursor-pointer bg-slate-50"
                    >
                      <input
                        type="checkbox"
                        checked={workload.allowedProviders.includes(code)}
                        onChange={() => toggleProvider(code)}
                      />
                      {code.toUpperCase()}
                    </label>
                  ))}
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between mb-2">
                  <p className="text-xs font-medium text-ink">Security Requirements</p>
                  {sourceBadge("security")}
                </div>
                <div className="flex flex-col gap-1.5 text-xs">
                  {[
                    { key: "encryption-at-rest", label: "Encryption at rest" },
                    { key: "encryption-in-transit", label: "Encryption in transit (TLS)" },
                    {
                      key: "managed-identity-or-secrets",
                      label: "Managed identity & secrets store",
                    },
                  ].map((sec) => (
                    <label key={sec.key} className="inline-flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={workload.security.includes(sec.key)}
                        onChange={() => toggleSecurity(sec.key)}
                      />
                      {sec.label}
                    </label>
                  ))}
                </div>
              </div>
            </div>

            <div className="pt-2 border-t border-line">
              <div className="flex items-center justify-between mb-2">
                <p className="text-xs font-medium text-ink">Mandatory Capability Roles</p>
                {sourceBadge("requiredCapabilities")}
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                {(Object.keys(ROLE_LABELS) as CapabilityRole[]).map((role) => (
                  <label
                    key={role}
                    className="inline-flex items-center gap-2 rounded-control border border-line px-2.5 py-1.5 text-xs cursor-pointer"
                  >
                    <input
                      type="checkbox"
                      checked={workload.requiredCapabilities.includes(role)}
                      onChange={() => toggleCapability(role)}
                    />
                    <span className="truncate">{ROLE_LABELS[role]}</span>
                  </label>
                ))}
              </div>
            </div>

            <div>
              <label htmlFor="req-notes" className="block text-xs font-medium text-ink mb-1">
                Assumptions &amp; Reviewer Notes
              </label>
              <textarea
                id="req-notes"
                rows={2}
                className="control-input"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </div>
          </section>
        </div>

        {/* Right column: Proposed Weights + Confirmation + Version History */}
        <div className="lg:col-span-5 space-y-6">
          <section className="panel-surface p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-ink">Scoring Weights</h2>
              <StatusBadge tone={Math.abs(weightSum - 100) < 0.01 ? "teal" : "amber"}>
                Sum: {weightSum.toFixed(0)}%
              </StatusBadge>
            </div>
            <p className="text-xs text-muted leading-relaxed">
              <strong>Proposed parameter — not calibrated.</strong> Weights are normalized
              proportionally if their sum differs from 100.
            </p>

            {(
              [
                { key: "cost", label: "Cost (lower INR estimate)" },
                { key: "capabilityFit", label: "Capability Fit" },
                { key: "reliability", label: "Reliability / SLA Fixture" },
                { key: "securityAlignment", label: "Security Alignment" },
                { key: "regionalPerformanceFit", label: "Regional & Performance Fit" },
                { key: "operationalSimplicity", label: "Operational Simplicity" },
              ] as const
            ).map((item) => (
              <div key={item.key} className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <label htmlFor={`weight-${item.key}`} className="font-medium text-ink">
                    {item.label}
                  </label>
                  <span className="font-mono font-semibold text-cobalt-700">
                    {weights[item.key]}% (norm{" "}
                    {weightSum > 0 ? ((weights[item.key] / weightSum) * 100).toFixed(1) : "0.0"}%)
                  </span>
                </div>
                <input
                  id={`weight-${item.key}`}
                  type="range"
                  min={0}
                  max={100}
                  step={1}
                  className="w-full"
                  value={weights[item.key]}
                  onChange={(e) => {
                    markEdited("weights");
                    setWeights({ ...weights, [item.key]: Number(e.target.value) });
                  }}
                />
              </div>
            ))}

            <div className="flex flex-wrap items-center gap-2.5 pt-3 border-t border-line">
              <button
                type="button"
                className="btn-secondary flex-1"
                disabled={saving}
                onClick={() => void saveProfile(false)}
              >
                Save Draft Version
              </button>
              <button type="submit" className="btn-primary flex-1" disabled={saving}>
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                {saving ? "Saving..." : "Confirm Requirements Profile"}
              </button>
            </div>
          </section>

          <section className="panel-surface p-5 space-y-3">
            <h2 className="text-sm font-semibold text-ink">Profile Version History</h2>
            <ul className="divide-y divide-line text-xs">
              {activeProject.profiles.map((prof) => (
                <li key={prof.profileId} className="py-2 flex items-center justify-between gap-2">
                  <div>
                    <span className="font-mono font-semibold text-ink">v{prof.version}</span>
                    <span className="text-muted ml-2">
                      {prof.workload.peakRequestsPerSecond} RPS · ₹
                      {prof.workload.monthlyBudgetINR.toLocaleString("en-IN")}
                    </span>
                  </div>
                  <StatusBadge tone={prof.isConfirmed ? "teal" : "neutral"}>
                    {prof.isConfirmed ? "Confirmed" : "Draft"}
                  </StatusBadge>
                </li>
              ))}
            </ul>
          </section>
        </div>
      </form>
    </div>
  );
}
