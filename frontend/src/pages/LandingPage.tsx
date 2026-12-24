import { lazy, Suspense, useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  ArrowUpRight,
  BrainCircuit,
  FileSearch,
  Scale,
  ShieldCheck,
} from "lucide-react";
import { LandingNavbar } from "../components/landing/LandingNavbar";
import { NetworkFallback } from "../components/landing/NetworkFallback";
import { PipelineFlow } from "../components/landing/PipelineFlow";
import { LivePreviewSection } from "../components/landing/LivePreviewSection";
import { useReducedMotion } from "../hooks/useReducedMotion";
import { useRevealOnScroll } from "../hooks/useRevealOnScroll";

const LazyPolicyNetworkCanvas = lazy(
  () => import("../components/landing/PolicyNetworkCanvas")
);

function detectWebGLSupport(): boolean {
  if (typeof window === "undefined") return false;
  try {
    const canvas = document.createElement("canvas");
    return Boolean(
      window.WebGLRenderingContext &&
        (canvas.getContext("webgl2") || canvas.getContext("webgl"))
    );
  } catch {
    return false;
  }
}

function RevealBlock({
  children,
  reducedMotion,
  className = "",
}: {
  children: ReactNode;
  reducedMotion: boolean;
  className?: string;
}) {
  const { ref, visible } = useRevealOnScroll<HTMLDivElement>(reducedMotion);
  return (
    <div
      ref={ref}
      className={`pg-reveal ${visible ? "pg-reveal-visible" : ""} ${className}`}
    >
      {children}
    </div>
  );
}

const CAPABILITIES = [
  {
    index: "01",
    title: "Policy Intelligence",
    subtitle: "Structured extraction of healthcare policy documents",
    description:
      "Converts public payer PDFs, HTML bulletins, and CMS NCD/LCD documents into versioned, typed Pydantic records that preserve exact numerical thresholds, operators, effective dates, and unknown states.",
    highlights: ["Version-aware SHA-256 tracking", "Wording vs. rule-change diffs"],
    to: "/versions",
    icon: BrainCircuit,
  },
  {
    index: "02",
    title: "Cross-Payer Benchmarking",
    subtitle: "Systematic comparison of equivalent services",
    description:
      "Aligns commercial policies and applicable Medicare baselines by setting, jurisdiction, and population — surfacing comparable, different, and unknown criteria without forcing mismatched comparisons.",
    highlights: ["Applicability-aware matrices", "Interactive criteria heatmap"],
    to: "/compare",
    icon: Scale,
  },
  {
    index: "03",
    title: "Evidence Verification",
    subtitle: "Source-linked claims with page and section references",
    description:
      "Separates quote existence, field association, and semantic support as independent checks. Unverified, OCR-incomplete, or internally conflicting passages are flagged explicitly rather than hidden.",
    highlights: ["Exact page & section citations", "Explicit uncertainty routing"],
    to: "/evidence",
    icon: FileSearch,
  },
  {
    index: "04",
    title: "Payment Integrity Insights",
    subtitle: "Explainable review leads based on verified policy variations",
    description:
      "Uses deterministic, transparent scoring rules to translate verified variations into prioritized auditor review leads with investigation questions — never asserting fraud, overpayment, or financial loss.",
    highlights: ["Verified-only lead promotion", "Immutable human review audit trail"],
    to: "/payment-integrity",
    icon: ShieldCheck,
  },
];

