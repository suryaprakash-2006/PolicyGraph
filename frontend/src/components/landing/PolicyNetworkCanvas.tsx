import { Component, useMemo, useRef, useState, type ReactNode } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import {
  ILLUSTRATIVE_EDGES,
  ILLUSTRATIVE_NODES,
  NODE_META,
  type ArchEdge,
  type ArchNode,
} from "./networkData";
import { NetworkFallback } from "./NetworkFallback";

class CanvasErrorBoundary extends Component<
  { children: ReactNode; fallback: ReactNode },
  { hasError: boolean }
> {
  state = { hasError: false };

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  render() {
    if (this.state.hasError) return this.props.fallback;
    return this.props.children;
  }
}

function AmbientParticles({ count = 170, reducedMotion = false }: { count?: number; reducedMotion?: boolean }) {
  const ref = useRef<THREE.Points>(null);

  const positions = useMemo(() => {
    const arr = new Float32Array(count * 3);
    // Deterministic seeded distribution so renders are reproducible and calm.
    let seed = 4219;
    const rand = () => {
      seed = (seed * 16807) % 2147483647;
      return (seed - 1) / 2147483646;
    };
    for (let i = 0; i < count; i++) {
      arr[i * 3] = (rand() - 0.5) * 14;
      arr[i * 3 + 1] = (rand() - 0.5) * 9;
      arr[i * 3 + 2] = (rand() - 0.5) * 8 - 1;
    }
    return arr;
  }, [count]);

  useFrame(({ clock }) => {
    if (!ref.current || reducedMotion) return;
    ref.current.rotation.y = clock.elapsedTime * 0.018;
  });

  return (
    <points ref={ref}>
      <bufferGeometry>
        <bufferAttribute
          attach="attributes-position"
          count={count}
          array={positions}
          itemSize={3}
        />
      </bufferGeometry>
      <pointsMaterial
        color="#67E8F9"
        size={0.032}
        transparent
        opacity={0.42}
        sizeAttenuation
        depthWrite={false}
      />
    </points>
  );
}

function CurvedConnection({
  edge,
  source,
  target,
  highlighted,
  index,
  reducedMotion,
}: {
  edge: ArchEdge;
  source: ArchNode;
  target: ArchNode;
  highlighted: boolean;
  index: number;
  reducedMotion: boolean;
}) {
  const pulseRef = useRef<THREE.Mesh>(null);

  const { curve, tubeGeom } = useMemo(() => {
    const p0 = new THREE.Vector3(...source.position);
    const p2 = new THREE.Vector3(...target.position);
    const mid = p0.clone().add(p2).multiplyScalar(0.5);
    const lift = edge.accent ? 0.36 : 0.2;
    mid.y += lift * (index % 2 === 0 ? 1 : 0.55);
    mid.z += 0.22 * (index % 3 === 0 ? 1 : -0.6);
    const c = new THREE.QuadraticBezierCurve3(p0, mid, p2);
    const geom = new THREE.TubeGeometry(c, 28, highlighted ? 0.018 : 0.01, 6, false);
    return { curve: c, tubeGeom: geom };
  }, [source, target, edge.accent, highlighted, index]);

  useFrame(({ clock }) => {
    if (!pulseRef.current) return;
    if (reducedMotion) {
      pulseRef.current.position.copy(curve.getPoint((index * 0.23) % 1));
      return;
    }
    const speed = edge.accent ? 0.28 : 0.19;
    const t = (clock.elapsedTime * speed + index * 0.17) % 1;
    pulseRef.current.position.copy(curve.getPoint(t));
  });

  const color = highlighted
    ? "#22D3EE"
    : edge.accent
    ? "#0EA5E9"
    : "#334155";

  return (
    <group>
      <mesh geometry={tubeGeom}>
        <meshBasicMaterial
          color={color}
          transparent
          opacity={highlighted ? 0.92 : edge.accent ? 0.55 : 0.42}
        />
      </mesh>
      <mesh ref={pulseRef}>
        <sphereGeometry args={[highlighted ? 0.055 : 0.036, 10, 10]} />
        <meshBasicMaterial
          color={edge.accent || highlighted ? "#67E8F9" : "#93C5FD"}
          transparent
          opacity={highlighted ? 0.95 : 0.7}
        />
      </mesh>
    </group>
  );
}

