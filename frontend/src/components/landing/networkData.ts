export type ArchNodeKind =
  | "payer"
  | "policy"
  | "version"
  | "medicare"
  | "evidence"
  | "variation";

export interface ArchNode {
  id: string;
  label: string;
  kind: ArchNodeKind;
  role: string;
  detail: string;
  position: [number, number, number];
  /** 2D SVG schematic coordinates (0..640 x 0..420) for mobile / reduced-motion fallback. */
  svgPos: [number, number];
}

export interface ArchEdge {
  id: string;
  source: string;
  target: string;
  relation: string;
  accent?: boolean;
}

export const NODE_META: Record<
  ArchNodeKind,
  { color: string; emissive: string; label: string; shapeLabel: string }
> = {
  payer: {
    color: "#3B82F6",
    emissive: "#1D4ED8",
    label: "Payer Entity",
    shapeLabel: "Hex Prism",
  },
  medicare: {
    color: "#22D3EE",
    emissive: "#0891B2",
    label: "Medicare Reference",
    shapeLabel: "Beacon Diamond",
  },
  policy: {
    color: "#60A5FA",
    emissive: "#2563EB",
    label: "Policy Document",
    shapeLabel: "Document Slab",
  },
  version: {
    color: "#818CF8",
    emissive: "#4F46E5",
    label: "Policy Version",
    shapeLabel: "Dual Ring",
  },
  evidence: {
    color: "#10B981",
    emissive: "#047857",
    label: "Evidence Span",
    shapeLabel: "Tetrahedron",
  },
  variation: {
    color: "#F59E0B",
    emissive: "#B45309",
    label: "Policy Variation",
    shapeLabel: "Signal Node",
  },
};

/**
 * Static illustrative graph communicating the PolicyGraph Sentinel architecture.
 * It intentionally uses generic role labels rather than asserting real payer relationships.
 */
export const ILLUSTRATIVE_NODES: ArchNode[] = [
  {
    id: "med-ref",
    label: "CMS NCD / LCD Baseline",
    kind: "medicare",
    role: "Reference Authority",
    detail: "Matched only when scope, code, jurisdiction, and effective date align.",
    position: [0, 1.85, 0.2],
    svgPos: [320, 62],
  },
  {
    id: "payer-a",
    label: "Commercial Payer A",
    kind: "payer",
    role: "Payer Entity",
    detail: "Public medical coverage policies normalized by line of business.",
    position: [-3.1, 0.55, 0.45],
    svgPos: [92, 145],
  },
  {
    id: "payer-b",
    label: "Commercial Payer B",
    kind: "payer",
    role: "Payer Entity",
    detail: "Parallel commercial policy set evaluated on equivalent service criteria.",
    position: [3.1, 0.5, -0.25],
    svgPos: [548, 145],
  },
  {
    id: "payer-c",
    label: "Commercial Payer C",
    kind: "payer",
    role: "Payer Entity",
    detail: "Additional benchmark payer aligned by outpatient applicability context.",
    position: [-2.4, -1.65, -0.75],
    svgPos: [120, 326],
  },
  {
    id: "pol-a",
    label: "Medical Policy A",
    kind: "policy",
    role: "Canonical Policy Record",
    detail: "Metadata, procedure code identifiers, and Neo4j reasoning graph reference.",
    position: [-1.45, 0.45, 1.05],
    svgPos: [214, 165],
  },
  {
    id: "pol-b",
    label: "Medical Policy B",
    kind: "policy",
    role: "Canonical Policy Record",
    detail: "Versioned policy document with SHA-256 hash and source URL provenance.",
    position: [1.55, 0.35, 0.85],
    svgPos: [426, 165],
  },
  {
    id: "pol-c",
    label: "Medical Policy C",
    kind: "policy",
    role: "Canonical Policy Record",
    detail: "Structured coverage conditions extracted with unknown-preserving rules.",
    position: [-0.85, -1.45, 0.35],
    svgPos: [215, 296],
  },
  {
    id: "ver-a",
    label: "v2.0 Diff Snapshot",
    kind: "version",
    role: "Version Tracking",
    detail: "Distinguishes wording-only edits from structured requirement changes.",
    position: [-2.15, -0.35, -0.95],
    svgPos: [165, 240],
  },
  {
    id: "ver-b",
    label: "v1.1 Active Snapshot",
    kind: "version",
    role: "Version Tracking",
    detail: "Tracks effective date, publication date, retrieval date, and document hash.",
    position: [2.35, -1.15, -0.6],
    svgPos: [478, 260],
  },
  {
    id: "ev-1",
    label: "Verified Passage (p.4)",
    kind: "evidence",
    role: "Source Evidence Link",
    detail: "Separate checks for quote existence, field match, and semantic support.",
    position: [-0.2, 0.3, -1.3],
    svgPos: [320, 212],
  },
  {
    id: "ev-2",
    label: "Verified Passage (p.2)",
    kind: "evidence",
    role: "Source Evidence Link",
    detail: "Exact verbatim citation preserving page number and section heading.",
    position: [1.15, -1.65, 0.95],
    svgPos: [412, 336],
  },
  {
    id: "var-1",
    label: "Prior Auth Variation",
    kind: "variation",
    role: "Verified Policy Difference",
    detail: "Promoted to Payment Integrity review queue only after evidence verification.",
    position: [0.05, -0.55, 1.55],
    svgPos: [342, 286],
  },
  {
    id: "var-2",
    label: "Utilization Limit Diff",
    kind: "variation",
    role: "Verified Policy Difference",
    detail: "Deterministic rule-based priority score — never a fraud determination.",
    position: [0.35, -2.05, -0.35],
    svgPos: [320, 366],
  },
];

export const ILLUSTRATIVE_EDGES: ArchEdge[] = [
  { id: "e1", source: "payer-a", target: "pol-a", relation: "PUBLISHES" },
  { id: "e2", source: "payer-b", target: "pol-b", relation: "PUBLISHES" },
  { id: "e3", source: "payer-c", target: "pol-c", relation: "PUBLISHES" },
  { id: "e4", source: "pol-a", target: "ver-a", relation: "SUPERSEDES" },
  { id: "e5", source: "pol-b", target: "ver-b", relation: "SUPERSEDES" },
  { id: "e6", source: "med-ref", target: "pol-a", relation: "BENCHMARKS", accent: true },
  { id: "e7", source: "med-ref", target: "pol-b", relation: "BENCHMARKS", accent: true },
  { id: "e8", source: "ev-1", target: "pol-a", relation: "SUPPORTS" },
  { id: "e9", source: "ev-1", target: "pol-b", relation: "SUPPORTS" },
  { id: "e10", source: "ev-2", target: "pol-c", relation: "SUPPORTS" },
  { id: "e11", source: "pol-a", target: "var-1", relation: "DIVERGES_ON", accent: true },
  { id: "e12", source: "pol-b", target: "var-1", relation: "DIVERGES_ON", accent: true },
  { id: "e13", source: "pol-c", target: "var-2", relation: "DIVERGES_ON", accent: true },
  { id: "e14", source: "ev-2", target: "var-2", relation: "GROUNDS" },
  { id: "e15", source: "ev-1", target: "var-1", relation: "GROUNDS" },
  { id: "e16", source: "ver-b", target: "ev-2", relation: "CITES" },
];
