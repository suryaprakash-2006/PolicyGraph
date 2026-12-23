import type { ReactNode } from "react";

interface BadgeProps {
  tone: "emerald" | "amber" | "rose" | "slate" | "sky" | "teal";
  children: ReactNode;
}

const TONE_CLASSES: Record<BadgeProps["tone"], string> = {
  emerald: "bg-emerald-50 text-emerald-800 border-emerald-200",
  amber: "bg-amber-50 text-amber-800 border-amber-200",
  rose: "bg-rose-50 text-rose-800 border-rose-200",
  slate: "bg-slate-100 text-slate-700 border-slate-300",
  sky: "bg-sky-50 text-sky-800 border-sky-200",
  teal: "bg-teal-50 text-teal-800 border-teal-200",
};

export function Badge({ tone, children }: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${TONE_CLASSES[tone]}`}
    >
      {children}
    </span>
  );
}

export function PriorityBadge({ priority }: { priority: string }) {
  if (priority === "high") return <Badge tone="rose">High Priority</Badge>;
  if (priority === "medium") return <Badge tone="amber">Medium Priority</Badge>;
  return <Badge tone="slate">Low Priority</Badge>;
}

export function VerificationBadge({ status }: { status: string }) {
  if (status === "verified") return <Badge tone="emerald">Verified</Badge>;
  if (status === "partial") return <Badge tone="amber">Partial</Badge>;
  if (status === "conflicting") return <Badge tone="rose">Conflicting</Badge>;
  if (status === "unverified") return <Badge tone="rose">Unverified</Badge>;
  return <Badge tone="slate">Incomplete</Badge>;
}

export function ComparisonStatusBadge({ status }: { status: string }) {
  if (status === "comparable") return <Badge tone="emerald">Comparable</Badge>;
  if (status === "different") return <Badge tone="amber">Different</Badge>;
  return <Badge tone="slate">Unknown</Badge>;
}

export function ChangeTypeBadge({ changeType }: { changeType: string }) {
  if (changeType === "requirement_change") return <Badge tone="rose">Requirement Change</Badge>;
  if (changeType === "mixed") return <Badge tone="amber">Mixed (Wording + Rules)</Badge>;
  if (changeType === "wording_only") return <Badge tone="sky">Wording Only</Badge>;
  return <Badge tone="slate">Initial Snapshot</Badge>;
}

export function ReviewStatusBadge({ status }: { status: string }) {
  if (status === "validated_lead") return <Badge tone="emerald">Validated Lead</Badge>;
  if (status === "in_review") return <Badge tone="sky">In Review</Badge>;
  if (status === "needs_more_evidence") return <Badge tone="amber">Needs Evidence</Badge>;
  if (status === "dismissed") return <Badge tone="slate">Dismissed</Badge>;
  return <Badge tone="teal">Pending Review</Badge>;
}
