import { useMemo } from "react";
import {
  Background,
  Controls,
  Edge,
  Handle,
  MarkerType,
  MiniMap,
  Node,
  NodeProps,
  Position,
  ReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { PROVIDER_META, ROLE_LABELS } from "../lib/format";
import type { ArchitectureGraph, GraphNode } from "../types/domain";

interface CloudNodeData extends Record<string, unknown> {
  graphNode: GraphNode;
  isSelected: boolean;
}

function CloudServiceNode({ data }: NodeProps<Node<CloudNodeData>>) {
  const { graphNode, isSelected } = data;
  const prov = PROVIDER_META[graphNode.provider];

  return (
    <div
      className={`w-56 rounded-panel bg-white border-2 px-3.5 py-2.5 shadow-sm transition-all ${
        isSelected
          ? "ring-4 ring-cobalt-600/25 border-cobalt-600"
          : "border-slate-200 hover:border-slate-400"
      }`}
    >
      <Handle type="target" position={Position.Left} className="!bg-slate-400 !w-2 !h-2" />
      <div className="flex items-center justify-between gap-2 mb-1">
        <span
          className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-bold border ${prov.badgeClass}`}
        >
          {prov.short}
        </span>
        <span className="font-mono text-[10px] text-muted">{graphNode.region}</span>
      </div>
      <p className="text-xs font-semibold text-ink leading-snug">{graphNode.serviceName}</p>
      <p className="text-[11px] text-muted mt-0.5">{ROLE_LABELS[graphNode.role]}</p>
      <p className="text-[10px] font-mono text-slate-400 mt-1">{graphNode.id}</p>
      <Handle type="source" position={Position.Right} className="!bg-cobalt-600 !w-2 !h-2" />
    </div>
  );
}

const nodeTypes = { cloudService: CloudServiceNode };

export function Architecture2DView({
  graph,
  selectedNodeId,
  selectedEdgeId,
  onSelectNode,
  onSelectEdge,
}: {
  graph: ArchitectureGraph;
  selectedNodeId: string | null;
  selectedEdgeId: string | null;
  onSelectNode: (nodeId: string) => void;
  onSelectEdge: (edgeId: string) => void;
}) {
  const nodes: Array<Node<CloudNodeData>> = useMemo(
    () =>
      graph.nodes.map((n) => ({
        id: n.id,
        type: "cloudService",
        position: { x: n.position.x, y: n.position.y },
        selected: n.id === selectedNodeId,
        data: { graphNode: n, isSelected: n.id === selectedNodeId },
      })),
    [graph.nodes, selectedNodeId]
  );

  const edges: Edge[] = useMemo(
    () =>
      graph.edges.map((e) => {
        const active = e.id === selectedEdgeId;
        const strokeColor = e.crossesProviderBoundary
          ? "#DC2626"
          : active
            ? "#1E4ED8"
            : "#475569";
        return {
          id: e.id,
          source: e.source,
          target: e.target,
          label: e.crossesProviderBoundary ? `${e.label} · CROSS-CLOUD` : e.label,
          animated: e.crossesProviderBoundary || active,
          selected: active,
          markerEnd: { type: MarkerType.ArrowClosed, color: strokeColor },
          style: {
            stroke: strokeColor,
            strokeWidth: active ? 2.8 : e.crossesProviderBoundary ? 2.2 : 1.6,
            strokeDasharray: e.crossesProviderBoundary ? "6 4" : undefined,
          },
          labelStyle: {
            fontSize: 10,
            fontWeight: e.crossesProviderBoundary ? 700 : 500,
            fill: e.crossesProviderBoundary ? "#B91C1C" : "#334155",
          },
          labelBgStyle: {
            fill: e.crossesProviderBoundary ? "#FEF2F2" : "#FFFFFF",
            fillOpacity: 0.92,
          },
        };
      }),
    [graph.edges, selectedEdgeId]
  );

  return (
    <div className="h-[460px] w-full rounded-panel border border-line bg-slate-50/70 overflow-hidden">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={{ padding: 0.2 }}
        onNodeClick={(_evt, node) => onSelectNode(node.id)}
        onEdgeClick={(_evt, edge) => onSelectEdge(edge.id)}
        proOptions={{ hideAttribution: true }}
      >
        <Background gap={20} color="#E2E8F0" />
        <Controls showInteractive={false} />
        <MiniMap
          nodeColor={(n) => {
            const gn = (n.data as CloudNodeData | undefined)?.graphNode;
            return gn ? PROVIDER_META[gn.provider].colorHex : "#64748B";
          }}
          maskColor="rgba(241, 245, 249, 0.7)"
        />
      </ReactFlow>
    </div>
  );
}