function NodeGlyph({
  node,
  active,
  dimmed,
  index,
  reducedMotion,
  onHover,
  onSelect,
}: {
  node: ArchNode;
  active: boolean;
  dimmed: boolean;
  index: number;
  reducedMotion: boolean;
  onHover: (node: ArchNode | null) => void;
  onSelect: (node: ArchNode) => void;
}) {
  const groupRef = useRef<THREE.Group>(null);
  const ringRef = useRef<THREE.Mesh>(null);
  const meta = NODE_META[node.kind];

  useFrame(({ clock }) => {
    const t = clock.elapsedTime;
    if (groupRef.current) {
      groupRef.current.position.y = reducedMotion
        ? node.position[1]
        : node.position[1] + Math.sin(t * 0.9 + index * 0.85) * 0.065;
      const targetScale = active ? 1.24 : dimmed ? 0.92 : 1;
      groupRef.current.scale.lerp(
        new THREE.Vector3(targetScale, targetScale, targetScale),
        reducedMotion ? 0.35 : 0.1
      );
      if (!reducedMotion && (node.kind === "medicare" || node.kind === "evidence")) {
        groupRef.current.rotation.y = t * 0.35 + index;
      }
    }
    if (ringRef.current) {
      ringRef.current.rotation.z = reducedMotion ? 0.4 : t * 0.5;
      ringRef.current.rotation.x = Math.PI * 0.36;
    }
  });

  const opacity = dimmed ? 0.42 : 0.96;

  return (
    <group
      ref={groupRef}
      position={node.position}
      onPointerOver={(e) => {
        e.stopPropagation();
        document.body.style.cursor = "pointer";
        onHover(node);
      }}
      onPointerOut={() => {
        document.body.style.cursor = "auto";
        onHover(null);
      }}
      onClick={(e) => {
        e.stopPropagation();
        onSelect(node);
      }}
    >
      {node.kind === "medicare" ? (
        <>
          <mesh>
            <octahedronGeometry args={[0.36, 0]} />
            <meshStandardMaterial
              color={meta.color}
              emissive={meta.emissive}
              emissiveIntensity={active ? 1.15 : 0.7}
              roughness={0.2}
              metalness={0.65}
              transparent
              opacity={opacity}
            />
          </mesh>
          <mesh ref={ringRef}>
            <torusGeometry args={[0.58, 0.018, 12, 48]} />
            <meshBasicMaterial color="#22D3EE" transparent opacity={0.65} />
          </mesh>
          <mesh rotation={[Math.PI * 0.5, 0.4, 0]}>
            <torusGeometry args={[0.72, 0.01, 10, 48]} />
            <meshBasicMaterial color="#60A5FA" transparent opacity={0.32} />
          </mesh>
        </>
      ) : node.kind === "payer" ? (
        <mesh rotation={[0.25, 0.4, 0]}>
          <cylinderGeometry args={[0.28, 0.28, 0.22, 6]} />
          <meshStandardMaterial
            color={meta.color}
            emissive={meta.emissive}
            emissiveIntensity={active ? 0.9 : 0.42}
            roughness={0.28}
            metalness={0.6}
            transparent
            opacity={opacity}
          />
        </mesh>
      ) : node.kind === "policy" ? (
        <mesh rotation={[0.15, -0.25, 0.06]}>
          <boxGeometry args={[0.34, 0.42, 0.08]} />
          <meshStandardMaterial
            color={meta.color}
            emissive={meta.emissive}
            emissiveIntensity={active ? 0.85 : 0.35}
            roughness={0.3}
            metalness={0.45}
            transparent
            opacity={opacity}
          />
        </mesh>
      ) : node.kind === "version" ? (
        <group rotation={[Math.PI * 0.32, 0.2, 0]}>
          <mesh position={[0, 0.05, 0]}>
            <torusGeometry args={[0.2, 0.036, 12, 28]} />
            <meshStandardMaterial
              color={meta.color}
              emissive={meta.emissive}
              emissiveIntensity={active ? 0.9 : 0.42}
              roughness={0.25}
              metalness={0.6}
              transparent
              opacity={opacity}
            />
          </mesh>
          <mesh position={[0, -0.06, 0]}>
            <torusGeometry args={[0.14, 0.025, 10, 24]} />
            <meshStandardMaterial
              color="#A5B4FC"
              emissive={meta.emissive}
              emissiveIntensity={0.35}
              transparent
              opacity={opacity}
            />
          </mesh>
        </group>
      ) : node.kind === "evidence" ? (
        <mesh>
          <tetrahedronGeometry args={[0.23, 0]} />
          <meshStandardMaterial
            color={meta.color}
            emissive={meta.emissive}
            emissiveIntensity={active ? 1.0 : 0.52}
            roughness={0.22}
            metalness={0.5}
            transparent
            opacity={opacity}
          />
        </mesh>
      ) : (
        <mesh>
          <icosahedronGeometry args={[0.22, 0]} />
          <meshStandardMaterial
            color={meta.color}
            emissive={meta.emissive}
            emissiveIntensity={active ? 1.1 : 0.6}
            roughness={0.25}
            metalness={0.55}
            transparent
            opacity={opacity}
          />
        </mesh>
      )}
    </group>
  );
}

