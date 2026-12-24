# PolicyGraph Sentinel — System Architecture

> **EXL × IIT Madras Shaastra 2027 — Data & AI Hackathon**
> Problem Statement 1: *Policy Benchmarking Pipeline Across Top Payers*

---

## 1. Architectural Overview

PolicyGraph Sentinel separates **AI proposal** from **deterministic verification and payment-integrity reasoning**. An LLM never directly decides whether two payers contradict each other or whether a finding merits auditor review.

```mermaid
flowchart TD
    A["Public Payer PDFs / HTML + CMS NCD API"] --> B["Member 1: Ingestion & Extraction"]
    B -->|"M1PolicyDocumentBundle JSON (SHA-256, dates, pages)"| C["Section- & Page-Aware Chunker"]
    C --> D["Member 2 Mod 1: Groq LLM Structured Extraction"]
    D --> E["Member 2 Mod 2: Verbatim Evidence Verification"]
    E --> F["Member 2 Mod 3: Terminology Normalization"]
    F --> G["Member 2 Mod 4: Cross-Payer Semantic Matching"]
    G --> H["Member 2 Mod 5: NetworkX Policy Reasoning Graph"]
    H --> I["Member 2 Mod 6: Deterministic Rule Engine"]
    I --> J["Member 2 Mod 7: Contradiction & Difference Detector"]
    J -->|"member2_translator.py + FileMember2Adapter"| K["Member 3: FastAPI Backend"]
    B -->|"FileMember1IngestionAdapter"| K
    K --> L["SQLAlchemy 2.x (PostgreSQL / SQLite fallback)"]
    K --> M["Deterministic Payment Integrity Insight Engine"]
    K --> N["React + TypeScript + Vite + React Flow + Recharts"]
    N --> O["Human Auditor Review & Immutable Status Audit Trail"]
```

---

## 2. Component Responsibilities

| Workstream | Directory / Modules | Core Responsibilities |
|---|---|---|
| **Member 1 — Data Ingestion** | `ingestion/` (`downloader.py`, `extractor.py`, `metadata.py`, `validator.py`, `pipeline.py`, `schemas.py`) | Public source registry (19 curated sources), `robots.txt` + rate-limited fetching, SHA-256 hashing & dedup, PyMuPDF / pdfplumber / BeautifulSoup / CMS NCD JSON extraction, policy number & effective date detection, OCR fallback hook (Tesseract), proprietary-marker flagging, `M1PolicyDocumentBundle` export |
| **Chunker & Merger** | `extraction/chunker.py` | Section- and page-aware chunking preserving policy code, version, SHA-256 hash, page ranges, continuation headings, and table/sentence boundaries; logs skipped boilerplate reasons explicitly; deduplicates overlapping chunks and flags cross-chunk contradictions |
| **Member 2 — AI & Reasoning** | `schemas/`, `extraction/`, `verification/`, `normalization/`, `semantic_matching/`, `policy_graph/`, `rule_engine/`, `contradiction_detection/` | Modules 1–7: Groq-powered typed extraction, verbatim & semantic evidence verification, dictionary/lexicon terminology normalization, cross-payer semantic matching (optional `sentence-transformers` with deterministic offline cosine fallback), NetworkX `MultiDiGraph` reasoning graph, deterministic Boolean/threshold rule engine, contradiction & material-difference classification |
| **Member 3 — Backend & Integrity** | `backend/app/` (`api/`, `core/`, `integrations/`, `models/`, `repositories/`, `schemas/`, `services/`, `utils/`) | FastAPI REST API, SQLAlchemy 2.x 9-table schema + Alembic migration, `FileMember1IngestionAdapter`, `FileMember2Adapter` (with honest empty/failed health reporting), conservative `member2_translator.py`, deterministic `PaymentIntegrityInsightEngine` with non-accusatory terminology guardrails, immutable `ReviewStatus` audit log |
| **Member 3 — Dashboard** | `frontend/src/` | Lazy 3D landing page (React Three Fiber + Three.js + reduced-motion fallback), Overview KPIs, Policy Explorer, Payer Comparison Heatmap (Recharts), Evidence Viewer, Reasoning Graph (React Flow with deterministic `{x, y}` layout), Payment Integrity Review Queue, Policy Version Timeline, Validation Panel |

---

