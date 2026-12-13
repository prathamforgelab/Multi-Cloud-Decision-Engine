"""Provider-neutral architecture graph serializer consumed identically by 2D and 3D views."""

from typing import Any

from app.schemas.domain import (
    ArchitectureGraphResponse,
    CapabilityRole,
    GraphEdge,
    GraphNode,
    GraphPosition,
    ProviderCode,
)

ROLE_ORDER: dict[str, int] = {
    "networking-ingress": 0,
    "compute": 1,
    "relational-database": 2,
    "object-storage": 3,
    "identity-access": 4,
    "observability": 5,
}

# Stable node IDs independent of provider or display label so 2D React Flow and 3D Three.js
# synchronize selection cleanly.
ROLE_NODE_LAYOUT: dict[CapabilityRole, dict[str, Any]] = {
    "networking-ingress": {
        "id": "node_ingress",
        "label": "TLS Ingress",
        "x": 90.0,
        "y": 210.0,
        "z": 0.0,
    },
    "compute": {
        "id": "node_api",
        "label": "API Runtime",
        "x": 360.0,
        "y": 210.0,
        "z": 0.0,
    },
    "relational-database": {
        "id": "node_db",
        "label": "Relational DB",
        "x": 680.0,
        "y": 90.0,
        "z": -160.0,
    },
    "object-storage": {
        "id": "node_storage",
        "label": "Object Storage",
        "x": 680.0,
        "y": 330.0,
        "z": 160.0,
    },
    "identity-access": {
        "id": "node_identity",
        "label": "Identity & Secrets",
        "x": 360.0,
        "y": 40.0,
        "z": -180.0,
    },
    "observability": {
        "id": "node_observability",
        "label": "Observability",
        "x": 360.0,
        "y": 390.0,
        "z": 180.0,
    },
}

EDGE_TOPOLOGY: tuple[dict[str, str], ...] = (
    {
        "id": "edge_ingress_api",
        "source_role": "networking-ingress",
        "target_role": "compute",
        "label": "HTTPS / TLS 1.3",
        "relationship": "routes_traffic",
        "protocol": "HTTPS",
        "dataClass": "public API requests",
    },
    {
        "id": "edge_api_db",
        "source_role": "compute",
        "target_role": "relational-database",
        "label": "SQL / TLS",
        "relationship": "reads_writes",
        "protocol": "TCP/5432 (TLS)",
        "dataClass": "application relational data",
    },
    {
        "id": "edge_api_storage",
        "source_role": "compute",
        "target_role": "object-storage",
        "label": "S3/Blob HTTPS",
        "relationship": "stores_objects",
        "protocol": "HTTPS",
        "dataClass": "user uploaded objects",
    },
    {
        "id": "edge_api_identity",
        "source_role": "compute",
        "target_role": "identity-access",
        "label": "OIDC / Secrets",
        "relationship": "authenticates_reads_secrets",
        "protocol": "HTTPS/IAM",
        "dataClass": "credentials & tokens",
    },
    {
        "id": "edge_api_observability",
        "source_role": "compute",
        "target_role": "observability",
        "label": "Logs & Metrics",
        "relationship": "emits_telemetry",
        "protocol": "HTTPS/OTLP",
        "dataClass": "operational telemetry",
    },
)


EDGE_ORDER: dict[str, int] = {
    "edge_ingress_api": 0,
    "edge_api_db": 1,
    "edge_api_storage": 2,
    "edge_api_identity": 3,
    "edge_api_observability": 4,
}


def build_architecture_graph(
    architecture_id: str,
    architecture_name: str,
    providers: list[ProviderCode],
    hybrid: bool,
    role_assignments: dict[CapabilityRole, dict[str, Any]],
) -> ArchitectureGraphResponse:
    """Serialize candidate role assignments into a shared provider-neutral 2D/3D graph."""
    nodes: list[GraphNode] = []
    node_by_role: dict[CapabilityRole, GraphNode] = {}

    for role, layout in ROLE_NODE_LAYOUT.items():
        if role not in role_assignments:
            continue
        assignment = role_assignments[role]
        node = GraphNode(
            id=layout["id"],
            role=role,
            provider=assignment["provider"],
            serviceId=assignment["serviceId"],
            serviceName=assignment["serviceName"],
            label=f"{layout['label']} ({assignment['serviceName']})",
            region=assignment["region"],
            position=GraphPosition(x=layout["x"], y=layout["y"], z=layout["z"]),
            attributes={
                "demo": True,
                "slaPct": assignment.get("slaPct"),
                "encryptionAtRest": assignment.get("encryptionAtRest"),
                "encryptionInTransit": assignment.get("encryptionInTransit"),
                "limitations": assignment.get("limitations", []),
                "summary": assignment.get("summary", ""),
                "capabilityMatch": "confirmed_required" if assignment.get("required") else "supporting_baseline",
            },
        )
        nodes.append(node)
        node_by_role[role] = node

    edges: list[GraphEdge] = []
    for spec in EDGE_TOPOLOGY:
        src_role: CapabilityRole = spec["source_role"]  # type: ignore[assignment]
        tgt_role: CapabilityRole = spec["target_role"]  # type: ignore[assignment]
        if src_role not in node_by_role or tgt_role not in node_by_role:
            continue
        src_node = node_by_role[src_role]
        tgt_node = node_by_role[tgt_role]
        crosses = src_node.provider != tgt_node.provider
        egress_note = (
            f"Cross-provider boundary ({src_node.provider.upper()} → {tgt_node.provider.upper()}): "
            "adds internet/interconnect egress charges, cross-cloud IAM trust, and latency sensitivity."
            if crosses
            else f"Intra-provider traffic within {src_node.provider.upper()} ({src_node.region})."
        )
        edges.append(
            GraphEdge(
                id=spec["id"],
                source=src_node.id,
                target=tgt_node.id,
                label=spec["label"],
                relationship=spec["relationship"],
                protocol=spec["protocol"],
                dataClass=spec["dataClass"],
                crossesProviderBoundary=crosses,
                egressNote=egress_note,
            )
        )

    return ArchitectureGraphResponse(
        architectureId=architecture_id,
        architectureName=architecture_name,
        providers=providers,
        hybrid=hybrid,
        nodes=nodes,
        edges=edges,
    )
