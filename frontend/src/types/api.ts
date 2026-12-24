export type PayerType = "commercial" | "medicare";

export type ChangeType = "initial" | "wording_only" | "requirement_change" | "mixed";

export type ComparisonStatus = "comparable" | "different" | "unknown";

export type VariationCategory =
  | "prior_authorization"
  | "coverage_eligibility"
  | "medical_necessity"
  | "frequency_utilization"
  | "exclusions_restrictions"
  | "coding_payment_rules";

export type EvidenceVerificationStatus =
  | "verified"
  | "partial"
  | "unverified"
  | "incomplete"
  | "conflicting";

export type VariationVerificationStatus = "verified" | "unverified" | "needs_review";

export type EvidenceCompleteness = "complete" | "partial" | "incomplete";

export type ReviewPriority = "high" | "medium" | "low";

export type ReviewStatusValue =
  | "pending_review"
  | "in_review"
  | "validated_lead"
  | "dismissed"
  | "needs_more_evidence";

export type MeasurementStatus = "measured" | "not_yet_measured" | "mock_placeholder";

export interface HealthComponent {
  status: "ok" | "degraded" | "unavailable" | "mock";
  detail: string | null;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  version: string;
  timestamp: string;
  database: HealthComponent;
  member1_ingestion: HealthComponent;
  member2_ai_engine: HealthComponent;
  neo4j_graph_store: HealthComponent;
  mock_data_active: boolean;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
  mock_data_active: boolean;
}

export interface PayerOut {
  id: string;
  code: string;
  name: string;
  payer_type: PayerType;
  jurisdiction: string;
  line_of_business: string;
  website_url: string | null;
  is_mock: boolean;
}

export interface RequirementChangeItem {
  field: string;
  label: string;
  previous_value: unknown;
  new_value: unknown;
  change_kind: string;
  impact_note: string | null;
  evidence_ids: string[];
}

export interface StructuredDiffOut {
  has_requirement_changes: boolean;
  has_wording_changes: boolean;
  changed_requirements: RequirementChangeItem[];
  wording_changes: string[];
}

export interface PolicyVersionOut {
  id: string;
  policy_id: string;
  version_label: string;
  version_number: number;
  is_current: boolean;
  effective_date: string;
  publication_date: string | null;
  retrieval_date: string;
  source_url: string;
  source_document_id: string;
  document_hash: string;
  change_type: ChangeType;
  change_summary: string;
  structured_snapshot: Record<string, unknown>;
  structured_diff: StructuredDiffOut;
  text_diff_summary: string | null;
  is_mock: boolean;
  created_at: string;
}

export interface PolicySummaryOut {
  id: string;
  policy_code: string;
  payer: PayerOut;
  title: string;
  service_category: string;
  procedure_codes: string[];
  product_line: string;
  jurisdiction: string;
  population: string;
  current_version: string | null;
  effective_date: string | null;
  source_url: string | null;
  version_count: number;
  evidence_count: number;
  neo4j_graph_id: string | null;
  is_active: boolean;
  is_mock: boolean;
}

export interface PolicyVersionsResponse {
  policy_id: string;
  policy_code: string;
  payer_name: string;
  title: string;
  versions: PolicyVersionOut[];
  total_versions: number;
  requirement_change_count: number;
  wording_only_count: number;
  is_mock: boolean;
}

export interface BenchmarkOverviewOut {
  payer_count: number;
  commercial_payer_count: number;
  medicare_baseline_count: number;
  policy_count: number;
  policy_version_count: number;
  comparison_count: number;
  variation_count: number;
  verified_variation_count: number;
  insight_count: number;
  pending_review_count: number;
  high_priority_count: number;
  evidence_reference_count: number;
  incomplete_evidence_count: number;
  variations_by_category: Array<{ category: string; label: string; count: number }>;
  insights_by_priority: Array<{ priority: string; count: number }>;
  insights_by_status: Array<{ status: string; count: number }>;
  applicability_summary: {
    total_comparisons: number;
    aligned_comparisons: number;
    partial_or_misaligned: number;
    with_medicare_baseline: number;
    without_medicare_baseline: number;
  };
  mock_data_active: boolean;
}

export interface ComparisonPolicyColumn {
  policy_id: string;
  policy_code: string;
  payer_id: string;
  payer_name: string;
  payer_type: string;
  version_label: string | null;
  effective_date: string | null;
  jurisdiction: string;
  product_line: string;
}

export interface ComparisonCellOut {
  policy_id: string;
  payer_name: string;
  status: ComparisonStatus;
  normalized_value: string;
  display_summary: string;
  evidence_ids: string[];
  notes: string | null;
}

export interface ComparisonRowOut {
  criterion_key: string;
  criterion_label: string;
  category: VariationCategory;
  row_status: ComparisonStatus;
  cells: ComparisonCellOut[];
}