## 3. Data Flow & Integration Contracts

See [`docs/API_CONTRACTS.md`](../docs/API_CONTRACTS.md) for exact JSON schemas.

1. **M1 → M2 / M3 (`M1PolicyDocumentBundle`):** Strictly requires a 64-char SHA-256 `document_hash` and ISO `effective_date`. Records missing a day-level effective date are excluded from strict bundles rather than fabricated.
2. **M2 → M3 (`FileMember2Adapter` + `member2_translator.py`):**
   - Joins M1 provenance on `(policy_code, version_label)` so `source_url`, `document_hash`, `effective_date`, `publication_date`, `retrieval_date`, `product_line`, `population`, and `jurisdiction` are preserved verbatim (`provenance_join_status: "matched_m1_bundle" | "missing_m1_bundle"`).
   - Converts `"not_specified"` to `None` only for nullable date fields.
   - Translates NetworkX `SerializedPolicyGraph` JSON with `graph_source: "networkx_adapter"` (never falsely claiming live Neo4j persistence).
   - Preserves `confidence_is_calibrated: false` everywhere.
   - Mock (`mock`), file (`file`), and HTTP (`http`) adapter modes are strictly isolated.

---

## 4. Evidence Verification & Safeguards

- **Two-stage verification:** Verbatim source matching (`exact` / `normalized_whitespace` / `unmatched`) is separate from semantic support (`SUPPORTED` / `PARTIALLY_SUPPORTED` / `CONTRADICTED` / `INSUFFICIENT`).
- **Conservative promotion gate:** Only `MATERIAL_DIFFERENCE` or `CONFIRMED_CONTRADICTION` findings where **both** sides are `SUPPORTED`, `requires_manual_review=false`, and every supporting quote has `verified_in_source=true` become `verification_status="verified"`.
- **Payment Integrity Eligibility:** `PaymentIntegrityInsightEngine` accepts `verification_status == "verified"` only. Scoring (`0–100`) uses transparent, deterministic Python weights (category impact, rule-engine severity signal, evidence completeness, applicability alignment, cross-payer breadth).
- **Language guardrail:** `backend/app/utils/terminology.py` blocks prohibited assertions (`fraud`, `confirmed overpayment`, `financial loss`, `billing abuse`, `recovery amount`) at lead generation time.
- **Medicare reference rule:** CMS NCD baselines are tagged `payer_type="medicare"` and treated as non-binding reference benchmarks for commercial payers. Partial alignments (e.g., `CMS-NCD-90.2` NGS vs broader hereditary cancer testing) are surfaced explicitly.

---

## 5. Database & Graph Architecture

- **Relational store (canonical):** PostgreSQL via SQLAlchemy 2.x + Alembic (`payers`, `policies`, `policy_versions`, `policy_comparisons`, `policy_variations`, `evidence_references`, `payment_integrity_insights`, `review_statuses`, `validation_metrics`). SQLite is used solely as an isolated unit-test and local-pilot fallback when PostgreSQL/Docker are unavailable.
- **Graph store:** Target production backend is Neo4j (referenced by `neo4j_graph_id` only; topology is not duplicated in PostgreSQL). Member 2 currently outputs NetworkX `SerializedPolicyGraph` JSON translated on demand with deterministic column-tiered `{x, y}` coordinates for React Flow.

---

## 6. Technology Stack

| Layer | Implemented Technologies |
|---|---|
| Frontend | React 18, TypeScript, Vite 6, Tailwind CSS 3, React Flow (`@xyflow/react`), Recharts, Three.js / React Three Fiber (landing page), Vitest |
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, psycopg3, Ruff, Pytest |
| Ingestion | `httpx`, PyMuPDF (`pymupdf`), `pdfplumber`, BeautifulSoup4, `lxml`, `openpyxl`, optional Tesseract OCR hook |
| AI & Reasoning | Groq SDK (`llama-3.3-70b-versatile`, `temperature=0.0`), Pydantic strict schemas, NetworkX, NumPy, optional lazy-loaded `sentence-transformers` (deterministic cosine fallback) |
| Packaging Status | Local venvs separated for M1 (`ingestion/`), M2 (root `requirements.txt`), and M3 (`backend/requirements.txt`). Target deployment via Docker Compose + PostgreSQL + Neo4j. |
