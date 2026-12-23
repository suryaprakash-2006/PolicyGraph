import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";
import type { GraphNodeType } from "../types/api";

export type PolicyNodeData = {
  label: string;
  subtitle?: string | null;
  nodeType: GraphNodeType;
  status?: string | null;
  evidenceCount: number;
};

export type CustomPolicyNode = Node<PolicyNodeData, "policyNode">;

const TYPE_STYLES: Record<GraphNodeType, { border: string; header: string; tag: string }> = {
  policy: { border: "border-navy-700", header: "bg-navy-800 text-white", tag: "Policy" },
  service: { border: "border-sky-600", header: "bg-sky-700 text-white", tag: "Service" },
  code: { border: "border-indigo-500", header: "bg-indigo-600 text-white", tag: "Code Ref" },
  diagnosis: { border: "border-violet-500", header: "bg-violet-600 text-white", tag: "Diagnosis" },
  clinical_criterion: {
    border: "border-teal-600",
    header: "bg-teal-700 text-white",
    tag: "Clinical Criterion",
  },
  prior_auth: { border: "border-amber-600", header: "bg-amber-600 text-white", tag: "Prior Auth" },
  limit: { border: "border-orange-500", header: "bg-orange-600 text-white", tag: "Limit" },
  exclusion: { border: "border-rose-600", header: "bg-rose-700 text-white", tag: "Exclusion" },
  decision: { border: "border-emerald-600", header: "bg-emerald-700 text-white", tag: "Decision" },
  payment_rule: {
    border: "border-cyan-700",
    header: "bg-cyan-800 text-white",
    tag: "Payment Rule",
  },
  evidence: { border: "border-slate-500", header: "bg-slate-600 text-white", tag: "Evidence" },
};

export function PolicyGraphNode({ data, selected }: NodeProps<CustomPolicyNode>) {
  const style = TYPE_STYLES[data.nodeType] ?? TYPE_STYLES.policy;
  return (
    <div
      className={`w-56 overflow-hidden rounded-lg border-2 bg-white shadow-sm transition-shadow ${
        style.border
      } ${selected ? "ring-2 ring-sky-500 ring-offset-1 shadow-md" : ""}`}
    >
      <Handle type="target" position={Position.Left} className="!h-2.5 !w-2.5 !bg-slate-500" />
      <div className={`flex items-center justify-between px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider ${style.header}`}>
        <span>{style.tag}</span>
        {data.evidenceCount > 0 ? (
          <span className="rounded bg-white/20 px-1.5 py-0.5 text-[9px] tabular-nums">
            {data.evidenceCount} ev
          </span>
        ) : null}
      </div>
      <div className="px-3 py-2">
        <p className="text-xs font-semibold leading-snug text-slate-900">{data.label}</p>
        {data.subtitle ? (
          <p className="mt-0.5 text-[11px] leading-tight text-slate-500">{data.subtitle}</p>
        ) : null}
      </div>
      <Handle type="source" position={Position.Right} className="!h-2.5 !w-2.5 !bg-slate-500" />
    </div>
  );
}
