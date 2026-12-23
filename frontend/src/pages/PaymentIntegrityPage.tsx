import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AlertTriangle, FileSearch, ShieldAlert } from "lucide-react";
import { api } from "../api/client";
import type {
  InsightDetailOut,
  InsightSummaryOut,
  ReviewStatusValue,
} from "../types/api";
import {
  CATEGORY_LABELS,
  STATUS_LABELS,
  formatCategory,
  formatDateTime,
  formatStatus,
} from "../utils/format";
import {
  Badge,
  PriorityBadge,
  ReviewStatusBadge,
  VerificationBadge,
} from "../components/StatusBadge";
import { EmptyPanel, ErrorPanel, LoadingPanel } from "../components/StatePanels";

const ALL_STATUSES: ReviewStatusValue[] = [
  "pending_review",
  "in_review",
  "needs_more_evidence",
  "validated_lead",
  "dismissed",
];

export function PaymentIntegrityPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedParam = searchParams.get("insight");

  const [insights, setInsights] = useState<InsightSummaryOut[]>([]);
  const [detail, setDetail] = useState<InsightDetailOut | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [categoryFilter, setCategoryFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  // Review update form state
  const [newStatus, setNewStatus] = useState<ReviewStatusValue>("in_review");
  const [reviewerName, setReviewerName] = useState("");
  const [rationale, setRationale] = useState("");
  const [submitState, setSubmitState] = useState<{
    busy: boolean;
    error: string | null;
    success: string | null;
  }>({ busy: false, error: null, success: null });

  const loadList = () => {
    setLoadingList(true);
    setError(null);
    api
      .listInsights({
        category: categoryFilter || undefined,
        priority: priorityFilter || undefined,
        status: statusFilter || undefined,
      })
      .then((res) => {
        setInsights(res.items);
        if (res.items.length > 0 && !res.items.some((i) => i.id === selectedParam)) {
          setSearchParams({ insight: res.items[0].id }, { replace: true });
        } else if (res.items.length === 0) {
          setDetail(null);
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load leads."))
      .finally(() => setLoadingList(false));
  };

  useEffect(loadList, [categoryFilter, priorityFilter, statusFilter]);

  useEffect(() => {
    if (!selectedParam) return;
    setLoadingDetail(true);
    setSubmitState({ busy: false, error: null, success: null });
    api
      .getInsightDetail(selectedParam)
      .then((res) => {
        setDetail(res);
        const defaultNext = res.current_status === "pending_review" ? "in_review" : "validated_lead";
        setNewStatus(defaultNext);
      })
      .catch(() => setDetail(null))
      .finally(() => setLoadingDetail(false));
  }, [selectedParam]);

  const handleStatusSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!detail) return;
    setSubmitState({ busy: true, error: null, success: null });
    try {
      const updated = await api.updateInsightStatus(detail.id, {
        new_status: newStatus,
        reviewer_name: reviewerName.trim(),
        rationale: rationale.trim(),
      });
      setDetail(updated);
      setInsights((prev) =>
        prev.map((item) =>
          item.id === updated.id
            ? { ...item, current_status: updated.current_status, updated_at: updated.updated_at }
            : item
        )
      );
      setRationale("");
      setSubmitState({
        busy: false,
        error: null,
        success: `Status updated to "${formatStatus(updated.current_status)}".`,
      });
    } catch (err) {
      setSubmitState({
        busy: false,
        error: err instanceof Error ? err.message : "Update failed.",
        success: null,
      });
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Payment Integrity Review Queue</h2>
        <p className="mt-1 text-sm text-slate-600">
          Explainable potential review leads generated deterministically from verified policy variations.
        </p>
      </div>

      {/* Responsible Use Guardrail Banner */}
      <div className="flex items-start gap-2.5 rounded-xl border border-sky-200 bg-sky-50/80 px-4 py-3 text-xs text-sky-950">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-sky-700" aria-hidden="true" />
        <p>
          <strong>Decision-support guardrail:</strong> Priority scores are transparent rule-based
          review-priority heuristics only. Leads listed here do <strong>not</strong> constitute
          fraud, confirmed overpayment, improper payment, or financial loss. Human review is required.
        </p>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-800"
          aria-label="Filter by variation category"
        >
          <option value="">All Categories</option>
          {Object.entries(CATEGORY_LABELS).map(([k, label]) => (
            <option key={k} value={k}>
              {label}
            </option>
          ))}
        </select>

        <select
          value={priorityFilter}
          onChange={(e) => setPriorityFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-800"
          aria-label="Filter by review priority"
        >
          <option value="">All Priorities</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-800"
          aria-label="Filter by review status"
        >
          <option value="">All Review Statuses</option>
          {ALL_STATUSES.map((st) => (
            <option key={st} value={st}>
              {STATUS_LABELS[st]}
            </option>
          ))}
        </select>
      </div>

      {error ? (
        <ErrorPanel message={error} onRetry={loadList} />
      ) : loadingList ? (
        <LoadingPanel label="Loading review queue..." />
      ) : insights.length === 0 ? (
        <EmptyPanel
          title="No matching review leads"
          message="No verified insights match the active filters."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Queue list */}
          <div className="space-y-2.5 lg:col-span-5">
            {insights.map((ins) => {
              const active = detail?.id === ins.id;
              return (
                <button
                  key={ins.id}
                  type="button"
                  onClick={() => setSearchParams({ insight: ins.id })}
                  className={`w-full rounded-xl border p-4 text-left transition-colors ${
                    active
                      ? "border-navy-700 bg-navy-800/5 ring-1 ring-navy-700/20"
                      : "border-slate-200 bg-white hover:bg-slate-50"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-navy-800">
                      {ins.insight_code}
                    </span>
                    <span className="text-xs font-bold text-slate-900 tabular-nums">
                      Score {ins.priority_score}/100
                    </span>
                  </div>
                  <p className="mt-1.5 text-sm font-semibold text-slate-900 leading-snug">
                    {ins.title}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    {formatCategory(ins.category)} · {ins.service_reference}
                  </p>
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    <PriorityBadge priority={ins.priority_level} />
                    <ReviewStatusBadge status={ins.current_status} />
                    <Badge tone={ins.evidence_completeness === "complete" ? "emerald" : "amber"}>
                      Evidence: {ins.evidence_completeness}
                    </Badge>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Detail panel */}
          <div className="lg:col-span-7">
            {loadingDetail || !detail ? (
              <LoadingPanel label="Loading lead details..." />
            ) : (
              <div className="space-y-6 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="border-b border-slate-100 pb-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-bold text-navy-800">
                      {detail.insight_code}
                    </span>
                    <PriorityBadge priority={detail.priority_level} />
                    <ReviewStatusBadge status={detail.current_status} />
                    <Badge tone="slate">{detail.generated_by}</Badge>
                  </div>
                  <h3 className="mt-2 text-lg font-bold text-slate-900">{detail.title}</h3>
                  <p className="mt-1 text-xs text-slate-500">
                    {detail.payer_names.join(" · ")}
                  </p>
                </div>

                {/* Variation Description & Why it matters */}
                <div className="space-y-3 text-sm leading-relaxed text-slate-700">
                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                      Detected Policy Variation
                    </h4>
                    <p className="mt-1">{detail.variation_description}</p>
                  </div>
                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                      Why This Difference May Matter
                    </h4>
                    <p className="mt-1">{detail.why_it_may_matter}</p>
                  </div>
                </div>

                {/* Referenced Policies */}
                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Policy Identifiers &amp; Versions
                  </h4>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {detail.policy_refs.map((ref) => (
                      <Link
                        key={`${ref.policy_code}-${ref.version_label}`}
                        to={`/versions/${encodeURIComponent(ref.policy_code)}`}
                        className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-100"
                      >
                        <span className="font-mono font-bold text-navy-800">
                          {ref.policy_code}
                        </span>{" "}
                        ({ref.version_label}) — {ref.payer_name}
                      </Link>
                    ))}
                  </div>
                </div>

                {/* Transparent Priority Score Breakdown */}
                <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4">
                  <div className="flex items-center justify-between">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                      Transparent Priority Score Breakdown
                    </h4>
                    <span className="text-sm font-bold text-slate-900 tabular-nums">
                      {detail.priority_breakdown.total_score} / 100
                    </span>
                  </div>
                  <div className="mt-3 space-y-2.5">
                    {detail.priority_breakdown.components.map((comp) => {
                      const pct = Math.round((comp.points / Math.max(comp.max_points, 1)) * 100);
                      return (
                        <div key={comp.factor}>
                          <div className="flex items-center justify-between text-xs">
                            <span className="font-semibold text-slate-800">{comp.factor}</span>
                            <span className="font-mono font-semibold text-slate-900 tabular-nums">
                              {comp.points}/{comp.max_points}
                            </span>
                          </div>
                          <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                            <div
                              className="h-full rounded-full bg-teal-600"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                          <p className="mt-0.5 text-[11px] text-slate-500">{comp.rationale}</p>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Auditor Investigation Questions */}
                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Suggested Auditor Investigation Questions
                  </h4>
                  <ul className="mt-2 list-disc space-y-1.5 pl-5 text-xs leading-relaxed text-slate-700">
                    {detail.suggested_questions.map((q) => (
                      <li key={q}>{q}</li>
                    ))}
                  </ul>
                </div>

                {/* Unknowns & Limitations */}
                {detail.unknowns_and_limitations.length > 0 ? (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-950">
                    <div className="flex items-center gap-1.5 font-semibold">
                      <AlertTriangle className="h-4 w-4 text-amber-700" aria-hidden="true" />
                      Unknowns &amp; Limitations
                    </div>
                    <ul className="mt-1.5 list-disc space-y-1 pl-5">
                      {detail.unknowns_and_limitations.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}

                {/* Evidence Links */}
                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Supporting Evidence ({Math.round(detail.completeness_ratio * 100)}% complete)
                  </h4>
                  <div className="mt-2 space-y-2">
                    {detail.supporting_evidence.map((ev) => (
                      <div
                        key={ev.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 p-3 text-xs"
                      >
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="font-mono font-semibold text-navy-800">{ev.id}</span>
                            <VerificationBadge status={ev.verification_status} />
                          </div>
                          <p className="mt-0.5 text-slate-600">
                            {ev.policy_code} ({ev.version_label}) ·{" "}
                            {ev.page_number !== null ? `p. ${ev.page_number}` : "No page"} ·{" "}
                            {ev.section_heading ?? "No section"}
                          </p>
                        </div>
                        <Link
                          to={`/evidence/${encodeURIComponent(ev.id)}`}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 font-semibold text-slate-700 hover:bg-slate-50"
                        >
                          <FileSearch className="h-3.5 w-3.5" aria-hidden="true" />
                          Inspect
                        </Link>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Human Review Status Update Form */}
                <form
                  onSubmit={handleStatusSubmit}
                  className="space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-4"
                >
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                    Update Human Review Status
                  </h4>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <label className="text-xs font-medium text-slate-700">
                      New Status
                      <select
                        value={newStatus}
                        onChange={(e) => setNewStatus(e.target.value as ReviewStatusValue)}
                        className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs text-slate-900"
                      >
                        {ALL_STATUSES.map((st) => (
                          <option key={st} value={st}>
                            {STATUS_LABELS[st]}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="text-xs font-medium text-slate-700">
                      Reviewer Name
                      <input
                        type="text"
                        required
                        minLength={2}
                        value={reviewerName}
                        onChange={(e) => setReviewerName(e.target.value)}
                        placeholder="e.g., A. Analyst"
                        className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs text-slate-900"
                      />
                    </label>
                  </div>
                  <label className="block text-xs font-medium text-slate-700">
                    Review Rationale (recorded in audit history)
                    <textarea
                      required
                      minLength={5}
                      rows={2}
                      value={rationale}
                      onChange={(e) => setRationale(e.target.value)}
                      placeholder="Document why this status is being updated..."
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs text-slate-900"
                    />
                  </label>

                  {submitState.error ? (
                    <p role="alert" className="text-xs font-medium text-rose-700">
                      {submitState.error}
                    </p>
                  ) : null}
                  {submitState.success ? (
                    <p className="text-xs font-medium text-emerald-700">{submitState.success}</p>
                  ) : null}

                  <button
                    type="submit"
                    disabled={submitState.busy}
                    className="rounded-lg bg-navy-800 px-4 py-2 text-xs font-semibold text-white hover:bg-navy-700 disabled:opacity-50"
                  >
                    {submitState.busy ? "Saving..." : "Record Review Status"}
                  </button>
                </form>

                {/* Immutable Audit Trail */}
                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Review Status Audit Trail
                  </h4>
                  <ol className="mt-2 space-y-2 border-l-2 border-slate-200 pl-4">
                    {detail.review_history.map((entry) => (
                      <li key={entry.id} className="text-xs">
                        <div className="flex flex-wrap items-center gap-2">
                          <ReviewStatusBadge status={entry.new_status} />
                          <span className="font-semibold text-slate-900">
                            {entry.reviewer_name}
                          </span>
                          <span className="text-slate-400">
                            {formatDateTime(entry.created_at)}
                          </span>
                        </div>
                        <p className="mt-0.5 text-slate-600">{entry.rationale}</p>
                      </li>
                    ))}
                  </ol>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
