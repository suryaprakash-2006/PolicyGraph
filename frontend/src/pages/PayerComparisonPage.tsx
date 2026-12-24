import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, FileSearch, HelpCircle, X } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import type {
  BenchmarkCompareOut,
  ComparisonStatus,
  EvidenceReferenceOut,
} from "../types/api";
import { formatCategory } from "../utils/format";
import {
  Badge,
  ComparisonStatusBadge,
  VerificationBadge,
} from "../components/StatusBadge";
import { EmptyPanel, ErrorPanel, LoadingPanel } from "../components/StatePanels";

const CELL_STYLES: Record<ComparisonStatus, string> = {
  comparable: "bg-emerald-50 border-emerald-200 text-emerald-950 hover:bg-emerald-100",
  different: "bg-amber-50 border-amber-300 text-amber-950 hover:bg-amber-100",
  unknown: "bg-slate-100 border-slate-300 text-slate-700 hover:bg-slate-200",
};

const CELL_ICON = {
  comparable: CheckCircle2,
  different: AlertTriangle,
  unknown: HelpCircle,
};

export function PayerComparisonPage() {
  const [data, setData] = useState<BenchmarkCompareOut | null>(null);
  const [allPayers, setAllPayers] = useState<Array<{ payer_id: string; payer_name: string }>>([]);
  const [selectedComparisonId, setSelectedComparisonId] = useState<string>("");
  const [selectedPayerIds, setSelectedPayerIds] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [drawerEvidence, setDrawerEvidence] = useState<EvidenceReferenceOut | null>(null);
  const [drawerLoading, setDrawerLoading] = useState(false);

  const loadComparison = (compId?: string, payerIds?: string[]) => {
    setLoading(true);
    setError(null);
    api
      .comparePolicies({
        comparison_id: compId || undefined,
        payer_ids: payerIds && payerIds.length > 0 ? payerIds : undefined,
      })
      .then((res) => {
        setData(res);
        setSelectedComparisonId(res.comparison_id);
        if (!payerIds || payerIds.length === 0) {
          setAllPayers(
            res.columns.map((c) => ({ payer_id: c.payer_id, payer_name: c.payer_name }))
          );
          setSelectedPayerIds(res.columns.map((c) => c.payer_id));
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Comparison failed."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadComparison();
  }, []);

  const handleComparisonSwitch = (compId: string) => {
    setSelectedPayerIds([]);
    loadComparison(compId, []);
  };

  const togglePayer = (payerId: string) => {
    const exists = selectedPayerIds.includes(payerId);
    const next = exists
      ? selectedPayerIds.filter((id) => id !== payerId)
      : [...selectedPayerIds, payerId];
    if (next.length === 0) return;
    setSelectedPayerIds(next);
    loadComparison(selectedComparisonId, next);
  };

  const inspectEvidence = (evidenceId: string) => {
    setDrawerLoading(true);
    api
      .getEvidence(evidenceId)
      .then((ev) => setDrawerEvidence(ev))
      .catch(() => setDrawerEvidence(null))
      .finally(() => setDrawerLoading(false));
  };

  if (loading && !data) return <LoadingPanel label="Loading multi-payer comparison matrix..." />;
  if (error && error.toLowerCase().includes("no matching policy comparison")) {
    return (
      <div className="space-y-5">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Payer Comparison &amp; Heatmap</h2>
          <p className="mt-1 text-sm text-slate-600">
            Criterion-level comparison clearly distinguishing Comparable, Different, and Unknown cells.
          </p>
        </div>
        <EmptyPanel
          title="No verified cross-payer comparisons available yet"
          message="Policy records are loaded, but Member 2 Modules 1–7 have not generated verified comparison bundles yet. Configure a valid GROQ_API_KEY locally and run the chunked reasoning pipeline to compare aligned commercial and Medicare baseline policies."
        />
      </div>
    );
  }
  if (error || !data) return <ErrorPanel message={error ?? "No comparison found."} onRetry={() => loadComparison()} />;

  const chartData = [
    {
      name: "Criteria",
      Comparable: data.summary_counts.comparable ?? 0,
      Different: data.summary_counts.different ?? 0,
      Unknown: data.summary_counts.unknown ?? 0,
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Payer Comparison &amp; Heatmap</h2>
          <p className="mt-1 text-sm text-slate-600">
            Criterion-level comparison clearly distinguishing Comparable, Different, and Unknown cells.
          </p>
        </div>

        <select
          value={selectedComparisonId}
          onChange={(e) => handleComparisonSwitch(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-900 shadow-sm"
          aria-label="Select policy comparison set"
        >
          {data.available_comparisons.map((comp) => (
            <option key={comp.id} value={comp.id}>
              {comp.title}
            </option>
          ))}
        </select>
      </div>

      {/* Applicability & Medicare Baseline Card */}
      <div
        className={`rounded-xl border p-4 ${
          data.applicability_aligned
            ? "border-sky-200 bg-sky-50/70 text-sky-950"
            : "border-amber-300 bg-amber-50 text-amber-950"
        }`}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={data.applicability_aligned ? "sky" : "amber"}>
              {data.applicability_aligned
                ? "Applicability Aligned"
                : "Partial Applicability Warning"}
            </Badge>
            <span className="text-xs font-semibold">
              Medicare Baseline: {data.baseline_label}
            </span>
          </div>
          <span className="font-mono text-[11px] opacity-80">
            Codes: {data.procedure_codes.join(", ")}
          </span>
        </div>
        <p className="mt-2 text-xs leading-relaxed opacity-90">{data.applicability_notes}</p>
      </div>

      {/* Multi-Payer Selector & Summary Chart */}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Included Payers (Toggle to Compare Subset)
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            {allPayers.map((payer) => {
              const checked = selectedPayerIds.includes(payer.payer_id);
              return (
                <label
                  key={payer.payer_id}
                  className={`inline-flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                    checked
                      ? "border-navy-700 bg-navy-800 text-white"
                      : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => togglePayer(payer.payer_id)}
                    className="sr-only"
                  />
                  {payer.payer_name}
                </label>
              );
            })}
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-4 text-xs text-slate-600">
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-700" aria-hidden="true" />
              Comparable ({data.summary_counts.comparable ?? 0})
            </span>
            <span className="inline-flex items-center gap-1.5">
              <AlertTriangle className="h-3.5 w-3.5 text-amber-700" aria-hidden="true" />
              Different ({data.summary_counts.different ?? 0})
            </span>
            <span className="inline-flex items-center gap-1.5">
              <HelpCircle className="h-3.5 w-3.5 text-slate-600" aria-hidden="true" />
              Unknown ({data.summary_counts.unknown ?? 0})
            </span>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Row Status Distribution
          </p>
          <div className="h-24 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} layout="vertical" margin={{ left: -10, right: 10 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" horizontal={false} />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 10 }} />
                <YAxis type="category" dataKey="name" tick={{ fontSize: 11 }} width={56} />
                <Tooltip contentStyle={{ fontSize: "12px", borderRadius: "8px" }} />
                <Bar dataKey="Comparable" stackId="a" fill="#059669" />
                <Bar dataKey="Different" stackId="a" fill="#D97706" />
                <Bar dataKey="Unknown" stackId="a" fill="#64748B" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Criteria Comparison Heatmap Table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="min-w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50">
                <th className="sticky left-0 z-10 min-w-[220px] bg-slate-50 px-4 py-3 font-semibold uppercase tracking-wide text-slate-600">
                  Criterion / Category
                </th>
                <th className="px-3 py-3 font-semibold uppercase tracking-wide text-slate-600">
                  Status
                </th>
                {data.columns.map((col) => (
                  <th
                    key={col.policy_id}
                    className="min-w-[190px] px-3 py-3 align-top font-semibold text-slate-800"
                  >
                    <p className="text-xs font-bold text-navy-800">{col.payer_name}</p>
                    <p className="mt-0.5 font-mono text-[11px] font-normal text-slate-500">
                      {col.policy_code} · {col.version_label}
                    </p>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {data.rows.map((row) => (
                <tr key={row.criterion_key}>
                  <td className="sticky left-0 z-10 bg-white px-4 py-3 align-top">
                    <p className="font-semibold text-slate-900">{row.criterion_label}</p>
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      {formatCategory(row.category)}
                    </p>
                  </td>
                  <td className="px-3 py-3 align-top">
                    <ComparisonStatusBadge status={row.row_status} />
                  </td>
                  {data.columns.map((col) => {
                    const cell = row.cells.find((c) => c.policy_id === col.policy_id);
                    if (!cell) {
                      return (
                        <td key={col.policy_id} className="p-2 align-top">
                          <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-slate-500">
                            Unknown
                          </div>
                        </td>
                      );
                    }
                    const Icon = CELL_ICON[cell.status];
                    const firstEv = cell.evidence_ids[0];
                    return (
                      <td key={col.policy_id} className="p-2 align-top">
                        <div
                          className={`rounded-lg border p-2.5 transition-colors ${CELL_STYLES[cell.status]}`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <span className="inline-flex items-center gap-1 font-semibold uppercase tracking-wide text-[10px]">
                              <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                              {cell.status}
                            </span>
                            {firstEv ? (
                              <button
                                type="button"
                                onClick={() => inspectEvidence(firstEv)}
                                className="inline-flex items-center gap-1 rounded bg-white/80 px-1.5 py-0.5 text-[10px] font-semibold text-slate-800 hover:bg-white"
                                title="Inspect source evidence passage"
                              >
                                <FileSearch className="h-3 w-3" aria-hidden="true" />
                                Ev
                              </button>
                            ) : null}
                          </div>
                          <p className="mt-1.5 text-xs font-medium leading-snug">
                            {cell.display_summary}
                          </p>
                          {cell.notes ? (
                            <p className="mt-1 text-[11px] opacity-80">{cell.notes}</p>
                          ) : null}
                        </div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Inline Evidence Quick-Preview Drawer */}
      {drawerLoading || drawerEvidence ? (
        <div className="fixed inset-y-0 right-0 z-50 w-full max-w-md overflow-y-auto border-l border-slate-200 bg-white p-6 shadow-2xl">
          <div className="flex items-center justify-between border-b border-slate-200 pb-3">
            <h3 className="text-sm font-bold text-slate-900">Source Evidence Preview</h3>
            <button
              type="button"
              onClick={() => setDrawerEvidence(null)}
              className="rounded p-1 text-slate-500 hover:bg-slate-100"
              aria-label="Close evidence preview"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          {drawerLoading ? (
            <p className="mt-6 text-xs text-slate-500">Loading passage...</p>
          ) : drawerEvidence ? (
            <div className="mt-4 space-y-4">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs font-semibold text-navy-800">
                  {drawerEvidence.id}
                </span>
                <VerificationBadge status={drawerEvidence.verification_status} />
              </div>
              {drawerEvidence.warning_message ? (
                <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                  {drawerEvidence.warning_message}
                </div>
              ) : null}
              <blockquote className="rounded-lg border-l-4 border-teal-600 bg-slate-50 p-3 text-sm leading-relaxed text-slate-800">
                {drawerEvidence.excerpt_text}
              </blockquote>
              <dl className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <dt className="text-slate-500">Payer</dt>
                  <dd className="font-semibold text-slate-900">{drawerEvidence.payer_name}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Version</dt>
                  <dd className="font-mono font-semibold text-slate-900">
                    {drawerEvidence.policy_code} ({drawerEvidence.version_label})
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Page</dt>
                  <dd className="font-semibold text-slate-900">
                    {drawerEvidence.page_number ?? "Missing"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Section</dt>
                  <dd className="font-semibold text-slate-900">
                    {drawerEvidence.section_heading ?? "Missing"}
                  </dd>
                </div>
              </dl>
              <Link
                to={`/evidence/${encodeURIComponent(drawerEvidence.id)}`}
                className="inline-flex w-full items-center justify-center rounded-lg bg-navy-800 px-3 py-2 text-xs font-semibold text-white hover:bg-navy-700"
              >
                Open Full Evidence Viewer
              </Link>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
