import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Check, Edit3, ShieldAlert, XCircle } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { ROLE_LABELS } from "../lib/format";
import { useWorkspace } from "../context/WorkspaceContext";
import { ProjectWorkflowBar } from "../components/ProjectWorkflowBar";
import { EmptyState, NoticeBanner, PanelSkeleton, StatusBadge } from "../components/ui";
import type { CapabilityRole, Finding, FindingUserStatus } from "../types/domain";

export function StaticAnalysisPage() {
  const { id } = useParams<{ id: string }>();
  const { activeProject, selectProject, pushToast } = useWorkspace();

  const [loading, setLoading] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editLabel, setEditLabel] = useState("");
  const [editCap, setEditCap] = useState<CapabilityRole>("compute");
  const [editNotes, setEditNotes] = useState("");
  const [savingId, setSavingId] = useState<string | null>(null);

  useEffect(() => {
    if (id && activeProject?.projectId !== id) {
      setLoading(true);
      void selectProject(id).finally(() => setLoading(false));
    }
  }, [id, activeProject?.projectId, selectProject]);

  if (loading || !activeProject) {
    return <PanelSkeleton lines={5} />;
  }

  const run = activeProject.latestAnalysisRun;
  const findings = run?.findings || [];

  const handleStatusChange = async (
    finding: Finding,
    userStatus: FindingUserStatus,
    override?: { label?: string; capability?: CapabilityRole; editedNotes?: string }
  ) => {
    setSavingId(finding.findingId);
    try {
      await api.updateFinding(activeProject.projectId, finding.findingId, {
        userStatus,
        label: override?.label,
        capability: override?.capability,
        editedNotes: override?.editedNotes,
      });
      await selectProject(activeProject.projectId);
      setEditingId(null);
      pushToast({
        tone: "success",
        title: `Finding ${userStatus.replace("_", " ")}`,
        detail: `${override?.label || finding.label} updated.`,
      });
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Could not update finding.";
      pushToast({ tone: "error", title: "Update failed", detail: msg });
    } finally {
      setSavingId(null);
    }
  };

  const openEditor = (finding: Finding) => {
    setEditingId(finding.findingId);
    setEditLabel(finding.label);
    setEditCap(finding.capability);
    setEditNotes(finding.editedNotes || "");
  };

  const activeCapabilities = Array.from(
    new Set(findings.filter((f) => f.userStatus !== "dismissed").map((f) => f.capability))
  );

  return (
    <div className="space-y-6">
      <ProjectWorkflowBar project={activeProject} activeStep="analysis" />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-ink">Static Analysis Findings</h1>
          <p className="text-sm text-muted">
            Evidence-backed capabilities detected without executing imported code. Confirm, edit, or
            dismiss findings before confirming requirements.
          </p>
        </div>
        <Link to={`/projects/${activeProject.projectId}/requirements`} className="btn-primary">
          Proceed to Requirement Review →
        </Link>
      </div>

      <NoticeBanner tone="warning" title="Static analysis hint — confirm before use">
        Static source inspection cannot measure runtime request volume, production secrets, or live
        traffic patterns. Potential credentials in excerpts are automatically replaced with{" "}
        <code>[REDACTED_SECRET]</code>.
      </NoticeBanner>

      {!run || findings.length === 0 ? (
        <EmptyState
          icon={<ShieldAlert className="h-5 w-5" aria-hidden="true" />}
          title="No static findings recorded yet"
          description="Import a sample repository, GitHub repo, or ZIP archive in Intake, or continue directly to Manual Requirements."
          action={
            <Link to={`/projects/${activeProject.projectId}/intake`} className="btn-primary">
              Go to Project Intake
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Findings list */}
          <div className="lg:col-span-8 space-y-4">
            {findings.map((finding) => {
              const isEditing = editingId === finding.findingId;
              const statusTone =
                finding.userStatus === "confirmed" || finding.userStatus === "edited"
                  ? "teal"
                  : finding.userStatus === "dismissed"
                    ? "neutral"
                    : "amber";
              return (
                <article key={finding.findingId} className="panel-surface p-5 space-y-3">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="text-base font-semibold text-ink">{finding.label}</h2>
                        <StatusBadge tone="cobalt">
                          {ROLE_LABELS[finding.capability] || finding.capability}
                        </StatusBadge>
                        <StatusBadge tone={statusTone}>
                          {finding.userStatus.replace("_", " ")}
                        </StatusBadge>
                      </div>
                      <p className="text-xs text-muted font-mono mt-1">
                        {finding.evidencePath} · Rule {finding.ruleId} · {finding.analyzerVersion}
                      </p>
                    </div>

                    <div className="text-right">
                      <p className="text-xs font-medium text-muted">Confidence</p>
                      <p className="font-mono text-sm font-bold text-ink">
                        {Math.round(finding.confidence * 100)}%
                      </p>
                    </div>
                  </div>

                  <pre className="rounded-control bg-slate-900 text-slate-100 p-3 text-xs font-mono overflow-x-auto leading-relaxed">
                    {finding.evidenceExcerptSanitized}
                  </pre>

                  {finding.warning && (
                    <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-control px-3 py-2">
                      <strong>Caveat:</strong> {finding.warning}
                    </p>
                  )}

                  {finding.editedNotes && (
                    <p className="text-xs text-ink bg-slate-50 border border-line rounded-control px-3 py-2">
                      <strong>Reviewer note:</strong> {finding.editedNotes}
                    </p>
                  )}

                  {isEditing ? (
                    <div className="border-t border-line pt-3 space-y-3">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <div>
                          <label className="block text-xs font-medium text-ink mb-1">Label</label>
                          <input
                            type="text"
                            className="control-input"
                            value={editLabel}
                            onChange={(e) => setEditLabel(e.target.value)}
                          />
                        </div>
                        <div>
                          <label className="block text-xs font-medium text-ink mb-1">
                            Capability Role
                          </label>
                          <select
                            className="control-input"
                            value={editCap}
                            onChange={(e) => setEditCap(e.target.value as CapabilityRole)}
                          >
                            {Object.entries(ROLE_LABELS).map(([k, v]) => (
                              <option key={k} value={k}>
                                {v}
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>
                      <div>
                        <label className="block text-xs font-medium text-ink mb-1">Notes</label>
                        <input
                          type="text"
                          className="control-input"
                          placeholder="Add reviewer context..."
                          value={editNotes}
                          onChange={(e) => setEditNotes(e.target.value)}
                        />
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          className="btn-primary !py-1.5 text-xs"
                          disabled={savingId === finding.findingId}
                          onClick={() =>
                            void handleStatusChange(finding, "edited", {
                              label: editLabel,
                              capability: editCap,
                              editedNotes: editNotes,
                            })
                          }
                        >
                          Save &amp; Mark Edited
                        </button>
                        <button
                          type="button"
                          className="btn-secondary !py-1.5 text-xs"
                          onClick={() => setEditingId(null)}
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <button
                        type="button"
                        className="btn-primary !px-3 !py-1.5 text-xs"
                        disabled={savingId === finding.findingId}
                        onClick={() => void handleStatusChange(finding, "confirmed")}
                      >
                        <Check className="h-3.5 w-3.5" aria-hidden="true" />
                        Confirm
                      </button>
                      <button
                        type="button"
                        className="btn-secondary !px-3 !py-1.5 text-xs"
                        onClick={() => openEditor(finding)}
                      >
                        <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
                        Edit
                      </button>
                      <button
                        type="button"
                        className="btn-secondary !px-3 !py-1.5 text-xs text-muted"
                        disabled={savingId === finding.findingId}
                        onClick={() => void handleStatusChange(finding, "dismissed")}
                      >
                        <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                        Dismiss
                      </button>
                    </div>
                  )}
                </article>
              );
            })}
          </div>

          {/* Right-side Summary */}
          <aside className="lg:col-span-4 panel-surface p-5 space-y-4 sticky top-28">
            <h2 className="text-base font-semibold text-ink">Inferred Architecture Components</h2>
            <p className="text-xs text-muted leading-relaxed">
              Analyzer version <span className="font-mono">{run.analyzerVersion}</span> inspected{" "}
              <strong>{String(run.summary.filesInspected ?? 0)}</strong> allowlisted text files
              with secret redaction enabled.
            </p>
            <div className="space-y-2">
              {activeCapabilities.map((cap) => (
                <div
                  key={cap}
                  className="flex items-center justify-between rounded-control border border-line bg-slate-50 px-3 py-2 text-xs"
                >
                  <span className="font-medium text-ink">{ROLE_LABELS[cap]}</span>
                  <StatusBadge tone="teal">Active</StatusBadge>
                </div>
              ))}
            </div>
            <div className="border-t border-line pt-3 text-xs text-muted space-y-1">
              <p>
                Confirmed/edited:{" "}
                <strong>
                  {
                    findings.filter(
                      (f) => f.userStatus === "confirmed" || f.userStatus === "edited"
                    ).length
                  }
                </strong>{" "}
                / {findings.length}
              </p>
              <p>Dismissed: {findings.filter((f) => f.userStatus === "dismissed").length}</p>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
