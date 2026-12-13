import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Network } from "lucide-react";
import { formatINR, ROLE_LABELS } from "../lib/format";
import { useWorkspace } from "../context/WorkspaceContext";
import { ProjectWorkflowBar } from "../components/ProjectWorkflowBar";
import { EmptyState, NoticeBanner, PanelSkeleton, ProviderBadge, StatusBadge } from "../components/ui";
import type { CapabilityRole } from "../types/domain";

export function CompareArchitecturesPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { activeProject, selectProject, setSelectedArchitectureId } = useWorkspace();
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (id && activeProject?.projectId !== id) {
      setLoading(true);
      void selectProject(id).finally(() => setLoading(false));
    }
  }, [id, activeProject?.projectId, selectProject]);

  if (loading || !activeProject) {
    return <PanelSkeleton lines={6} />;
  }

  const feasible = activeProject.architectures.filter((a) => a.feasible);

  if (feasible.length === 0) {
    return (
      <div className="space-y-6">
        <ProjectWorkflowBar project={activeProject} activeStep="compare" />
        <EmptyState
          icon={<Network className="h-5 w-5" aria-hidden="true" />}
          title="No feasible candidates available to compare"
          description="Confirm requirements and run recommendation generation first to compare at least three candidates side-by-side."
          action={
            <Link to={`/projects/${activeProject.projectId}/results`} className="btn-primary">
              Go to Recommendations
            </Link>
          }
        />
      </div>
    );
  }

  const compared = feasible.slice(0, 4);

  const costChartData = compared.map((c) => {
    const totals = {
      compute: 0,
      database: 0,
      crossCloudEgress: 0,
      ingressAndEgress: 0,
      storageAndOps: 0,
    };
    for (const li of c.costBreakdown) {
      const amount = li.monthlyINR || 0;
      const text = `${li.meter} ${li.serviceName}`.toLowerCase();
      if (text.includes("cross-provider") || text.includes("cross_provider")) {
        totals.crossCloudEgress += amount;
      } else if (text.includes("egress") || text.includes("gateway") || text.includes("load balancer") || text.includes("ingress")) {
        totals.ingressAndEgress += amount;
      } else if (text.includes("postgres") || text.includes("rds") || text.includes("cloud sql") || text.includes("database")) {
        totals.database += amount;
      } else if (text.includes("vcpu") || text.includes("cpu") || text.includes("cloud run") || text.includes("container apps") || text.includes("fargate") || text.includes("ecs")) {
        totals.compute += amount;
      } else {
        totals.storageAndOps += amount;
      }
    }
    return {
      name: c.name.replace(" Architecture", "").replace(" Pairwise", ""),
      Compute: Math.round(totals.compute),
      Database: Math.round(totals.database),
      "Ingress & Egress": Math.round(totals.ingressAndEgress),
      "Storage & Ops": Math.round(totals.storageAndOps),
      "Cross-Cloud Egress": Math.round(totals.crossCloudEgress),
    };
  });

  const dimChartData = ["cost", "capabilityFit", "reliability", "securityAlignment", "regionalPerformanceFit", "operationalSimplicity"].map(
    (dimKey) => {
      const row: Record<string, string | number> = {
        dimension:
          compared[0]?.scoreDimensions.find((d) => d.dimension === dimKey)?.label || dimKey,
      };
      compared.forEach((c) => {
        const d = c.scoreDimensions.find((item) => item.dimension === dimKey);
        row[c.name] = d ? d.normalizedScore : 0;
      });
      return row;
    }
  );

  const chartColors = ["#1E4ED8", "#0D9488", "#D97706", "#7C3AED"];

  return (
    <div className="space-y-6">
      <ProjectWorkflowBar project={activeProject} activeStep="compare" />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-ink">Compare Feasible Architectures</h1>
          <p className="text-sm text-muted">
            Side-by-side comparison across provider boundaries, cost fixtures (INR/month),
            dimensions, and missing/unknown data.
          </p>
        </div>
        <Link to={`/projects/${activeProject.projectId}/results`} className="btn-secondary">
          ← Back to Ranked Results
        </Link>
      </div>

      <NoticeBanner tone="info" title="Illustrative Demo Comparison — Missing Data Never Shown as Zero">
        Unmodeled cost meters are explicitly displayed as <strong>Unknown</strong> rather than ₹0.
        All costs are synthetic fixtures in INR/month (effective 2026-01-15), not live provider
        quotes.
      </NoticeBanner>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="panel-surface p-5 space-y-3">
          <h2 className="text-sm font-semibold text-ink">
            Estimated Monthly Cost Breakdown (Illustrative INR)
          </h2>
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%" minWidth={100} minHeight={240}>
              <BarChart data={costChartData} margin={{ top: 10, right: 16, left: 0, bottom: 10 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Compute" stackId="cost" fill="#1E4ED8" />
                <Bar dataKey="Database" stackId="cost" fill="#0D9488" />
                <Bar dataKey="Ingress & Egress" stackId="cost" fill="#64748B" />
                <Bar dataKey="Storage & Ops" stackId="cost" fill="#F59E0B" />
                <Bar dataKey="Cross-Cloud Egress" stackId="cost" fill="#DC2626" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="panel-surface p-5 space-y-3">
          <h2 className="text-sm font-semibold text-ink">
            Normalized Dimension Scores (0–100, Higher is Better)
          </h2>
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%" minWidth={100} minHeight={240}>
              <BarChart data={dimChartData} margin={{ top: 10, right: 16, left: 0, bottom: 10 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="dimension" tick={{ fontSize: 10 }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                {compared.map((c, idx) => (
                  <Bar
                    key={c.architectureId}
                    dataKey={c.name}
                    fill={chartColors[idx % chartColors.length]}
                  />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      {/* Comparison Matrix */}
      <section className="panel-surface p-5 overflow-x-auto">
        <table className="w-full text-left border-collapse text-xs">
          <thead>
            <tr className="border-b border-line">
              <th className="py-3 pr-4 font-semibold text-muted w-48">Comparison Dimension</th>
              {compared.map((c) => (
                <th key={c.architectureId} className="py-3 pr-4 min-w-[210px] align-top">
                  <div className="space-y-1.5">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="font-mono text-cobalt-700 font-bold">#{c.rankPosition}</span>
                      <span className="text-sm font-bold text-ink">{c.name}</span>
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {c.providers.map((p) => (
                        <ProviderBadge key={p} provider={p} />
                      ))}
                    </div>
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            <tr>
              <td className="py-3 pr-4 font-medium text-ink">Total Weighted Score</td>
              {compared.map((c) => (
                <td key={c.architectureId} className="py-3 pr-4 font-mono font-bold text-cobalt-700">
                  {c.totalScore?.toFixed(2)} / 100
                </td>
              ))}
            </tr>
            <tr>
              <td className="py-3 pr-4 font-medium text-ink">Monthly Estimate (INR)</td>
              {compared.map((c) => (
                <td key={c.architectureId} className="py-3 pr-4">
                  <p className="font-mono font-semibold text-ink">{formatINR(c.monthlyCostINR)}/mo</p>
                  <p className="text-[11px] text-muted">
                    Range: {formatINR(c.monthlyCostMinINR)} – {formatINR(c.monthlyCostMaxINR)}
                  </p>
                </td>
              ))}
            </tr>
            <tr>
              <td className="py-3 pr-4 font-medium text-ink">Estimate Completeness</td>
              {compared.map((c) => (
                <td key={c.architectureId} className="py-3 pr-4">
                  <StatusBadge tone={c.estimateStatus === "complete" ? "teal" : "amber"}>
                    {c.estimateStatus === "complete" ? "Complete" : "Incomplete (Unknown meter)"}
                  </StatusBadge>
                </td>
              ))}
            </tr>
            <tr>
              <td className="py-3 pr-4 font-medium text-ink">Cross-Cloud Edges &amp; Egress</td>
              {compared.map((c) => {
                const crossEdges = c.graph?.edges.filter((e) => e.crossesProviderBoundary) || [];
                const crossMeter = c.costBreakdown.find((li) =>
                  li.meter.toLowerCase().includes("cross-provider")
                );
                const unknownInterconnect = c.costBreakdown.find((li) => li.status === "unknown");
                return (
                  <td key={c.architectureId} className="py-3 pr-4 space-y-1">
                    <p className="font-medium text-ink">
                      {crossEdges.length} cross-provider edge(s)
                    </p>
                    <p className="text-muted">
                      Egress:{" "}
                      {crossMeter
                        ? `${formatINR(crossMeter.monthlyINR)}/mo`
                        : "Single-cloud (no cross-cloud egress)"}
                    </p>
                    {unknownInterconnect && (
                      <p className="text-amber-700 font-medium">
                        Private interconnect: Unknown
                      </p>
                    )}
                  </td>
                );
              })}
            </tr>
            {(Object.keys(ROLE_LABELS) as CapabilityRole[]).map((role) => (
              <tr key={role}>
                <td className="py-2.5 pr-4 font-medium text-muted">{ROLE_LABELS[role]}</td>
                {compared.map((c) => {
                  const node = c.graph?.nodes.find((n) => n.role === role);
                  return (
                    <td key={c.architectureId} className="py-2.5 pr-4">
                      {node ? (
                        <div>
                          <p className="font-medium text-ink">{node.serviceName}</p>
                          <p className="font-mono text-[11px] text-muted">
                            {node.provider.toUpperCase()} · {node.region}
                          </p>
                        </div>
                      ) : (
                        <span className="text-amber-700 font-medium">Unknown / Unmapped</span>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
            <tr>
              <td className="py-3 pr-4 font-medium text-ink">Action</td>
              {compared.map((c) => (
                <td key={c.architectureId} className="py-3 pr-4">
                  <button
                    type="button"
                    className="btn-primary !px-3 !py-1.5 text-xs"
                    onClick={() => {
                      setSelectedArchitectureId(c.architectureId);
                      navigate(`/projects/${activeProject.projectId}/studio/${c.architectureId}`);
                    }}
                  >
                    Open in Studio
                  </button>
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </section>
    </div>
  );
}
