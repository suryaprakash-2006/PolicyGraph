import { useState } from "react";
import { ILLUSTRATIVE_EDGES, ILLUSTRATIVE_NODES, NODE_META, type ArchNode } from "./networkData";

interface NetworkFallbackProps {
  reason?: "mobile" | "reduced-motion" | "webgl-unavailable";
  onEnable3D?: () => void;
}

/** Responsive, accessible SVG schematic used on mobile, reduced motion, or WebGL fallback. */
export function NetworkFallback({ reason, onEnable3D }: NetworkFallbackProps) {
  const [selected, setSelected] = useState<ArchNode>(ILLUSTRATIVE_NODES[0]);
  const byId = new Map(ILLUSTRATIVE_NODES.map((n) => [n.id, n]));

  return (
    <div className="relative flex h-full w-full flex-col justify-between overflow-hidden rounded-sm border border-white/10 bg-midnight-900/70 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono uppercase tracking-wider text-slate-400">
        <span>Architecture Topology</span>
        <div className="flex items-center gap-2.5">
          <span className="text-cyanx-300/90">
            {reason === "reduced-motion"
              ? "Static · Reduced Motion"
              : reason === "webgl-unavailable"
              ? "2D Schematic Fallback"
              : "Illustrative Schema"}
          </span>
          {onEnable3D ? (
            <button
              type="button"
              onClick={onEnable3D}
              className="rounded-sm border border-cyanx-400/40 bg-cyanx-500/10 px-2 py-0.5 text-[10px] font-semibold text-cyanx-300 transition-colors hover:bg-cyanx-400/20 hover:text-white"
            >
              Launch 3D View
            </button>
          ) : null}
        </div>
      </div>

      <svg
        viewBox="0 0 640 420"
        className="my-2 h-auto w-full"
        role="img"
        aria-label="Illustrative PolicyGraph architecture network connecting payers, policies, versions, Medicare baseline, evidence spans, and verified policy variations"
      >
        <defs>
          <radialGradient id="pgCoreGlow" cx="50%" cy="20%" r="55%">
            <stop offset="0%" stopColor="rgba(34,211,238,0.18)" />
            <stop offset="100%" stopColor="rgba(3,7,18,0)" />
          </radialGradient>
        </defs>
        <rect x="0" y="0" width="640" height="420" fill="url(#pgCoreGlow)" />

        {ILLUSTRATIVE_EDGES.map((edge) => {
          const s = byId.get(edge.source);
          const t = byId.get(edge.target);
          if (!s || !t) return null;
          const highlighted = selected.id === s.id || selected.id === t.id;
          return (
            <line
              key={edge.id}
              x1={s.svgPos[0]}
              y1={s.svgPos[1]}
              x2={t.svgPos[0]}
              y2={t.svgPos[1]}
              stroke={
                highlighted
                  ? "#22D3EE"
                  : edge.accent
                  ? "rgba(34, 211, 238, 0.35)"
                  : "rgba(148, 163, 184, 0.25)"
              }
              strokeWidth={highlighted ? 1.8 : 1.1}
              strokeDasharray={edge.accent ? "4 3" : undefined}
            />
          );
        })}

        {ILLUSTRATIVE_NODES.map((node) => {
          const meta = NODE_META[node.kind];
          const isSelected = selected.id === node.id;
          const r = node.kind === "medicare" ? 13 : node.kind === "payer" ? 10 : 8;
          return (
            <g
              key={node.id}
              className="cursor-pointer"
              onClick={() => setSelected(node)}
              role="button"
              tabIndex={0}
              aria-label={`${node.label}: ${meta.label}`}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  setSelected(node);
                }
              }}
            >
              {isSelected ? (
                <circle
                  cx={node.svgPos[0]}
                  cy={node.svgPos[1]}
                  r={r + 8}
                  fill="none"
                  stroke={meta.color}
                  strokeOpacity="0.45"
                  strokeWidth="1.5"
                />
              ) : null}
              <circle
                cx={node.svgPos[0]}
                cy={node.svgPos[1]}
                r={r}
                fill={meta.color}
                fillOpacity={isSelected ? 1 : 0.85}
                stroke="#030712"
                strokeWidth="2"
              />
              <text
                x={node.svgPos[0]}
                y={node.svgPos[1] + r + 14}
                textAnchor="middle"
                fill={isSelected ? "#F8FAFC" : "#CBD5E1"}
                fontSize="10"
                fontFamily="Inter, system-ui, sans-serif"
                fontWeight={isSelected ? "600" : "500"}
              >
                {node.label}
              </text>
            </g>
          );
        })}
      </svg>

      <div className="border-t border-white/10 pt-3 text-xs">
        <div className="flex items-center justify-between gap-2">
          <span className="font-semibold text-slate-100">{selected.label}</span>
          <span
            className="font-mono text-[10px] uppercase tracking-wider"
            style={{ color: NODE_META[selected.kind].color }}
          >
            {NODE_META[selected.kind].label}
          </span>
        </div>
        <p className="mt-1 text-[11px] leading-relaxed text-slate-400">{selected.detail}</p>
      </div>
    </div>
  );
}
