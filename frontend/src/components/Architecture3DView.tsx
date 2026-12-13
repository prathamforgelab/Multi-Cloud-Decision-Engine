import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RotateCcw } from "lucide-react";
import { PROVIDER_META } from "../lib/format";
import type { ArchitectureGraph } from "../types/domain";

interface ProjectedLabel {
  id: string;
  label: string;
  providerShort: string;
  x: number;
  y: number;
  visible: boolean;
}

function toScenePos(x: number, y: number, z: number): THREE.Vector3 {
  return new THREE.Vector3((x - 380) / 75, 0.9 + (210 - y) / 260, z / 85);
}

export function Architecture3DView({
  graph,
  selectedNodeId,
  onSelectNode,
}: {
  graph: ArchitectureGraph;
  selectedNodeId: string | null;
  onSelectNode: (nodeId: string) => void;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);
  const nodeMeshesRef = useRef<Map<string, THREE.Mesh>>(new Map());
  const haloMeshesRef = useRef<Map<string, THREE.Mesh>>(new Map());
  const onSelectRef = useRef(onSelectNode);
  onSelectRef.current = onSelectNode;

  const [webglUnavailable, setWebglUnavailable] = useState(false);
  const [labels, setLabels] = useState<ProjectedLabel[]>([]);

  const setCameraPreset = (preset: "iso" | "top" | "front") => {
    const cam = cameraRef.current;
    const ctrl = controlsRef.current;
    if (!cam || !ctrl) return;
    if (preset === "iso") cam.position.set(7.5, 6.2, 8.5);
    if (preset === "top") cam.position.set(0.1, 11.5, 0.5);
    if (preset === "front") cam.position.set(0, 3.2, 10.5);
    ctrl.target.set(0, 0.8, 0);
    ctrl.update();
  };

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      setWebglUnavailable(true);
      return;
    }

    setWebglUnavailable(false);
    const width = container.clientWidth || 720;
    const height = container.clientHeight || 460;
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#F8FAFC");

    const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 100);
    camera.position.set(7.5, 6.2, 8.5);
    cameraRef.current = camera;

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.target.set(0, 0.8, 0);
    controlsRef.current = controls;

    // Lighting
    scene.add(new THREE.AmbientLight(0xffffff, 0.85));
    const dirLight = new THREE.DirectionalLight(0xffffff, 0.9);
    dirLight.position.set(6, 12, 8);
    scene.add(dirLight);

    // Subtle engineering grid
    const grid = new THREE.GridHelper(16, 16, 0xcbd5e1, 0xe2e8f0);
    scene.add(grid);

    const geometriesToDispose: THREE.BufferGeometry[] = [];
    const materialsToDispose: THREE.Material[] = [];

    // Provider zone base plates
    const uniqueProviders = Array.from(new Set(graph.nodes.map((n) => n.provider)));
    uniqueProviders.forEach((prov) => {
      const provNodes = graph.nodes.filter((n) => n.provider === prov);
      const avgX =
        provNodes.reduce((acc, n) => acc + toScenePos(n.position.x, n.position.y, n.position.z).x, 0) /
        Math.max(provNodes.length, 1);
      const plateGeo = new THREE.BoxGeometry(graph.hybrid ? 5.2 : 11.2, 0.08, 6.2);
      const plateMat = new THREE.MeshStandardMaterial({
        color: PROVIDER_META[prov].colorHex,
        transparent: true,
        opacity: 0.12,
      });
      geometriesToDispose.push(plateGeo);
      materialsToDispose.push(plateMat);
      const plate = new THREE.Mesh(plateGeo, plateMat);
      plate.position.set(graph.hybrid ? avgX : 0, 0.04, 0);
      scene.add(plate);
    });

    // Nodes & Selection Halos
    const nodeMeshes = new Map<string, THREE.Mesh>();
    const haloMeshes = new Map<string, THREE.Mesh>();
    const posById = new Map<string, THREE.Vector3>();

    graph.nodes.forEach((node) => {
      const pos = toScenePos(node.position.x, node.position.y, node.position.z);
      posById.set(node.id, pos);

      const color = new THREE.Color(PROVIDER_META[node.provider].colorHex);
      const boxGeo = new THREE.BoxGeometry(1.15, 0.72, 1.15);
      const boxMat = new THREE.MeshStandardMaterial({
        color,
        roughness: 0.35,
        metalness: 0.12,
      });
      geometriesToDispose.push(boxGeo);
      materialsToDispose.push(boxMat);
      const mesh = new THREE.Mesh(boxGeo, boxMat);
      mesh.position.copy(pos);
      mesh.userData = { nodeId: node.id };
      scene.add(mesh);
      nodeMeshes.set(node.id, mesh);

      const haloGeo = new THREE.RingGeometry(0.85, 1.04, 32);
      const haloMat = new THREE.MeshBasicMaterial({
        color: 0x1e4ed8,
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.9,
      });
      geometriesToDispose.push(haloGeo);
      materialsToDispose.push(haloMat);
      const halo = new THREE.Mesh(haloGeo, haloMat);
      halo.rotation.x = -Math.PI / 2;
      halo.position.set(pos.x, pos.y - 0.34, pos.z);
      halo.visible = node.id === selectedNodeId;
      scene.add(halo);
      haloMeshes.set(node.id, halo);
    });

    nodeMeshesRef.current = nodeMeshes;
    haloMeshesRef.current = haloMeshes;

    // Edges
    graph.edges.forEach((edge) => {
      const src = posById.get(edge.source);
      const tgt = posById.get(edge.target);
      if (!src || !tgt) return;

      const curve = new THREE.LineCurve3(src, tgt);
      const tubeGeo = new THREE.TubeGeometry(curve, 8, edge.crossesProviderBoundary ? 0.055 : 0.032, 8, false);
      const tubeMat = new THREE.MeshStandardMaterial({
        color: edge.crossesProviderBoundary ? 0xdc2626 : 0x475569,
        roughness: 0.4,
      });
      geometriesToDispose.push(tubeGeo);
      materialsToDispose.push(tubeMat);
      const tube = new THREE.Mesh(tubeGeo, tubeMat);
      scene.add(tube);
    });

    // Click Raycaster
    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    const handlePointerDown = (evt: PointerEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((evt.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((evt.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(Array.from(nodeMeshes.values()), false);
      if (hits.length > 0) {
        const hitId = hits[0].object.userData?.nodeId as string | undefined;
        if (hitId) onSelectRef.current(hitId);
      }
    };
    renderer.domElement.addEventListener("pointerdown", handlePointerDown);

    // Resize observer
    const handleResize = () => {
      if (!container) return;
      const w = container.clientWidth || 720;
      const h = container.clientHeight || 460;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener("resize", handleResize);

    // Animation & HTML label projection loop
    let animId = 0;
    let frameTick = 0;
    const animate = () => {
      animId = window.requestAnimationFrame(animate);
      controls.update();
      renderer.render(scene, camera);

      frameTick += 1;
      if (frameTick % 2 === 0 && container) {
        const w = container.clientWidth || 720;
        const h = container.clientHeight || 460;
        const nextLabels: ProjectedLabel[] = graph.nodes.map((node) => {
          const pos = posById.get(node.id)!.clone();
          pos.y += 0.65;
          pos.project(camera);
          return {
            id: node.id,
            label: node.serviceName,
            providerShort: PROVIDER_META[node.provider].short,
            x: (pos.x * 0.5 + 0.5) * w,
            y: (-pos.y * 0.5 + 0.5) * h,
            visible: pos.z < 1 && pos.z > -1,
          };
        });
        setLabels(nextLabels);
      }
    };
    animate();

    return () => {
      window.cancelAnimationFrame(animId);
      window.removeEventListener("resize", handleResize);
      renderer.domElement.removeEventListener("pointerdown", handlePointerDown);
      controls.dispose();
      grid.dispose();
      geometriesToDispose.forEach((g) => g.dispose());
      materialsToDispose.forEach((m) => m.dispose());
      renderer.dispose();
    };
  }, [graph]);

  // Synchronize selectedNodeId highlight without tearing down WebGL context
  useEffect(() => {
    haloMeshesRef.current.forEach((halo, nodeId) => {
      halo.visible = nodeId === selectedNodeId;
    });
    nodeMeshesRef.current.forEach((mesh, nodeId) => {
      const mat = mesh.material as THREE.MeshStandardMaterial;
      mat.emissive = new THREE.Color(nodeId === selectedNodeId ? 0x1e4ed8 : 0x000000);
      mat.emissiveIntensity = nodeId === selectedNodeId ? 0.35 : 0;
    });
  }, [selectedNodeId]);

  if (webglUnavailable) {
    return (
      <div className="h-[460px] rounded-panel border border-line bg-slate-50 flex flex-col items-center justify-center p-6 text-center space-y-2">
        <p className="text-sm font-semibold text-ink">3D WebGL renderer unavailable in this browser context</p>
        <p className="text-xs text-muted max-w-md">
          Use the synchronized 2D React Flow canvas or the accessible Node &amp; Edge List below to
          inspect every node and provider boundary.
        </p>
      </div>
    );
  }

  return (
    <div className="relative h-[460px] w-full rounded-panel border border-line bg-slate-50 overflow-hidden">
      <div ref={containerRef} className="h-full w-full" aria-label="Interactive 3D architecture canvas" />

      {/* Crisp HTML Projected Labels */}
      <div className="pointer-events-none absolute inset-0 overflow-hidden">
        {labels.map(
          (lbl) =>
            lbl.visible && (
              <button
                key={lbl.id}
                type="button"
                onClick={() => onSelectNode(lbl.id)}
                style={{
                  transform: `translate(-50%, -100%) translate(${lbl.x}px, ${lbl.y}px)`,
                }}
                className={`pointer-events-auto absolute top-0 left-0 rounded-md border px-2 py-0.5 text-[11px] font-medium shadow-sm whitespace-nowrap transition-colors ${
                  lbl.id === selectedNodeId
                    ? "bg-cobalt-600 text-white border-cobalt-700"
                    : "bg-white/95 text-ink border-slate-300 hover:border-cobalt-600"
                }`}
              >
                <span className="font-bold mr-1">{lbl.providerShort}</span>
                {lbl.label}
              </button>
            )
        )}
      </div>

      {/* Camera Preset Controls */}
      <div className="absolute top-3 right-3 flex items-center gap-1.5 bg-white/95 border border-line rounded-control p-1 shadow-sm">
        <button
          type="button"
          className="px-2 py-1 text-xs font-medium text-ink hover:bg-slate-100 rounded"
          onClick={() => setCameraPreset("iso")}
        >
          Isometric
        </button>
        <button
          type="button"
          className="px-2 py-1 text-xs font-medium text-ink hover:bg-slate-100 rounded"
          onClick={() => setCameraPreset("top")}
        >
          Top
        </button>
        <button
          type="button"
          className="px-2 py-1 text-xs font-medium text-ink hover:bg-slate-100 rounded inline-flex items-center gap-1"
          onClick={() => setCameraPreset("front")}
          aria-label="Reset camera"
        >
          <RotateCcw className="h-3 w-3" aria-hidden="true" />
          Front
        </button>
      </div>

      <div className="absolute bottom-3 left-3 bg-white/90 border border-line rounded-control px-3 py-1.5 text-[11px] text-muted">
        Drag to orbit · Scroll to zoom · Click a node or label to synchronize inspector
      </div>
    </div>
  );
}
