import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  HelpCircle,
  Search,
  XCircle,
} from "lucide-react";
import { api } from "../api/client";
import type { EvidenceReferenceOut } from "../types/api";
import { formatDate } from "../utils/format";
import { Badge, VerificationBadge } from "../components/StatusBadge";
import { EmptyPanel, ErrorPanel, LoadingPanel } from "../components/StatePanels";

function TriStateCheck({ label, value }: { label: string; value: boolean | null }) {
  if (value === true) {
    return (
      <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-900">
        <CheckCircle2 className="h-4 w-4 text-emerald-700" aria-hidden="true" />
        {label}: Passed
      </div>
    );
  }
  if (value === false) {
    return (
      <div className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-900">
        <XCircle className="h-4 w-4 text-rose-700" aria-hidden="true" />
        {label}: Failed
      </div>
    );
  }
  return (
    <div className="flex items-center gap-2 rounded-lg border border-slate-300 bg-slate-100 px-3 py-2 text-xs font-semibold text-slate-700">
      <HelpCircle className="h-4 w-4 text-slate-500" aria-hidden="true" />
      {label}: Unknown
    </div>
  );
}

export function EvidenceViewerPage() {
  const { evidenceId } = useParams();
  const navigate = useNavigate();

  const [items, setItems] = useState<EvidenceReferenceOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");

  const load = () => {
    setLoading(true);
    setError(null);
    api
      .listEvidence()
      .then((rows) => setItems(rows))
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load evidence."))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return items.filter((ev) => {
      if (statusFilter && ev.verification_status !== statusFilter) return false;
      if (!q) return true;
      return (
        ev.id.toLowerCase().includes(q) ||
        ev.excerpt_text.toLowerCase().includes(q) ||
        ev.policy_code.toLowerCase().includes(q) ||
        (ev.section_heading ?? "").toLowerCase().includes(q)
      );
    });
  }, [items, statusFilter, search]);

  const selected = useMemo(() => {
    if (evidenceId) {
      return items.find((ev) => ev.id === evidenceId) ?? null;
    }
    return filtered[0] ?? items[0] ?? null;
  }, [items, filtered, evidenceId]);

  if (loading) return <LoadingPanel label="Loading source evidence passages..." />;
  if (error) return <ErrorPanel message={error} onRetry={load} />;

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Evidence Viewer</h2>
        <p className="mt-1 text-sm text-slate-600">
          Inspect exact supporting passages, page/section citations, and separate existence vs semantic-support checks.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left List */}
        <div className="space-y-3 lg:col-span-5">
          <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
            <div className="flex flex-col gap-2 sm:flex-row">
              <div className="relative flex-1">
                <Search
                  className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search ID, section, quote..."
                  className="w-full rounded-lg border border-slate-300 py-1.5 pl-8 pr-2.5 text-xs focus:border-teal-600 focus:outline-none"
                  aria-label="Search evidence passages"
                />
              </div>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                aria-label="Filter evidence verification status"
              >
                <option value="">All Statuses</option>
                <option value="verified">Verified</option>
                <option value="partial">Partial</option>
                <option value="incomplete">Incomplete</option>
                <option value="conflicting">Conflicting</option>
                <option value="unverified">Unverified</option>
              </select>
            </div>
          </div>

          <div className="max-h-[640px] space-y-2 overflow-y-auto pr-1">
            {filtered.length === 0 ? (
              <EmptyPanel title="No matching evidence" message="Try clearing filters." />
            ) : (
              filtered.map((ev) => {
                const isActive = selected?.id === ev.id;
                return (
                  <button
                    key={ev.id}
                    type="button"
                    onClick={() => navigate(`/evidence/${encodeURIComponent(ev.id)}`)}
                    className={`w-full rounded-xl border p-3.5 text-left transition-colors ${
                      isActive
                        ? "border-navy-700 bg-navy-800/5 ring-1 ring-navy-700/20"
                        : "border-slate-200 bg-white hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-semibold text-navy-800">{ev.id}</span>
                      <VerificationBadge status={ev.verification_status} />
                    </div>
                    <p className="mt-1 text-xs font-medium text-slate-800">
                      {ev.policy_code} ({ev.version_label}) ·{" "}
                      {ev.page_number !== null ? `p. ${ev.page_number}` : "No page"}
                    </p>
                    <p className="mt-1 line-clamp-2 text-[11px] text-slate-500">{ev.excerpt_text}</p>
                  </button>
                );
              })
            )}
          </div>
        </div>

        {/* Right Detail */}
        <div className="lg:col-span-7">
          {!selected ? (
            <EmptyPanel
              title="Select an evidence reference"
              message="Choose a passage on the left to inspect provenance and verification checks."
            />
          ) : (
            <div className="space-y-5 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-bold text-navy-800">{selected.id}</span>
                    <VerificationBadge status={selected.verification_status} />
                    {!selected.is_complete ? <Badge tone="amber">Incomplete Trace</Badge> : null}
                    {selected.is_mock ? <Badge tone="amber">MOCK</Badge> : null}
                  </div>
                  <p className="mt-1 text-sm font-semibold text-slate-900">
                    {selected.payer_name} — {selected.policy_title}
                  </p>
                </div>

                <a
                  href={selected.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  Source URL
                  <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                </a>
              </div>

              {selected.warning_message ? (
                <div
                  role="alert"
                  className="flex items-start gap-2.5 rounded-lg border border-amber-300 bg-amber-50 p-3.5 text-xs text-amber-950"
                >
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
                  <div>
                    <p className="font-semibold">Verification Caution</p>
                    <p className="mt-0.5 leading-relaxed">{selected.warning_message}</p>
                  </div>
                </div>
              ) : null}

              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Source Passage Excerpt
                </p>
                <blockquote className="mt-2 rounded-lg border-l-4 border-teal-600 bg-slate-50 p-4 text-sm leading-relaxed text-slate-900">
                  {selected.excerpt_text}
                </blockquote>
              </div>

              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Independent Verification Checks
                </p>
                <div className="grid gap-2 sm:grid-cols-3">
                  <TriStateCheck label="Quote Exists" value={selected.quote_exists} />
                  <TriStateCheck label="Field Match" value={selected.quote_to_field_match} />
                  <TriStateCheck label="Semantic Support" value={selected.semantic_support} />
                </div>
                {selected.verification_notes ? (
                  <p className="mt-2 text-xs text-slate-600">{selected.verification_notes}</p>
                ) : null}
              </div>

              <dl className="grid gap-4 rounded-lg border border-slate-200 bg-slate-50/70 p-4 text-xs sm:grid-cols-2">
                <div>
                  <dt className="text-slate-500">Source Document ID</dt>
                  <dd className="mt-0.5 font-mono font-semibold text-slate-900">
                    {selected.source_document_id}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Policy Code &amp; Version</dt>
                  <dd className="mt-0.5 font-mono font-semibold text-slate-900">
                    {selected.policy_code} · {selected.version_label}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Page Reference</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {selected.page_number !== null ? `Page ${selected.page_number}` : "Not available"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Section Heading</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {selected.section_heading ?? "Not available"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Effective Date</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900 tabular-nums">
                    {formatDate(selected.effective_date)}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Mapped Field Path</dt>
                  <dd className="mt-0.5 font-mono text-slate-800">
                    {selected.field_path ?? "—"}
                  </dd>
                </div>
              </dl>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
