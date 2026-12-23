import { useEffect, useState } from "react";
import { Info } from "lucide-react";
import { api } from "../api/client";
import type { ValidationMetricsResponse } from "../types/api";
import { MEASUREMENT_LABELS } from "../utils/format";
import { Badge } from "../components/StatusBadge";
import { ErrorPanel, LoadingPanel } from "../components/StatePanels";

export function ValidationPage() {
  const [data, setData] = useState<ValidationMetricsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    setError(null);
    api
      .getValidationMetrics()
      .then((res) => setData(res))
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load metrics."))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  if (loading) return <LoadingPanel label="Loading validation panel..." />;
  if (error || !data) return <ErrorPanel message={error ?? "No validation data."} onRetry={load} />;

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Validation Panel</h2>
        <p className="mt-1 text-sm text-slate-600">
          Evaluation readiness and measured benchmark metrics across extraction, evidence traceability, rules, and insights.
        </p>
      </div>

      <div className="flex items-start gap-2.5 rounded-xl border border-slate-300 bg-white p-4 text-xs text-slate-700 shadow-sm">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-700" aria-hidden="true" />
        <p>{data.evaluation_notice}</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Measured</p>
          <p className="mt-1 text-2xl font-bold text-emerald-700 tabular-nums">
            {data.measured_count}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Not Yet Measured
          </p>
          <p className="mt-1 text-2xl font-bold text-slate-800 tabular-nums">
            {data.not_yet_measured_count}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Mock Placeholders
          </p>
          <p className="mt-1 text-2xl font-bold text-amber-700 tabular-nums">
            {data.mock_placeholder_count}
          </p>
        </div>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead className="bg-slate-50 font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-5 py-3">Metric</th>
                <th className="px-4 py-3">Area</th>
                <th className="px-4 py-3">Value</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Evaluation Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.items.map((metric) => (
                <tr key={metric.id} className="hover:bg-slate-50">
                  <td className="px-5 py-3.5 font-semibold text-slate-900">
                    {metric.metric_name}
                  </td>
                  <td className="px-4 py-3.5 text-slate-600 capitalize">
                    {metric.area.replace(/_/g, " ")}
                  </td>
                  <td className="px-4 py-3.5 font-mono font-semibold text-slate-800 tabular-nums">
                    {metric.metric_value !== null ? `${metric.metric_value} ${metric.unit}` : "Not measured"}
                  </td>
                  <td className="px-4 py-3.5">
                    <Badge
                      tone={
                        metric.measurement_status === "measured"
                          ? "emerald"
                          : metric.measurement_status === "mock_placeholder"
                          ? "amber"
                          : "slate"
                      }
                    >
                      {MEASUREMENT_LABELS[metric.measurement_status] ?? metric.measurement_status}
                    </Badge>
                  </td>
                  <td className="px-4 py-3.5 text-slate-600 max-w-md">{metric.notes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