export interface BenchmarkCompareOut {
  comparison_id: string;
  comparison_key: string;
  title: string;
  service_category: string;
  procedure_codes: string[];
  baseline_policy_id: string | null;
  baseline_label: string;
  applicability_aligned: boolean;
  applicability_notes: string;
  columns: ComparisonPolicyColumn[];
  rows: ComparisonRowOut[];
  summary_counts: Record<string, number>;
  available_comparisons: Array<{
    id: string;
    comparison_key: string;
    title: string;
    service_category: string;
  }>;
  is_mock: boolean;
}

export interface EvidenceReferenceOut {
  id: string;
  policy_id: string;
  policy_code: string;
  policy_title: string;
  payer_name: string;
  policy_version_id: string;
  version_label: string;
  effective_date: string;
  source_document_id: string;
  source_url: string;
  page_number: number | null;
  section_heading: string | null;
  excerpt_text: string;
  field_path: string | null;
  quote_exists: boolean | null;
  quote_to_field_match: boolean | null;
  semantic_support: boolean | null;
  verification_status: EvidenceVerificationStatus;
  verification_notes: string | null;
  is_complete: boolean;
  warning_message: string | null;
  is_mock: boolean;
  created_at: string;
}

export type GraphNodeType =
  | "policy"
  | "service"
  | "code"
  | "diagnosis"
  | "clinical_criterion"
  | "prior_auth"
  | "limit"
  | "exclusion"
  | "decision"
  | "payment_rule"
  | "evidence";

export interface GraphNodeOut {
  id: string;
  node_type: GraphNodeType;
  label: string;
  subtitle: string | null;
  position: { x: number; y: number };
  status: string | null;
  metadata: Record<string, unknown>;
  evidence_ids: string[];
}

export interface GraphEdgeOut {
  id: string;
  source: string;
  target: string;
  relationship: string;
  label: string | null;
  metadata: Record<string, unknown>;
}

export interface ReasoningGraphOut {
  policy_id: string;
  policy_code: string;
  payer_name: string;
  version_label: string | null;
  neo4j_graph_id: string;
  graph_source: "neo4j" | "networkx_adapter" | "mock_adapter";
  nodes: GraphNodeOut[];
  edges: GraphEdgeOut[];
  provenance_note: string;
  is_mock: boolean;
}

export interface InsightPolicyRef {
  policy_id: string;
  policy_code: string;
  payer_name: string;
  version_label: string;
}

export interface PriorityComponent {
  factor: string;
  points: number;
  max_points: number;
  rationale: string;
}

export interface PriorityBreakdown {
  total_score: number;
  priority_level: ReviewPriority;
  rubric_version: string;
  thresholds: Record<string, string>;
  components: PriorityComponent[];
  interpretation_note: string;
}

export interface ReviewStatusHistoryOut {
  id: string;
  insight_id: string;
  previous_status: ReviewStatusValue | null;
  new_status: ReviewStatusValue;
  reviewer_name: string;
  rationale: string;
  action_source: string;
  created_at: string;
}

export interface InsightSummaryOut {
  id: string;
  insight_code: string;
  variation_id: string;
  payer_names: string[];
  policy_refs: InsightPolicyRef[];
  service_reference: string;
  category: VariationCategory;
  title: string;
  variation_description: string;
  supporting_evidence_ids: string[];
  evidence_completeness: EvidenceCompleteness;
  completeness_ratio: number;
  priority_score: number;
  priority_level: ReviewPriority;
  current_status: ReviewStatusValue;
  generated_by: string;
  is_mock: boolean;
  created_at: string;
  updated_at: string;
}

export interface InsightDetailOut extends InsightSummaryOut {
  why_it_may_matter: string;
  suggested_questions: string[];
  unknowns_and_limitations: string[];
  priority_breakdown: PriorityBreakdown;
  supporting_evidence: EvidenceReferenceOut[];
  review_history: ReviewStatusHistoryOut[];
  disclaimer: string;
}

export interface InsightsListOut {
  items: InsightSummaryOut[];
  total: number;
  pending_count: number;
  high_priority_count: number;
  mock_data_active: boolean;
}

export interface ValidationMetricOut {
  id: string;
  metric_key: string;
  area: string;
  metric_name: string;
  metric_value: number | null;
  unit: string;
  sample_size: number | null;
  measurement_status: MeasurementStatus;
  notes: string;
  measured_at: string | null;
  is_mock: boolean;
}

export interface ValidationMetricsResponse {
  items: ValidationMetricOut[];
  total: number;
  measured_count: number;
  not_yet_measured_count: number;
  mock_placeholder_count: number;
  evaluation_notice: string;
}
