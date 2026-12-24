# PolicyGraph Sentinel — 3–5 Minute Hackathon Demo Script

> **Honesty note for presenters:** Clearly state which mode you are showing!
> - **Real-Data Mode** (`MEMBER1_ADAPTER_MODE=file`, `MEMBER2_ADAPTER_MODE=file`, `combined_m1_policy_bundles.json`): shows **6 real public documents** (3 UnitedHealthcare PDFs + 3 CMS Medicare NCDs) with honest `DEGRADED` status until a live `GROQ_API_KEY` runs Modules 1–7.
> - **Mock Showcase Mode** (`MEMBER1_ADAPTER_MODE=mock`, `MEMBER2_ADAPTER_MODE=mock`): shows **illustrative synthetic data** (clearly labeled `MOCK` throughout the UI) to demonstrate populated heatmaps, reasoning graphs, evidence verification, and payment-integrity status transitions.

---

## 0:00 – 0:40 | 1. The Problem & Landing Page (`/`)
- Open `http://localhost:5173/` (or `5174`).
- Show the PolicyGraph Sentinel 3D architecture network and pipeline flow (`Public Policy Documents → Document Ingestion → Structured Extraction → Evidence Verification → Policy Comparison → Payment Integrity Insights`).
- Frame the pain: payers publish 18–55 page PDFs and CMS publishes JSON/API NCDs with mismatched structures, hidden rule edits, and proprietary InterQual/CPT boundaries. Generic LLM summaries hallucinate and can't drive audits.
- Point to the **Live Prototype Preview** pulling real counts directly from FastAPI.

## 0:40 – 1:25 | 2. Real Public Policy Ingestion (`/policies` & `/versions/CMS-NCD-100.1`)
- Launch `/dashboard` → `/policies`.
- **In Real-Data Mode**, show all **6 real public policies** loaded from UnitedHealthcare and CMS Medicare:
  - Bariatric Surgery: `UHC-BARIATRIC-SURGERY` (`2026T0362SS`, eff. `2026-12-01`) vs `CMS-NCD-100.1 v5` (eff. `2013-09-24`)
  - Sleep Studies: `UHC-SLEEP-STUDIES` (`2026T0334SS`, eff. `2026-07-01`) vs `CMS-NCD-240.4.1 v1` (eff. `2009-03-03`)
  - Genetic Testing: `UHC-GENETIC-HEREDITARY-CANCER` (`2026T0009VV`, eff. `2026-10-01`) vs `CMS-NCD-90.2 v2` (eff. `2020-01-27`, *partially aligned*)
- Click **Versions** on `CMS-NCD-100.1` to prove source provenance: SHA-256 digest (`e7dcdab7…`), retrieval date (`2026-12-24`), effective date (`2013-09-24`), and direct link to `api.coverage.cms.gov`.
- Highlight the **honest `API Status: DEGRADED`** indicator when live Groq extraction hasn't run — zero fabricated outputs!

## 1:25 – 2:30 | 3. Section-Aware Chunking & Safety Architecture (Brief Terminal / Code Highlight)
- Mention how [extraction/chunker.py](../extraction/chunker.py) reduces UHC Bariatric Surgery from `294,140` chars (55 pages) to an `11,613`-char `Coverage Rationale + Definitions` chunk while excluding CPT description tables and logging every skipped segment reason (`clinical_evidence_literature_review`, `reference_bibliography`, etc.).
- Emphasize: **LLM proposes; deterministic code verifies.** Only `SUPPORTED`, verbatim-matched, non-manual-review differences can become Payment Integrity leads.

## 2:30 – 4:10 | 4. End-to-End Interactive Walkthrough *(Illustrative `MOCK` Mode if Groq key not yet run)*
- Switch to the **Mock Showcase** backend (`MEMBER1_ADAPTER_MODE=mock`, `MEMBER2_ADAPTER_MODE=mock`) — explicitly point out the **`MOCK`** badges so judges know these records are illustrative!
- **`/compare`:** Show the criterion-level heatmap distinguishing `Comparable`, `Different`, and `Unknown` cells across payers and Medicare baseline applicability warning. Click **Ev** to open the source evidence quick-preview drawer.
- **`/evidence`:** Show separate checks for `quote_exists`, `quote_to_field_match`, and `semantic_support`, plus warnings on `incomplete` / `unverified` passages.
- **`/graph/APX-RAD-104`:** Click nodes in the React Flow Policy Reasoning Graph to show connected requirements, limits, exclusions, and evidence IDs (note: NetworkX adapter translates real M2 graphs honestly as `networkx_adapter`, live Neo4j is target production store).
- **`/payment-integrity`:** Filter by priority/category, open a lead to show the transparent `0–100` point-by-point priority breakdown and investigation questions, read the non-accusatory guardrail banner (*never fraud or confirmed overpayment*), and update review status (`pending_review` → `in_review`) with reviewer name and rationale to demonstrate the immutable audit trail.

## 4:10 – 4:45 | 5. Honest Validation & Impact Close (`/validation`)
- Show `/validation` explaining that accuracy/precision/recall are **not claimed** until the manually labelled 10–15 policy ground-truth set is scored.
- Close with test strength (`194+` automated backend/pipeline tests + frontend Vitest/TS/build) and next step: run Modules 1–7 with a valid `GROQ_API_KEY` on the already-ingested 3 UHC + 3 CMS pairs + deploy PostgreSQL/Neo4j via Docker Compose.
