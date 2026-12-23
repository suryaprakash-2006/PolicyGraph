import type {
  BenchmarkCompareOut,
  BenchmarkOverviewOut,
  EvidenceReferenceOut,
  HealthResponse,
  InsightDetailOut,
  InsightsListOut,
  PaginatedResponse,
  PolicySummaryOut,
  PolicyVersionsResponse,
  ReasoningGraphOut,
  ReviewStatusValue,
  ValidationMetricsResponse,
} from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "/api").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = "api_error") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    let code = "http_error";
    try {
      const payload = (await response.json()) as {
        error?: { message?: string; code?: string };
      };
      if (payload?.error?.message) {
        message = payload.error.message;
      }
      if (payload?.error?.code) {
        code = payload.error.code;
      }
    } catch {
      // Fallback to status text
    }
    throw new ApiError(message, response.status, code);
  }
  return (await response.json()) as T;
}

function toQuery(params: Record<string, string | string[] | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      value.forEach((v) => search.append(key, v));
    } else {
      search.set(key, value);
    }
  }
  const str = search.toString();
  return str ? `?${str}` : "";
}

export const api = {
  getHealth: () => request<HealthResponse>("/health"),

  getOverview: () => request<BenchmarkOverviewOut>("/benchmark/overview"),

  getPolicies: (params?: {
    search?: string;
    payer_type?: string;
    service_category?: string;
  }) =>
    request<PaginatedResponse<PolicySummaryOut>>(
      `/policies${toQuery(params ?? {})}`
    ),

  getPolicyVersions: (policyId: string) =>
    request<PolicyVersionsResponse>(`/policies/${encodeURIComponent(policyId)}/versions`),

  comparePolicies: (params?: {
    comparison_id?: string;
    payer_ids?: string[];
  }) =>
    request<BenchmarkCompareOut>(`/benchmark/compare${toQuery(params ?? {})}`),

  listEvidence: (params?: {
    policy_id?: string;
    verification_status?: string;
    search?: string;
  }) =>
    request<EvidenceReferenceOut[]>(`/evidence${toQuery(params ?? {})}`),

  getEvidence: (evidenceId: string) =>
    request<EvidenceReferenceOut>(`/evidence/${encodeURIComponent(evidenceId)}`),

  getReasoningGraph: (policyId: string) =>
    request<ReasoningGraphOut>(`/reasoning-graph/${encodeURIComponent(policyId)}`),

  listInsights: (params?: {
    category?: string;
    priority?: string;
    status?: string;
    evidence_completeness?: string;
    search?: string;
  }) =>
    request<InsightsListOut>(`/payment-integrity/insights${toQuery(params ?? {})}`),

  getInsightDetail: (insightId: string) =>
    request<InsightDetailOut>(
      `/payment-integrity/insights/${encodeURIComponent(insightId)}`
    ),

  updateInsightStatus: (
    insightId: string,
    payload: {
      new_status: ReviewStatusValue;
      reviewer_name: string;
      rationale: string;
    }
  ) =>
    request<InsightDetailOut>(
      `/payment-integrity/insights/${encodeURIComponent(insightId)}/status`,
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      }
    ),

  getValidationMetrics: () => request<ValidationMetricsResponse>("/validation/metrics"),
};
