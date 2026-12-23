import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Building2,
  FileWarning,
  FileText,
  ShieldAlert,
  ArrowRight,
  Info,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import type { BenchmarkOverviewOut, InsightSummaryOut } from "../types/api";
import { formatCategory, formatStatus } from "../utils/format";
import { StatCard } from "../components/StatCard";
import { PriorityBadge, ReviewStatusBadge } from "../components/StatusBadge";
import { ErrorPanel, LoadingPanel } from "../components/StatePanels";

const PRIORITY_COLORS: Record<string, string> = {
  high: "#BE123C",
  medium: "#D97706",
  low: "#64748B",
};

export function OverviewPage() {
  const [overview, setOverview] = useState<BenchmarkOverviewOut | null>(null);
  const [topInsights, setTopInsights] = useState<InsightSummaryOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    setError(null);
    Promise.all([api.getOverview(), api.listInsights()])
      .then(([ov, ins]) => {
        setOverview(ov);
        setTopInsights(ins.items.slice(0, 5));
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load overview."))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  if (loading) return <LoadingPanel label="Loading benchmarking overview..." />;
  if (error || !overview) return <ErrorPanel message={error ?? "No overview data."} onRetry={load} />;

  const statusData = overview.insights_by_status.map((item) => ({
    label: formatStatus(item.status),
    count: item.count,
  }));

  const priorityData = overview.insights_by_priority.map((item) => ({
    priority: item.priority,
    label: item.priority.charAt(0).toUpperCase() + item.priority.slice(1),
    count: item.count,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Overview Dashboard</h2>
          <p className="mt-1 text-sm text-slate-600">
            Cross-payer coverage benchmarking, evidence verification status, and human-review lead queue.
          </p>
        </div>
        <div className="flex gap-2">
          <Link
            to="/compare"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50"
          >
            Compare Payers
          </Link>
          <Link
            to="/payment-integrity"
            className="inline-flex items-center gap-1.5 rounded-lg bg-navy-800 px-3.5 py-2 text-xs font-semibold text-white hover:bg-navy-700"
          >
            Open Review Queue
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Tracked Payers"
          value={overview.payer_count}
          subtitle={`${overview.commercial_payer_count} commercial · ${overview.medicare_baseline_count} Medicare baseline`}
          icon={Building2}
          accent="navy"
        />
        <StatCard
          label="Active Policies"
          value={overview.policy_count}
          subtitle={`${overview.policy_version_count} version snapshots tracked`}
          icon={FileText}
          accent="teal"
        />
        <StatCard
          label="Detected Variations"
          value={overview.variation_count}
          subtitle={`${overview.verified_variation_count} verified · ${overview.variation_count - overview.verified_variation_count} held for review`}
          icon={FileWarning}
          accent="amber"
        />
        <StatCard
          label="Pending Auditor Reviews"
          value={overview.pending_review_count}
          subtitle={`${overview.high_priority_count} high-priority review leads`}
          icon={ShieldAlert}
          accent="rose"
        />
      </div>

      {/* Charts Row */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Detected Variations by Category
              </h3>
              <p className="text-xs text-slate-500">
                Structured cross-payer differences identified by rule evaluation
              </p>
            </div>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={overview.variations_by_category}
                layout="vertical"
                margin={{ top: 4, right: 20, left: 20, bottom: 4 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" horizontal={false} />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "#475569" }} />
                <YAxis
                  type="category"
                  dataKey="label"
                  width={150}
                  tick={{ fontSize: 11, fill: "#334155" }}
                />
                <Tooltip
                  contentStyle={{
                    borderRadius: "8px",
                    border: "1px solid #CBD5E1",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="count" name="Variations" fill="#0F4C81" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Review Lead Priority Mix</h3>
          <p className="mb-4 text-xs text-slate-500">
            Transparent rule-based heuristic (not fraud risk)
          </p>
          <div className="h-44 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={priorityData} margin={{ top: 8, right: 12, left: -16, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#334155" }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#475569" }} />
                <Tooltip
                  contentStyle={{
                    borderRadius: "8px",
                    border: "1px solid #CBD5E1",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="count" name="Leads" radius={[4, 4, 0, 0]}>
                  {priorityData.map((entry) => (
                    <Cell
                      key={entry.priority}
                      fill={PRIORITY_COLORS[entry.priority] ?? "#64748B"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="mt-4 space-y-1.5 border-t border-slate-100 pt-3">
            {statusData.map((item) => (
              <div key={item.label} className="flex items-center justify-between text-xs">
                <span className="text-slate-600">{item.label}</span>
                <span className="font-semibold text-slate-900 tabular-nums">{item.count}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Applicability & Evidence Callout */}
      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Info className="h-4 w-4 text-sky-700" aria-hidden="true" />
            Applicability &amp; Medicare Baseline Context
          </div>
          <p className="mt-2 text-xs leading-relaxed text-slate-600">
            {overview.applicability_summary.aligned_comparisons} of{" "}
            {overview.applicability_summary.total_comparisons} comparison sets are fully aligned on
            setting, jurisdiction, and population.{" "}
            {overview.applicability_summary.without_medicare_baseline} comparison set has no
            directly applicable Medicare baseline identified (never forced into a match).
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-sm font-semibold text-slate-900">Evidence Traceability Health</span>
            <Link
              to="/evidence"
              className="text-xs font-semibold text-teal-700 hover:text-teal-800"
            >
              Inspect passages →
            </Link>
          </div>
          <p className="mt-2 text-xs leading-relaxed text-slate-600">
            <span className="font-semibold text-slate-900 tabular-nums">
              {overview.evidence_reference_count}
            </span>{" "}
            total source passages tracked;{" "}
            <span className="font-semibold text-amber-800 tabular-nums">
              {overview.incomplete_evidence_count}
            </span>{" "}
            flagged as partial, incomplete, conflicting, or unverified and excluded from automatic
            lead promotion.
          </p>
        </div>
      </div>

      {/* Top Leads Table */}
      <div className="rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Highest-Priority Review Leads
            </h3>
            <p className="text-xs text-slate-500">
              Generated strictly from verified policy variations using deterministic scoring rules
            </p>
          </div>
          <Link
            to="/payment-integrity"
            className="text-xs font-semibold text-sky-700 hover:text-sky-800"
          >
            View all →
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-5 py-3">Lead</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">Service</th>
                <th className="px-4 py-3">Priority Score</th>
                <th className="px-4 py-3">Review Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {topInsights.map((ins) => (
                <tr key={ins.id} className="hover:bg-slate-50">
                  <td className="px-5 py-3">
                    <Link
                      to={`/payment-integrity?insight=${encodeURIComponent(ins.id)}`}
                      className="font-semibold text-navy-800 hover:underline"
                    >
                      {ins.insight_code}
                    </Link>
                    <p className="mt-0.5 max-w-md text-xs text-slate-600 line-clamp-1">
                      {ins.title}
                    </p>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-700">
                    {formatCategory(ins.category)}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600">{ins.service_reference}</td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold text-slate-900 tabular-nums">
                        {ins.priority_score}/100
                      </span>
                      <PriorityBadge priority={ins.priority_level} />
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <ReviewStatusBadge status={ins.current_status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
