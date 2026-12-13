import { lazy, Suspense, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Box, FileCode2, ListTree, Network } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { ROLE_LABELS } from "../lib/format";
import { useWorkspace } from "../context/WorkspaceContext";
import { ProjectWorkflowBar } from "../components/ProjectWorkflowBar";
import { EmptyState, NoticeBanner, PanelSkeleton, ProviderBadge, StatusBadge } from "../components/ui";
import type { ArchitectureGraph } from "../types/domain";

const Architecture2DView = lazy(() =>
  import("../components/Architecture2DView").then((m) => ({ default: m.Architecture2DView }))
);
const Architecture3DView = lazy(() =>
  import("../components/Architecture3DView").then((m) => ({ default: m.Architecture3DView }))
);

export function ArchitectureStudioPage() {
  const { id, archId } = useParams<{ id?: string; archId?: string }>();
  const navigate = useNavigate();
  const {
    activeProject,
    selectedArchitectureId,
    selectedNodeId,
    selectedEdgeId,
    setSelectedArchitectureId,
    setSelectedNodeId,
    setSelectedEdgeId,
    selectProject,
    pushToast,
  } = useWorkspace();

  const [viewMode, setViewMode] = useState<"2d" | "3d" | "list">("2d");
  const [graph, setGraph] = useState<ArchitectureGraph | null>(null);
  const [graphError, setGraphError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (id && activeProject?.projectId !== id) {
      void selectProject(id);
    }
  }, [id, activeProject?.projectId, selectProject]);

  const feasible = (activeProject?.architectures || []).filter((a) => a.feasible);
  const effectiveArchId =
    archId ||
    selectedArchitectureId ||
    feasible[0]?.architectureId ||
    null;

  useEffect(() => {
    if (!effectiveArchId) {
      setGraph(null);
      setGraphError(null);
      return;
    }
    setSelectedArchitectureId(effectiveArchId);
    setLoading(true);
    setGraphError(null);
    void api
      .getArchitectureGraph(effectiveArchId)
      .then((g) => {
        setGraph(g);
        setGraphError(null);
        setSelectedNodeId((prev) =>
          prev && g.nodes.some((n) => n.id === prev) ? prev : g.nodes[0]?.id || null
        );
      })
      .catch((err) => {
        const msg = err instanceof ApiError ? err.message : "Could not load architecture graph.";
        setGraph(null);
        setGraphError(msg);
        pushToast({ tone: "error", title: "Graph load failed", detail: msg });
      })
      .finally(() => setLoading(false));
  }, [effectiveArchId, pushToast, setSelectedArchitectureId, setSelectedNodeId]);

  const handleSelectNode = (nodeId: string) => {
    setSelectedNodeId(nodeId);
    setSelectedEdgeId(null);
  };

  const handleSelectEdge = (edgeId: string) => {
    setSelectedEdgeId(edgeId);
    setSelectedNodeId(null);
  };

  if (!activeProject) {
    return (
      <EmptyState
        icon={<Network className="h-5 w-5" aria-hidden="true" />}
        title="No project loaded in Architecture Studio"
        description="Load the Sample REST API Platform from Overview or select a project with generated recommendations."
        action={
          <Link to="/" className="btn-primary">
            Go to Overview
          </Link>
        }
      />
    );
  }

  if (feasible.length === 0) {
    return (
      <div className="space-y-6">
        <ProjectWorkflowBar project={activeProject} activeStep="studio" />
        <EmptyState
          icon={<Network className="h-5 w-5" aria-hidden="true" />}
          title="No feasible architecture graph available yet"
          description="Confirm requirements and generate candidate recommendations first so the shared 2D/3D graph can be inspected."
          action={
            <Link to={`/projects/${activeProject.projectId}/requirements`} className="btn-primary">
              Go to Requirement Review
            </Link>
          }
        />
      </div>
    );
  }

  const selectedNode = graph?.nodes.find((n) => n.id === selectedNodeId) || null;
  const selectedEdge = graph?.edges.find((e) => e.id === selectedEdgeId) || null;

  return (
    <div className="space-y-6">
      <ProjectWorkflowBar project={activeProject} activeStep="studio" />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-ink">Synchronized 2D / 3D Architecture Studio</h1>
          <p className="text-sm text-muted">
            Both 2D React Flow and 3D Three.js renderers consume the exact same graph JSON keyed by
            stable node IDs.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <label htmlFor="studio-arch-select" className="sr-only">
            Select candidate architecture
          </label>
          <select
            id="studio-arch-select"
            className="control-input !w-auto min-w-[230px]"
            value={effectiveArchId || ""}
            onChange={(e) => {
              const nextId = e.target.value;
              setSelectedArchitectureId(nextId);
              navigate(`/projects/${activeProject.projectId}/studio/${nextId}`);
            }}
          >
            {feasible.map((a) => (
              <option key={a.architectureId} value={a.architectureId}>
                #{a.rankPosition} {a.name}
              </option>
            ))}
          </select>

          {effectiveArchId && (
            <Link
              to={`/projects/${activeProject.projectId}/terraform/${effectiveArchId}`}
              className="btn-primary"
            >
              <FileCode2 className="h-4 w-4" aria-hidden="true" />
              Open in Terraform Lab
            </Link>
          )}
        </div>
      </div>

      {graphError ? (
        <NoticeBanner tone="danger" title="Could not load architecture graph">
          {graphError}
        </NoticeBanner>
      ) : loading || !graph ? (
        <PanelSkeleton lines={6} />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Canvas + Accessible List */}
          <div className="lg:col-span-8 space-y-4">
            <div className="panel-surface p-4 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2" role="tablist" aria-label="Architecture view modes">
                  <button
                    type="button"
                    role="tab"
                    aria-selected={viewMode === "2d"}
                    onClick={() => setViewMode("2d")}
                    className={`inline-flex items-center gap-1.5 rounded-control px-3.5 py-1.5 text-xs font-medium ${
                      viewMode === "2d"
                        ? "bg-cobalt-600 text-white"
                        : "bg-slate-100 text-ink hover:bg-slate-200"
                    }`}
                  >
                    <Network className="h-3.5 w-3.5" aria-hidden="true" />
                    2D Graph (React Flow)
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={viewMode === "3d"}
                    onClick={() => setViewMode("3d")}
                    className={`inline-flex items-center gap-1.5 rounded-control px-3.5 py-1.5 text-xs font-medium ${
                      viewMode === "3d"
                        ? "bg-cobalt-600 text-white"
                        : "bg-slate-100 text-ink hover:bg-slate-200"
                    }`}
                  >
                    <Box className="h-3.5 w-3.5" aria-hidden="true" />
                    3D View (Three.js)
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={viewMode === "list"}
                    onClick={() => setViewMode("list")}
                    className={`inline-flex items-center gap-1.5 rounded-control px-3.5 py-1.5 text-xs font-medium ${
                      viewMode === "list"
                        ? "bg-cobalt-600 text-white"
                        : "bg-slate-100 text-ink hover:bg-slate-200"
                    }`}
                  >
                    <ListTree className="h-3.5 w-3.5" aria-hidden="true" />
                    Accessible Node/Edge List
                  </button>
                </div>

                <div className="flex items-center gap-1.5">
                  {graph.providers.map((p) => (
                    <ProviderBadge key={p} provider={p} />
                  ))}
                </div>
              </div>

              {viewMode === "2d" && (
                <Suspense fallback={<PanelSkeleton lines={5} />}>
                  <Architecture2DView
                    graph={graph}
                    selectedNodeId={selectedNodeId}
                    selectedEdgeId={selectedEdgeId}
                    onSelectNode={handleSelectNode}
                    onSelectEdge={handleSelectEdge}
                  />
                </Suspense>
              )}

              {viewMode === "3d" && (
                <Suspense fallback={<PanelSkeleton lines={5} />}>
                  <Architecture3DView
                    graph={graph}
                    selectedNodeId={selectedNodeId}
                    onSelectNode={handleSelectNode}
                  />
                </Suspense>
              )}

              {/* Provider boundary legend */}
              <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-muted border-t border-line pt-3">
                <div className="flex flex-wrap items-center gap-4">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-5 rounded-sm bg-slate-600 inline-block" />
                    Intra-provider edge
                  </span>
                  <span className="inline-flex items-center gap-1.5 text-crimson-700 font-medium">
                    <span className="h-0.5 w-5 border-t-2 border-dashed border-crimson-600 inline-block" />
                    Cross-provider boundary (egress &amp; latency)
                  </span>
                </div>
                <span className="font-mono">
                  Selected ID: {selectedNodeId || selectedEdgeId || "none"}
                </span>
              </div>
            </div>

            {/* Always-available Accessible Node & Edge List */}
            <section
              aria-label="Accessible graph node and edge table"
              className="panel-surface p-5 space-y-4"
            >
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink">
                  Accessible Node &amp; Edge Index (Keyboard-Synchronized)
                </h2>
                <span className="text-xs text-muted">
                  {graph.nodes.length} nodes · {graph.edges.length} edges
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-muted mb-2">
                    Nodes
                  </h3>
                  <ul className="space-y-1.5">
                    {graph.nodes.map((node) => (
                      <li key={node.id}>
                        <button
                          type="button"
                          onClick={() => handleSelectNode(node.id)}
                          className={`w-full text-left rounded-control border px-3 py-2 text-xs transition-colors flex items-center justify-between gap-2 ${
                            node.id === selectedNodeId
                              ? "border-cobalt-600 bg-cobalt-50 text-ink"
                              : "border-line hover:bg-slate-50"
                          }`}
                        >
                          <div className="min-w-0">
                            <p className="font-semibold truncate">{node.serviceName}</p>
                            <p className="text-[11px] text-muted font-mono">
                              {node.id} · {ROLE_LABELS[node.role]} · {node.region}
                            </p>
                          </div>
                          <ProviderBadge provider={node.provider} />
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>

                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-muted mb-2">
                    Edges / Data Flows
                  </h3>
                  <ul className="space-y-1.5">
                    {graph.edges.map((edge) => (
                      <li key={edge.id}>
                        <button
                          type="button"
                          onClick={() => handleSelectEdge(edge.id)}
                          className={`w-full text-left rounded-control border px-3 py-2 text-xs transition-colors flex items-center justify-between gap-2 ${
                            edge.id === selectedEdgeId
                              ? "border-cobalt-600 bg-cobalt-50 text-ink"
                              : "border-line hover:bg-slate-50"
                          }`}
                        >
                          <div className="min-w-0">
                            <p className="font-semibold truncate">
                              {edge.source} → {edge.target}
                            </p>
                            <p className="text-[11px] text-muted">
                              {edge.protocol} · {edge.dataClass}
                            </p>
                          </div>
                          <StatusBadge tone={edge.crossesProviderBoundary ? "crimson" : "teal"}>
                            {edge.crossesProviderBoundary ? "Cross-Cloud" : "Same-Cloud"}
                          </StatusBadge>
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </section>
          </div>

          {/* Side Inspector */}
          <aside className="lg:col-span-4 panel-surface p-5 space-y-4 sticky top-28">
            <h2 className="text-base font-semibold text-ink">Graph Inspector</h2>

            {selectedNode ? (
              <div className="space-y-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <ProviderBadge provider={selectedNode.provider} />
                  <span className="font-mono text-muted">{selectedNode.id}</span>
                </div>
                <div>
                  <h3 className="text-base font-bold text-ink">{selectedNode.serviceName}</h3>
                  <p className="text-muted mt-0.5">{ROLE_LABELS[selectedNode.role]}</p>
                </div>

                <dl className="grid grid-cols-2 gap-2 border-y border-line py-3">
                  <div>
                    <dt className="text-muted">Region</dt>
                    <dd className="font-mono font-semibold text-ink">{selectedNode.region}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Service ID</dt>
                    <dd className="font-mono text-ink truncate">{selectedNode.serviceId}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">SLA Fixture</dt>
                    <dd className="font-mono text-ink">
                      {String(selectedNode.attributes.slaPct ?? "N/A")}%
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted">Capability Match</dt>
                    <dd className="font-medium text-teal-700">
                      {String(selectedNode.attributes.capabilityMatch ?? "matched")}
                    </dd>
                  </div>
                </dl>

                {typeof selectedNode.attributes.summary === "string" && (
                  <p className="text-muted leading-relaxed">{selectedNode.attributes.summary}</p>
                )}

                {Array.isArray(selectedNode.attributes.limitations) &&
                  selectedNode.attributes.limitations.length > 0 && (
                    <div className="space-y-1">
                      <p className="font-semibold text-ink">Caveats &amp; Assumptions</p>
                      <ul className="list-disc pl-4 space-y-1 text-muted">
                        {(selectedNode.attributes.limitations as string[]).map((lim, idx) => (
                          <li key={idx}>{lim}</li>
                        ))}
                      </ul>
                    </div>
                  )}
              </div>
            ) : selectedEdge ? (
              <div className="space-y-3 text-xs">
                <div className="flex items-center justify-between">
                  <StatusBadge tone={selectedEdge.crossesProviderBoundary ? "crimson" : "teal"}>
                    {selectedEdge.crossesProviderBoundary
                      ? "Cross-Provider Boundary"
                      : "Intra-Provider Flow"}
                  </StatusBadge>
                  <span className="font-mono text-muted">{selectedEdge.id}</span>
                </div>
                <h3 className="text-base font-bold text-ink">
                  {selectedEdge.source} → {selectedEdge.target}
                </h3>
                <dl className="grid grid-cols-2 gap-2 border-y border-line py-3">
                  <div>
                    <dt className="text-muted">Protocol</dt>
                    <dd className="font-mono font-semibold text-ink">{selectedEdge.protocol}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Data Class</dt>
                    <dd className="text-ink">{selectedEdge.dataClass}</dd>
                  </div>
                </dl>
                <NoticeBanner
                  tone={selectedEdge.crossesProviderBoundary ? "warning" : "info"}
                  title="Egress & Boundary Implication"
                >
                  {selectedEdge.egressNote}
                </NoticeBanner>
              </div>
            ) : (
              <p className="text-xs text-muted">
                Click any node or edge in 2D, 3D, or the accessible list to inspect details.
              </p>
            )}
          </aside>
        </div>
      )}
    </div>
  );
}
