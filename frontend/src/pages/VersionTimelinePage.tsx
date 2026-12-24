import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ExternalLink, FileSearch } from "lucide-react";
import { api } from "../api/client";
import type { PolicySummaryOut, PolicyVersionsResponse } from "../types/api";
import { formatDate, truncateHash } from "../utils/format";
import { Badge, ChangeTypeBadge } from "../components/StatusBadge";
import { ErrorPanel, LoadingPanel } from "../components/StatePanels";

export function VersionTimelinePage() {
  const { policyId } = useParams();
  const navigate = useNavigate();

  const [policies, setPolicies] = useState<PolicySummaryOut[]>([]);
  const [timeline, setTimeline] = useState<PolicyVersionsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getPolicies()
      .then((res) => {
        setPolicies(res.items);
        if (!policyId && res.items.length > 0) {
          navigate(`/versions/${encodeURIComponent(res.items[0].policy_code)}`, {
            replace: true,
          });
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load policies."));
  }, [policyId, navigate]);

  useEffect(() => {
    if (!policyId) return;
    setLoading(true);
    setError(null);
    api
      .getPolicyVersions(policyId)
      .then((res) => setTimeline(res))
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load timeline."))
      .finally(() => setLoading(false));
  }, [policyId]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Policy Version Timeline</h2>
          <p className="mt-1 text-sm text-slate-600">
            Track version history and clearly separate wording-only edits from structured requirement changes.
          </p>
        </div>

        <select
          value={policyId ?? ""}
          onChange={(e) => navigate(`/versions/${encodeURIComponent(e.target.value)}`)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-900 shadow-sm"
          aria-label="Select policy for version timeline"
        >
          {policies.map((p) => (
            <option key={p.id} value={p.policy_code}>
              {p.policy_code} — {p.payer.name}
            </option>
          ))}
        </select>
      </div>

      {loading ? (
        <LoadingPanel label="Loading version timeline..." />
      ) : error || !timeline ? (
        <ErrorPanel
          message={error ?? "Timeline unavailable."}
          onRetry={() => {
            if (!policyId) return;
            setLoading(true);
            setError(null);
            api
              .getPolicyVersions(policyId)
              .then((res) => setTimeline(res))
              .catch((err) => setError(err instanceof Error ? err.message : "Failed to load timeline."))
              .finally(() => setLoading(false));
          }}
        />
      ) : (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm text-xs">
            <div>
              <p className="font-mono text-xs font-bold text-navy-800">{timeline.policy_code}</p>
              <p className="text-sm font-semibold text-slate-900">{timeline.title}</p>
              <p className="text-slate-500">{timeline.payer_name}</p>
            </div>
            <div className="ml-auto flex flex-wrap gap-2">
              <Badge tone="slate">{timeline.total_versions} total version(s)</Badge>
              <Badge tone="rose">{timeline.requirement_change_count} rule/mixed change(s)</Badge>
              <Badge tone="sky">{timeline.wording_only_count} wording-only edit(s)</Badge>
            </div>
          </div>

          <ol className="relative space-y-5 border-l-2 border-slate-300 pl-6">
            {timeline.versions.map((ver) => (
              <li key={ver.id} className="relative">
                <span
                  className={`absolute -left-[31px] top-4 h-3.5 w-3.5 rounded-full border-2 border-white ${
                    ver.change_type === "requirement_change"
                      ? "bg-rose-600"
                      : ver.change_type === "mixed"
                      ? "bg-amber-500"
                      : ver.change_type === "wording_only"
                      ? "bg-sky-600"
                      : "bg-slate-500"
                  }`}
                  aria-hidden="true"
                />

                <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-base font-bold text-slate-900">
                          {ver.version_label}
                        </span>
                        {ver.is_current ? <Badge tone="emerald">Current</Badge> : null}
                        <ChangeTypeBadge changeType={ver.change_type} />
                      </div>
                      <p className="mt-1.5 text-sm text-slate-700">{ver.change_summary}</p>
                    </div>
                    <a
                      href={ver.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      Source
                      <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                    </a>
                  </div>

                  {/* Metadata Row */}
                  <dl className="mt-4 grid gap-3 rounded-lg bg-slate-50 p-3 text-xs sm:grid-cols-4">
                    <div>
                      <dt className="text-slate-500">Effective Date</dt>
                      <dd className="mt-0.5 font-semibold text-slate-900 tabular-nums">
                        {formatDate(ver.effective_date)}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-slate-500">Publication Date</dt>
                      <dd className="mt-0.5 font-semibold text-slate-900 tabular-nums">
                        {formatDate(ver.publication_date)}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-slate-500">Retrieval Date</dt>
                      <dd className="mt-0.5 font-semibold text-slate-900 tabular-nums">
                        {formatDate(ver.retrieval_date)}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-slate-500">SHA-256 Hash</dt>
                      <dd
                        className="mt-0.5 font-mono text-[11px] font-semibold text-slate-800"
                        title={ver.document_hash}
                      >
                        {truncateHash(ver.document_hash)}
                      </dd>
                    </div>
                  </dl>

                  {/* Structured Requirement Changes */}
                  {ver.structured_diff.changed_requirements.length > 0 ? (
                    <div className="mt-4">
                      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-rose-800">
                        Structured Requirement Changes
                      </p>
                      <div className="overflow-x-auto rounded-lg border border-rose-200">
                        <table className="min-w-full divide-y divide-rose-100 text-left text-xs">
                          <thead className="bg-rose-50 text-[11px] font-semibold uppercase text-rose-900">
                            <tr>
                              <th className="px-3 py-2">Requirement</th>
                              <th className="px-3 py-2">Previous Value</th>
                              <th className="px-3 py-2">New Value</th>
                              <th className="px-3 py-2">Evidence</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-rose-100 bg-white">
                            {ver.structured_diff.changed_requirements.map((chg) => (
                              <tr key={chg.field}>
                                <td className="px-3 py-2.5 font-semibold text-slate-900">
                                  {chg.label}
                                  {chg.impact_note ? (
                                    <p className="mt-0.5 font-normal text-slate-500">
                                      {chg.impact_note}
                                    </p>
                                  ) : null}
                                </td>
                                <td className="px-3 py-2.5 text-slate-600">
                                  {String(chg.previous_value ?? "—")}
                                </td>
                                <td className="px-3 py-2.5 font-semibold text-rose-900">
                                  {String(chg.new_value ?? "—")}
                                </td>
                                <td className="px-3 py-2.5">
                                  {chg.evidence_ids.map((eid) => (
                                    <Link
                                      key={eid}
                                      to={`/evidence/${encodeURIComponent(eid)}`}
                                      className="inline-flex items-center gap-1 font-mono text-[11px] font-semibold text-teal-700 hover:underline"
                                    >
                                      <FileSearch className="h-3 w-3" aria-hidden="true" />
                                      {eid}
                                    </Link>
                                  ))}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  ) : null}

                  {/* Wording-only Changes */}
                  {ver.structured_diff.wording_changes.length > 0 ? (
                    <div className="mt-4 rounded-lg border border-sky-200 bg-sky-50/70 p-3 text-xs text-sky-950">
                      <p className="font-semibold">
                        Document Wording Changes (no change to structured rules indicated here)
                      </p>
                      <ul className="mt-1 list-disc space-y-1 pl-5">
                        {ver.structured_diff.wording_changes.map((item) => (
                          <li key={item}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}

                  {ver.text_diff_summary ? (
                    <p className="mt-3 text-xs text-slate-500">
                      <span className="font-semibold text-slate-700">Text diff note:</span>{" "}
                      {ver.text_diff_summary}
                    </p>
                  ) : null}
                </div>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}
