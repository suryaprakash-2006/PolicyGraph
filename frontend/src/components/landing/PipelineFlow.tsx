import {
  ArrowRight,
  Cpu,
  Download,
  FileText,
  Scale,
  ShieldCheck,
  Stamp,
} from "lucide-react";

const STAGES = [
  {
    step: "01",
    title: "Public Policy Documents",
    desc: "Public commercial PDFs/HTML and applicable CMS NCD/LCD sources.",
    icon: FileText,
  },
  {
    step: "02",
    title: "Document Ingestion",
    desc: "Rate-limited capture, SHA-256 hashing, page text, and table extraction.",
    icon: Download,
  },
  {
    step: "03",
    title: "Structured Extraction",
    desc: "Typed Pydantic schemas preserving numbers, operators, and unknowns.",
    icon: Cpu,
  },
  {
    step: "04",
    title: "Evidence Verification",
    desc: "Independent checks for quote existence, field match, and semantic support.",
    icon: Stamp,
  },
  {
    step: "05",
    title: "Policy Comparison",
    desc: "Applicability-aware benchmarking across equivalent services and versions.",
    icon: Scale,
  },
  {
    step: "06",
    title: "Payment Integrity Insights",
    desc: "Explainable, rule-prioritized leads routed explicitly for human review.",
    icon: ShieldCheck,
  },
];

export function PipelineFlow() {
  return (
    <div className="relative">
      {/* Subtle animated beam connector across desktop row */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute left-6 right-6 top-8 hidden h-px overflow-hidden bg-white/10 lg:block"
      >
        <div className="animate-pipeline-pulse h-full w-1/3 bg-gradient-to-r from-transparent via-cyanx-400/80 to-transparent" />
      </div>

      <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
        {STAGES.map((stage, idx) => {
          const Icon = stage.icon;
          return (
            <li
              key={stage.step}
              className="group relative flex flex-col border border-white/10 bg-midnight-900/60 p-4 transition-colors hover:border-cyanx-400/35"
            >
              <div className="flex items-center justify-between">
                <span className="flex h-8 w-8 items-center justify-center border border-cyanx-400/30 bg-midnight-850 text-cyanx-300">
                  <Icon className="h-4 w-4" aria-hidden="true" />
                </span>
                <span className="font-mono text-[11px] text-slate-500">{stage.step}</span>
              </div>

              <h3 className="mt-4 font-display text-sm font-semibold leading-snug text-white">
                {stage.title}
              </h3>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{stage.desc}</p>

              {idx < STAGES.length - 1 ? (
                <ArrowRight
                  aria-hidden="true"
                  className="absolute -right-2.5 top-6 z-10 hidden h-4 w-4 text-cyanx-400/60 lg:block"
                />
              ) : null}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