function NetworkRig({
  activeId,
  hoveredId,
  reducedMotion,
  onHover,
  onSelect,
}: {
  activeId: string;
  hoveredId: string | null;
  reducedMotion: boolean;
  onHover: (node: ArchNode | null) => void;
  onSelect: (node: ArchNode) => void;
}) {
  const rigRef = useRef<THREE.Group>(null);
  const { camera, pointer } = useThree();
  const focusId = hoveredId ?? activeId;

  const nodeMap = useMemo(
    () => new Map(ILLUSTRATIVE_NODES.map((n) => [n.id, n])),
    []
  );

  const connected = useMemo(() => {
    const set = new Set<string>([focusId]);
    for (const edge of ILLUSTRATIVE_EDGES) {
      if (edge.source === focusId) set.add(edge.target);
      if (edge.target === focusId) set.add(edge.source);
    }
    return set;
  }, [focusId]);

  useFrame(({ clock }) => {
    if (reducedMotion) {
      camera.position.set(0, 0.18, 7.25);
      camera.lookAt(0, -0.25, 0);
      return;
    }
    // Gentle camera parallax driven by pointer + calm ambient drift.
    const targetX = pointer.x * 1.15 + Math.sin(clock.elapsedTime * 0.14) * 0.35;
    const targetY = pointer.y * 0.65 + 0.18;
    camera.position.x = THREE.MathUtils.lerp(camera.position.x, targetX, 0.035);
    camera.position.y = THREE.MathUtils.lerp(camera.position.y, targetY, 0.035);
    camera.lookAt(0, -0.25, 0);
    if (rigRef.current) {
      rigRef.current.rotation.y = Math.sin(clock.elapsedTime * 0.1) * 0.11;
    }
  });

  return (
    <group ref={rigRef}>
      <AmbientParticles reducedMotion={reducedMotion} />

      {ILLUSTRATIVE_EDGES.map((edge, idx) => {
        const s = nodeMap.get(edge.source);
        const t = nodeMap.get(edge.target);
        if (!s || !t) return null;
        const highlighted = edge.source === focusId || edge.target === focusId;
        return (
          <CurvedConnection
            key={edge.id}
            edge={edge}
            source={s}
            target={t}
            highlighted={highlighted}
            index={idx}
            reducedMotion={reducedMotion}
          />
        );
      })}

      {ILLUSTRATIVE_NODES.map((node, idx) => (
        <NodeGlyph
          key={node.id}
          node={node}
          active={node.id === focusId}
          dimmed={hoveredId !== null && !connected.has(node.id)}
          index={idx}
          reducedMotion={reducedMotion}
          onHover={onHover}
          onSelect={onSelect}
        />
      ))}
    </group>
  );
}

