import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { OverviewPage } from "../pages/OverviewPage";
import { PayerComparisonPage } from "../pages/PayerComparisonPage";
import { PaymentIntegrityPage } from "../pages/PaymentIntegrityPage";
import { api } from "../api/client";

vi.mock("../api/client", () => ({
  api: {
    getHealth: vi.fn(),
    getOverview: vi.fn(),
    listInsights: vi.fn(),
    getInsightDetail: vi.fn(),
    updateInsightStatus: vi.fn(),
    comparePolicies: vi.fn(),
    getEvidence: vi.fn(),
  },
}));

const mockedApi = vi.mocked(api);

describe("PolicyGraph Sentinel Dashboard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders Overview KPIs and top review leads", async () => {
    mockedApi.getOverview.mockResolvedValue({
      payer_count: 4,
      commercial_payer_count: 3,
      medicare_baseline_count: 1,
      policy_count: 6,
      policy_version_count: 10,
      comparison_count: 2,
      variation_count: 8,
      verified_variation_count: 6,
      insight_count: 6,
      pending_review_count: 5,
      high_priority_count: 3,
      evidence_reference_count: 12,
      incomplete_evidence_count: 4,
      variations_by_category: [
        { category: "prior_authorization", label: "Prior Authorization", count: 2 },
      ],
      insights_by_priority: [{ priority: "high", count: 3 }],
      insights_by_status: [{ status: "pending_review", count: 5 }],
      applicability_summary: {
        total_comparisons: 2,
        aligned_comparisons: 1,
        partial_or_misaligned: 1,
        with_medicare_baseline: 1,
        without_medicare_baseline: 1,
      },
      mock_data_active: true,
    });
    mockedApi.listInsights.mockResolvedValue({
      items: [
        {
          id: "ins-1",
          insight_code: "PI-2026-0001",
          variation_id: "var-1",
          payer_names: ["Apex [MOCK]"],
          policy_refs: [],
          service_reference: "Lumbar MRI",
          category: "prior_authorization",
          title: "PA divergence test lead",
          variation_description: "Test variation description",
          supporting_evidence_ids: ["ev-1"],
          evidence_completeness: "complete",
          completeness_ratio: 1,
          priority_score: 86,
          priority_level: "high",
          current_status: "pending_review",
          generated_by: "deterministic_rule_engine_v1",
          is_mock: true,
          created_at: "2026-12-23T00:00:00Z",
          updated_at: "2026-12-23T00:00:00Z",
        },
      ],
      total: 1,
      pending_count: 1,
      high_priority_count: 1,
      mock_data_active: true,
    });

    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>
    );

    expect(await screen.findByText("Overview Dashboard")).toBeInTheDocument();
    expect(screen.getByText("PI-2026-0001")).toBeInTheDocument();
    expect(screen.getByText("86/100")).toBeInTheDocument();
  });

  it("distinguishes comparable, different, and unknown cells in Payer Comparison", async () => {
    mockedApi.comparePolicies.mockResolvedValue({
      comparison_id: "comp-1",
      comparison_key: "comp-1",
      title: "Lumbar MRI Benchmark",
      service_category: "Lumbar Spine Imaging",
      procedure_codes: ["CPT-72148"],
      baseline_policy_id: "pol-cms",
      baseline_label: "CMS Mock LCD",
      applicability_aligned: true,
      applicability_notes: "Aligned outpatient scope.",
      columns: [
        {
          policy_id: "p1",
          policy_code: "APX-1",
          payer_id: "pay-1",
          payer_name: "Apex [MOCK]",
          payer_type: "commercial",
          version_label: "v2.0",
          effective_date: "2026-07-01",
          jurisdiction: "US",
          product_line: "Commercial",
        },
      ],
      rows: [
        {
          criterion_key: "c1",
          criterion_label: "Red-Flag Exception",
          category: "coverage_eligibility",
          row_status: "comparable",
          cells: [
            {
              policy_id: "p1",
              payer_name: "Apex [MOCK]",
              status: "comparable",
              normalized_value: "allowed",
              display_summary: "Immediate allowed",
              evidence_ids: [],
              notes: null,
            },
          ],
        },
        {
          criterion_key: "c2",
          criterion_label: "Upright MRI",
          category: "exclusions_restrictions",
          row_status: "unknown",
          cells: [
            {
              policy_id: "p1",
              payer_name: "Apex [MOCK]",
              status: "unknown",
              normalized_value: "unknown",
              display_summary: "Unknown (OCR incomplete)",
              evidence_ids: [],
              notes: null,
            },
          ],
        },
      ],
      summary_counts: { comparable: 1, different: 0, unknown: 1 },
      available_comparisons: [
        {
          id: "comp-1",
          comparison_key: "comp-1",
          title: "Lumbar MRI Benchmark",
          service_category: "Lumbar Spine Imaging",
        },
      ],
      is_mock: true,
    });

    render(
      <MemoryRouter>
        <PayerComparisonPage />
      </MemoryRouter>
    );

    expect(await screen.findByText("Payer Comparison & Heatmap")).toBeInTheDocument();
    expect(screen.getByText("Immediate allowed")).toBeInTheDocument();
    expect(screen.getByText("Unknown (OCR incomplete)")).toBeInTheDocument();
    expect(screen.getByText("Comparable")).toBeInTheDocument();
    expect(screen.getByText("Unknown")).toBeInTheDocument();
  });

  it("allows an analyst to update Payment Integrity review status with rationale", async () => {
    const user = userEvent.setup();
    const baseInsight = {
      id: "ins-1",
      insight_code: "PI-2026-0001",
      variation_id: "var-1",
      payer_names: ["Apex [MOCK]"],
      policy_refs: [],
      service_reference: "Lumbar MRI",
      category: "prior_authorization" as const,
      title: "PA divergence test lead",
      variation_description: "Test variation description",
      supporting_evidence_ids: [],
      evidence_completeness: "complete" as const,
      completeness_ratio: 1,
      priority_score: 86,
      priority_level: "high" as const,
      current_status: "pending_review" as const,
      generated_by: "deterministic_rule_engine_v1",
      is_mock: true,
      created_at: "2026-12-23T00:00:00Z",
      updated_at: "2026-12-23T00:00:00Z",
    };

    mockedApi.listInsights.mockResolvedValue({
      items: [baseInsight],
      total: 1,
      pending_count: 1,
      high_priority_count: 1,
      mock_data_active: true,
    });
    mockedApi.getInsightDetail.mockResolvedValue({
      ...baseInsight,
      why_it_may_matter: "Explains review relevance.",
      suggested_questions: ["Check specialty waiver scope?"],
      unknowns_and_limitations: [],
      priority_breakdown: {
        total_score: 86,
        priority_level: "high",
        rubric_version: "rule_rubric_v1",
        thresholds: { high: ">= 70" },
        components: [
          { factor: "Category Impact", points: 26, max_points: 30, rationale: "PA gate" },
        ],
        interpretation_note: "Heuristic only.",
      },
      supporting_evidence: [],
      review_history: [],
      disclaimer: "Not fraud.",
    });
    mockedApi.updateInsightStatus.mockResolvedValue({
      ...baseInsight,
      current_status: "in_review",
      why_it_may_matter: "Explains review relevance.",
      suggested_questions: ["Check specialty waiver scope?"],
      unknowns_and_limitations: [],
      priority_breakdown: {
        total_score: 86,
        priority_level: "high",
        rubric_version: "rule_rubric_v1",
        thresholds: { high: ">= 70" },
        components: [],
        interpretation_note: "Heuristic only.",
      },
      supporting_evidence: [],
      review_history: [
        {
          id: "rev-1",
          insight_id: "ins-1",
          previous_status: "pending_review",
          new_status: "in_review",
          reviewer_name: "Dr. Reviewer",
          rationale: "Validating portal waiver text.",
          action_source: "analyst_ui",
          created_at: "2026-12-23T01:00:00Z",
        },
      ],
      disclaimer: "Not fraud.",
    });

    render(
      <MemoryRouter initialEntries={["/payment-integrity?insight=ins-1"]}>
        <Routes>
          <Route path="/payment-integrity" element={<PaymentIntegrityPage />} />
        </Routes>
      </MemoryRouter>
    );

    expect(await screen.findByText("Decision-support guardrail:")).toBeInTheDocument();
    await user.type(screen.getByPlaceholderText("e.g., A. Analyst"), "Dr. Reviewer");
    await user.type(
      screen.getByPlaceholderText("Document why this status is being updated..."),
      "Validating portal waiver text."
    );
    await user.click(screen.getByRole("button", { name: "Record Review Status" }));

    await waitFor(() => {
      expect(mockedApi.updateInsightStatus).toHaveBeenCalledWith("ins-1", {
        new_status: "in_review",
        reviewer_name: "Dr. Reviewer",
        rationale: "Validating portal waiver text.",
      });
    });
    expect(await screen.findByText('Status updated to "In Review".')).toBeInTheDocument();
  });
});
