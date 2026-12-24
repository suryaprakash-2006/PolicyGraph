import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  type Edge,
  type NodeMouseHandler,
} from "@xyflow/react";
import { FileSearch, Info } from "lucide-react";
import { api } from "../api/client";
import type { GraphNodeOut, PolicySummaryOut, ReasoningGraphOut } from "../types/api";
import { PolicyGraphNode, type CustomPolicyNode } from "../components/PolicyGraphNode";
import { Badge } from "../components/StatusBadge";
import { EmptyPanel, ErrorPanel, LoadingPanel } from "../components/StatePanels";

const nodeTypes = { policyNode: PolicyGraphNode };

const EDGE_COLORS: Record<string, string> = {
  APPLIES_TO: "#0369A1",
  REQUIRES: "#0F766E",
  EXCLUDES: "#BE123C",
  LIMITS: "#C2410C",
  SUPPORTS: "#475569",
  SUPERSEDES: "#64748B",
  RESULTS_IN: "#047857",
  CODED_AS: "#4338CA",
};

export function ReasoningGraphPage() {
  const { policyId } = useParams();
  const navigate = useNavigate();

  const [policies, setPolicies] = useState<PolicySummaryOut[]>([]);
  const [graph, setGraph] = useState<ReasoningGraphOut | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNodeOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getPolicies()
      .then((res) => {
        setPolicies(res.items);
        if (!policyId && res.items.length > 0) {
          navigate(`/graph/${encodeURIComponent(res.items[0].policy_code)}`, {
            replace: true,
          });
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load policies."));
  }, [policyId, navigate]);

  useEffect(() => {
    if (!policyId) return;
    setLoading(true);
    setError(null);
    setSelectedNode(null);
    api
      .getReasoningGraph(policyId)
      .then((res) => {
        setGraph(res);
        setSelectedNode(res.nodes[0] ?? null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Graph unavailable."))
      .finally(() => setLoading(false));
  }, [policyId]);

  const rfNodes: CustomPolicyNode[] = useMemo(() => {
    if (!graph) return [];
    return graph.nodes.map((n) => ({
      id: n.id,
      type: "policyNode",
      position: n.position,
      data: {
        label: n.label,
        subtitle: n.subtitle,
        nodeType: n.node_type,
        status: n.status,
        evidenceCount: n.evidence_ids.length,
      },
    }));
  }, [graph]);

  const rfEdges: Edge[] = useMemo(() => {
    if (!graph) return [];
    return graph.edges.map((e) => {
      const color = EDGE_COLORS[e.relationship] ?? "#64748B";
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.label ?? e.relationship,
        animated: false,
        type: "smoothstep",
        markerEnd: { type: MarkerType.ArrowClosed, color },
        style: { stroke: color, strokeWidth: 1.75 },
        labelStyle: { fontSize: 10, fontWeight: 600, fill: color },
        labelBgStyle: { fill: "#ffffff", fillOpacity: 0.92 },
      };
    });
  }, [graph]);

  const handleNodeClick: NodeMouseHandler = (_event, node) => {
    const match = graph?.nodes.find((n) => n.id === node.id) ?? null;
    setSelectedNode(match);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Policy Reasoning Graph</h2>
          <p className="mt-1 text-sm text-slate-600">
            Interactive view of requirements, codes, limits, exclusions, coverage decisions, and evidence links.
          </p>
        </div>

        <select
          value={policyId ?? ""}
          onChange={(e) => navigate(`/graph/${encodeURIComponent(e.target.value)}`)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-900 shadow-sm"
          aria-label="Select policy for reasoning graph"
        >
          {policies.map((p) => (
            <option key={p.id} value={p.policy_code}>
              {p.policy_code} — {p.payer.name} ({p.current_version})
            </option>
          ))}
        </select>
      </div>

      {graph ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-600">
          <div className="flex items-center gap-2">
            <Info className="h-4 w-4 text-sky-700" aria-hidden="true" />
            <span>{graph.provenance_note}</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-[11px] text-slate-500">
              Graph ref: {graph.neo4j_graph_id}
            </span>
            <Badge
              tone={
                graph.graph_source === "neo4j"
                  ? "emerald"
                  : graph.graph_source === "networkx_adapter"
                  ? "sky"
                  : "amber"
              }
            >
              {graph.graph_source === "neo4j"
                ? "Live Neo4j"
                : graph.graph_source === "networkx_adapter"
                ? "NetworkX Adapter"
                : "Mock Adapter"}
            </Badge>
          </div>
        </div>
      ) : null}

      {loading ? (
        <LoadingPanel label="Loading Policy Reasoning Graph..." />
      ) : error && error.toLowerCase().includes("no reasoning graph found") ? (
        <EmptyPanel
          title="No reasoning graph generated yet for this policy"
          message="Policy metadata is loaded, but Member 2 Module 5 (NetworkX Policy Reasoning Graph) has not generated a graph snapshot yet. Configure a valid GROQ_API_KEY locally and run Modules 1–5 to inspect nodes, rules, and evidence links."
        />
      ) : error || !graph ? (
        <ErrorPanel message={error ?? "Graph not found."} />
      ) : (
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="h-[580px] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm lg:col-span-8">
            <ReactFlow
              nodes={rfNodes}
              edges={rfEdges}
              nodeTypes={nodeTypes}
              onNodeClick={handleNodeClick}
              fitView
              fitViewOptions={{ padding: 0.18 }}
              minZoom={0.4}
              maxZoom={1.6}
            >
              <Background color="#CBD5E1" gap={20} size={1} />
              <Controls />
              <MiniMap
                nodeStrokeWidth={2}
                zoomable
                pannable
                className="!bg-slate-50 !border-slate-200"
              />
            </ReactFlow>
          </div>

          <aside className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-4">
            <h3 className="text-sm font-bold text-slate-900">Selected Node Inspector</h3>
            {!selectedNode ? (
              <EmptyPanel
                title="Click any node"
                message="Select a node in the reasoning graph to inspect rule metadata and evidence links."
              />
            ) : (
              <div className="space-y-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="sky">{selectedNode.node_type.replace(/_/g, " ")}</Badge>
                    {selectedNode.status ? (
                      <Badge tone="slate">{selectedNode.status.replace(/_/g, " ")}</Badge>
                    ) : null}
                  </div>
                  <p className="mt-2 text-base font-bold text-slate-900">{selectedNode.label}</p>
                  {selectedNode.subtitle ? (
                    <p className="mt-0.5 text-xs text-slate-600">{selectedNode.subtitle}</p>
                  ) : null}
                </div>

                <div>
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Node Metadata
                  </p>
                  {Object.keys(selectedNode.metadata).length === 0 ? (
                    <p className="mt-1 text-xs text-slate-500">No extra metadata attached.</p>
                  ) : (
                    <dl className="mt-2 space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                      {Object.entries(selectedNode.metadata).map(([key, val]) => (
                        <div key={key}>
                          <dt className="font-mono text-[10px] uppercase text-slate-500">{key}</dt>
                          <dd className="mt-0.5 font-medium text-slate-900">
                            {typeof val === "object" ? JSON.stringify(val) : String(val)}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  )}
                </div>

                <div>
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Linked Evidence ({selectedNode.evidence_ids.length})
                  </p>
                  {selectedNode.evidence_ids.length === 0 ? (
                    <p className="mt-1 text-xs text-slate-500">
                      Structural node — no direct passage link.
                    </p>
                  ) : (
                    <div className="mt-2 flex flex-col gap-2">
                      {selectedNode.evidence_ids.map((eid) => (
                        <Link
                          key={eid}
                          to={`/evidence/${encodeURIComponent(eid)}`}
                          className="inline-flex items-center justify-between rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-navy-800 hover:bg-slate-50"
                        >
                          <span className="font-mono">{eid}</span>
                          <FileSearch className="h-3.5 w-3.5 text-teal-700" aria-hidden="true" />
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}

            <div className="border-t border-slate-100 pt-3">
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                Relationship Legend
              </p>
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(EDGE_COLORS).map(([rel, color]) => (
                  <span
                    key={rel}
                    className="inline-flex items-center gap-1 rounded border border-slate-200 px-1.5 py-0.5 font-mono text-[10px] text-slate-700"
                  >
                    <span
                      className="h-2 w-2 rounded-full"
                      style={{ backgroundColor: color }}
                      aria-hidden="true"
                    />
                    {rel}
                  </span>
                ))}
              </div>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