export default function PolicyNetworkCanvas({
  reducedMotion = false,
  onUseStatic,
}: {
  reducedMotion?: boolean;
  onUseStatic?: () => void;
}) {
  const [selected, setSelected] = useState<ArchNode>(ILLUSTRATIVE_NODES[0]);
  const [hovered, setHovered] = useState<ArchNode | null>(null);
  const displayNode = hovered ?? selected;
  const meta = NODE_META[displayNode.kind];

  return (
    <CanvasErrorBoundary fallback={<NetworkFallback reason="webgl-unavailable" />}>
      <div className="relative h-[440px] w-full overflow-hidden rounded-sm border border-white/10 bg-midnight-950/60 sm:h-[500px] lg:h-[540px]">
        <Canvas
          dpr={[1, 1.75]}
          camera={{ position: [0, 0.15, 7.25], fov: 44 }}
          gl={{ antialias: true, alpha: true, powerPreference: "high-performance" }}
        >
          <ambientLight intensity={0.62} />
          <directionalLight position={[5, 6, 5]} intensity={1.1} color="#E0F2FE" />
          <pointLight position={[0, 2.8, 2.4]} intensity={1.6} color="#22D3EE" distance={10} />
          <pointLight position={[-4, -2, 2]} intensity={0.85} color="#3B82F6" distance={9} />

          <NetworkRig
            activeId={selected.id}
            hoveredId={hovered?.id ?? null}
            reducedMotion={reducedMotion}
            onHover={setHovered}
            onSelect={setSelected}
          />
        </Canvas>

        {/* Top-left subtle illustrative label + optional static toggle */}
        <div className="absolute left-4 right-4 top-4 flex flex-wrap items-center justify-between gap-2">
          <div className="pointer-events-none flex items-center gap-2 rounded-sm border border-white/10 bg-midnight-950/80 px-2.5 py-1 text-[10px] font-mono uppercase tracking-wider text-slate-300 backdrop-blur-md">
            <span className="h-1.5 w-1.5 rounded-full bg-cyanx-400" aria-hidden="true" />
            Illustrative Architecture Visualization
          </div>
          {onUseStatic ? (
            <button
              type="button"
              onClick={onUseStatic}
              className="rounded-sm border border-white/15 bg-midnight-950/80 px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider text-slate-300 backdrop-blur-md transition-colors hover:border-cyanx-400/40 hover:text-white"
            >
              2D Static
            </button>
          ) : null}
        </div>

        {/* Bottom overlay row: legend (left) and glassmorphic inspector (right), never overlapping */}
        <div className="pointer-events-none absolute bottom-3 left-3 right-3 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between sm:gap-4">
          <div className="hidden flex-wrap gap-x-3 gap-y-1 rounded-sm border border-white/10 bg-midnight-950/70 px-2.5 py-1.5 text-[10px] font-mono text-slate-300 backdrop-blur-md sm:flex sm:max-w-xs lg:max-w-sm">
            {(Object.keys(NODE_META) as Array<keyof typeof NODE_META>).map((kind) => (
              <span key={kind} className="inline-flex items-center gap-1.5">
                <span
                  className="h-2 w-2 rounded-full"
                  style={{ backgroundColor: NODE_META[kind].color }}
                  aria-hidden="true"
                />
                {NODE_META[kind].label}
              </span>
            ))}
          </div>

          <div className="pg-glass pointer-events-auto w-full rounded-sm p-3.5 sm:w-64 sm:shrink-0 lg:w-72">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-white">{displayNode.label}</span>
              <span
                className="font-mono text-[9px] uppercase tracking-widest"
                style={{ color: meta.color }}
              >
                {meta.label}
              </span>
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-slate-300">
              {displayNode.detail}
            </p>
            <p className="mt-2 font-mono text-[10px] text-slate-500">
              Hover or click any node to inspect links
            </p>
          </div>
        </div>
      </div>
    </CanvasErrorBoundary>
  );
}
