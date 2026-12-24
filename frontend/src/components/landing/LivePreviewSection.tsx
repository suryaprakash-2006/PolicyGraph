import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, ArrowUpRight, RefreshCw } from "lucide-react";
import { api } from "../../api/client";
import type {
  BenchmarkOverviewOut,
  HealthResponse,
  InsightSummaryOut,
  PolicySummaryOut,
} from "../../types/api";
import { formatCategory } from "../../utils/format";

interface PreviewState {
  loading: boolean;
  error: string | null;
  health: HealthResponse | null;
  overview: BenchmarkOverviewOut | null;
  policies: PolicySummaryOut[];
  insights: InsightSummaryOut[];
}

export function LivePreviewSection() {
  const [state, setState] = useState<PreviewState>({
    loading: true,
    error: null,
    health: null,
    overview: null,
    policies: [],
    insights: [],
  });

  const load = () => {
    setState((prev) => ({ ...prev, loading: true, error: null }));
    Promise.all([
      api.getHealth(),
      api.getOverview(),
      api.getPolicies(),
      api.listInsights(),
    ])
      .then(([health, overview, policyRes, insightRes]) => {
        setState({
          loading: false,
          error: null,
          health,
          overview,
          policies: policyRes.items.slice(0, 4),
          insights: insightRes.items.slice(0, 3),
        });
      })
      .catch((err) => {
        setState((prev) => ({
          ...prev,
          loading: false,
          error:
            err instanceof Error
              ? err.message
              : "Backend API is currently unreachable.",
        }));
      });
  };

  useEffect(load, []);

  const mockActive =
    state.health?.mock_data_active || state.overview?.mock_data_active || false;

  const metrics = state.overview
    ? [
        { label: "Available Policies", value: state.overview.policy_count },
        { label: "Payers Represented", value: state.overview.payer_count },
        { label: "Verified Variations", value: state.overview.verified_variation_count },
        { label: "Evidence References", value: state.overview.evidence_reference_count },
        { label: "Review Insights", value: state.overview.insight_count },
      ]
    : [];

  return (
    <div className="space-y-6">
      {/* Connection status & honesty bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 pb-4">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-2 font-mono text-xs text-slate-300">
            <span
              className={`h-2 w-2 rounded-full ${
                state.loading
                  ? "bg-slate-400"
                  : state.error
                  ? "bg-rose-400"
                  : "bg-emerald-400"
              }`}
              aria-hidden="true"
            />
            {state.loading
              ? "Connecting to FastAPI backend..."
              : state.error
              ? "Backend API Offline"
              : "Connected to FastAPI Prototype API"}
          </span>

          {!state.loading && !state.error && mockActive ? (
            <span className="inline-flex items-center gap-1.5 border border-amber-400/40 bg-amber-500/10 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-amber-300">
              <AlertCircle className="h-3 w-3" aria-hidden="true" />
              Mock Adapter Data — Synthetic Records
            </span>
          ) : null}
        </div>

        <Link
          to="/dashboard"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-cyanx-300 hover:text-white"
        >
          Open full analytics workspace
          <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>

      {state.loading ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {Array.from({ length: 5 }).map((_, i) => (
            <div
              key={i}
              className="h-24 animate-pulse border border-white/10 bg-midnight-900/50 p-4"
            />
          ))}
        </div>
      ) : state.error ? (
        <div
          role="alert"
          className="flex flex-col items-start justify-between gap-4 border border-white/10 bg-midnight-900/70 p-6 sm:flex-row sm:items-center"
        >
          <div>
            <p className="text-sm font-semibold text-white">
              Live prototype preview unavailable
            </p>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">
              {state.error} Start the FastAPI server locally to inspect live records — no fallback
              metrics are invented here.
            </p>
          </div>
          <button
            type="button"
            onClick={load}
            className="inline-flex shrink-0 items-center gap-1.5 border border-white/20 bg-white/5 px-3.5 py-2 text-xs font-semibold text-white hover:bg-white/10"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Retry Connection
          </button>
        </div>
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {metrics.map((m) => (
              <div
                key={m.label}
                className="border border-white/10 bg-midnight-900/60 px-5 py-4"
              >
                <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
                  {m.label}
                </p>
                <p className="mt-2 font-display text-3xl font-semibold text-white tabular-nums">
                  {m.value}
                </p>
              </div>
            ))}
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            {/* Recent Policies */}
            <div className="border border-white/10 bg-midnight-900/50 p-5">
              <div className="flex items-center justify-between border-b border-white/10 pb-3">
                <h3 className="font-display text-sm font-semibold text-white">
                  Tracked Policies Sample
                </h3>
                <Link
                  to="/policies"
                  className="font-mono text-[11px] text-cyanx-300 hover:text-white"
                >
                  Explorer →
                </Link>
              </div>
              {state.policies.length === 0 ? (
                <p className="py-6 text-xs text-slate-400">
                  No policies loaded in the connected database yet.
                </p>
              ) : (
                <ul className="divide-y divide-white/5 text-xs">
                  {state.policies.map((p) => (
                    <li
                      key={p.id}
                      className="flex items-center justify-between gap-4 py-3"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-medium text-slate-100">
                          <span className="font-mono text-cyanx-300">{p.policy_code}</span>{" "}
                          · {p.title}
                        </p>
                        <p className="mt-0.5 truncate text-[11px] text-slate-400">
                          {p.payer.name} · {p.current_version ?? "unversioned"}
                        </p>
                      </div>
                      {p.is_mock ? (
                        <span className="shrink-0 border border-amber-400/35 px-1.5 py-0.5 font-mono text-[9px] text-amber-300">
                          MOCK
                        </span>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
            </div>

            {/* Recent Review Insights */}
            <div className="border border-white/10 bg-midnight-900/50 p-5">
              <div className="flex items-center justify-between border-b border-white/10 pb-3">
                <h3 className="font-display text-sm font-semibold text-white">
                  Payment Integrity Review Leads
                </h3>
                <Link
                  to="/payment-integrity"
                  className="font-mono text-[11px] text-cyanx-300 hover:text-white"
                >
                  Queue →
                </Link>
              </div>
              {state.insights.length === 0 ? (
                <p className="py-6 text-xs text-slate-400">
                  No verified review leads available yet.
                </p>
              ) : (
                <ul className="divide-y divide-white/5 text-xs">
                  {state.insights.map((ins) => (
                    <li
                      key={ins.id}
                      className="flex items-start justify-between gap-4 py-3"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-medium text-slate-100">
                          {ins.title}
                        </p>
                        <p className="mt-0.5 text-[11px] text-slate-400">
                          {ins.insight_code} · {formatCategory(ins.category)}
                        </p>
                      </div>
                      <span className="shrink-0 font-mono text-[11px] font-semibold text-cyanx-300 tabular-nums">
                        {ins.priority_score}/100
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          <p className="text-[11px] text-slate-500">
            Decision-support disclaimer: Policy variations and review-priority heuristics are for
            human audit review only and do not establish fraud, confirmed overpayment, or financial
            loss.
          </p>
        </>
      )}
    </div>
  );
}
