# PolicyGraph Sentinel — Presentation Outline (10 Slides)

> **EXL × IIT Madras Shaastra 2027 — Data & AI Hackathon**
> *Problem Statement 1: Policy Benchmarking Pipeline Across Top Payers*

---

### Slide 1 — Title & Hook
- **PolicyGraph Sentinel** — *See the policy differences. Understand the impact.*
- Evidence-backed healthcare payer policy benchmarking and explainable payment-integrity intelligence.
- Team workstreams: Member 1 (Ingestion), Member 2 (AI & Reasoning), Member 3 (Backend, Payment Integrity & Dashboard).

### Slide 2 — The Problem
- Payer medical policies live across fragmented 18–55 page PDFs, HTML bulletins, and CMS NCD/LCD APIs.
- Wording changes mask rule changes; mismatched populations create false-positive variance alerts.
- Analysts need repeatable, auditable comparison across payers and Medicare reference baselines.

### Slide 3 — Why Existing Approaches Fall Short
- Manual spreadsheets: slow, brittle, unrepeatable across policy revisions.
- Keyword / embedding search alone: ignores negation, numeric operators (`≥` vs `>`), duration, and exceptions.
- Unchecked LLM summaries: hallucinate thresholds and cannot justify payment-integrity review leads.

### Slide 4 — Proposed Solution & Core Differentiator
- **Differentiator:** *LLM proposes; deterministic code verifies.*
- Three pillars: **Policy Reasoning Graph** + **Executable Rule Engine** + **Explainable Payment Integrity Insight Engine**.
- Human-in-the-loop review with explicit non-accusatory guardrails (never labels variation as fraud or confirmed overpayment).

### Slide 5 — System Architecture
- Diagram from [`submission/ARCHITECTURE.md`](ARCHITECTURE.md): Public sources → M1 ingestion & SHA-256 provenance → Section-aware chunker → M2 Modules 1–7 → Conservative M2-to-M3 translator → FastAPI + PostgreSQL (SQLite local fallback) → React / React Flow / Recharts dashboard.
- Strictly separates `mock`, `file`, and `http` adapter modes and labels NetworkX graphs honestly as `networkx_adapter`.

### Slide 6 — Data Ingestion, Provenance & Chunking
- **19 curated public sources** (6 loaded in real-data pilot: 3 UHC PDFs + 3 official CMS NCD baselines).
- Live quality proof: `608 / 608` UHC PDF segment prefixes matched raw source pages; exact SHA-256 hashes & effective dates verified; PDF policy numbers (`2026T0362SS`, `2026T0334SS`, `2026T0009VV`) extracted; decorative header banners filtered.
- Section-aware chunker (`extraction/chunker.py`) cuts 294k chars down to an 11.6k-char `Coverage Rationale + Definitions` chunk without pulling copyrighted CPT description tables.

### Slide 7 — AI Reasoning & Evidence Verification Pipeline (Modules 1–7)
- Typed Pydantic extraction via Groq (`llama-3.3-70b-versatile`, `temperature=0.0`).
- Verbatim source-quote matching separated from semantic support (`SUPPORTED`, `PARTIALLY_SUPPORTED`, `CONTRADICTED`, `INSUFFICIENT`).
- Conservative gate: only dual-`SUPPORTED`, verbatim-matched, non-manual-review material differences enter the Insight Engine.
- Transparency: `confidence_is_calibrated = false` everywhere; partial alignments (e.g., `CMS-NCD-90.2` NGS vs broader hereditary cancer testing) preserved explicitly.

### Slide 8 — Benchmarking & Payment Integrity Insight Engine
- Deterministic `0–100` priority scoring (category impact, rule-engine severity, evidence completeness, applicability alignment, cross-payer breadth).
- Every lead includes payer/version refs, supporting passages, why it matters, investigation questions, and unknowns/limitations.
- Automated terminology guardrail blocks prohibited fraud/overpayment claims; every status transition writes an immutable audit record.

### Slide 9 — Dashboard Demonstration
- **3D Landing Page (`/`)** with lazy-loaded React Three Fiber network + reduced-motion fallback.
- **Policy Explorer, Version Timeline, Comparison Heatmap, Evidence Viewer, React Flow Graph, Payment Integrity Queue, Validation Panel**.
- Live QA screenshots: Real-data mode (`6` real policies, honest `DEGRADED` status, zero mock contamination) + Illustrative `MOCK` walkthrough clearly badged.

### Slide 10 — Validation Honesty, Risks & Roadmap
- Automated tests passing across M1, M2 (+ chunker), M3 (+ Ruff), and Frontend (`typecheck`, Vitest, Vite build).
- Honest gaps: valid `GROQ_API_KEY` needed for live M1–M7 run; 10–15 policy labelled ground-truth set needed before claiming precision/recall/F1; PostgreSQL + Neo4j via Docker Compose next; CMS LCD APIs remain license-gated (`HTTP 401`, not bypassed).