export function LandingPage() {
  const reducedMotion = useReducedMotion();
  const [isDesktop, setIsDesktop] = useState<boolean>(() =>
    typeof window === "undefined" ? true : window.innerWidth >= 768
  );
  const [webglReady, setWebglReady] = useState<boolean>(() => detectWebGLSupport());
  const [force3D, setForce3D] = useState<boolean>(false);
  const [forceStatic, setForceStatic] = useState<boolean>(false);

  useEffect(() => {
    const onResize = () => setIsDesktop(window.innerWidth >= 768);
    window.addEventListener("resize", onResize);
    setWebglReady(detectWebGLSupport());
    return () => window.removeEventListener("resize", onResize);
  }, []);

  const show3D = webglReady && !forceStatic && (force3D || (isDesktop && !reducedMotion));

  return (
    <div className="min-h-screen overflow-x-hidden bg-midnight-950 text-slate-100 selection:bg-cyanx-400/30 selection:text-white">
      <LandingNavbar />

      {/* HERO SECTION */}
      <section className="pg-hero-atmosphere relative overflow-hidden border-b border-white/10">
        <div
          aria-hidden="true"
          className="pg-subtle-grid pointer-events-none absolute inset-0"
        />

        <div className="relative mx-auto grid max-w-[1320px] items-center gap-12 px-5 py-16 lg:grid-cols-12 lg:gap-10 lg:px-8 lg:py-24">
          {/* Copy Column */}
          <div className="space-y-7 lg:col-span-5">
            <div className="inline-flex items-center gap-2 border border-cyanx-400/30 bg-cyanx-500/10 px-3 py-1 font-mono text-[10px] uppercase tracking-[0.18em] text-cyanx-300">
              <span className="h-1.5 w-1.5 rounded-full bg-cyanx-400" aria-hidden="true" />
              EXL × IIT Madras Shaastra 2027
            </div>

            <h1 className="font-display text-4xl font-semibold leading-[1.06] tracking-tight text-white sm:text-5xl lg:text-[3.4rem]">
              See the policy differences.
              <span className="mt-1 block bg-gradient-to-r from-cyanx-300 via-sky-300 to-blue-400 bg-clip-text text-transparent">
                Understand the impact.
              </span>
            </h1>

            <p className="max-w-lg text-base leading-relaxed text-slate-300 sm:text-lg">
              An evidence-backed intelligence platform that transforms healthcare policy
              documents into structured, versioned, and explainable insights.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-2">
              <Link
                to="/dashboard"
                className="inline-flex items-center gap-2 rounded-sm bg-cyanx-400 px-5 py-3 text-sm font-semibold text-midnight-950 transition-colors hover:bg-cyanx-300"
              >
                Explore Intelligence
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>

              <a
                href="#methodology"
                className="inline-flex items-center gap-2 rounded-sm border border-white/20 bg-white/5 px-5 py-3 text-sm font-semibold text-slate-100 transition-colors hover:border-white/40 hover:bg-white/10"
              >
                How It Works
              </a>
            </div>

            <p className="border-t border-white/10 pt-5 text-xs leading-relaxed text-slate-400">
              Built for evidence traceability, deterministic verification, and human audit
              review — not autonomous adjudication or fraud determinations.
            </p>
          </div>

          {/* 3D Visualization Column */}
          <div className="min-w-0 lg:col-span-7">
            {show3D ? (
              <Suspense fallback={<NetworkFallback reason="mobile" />}>
                <LazyPolicyNetworkCanvas
                  reducedMotion={reducedMotion}
                  onUseStatic={() => {
                    setForce3D(false);
                    setForceStatic(true);
                  }}
                />
              </Suspense>
            ) : (
              <div className="h-[420px] sm:h-[460px]">
                <NetworkFallback
                  reason={
                    reducedMotion
                      ? "reduced-motion"
                      : !webglReady
                      ? "webgl-unavailable"
                      : "mobile"
                  }
                  onEnable3D={
                    webglReady
                      ? () => {
                          setForceStatic(false);
                          setForce3D(true);
                        }
                      : undefined
                  }
                />
              </div>
            )}
          </div>
        </div>
      </section>

      {/* PLATFORM CAPABILITIES */}
      <section
        id="platform"
        className="border-b border-white/10 bg-midnight-900/40 py-20 lg:py-28"
      >
        <div className="mx-auto max-w-[1320px] px-5 lg:px-8">
          <RevealBlock reducedMotion={reducedMotion} className="max-w-2xl">
            <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-cyanx-400">
              Platform Capabilities
            </p>
            <h2 className="mt-3 font-display text-3xl font-semibold tracking-tight text-white sm:text-4xl">
              From unstructured payer manuals to defensible review leads
            </h2>
            <p className="mt-4 text-sm leading-relaxed text-slate-400 sm:text-base">
              Every insight is anchored to original wording, effective-date context, and
              deterministic validation rules — never free-form LLM speculation.
            </p>
          </RevealBlock>

          <div className="mt-14 grid gap-6 md:grid-cols-2">
            {CAPABILITIES.map((cap) => {
              const Icon = cap.icon;
              return (
                <RevealBlock
                  key={cap.index}
                  reducedMotion={reducedMotion}
                  className="group flex flex-col justify-between border border-white/10 bg-midnight-900/70 p-7 transition-colors hover:border-cyanx-400/40"
                >
                  <div>
                    <div className="flex items-center justify-between">
                      <span className="flex h-10 w-10 items-center justify-center border border-cyanx-400/30 bg-cyanx-500/10 text-cyanx-300">
                        <Icon className="h-5 w-5" aria-hidden="true" />
                      </span>
                      <span className="font-mono text-xs text-slate-500">{cap.index}</span>
                    </div>

                    <h3 className="mt-6 font-display text-xl font-semibold text-white">
                      {cap.title}
                    </h3>
                    <p className="mt-1 font-mono text-[11px] text-cyanx-300/90">
                      {cap.subtitle}
                    </p>
                    <p className="mt-3.5 text-sm leading-relaxed text-slate-300">
                      {cap.description}
                    </p>
                  </div>

                  <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-white/10 pt-4">
                    <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] font-mono text-slate-400">
                      {cap.highlights.map((h) => (
                        <span key={h}>· {h}</span>
                      ))}
                    </div>
                    <Link
                      to={cap.to}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-cyanx-300 transition-colors hover:text-white"
                    >
                      Open
                      <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  </div>
                </RevealBlock>
              );
            })}
          </div>
        </div>
      </section>

      {/* METHODOLOGY / WORKFLOW PIPELINE */}
      <section id="methodology" className="border-b border-white/10 bg-midnight-950 py-20 lg:py-28">
        <div className="mx-auto max-w-[1320px] px-5 lg:px-8">
          <RevealBlock reducedMotion={reducedMotion} className="mb-12 max-w-2xl">
            <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-cyanx-400">
              Methodology &amp; Pipeline
            </p>
            <h2 className="mt-3 font-display text-3xl font-semibold tracking-tight text-white sm:text-4xl">
              Six verifiable stages from source PDF to human review
            </h2>
            <p className="mt-4 text-sm leading-relaxed text-slate-400 sm:text-base">
              PostgreSQL stores canonical structured records and audit trails; Neo4j stores
              connected requirement relationships; the Payment Integrity Insight Engine
              promotes only verified differences.
            </p>
          </RevealBlock>

          <RevealBlock reducedMotion={reducedMotion}>
            <PipelineFlow />
          </RevealBlock>
        </div>
      </section>

      {/* LIVE PROTOTYPE PREVIEW */}
      <section
        id="insights"
        className="border-b border-white/10 bg-midnight-900/40 py-20 lg:py-28"
      >
        <div className="mx-auto max-w-[1320px] px-5 lg:px-8">
          <RevealBlock reducedMotion={reducedMotion} className="mb-10 max-w-2xl">
            <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-cyanx-400">
              Live Prototype Preview
            </p>
            <h2 className="mt-3 font-display text-3xl font-semibold tracking-tight text-white sm:text-4xl">
              Real-time state from the PolicyGraph Sentinel API
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-slate-400 sm:text-base">
              Pulled directly from FastAPI endpoints. When synthetic adapter fixtures are
              active, mock labeling is surfaced transparently — no accuracy metrics or real
              payer findings are fabricated.
            </p>
          </RevealBlock>

          <RevealBlock reducedMotion={reducedMotion}>
            <LivePreviewSection />
          </RevealBlock>
        </div>
      </section>

      {/* FOOTER */}
      <footer className="bg-midnight-950 py-12">
        <div className="mx-auto flex max-w-[1320px] flex-col justify-between gap-6 px-5 sm:flex-row sm:items-end lg:px-8">
          <div className="max-w-xl">
            <p className="font-display text-sm font-semibold text-white">
              PolicyGraph <span className="text-cyanx-400">Sentinel</span>
            </p>
            <p className="mt-2 text-xs leading-relaxed text-slate-500">
              EXL × IIT Madras Shaastra 2027 — Data &amp; AI Hackathon prototype. Decision
              support for human policy review only. Not clinical advice, autonomous claim
              adjudication, legal interpretation, or fraud determination.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-5 text-xs font-medium text-slate-400">
            <Link to="/dashboard" className="hover:text-cyanx-300">
              Dashboard
            </Link>
            <Link to="/graph" className="hover:text-cyanx-300">
              Reasoning Graph
            </Link>
            <Link to="/validation" className="hover:text-cyanx-300">
              Validation Panel
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
