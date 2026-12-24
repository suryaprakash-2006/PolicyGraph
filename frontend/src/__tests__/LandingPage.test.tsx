import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LandingPage } from "../pages/LandingPage";
import { api } from "../api/client";

vi.mock("../api/client", () => ({
  api: {
    getHealth: vi.fn(),
    getOverview: vi.fn(),
    getPolicies: vi.fn(),
    listInsights: vi.fn(),
  },
}));

const mockedApi = vi.mocked(api);

describe("LandingPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders hero headline, navigation, illustrative fallback under reduced motion, and live mock preview", async () => {
    mockedApi.getHealth.mockResolvedValue({
      status: "ok",
      service: "PolicyGraph Sentinel API",
      version: "0.1.0",
      timestamp: "2026-12-24T00:00:00Z",
      database: { status: "ok", detail: "sqlite" },
      member1_ingestion: { status: "mock", detail: "mock" },
      member2_ai_engine: { status: "mock", detail: "mock" },
      neo4j_graph_store: { status: "mock", detail: "mock" },
      mock_data_active: true,
    });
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
      pending_review_count: 6,
      high_priority_count: 5,
      evidence_reference_count: 12,
      incomplete_evidence_count: 4,
      variations_by_category: [],
      insights_by_priority: [],
      insights_by_status: [],
      applicability_summary: {
        total_comparisons: 2,
        aligned_comparisons: 1,
        partial_or_misaligned: 1,
        with_medicare_baseline: 1,
        without_medicare_baseline: 1,
      },
      mock_data_active: true,
    });
    mockedApi.getPolicies.mockResolvedValue({
      items: [
        {
          id: "pol-1",
          policy_code: "APX-RAD-104",
          payer: {
            id: "pay-1",
            code: "APEX",
            name: "Apex Commercial Health [MOCK]",
            payer_type: "commercial",
            jurisdiction: "US",
            line_of_business: "Commercial",
            website_url: null,
            is_mock: true,
          },
          title: "Outpatient Lumbar Spine MRI",
          service_category: "Lumbar Spine Imaging",
          procedure_codes: ["CPT-72148"],
          product_line: "Commercial",
          jurisdiction: "US",
          population: "Adults",
          current_version: "v2.0",
          effective_date: "2026-07-01",
          source_url: null,
          version_count: 3,
          evidence_count: 5,
          neo4j_graph_id: null,
          is_active: true,
          is_mock: true,
        },
      ],
      total: 1,
      limit: 50,
      offset: 0,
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
          service_reference: "Lumbar Spine MRI",
          category: "prior_authorization",
          title: "Prior auth variance",
          variation_description: "Sample variation",
          supporting_evidence_ids: [],
          evidence_completeness: "complete",
          completeness_ratio: 1,
          priority_score: 96,
          priority_level: "high",
          current_status: "pending_review",
          generated_by: "deterministic_rule_engine_v1",
          is_mock: true,
          created_at: "2026-12-24T00:00:00Z",
          updated_at: "2026-12-24T00:00:00Z",
        },
      ],
      total: 1,
      pending_count: 1,
      high_priority_count: 1,
      mock_data_active: true,
    });

    render(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );

    expect(screen.getByText(/See the policy differences\./i)).toBeInTheDocument();
    expect(screen.getByText(/Understand the impact\./i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Explore Intelligence/i })).toHaveAttribute(
      "href",
      "/dashboard"
    );
    expect(screen.getByRole("link", { name: /How It Works/i })).toHaveAttribute(
      "href",
      "#methodology"
    );
    expect(screen.getByRole("link", { name: /Launch Dashboard/i })).toHaveAttribute(
      "href",
      "/dashboard"
    );

    // Live preview renders backend counts and explicit mock honesty badge
    expect(
      await screen.findByText(/Mock Adapter Data — Synthetic Records/i)
    ).toBeInTheDocument();
    expect(screen.getByText("APX-RAD-104")).toBeInTheDocument();
    expect(screen.getByText("96/100")).toBeInTheDocument();
    // jsdom has no WebGL context, so schematic fallback renders gracefully
    expect(screen.getByText(/Architecture Topology/i)).toBeInTheDocument();
  });

  it("handles offline backend cleanly without inventing metrics", async () => {
    mockedApi.getHealth.mockRejectedValue(new Error("Network down"));
    mockedApi.getOverview.mockRejectedValue(new Error("Network down"));
    mockedApi.getPolicies.mockRejectedValue(new Error("Network down"));
    mockedApi.listInsights.mockRejectedValue(new Error("Network down"));

    render(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );

    expect(
      await screen.findByText("Live prototype preview unavailable")
    ).toBeInTheDocument();
    expect(screen.getByText("Backend API Offline")).toBeInTheDocument();
  });
});
