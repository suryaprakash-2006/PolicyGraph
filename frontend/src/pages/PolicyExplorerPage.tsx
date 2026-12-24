import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ExternalLink, GitBranch, History, Search } from "lucide-react";
import { api } from "../api/client";
import type { PolicySummaryOut } from "../types/api";
import { formatDate } from "../utils/format";
import { Badge } from "../components/StatusBadge";
import { EmptyPanel, ErrorPanel, LoadingPanel } from "../components/StatePanels";

export function PolicyExplorerPage() {
  const [policies, setPolicies] = useState<PolicySummaryOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [payerType, setPayerType] = useState("");
  const [serviceCategory, setServiceCategory] = useState("");

  const load = () => {
    setLoading(true);
    setError(null);
    api
      .getPolicies()
      .then((res) => setPolicies(res.items))
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load policies."))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  const serviceCategories = useMemo(
    () => Array.from(new Set(policies.map((p) => p.service_category))).sort(),
    [policies]
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return policies.filter((p) => {
      if (payerType && p.payer.payer_type !== payerType) return false;
      if (serviceCategory && p.service_category !== serviceCategory) return false;
      if (!q) return true;
      return (
        p.policy_code.toLowerCase().includes(q) ||
        p.title.toLowerCase().includes(q) ||
        p.payer.name.toLowerCase().includes(q) ||
        p.procedure_codes.some((c) => c.toLowerCase().includes(q))
      );
    });
  }, [policies, search, payerType, serviceCategory]);

  if (loading) return <LoadingPanel label="Loading tracked payer policies..." />;
  if (error) return <ErrorPanel message={error} onRetry={load} />;

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Policy Explorer</h2>
        <p className="mt-1 text-sm text-slate-600">
          Search and inspect versioned commercial payer policies and reference CMS Medicare baselines.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="relative min-w-[240px] flex-1">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by policy code, title, payer, or CPT identifier..."
            className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600"
            aria-label="Search policies"
          />
        </div>

        <select
          value={payerType}
          onChange={(e) => setPayerType(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800"
          aria-label="Filter by payer type"
        >
          <option value="">All Payer Types</option>
          <option value="commercial">Commercial</option>
          <option value="medicare">Medicare Baseline</option>
        </select>

        <select
          value={serviceCategory}
          onChange={(e) => setServiceCategory(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800"
          aria-label="Filter by service category"
        >
          <option value="">All Service Categories</option>
          {serviceCategories.map((cat) => (
            <option key={cat} value={cat}>
              {cat}
            </option>
          ))}
        </select>
      </div>

      {filtered.length === 0 ? (
        <EmptyPanel
          title="No matching policies"
          message="Adjust your search query or clear payer/service filters to see tracked policies."
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Policy</th>
                  <th className="px-4 py-3">Payer</th>
                  <th className="px-4 py-3">Service / Codes</th>
                  <th className="px-4 py-3">Version</th>
                  <th className="whitespace-nowrap px-4 py-3">Effective Date</th>
                  <th className="px-4 py-3">Evidence</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((policy) => (
                  <tr key={policy.id} className="hover:bg-slate-50">
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-navy-800">
                          {policy.policy_code}
                        </span>
                        {policy.is_mock ? <Badge tone="amber">MOCK</Badge> : null}
                      </div>
                      <p className="mt-0.5 text-sm font-medium text-slate-900">{policy.title}</p>
                      <p className="text-xs text-slate-500">
                        {policy.jurisdiction} · {policy.population}
                      </p>
                    </td>
                    <td className="px-4 py-3.5">
                      <p className="text-xs font-semibold text-slate-800">{policy.payer.name}</p>
                      <div className="mt-1">
                        <Badge tone={policy.payer.payer_type === "medicare" ? "sky" : "slate"}>
                          {policy.payer.payer_type === "medicare" ? "Medicare Ref" : "Commercial"}
                        </Badge>
                      </div>
                    </td>
                    <td className="px-4 py-3.5">
                      <p className="text-xs font-medium text-slate-700">
                        {policy.service_category}
                      </p>
                      <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                        {policy.procedure_codes.join(", ")}
                      </p>
                    </td>
                    <td className="px-4 py-3.5">
                      <span className="font-mono text-xs font-semibold text-slate-900">
                        {policy.current_version ?? "—"}
                      </span>
                      <p className="text-[11px] text-slate-500">
                        {policy.version_count} snapshot{policy.version_count === 1 ? "" : "s"}
                      </p>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3.5 text-xs text-slate-700 tabular-nums">
                      {formatDate(policy.effective_date)}
                    </td>
                    <td className="px-4 py-3.5 text-xs font-semibold text-slate-800 tabular-nums">
                      {policy.evidence_count} passage{policy.evidence_count === 1 ? "" : "s"}
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex items-center justify-end gap-1.5">
                        <Link
                          to={`/versions/${encodeURIComponent(policy.policy_code)}`}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <History className="h-3.5 w-3.5" aria-hidden="true" />
                          Versions
                        </Link>
                        <Link
                          to={`/graph/${encodeURIComponent(policy.policy_code)}`}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <GitBranch className="h-3.5 w-3.5" aria-hidden="true" />
                          Graph
                        </Link>
                        {policy.source_url ? (
                          <a
                            href={policy.source_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-xs font-medium text-slate-600 hover:bg-slate-100"
                            title="Open policy source URL"
                          >
                            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                          </a>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
