export const CATEGORY_LABELS: Record<string, string> = {
  prior_authorization: "Prior Authorization",
  coverage_eligibility: "Coverage Eligibility",
  medical_necessity: "Medical Necessity",
  frequency_utilization: "Frequency & Utilization",
  exclusions_restrictions: "Exclusions & Restrictions",
  coding_payment_rules: "Coding & Payment Rules",
};

export const STATUS_LABELS: Record<string, string> = {
  pending_review: "Pending Review",
  in_review: "In Review",
  validated_lead: "Validated Lead",
  dismissed: "Dismissed",
  needs_more_evidence: "Needs More Evidence",
};

export const CHANGE_TYPE_LABELS: Record<string, string> = {
  initial: "Initial Snapshot",
  wording_only: "Wording Only",
  requirement_change: "Requirement Change",
  mixed: "Mixed (Wording + Rules)",
};

export const MEASUREMENT_LABELS: Record<string, string> = {
  measured: "Measured",
  not_yet_measured: "Not Yet Measured",
  mock_placeholder: "Mock Placeholder",
};

export function formatCategory(value: string): string {
  return CATEGORY_LABELS[value] ?? value.replace(/_/g, " ");
}

export function formatStatus(value: string): string {
  return STATUS_LABELS[value] ?? value.replace(/_/g, " ");
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  return value.slice(0, 10);
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("en-US", {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function truncateHash(hash: string): string {
  return hash.length > 16 ? `${hash.slice(0, 12)}…${hash.slice(-6)}` : hash;
}
