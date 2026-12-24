# PolicyGraph Sentinel

> **Evidence-backed healthcare payer policy benchmarking and payment-integrity intelligence.**

PolicyGraph Sentinel is an AI-assisted platform concept for converting publicly accessible healthcare payer policies and applicable Medicare coverage documents into structured, versioned, explainable policy intelligence.

Developed for **EXL × IIT Madras Shaastra 2027 — Data & AI Hackathon, Problem Statement 1: Policy Benchmarking Pipeline Across Top Payers**.

The system is designed to extract policy requirements with source-level evidence, connect requirements in a reasoning graph, evaluate supported conditions through a deterministic rule engine, compare comparable payer policies, and surface potential payment-integrity review leads.

> **Project status:** Integrated hackathon prototype on branch `feature/backend-dashboard`. Member 1 ingestion, section-aware chunking, Member 2 Modules 1–7, conservative M2→M3 translator/adapters, FastAPI backend, deterministic Payment Integrity Insight Engine, 3D landing page, and React dashboard are implemented and tested (`200/200` automated tests pass). In the 6-document real-data pilot, Module 1 live extraction succeeded (`6/6` via `qwen/qwen3.8-27b`), while live Modules 2–7 paused at Module 2 due to Groq individual quota limits (ready for teammates to resume). PostgreSQL, Docker, Neo4j, and Tesseract OCR are target deployment components not installed in the current local machine. No benchmark accuracy percentages are claimed prior to scoring a manually labelled reference set.

## Problem

Healthcare payer medical and payment policies are distributed across different websites and formats. Manual comparison is difficult because requirements vary in terminology, codes, clinical criteria, authorization conditions, limits, exceptions, jurisdiction and effective dates.

A wording difference does not necessarily indicate a substantive policy difference. A policy variation does not by itself establish an improper payment. Analysts need a repeatable way to identify meaningful differences, verify evidence and understand what merits further review.

## Proposed solution

1. Ingest publicly accessible payer policy PDFs/HTML and relevant CMS Medicare NCD/LCD documents.
2. Extract structured policy information using an LLM and typed schemas.
3. Verify extracted fields against exact source passages and page/section references.
4. Normalize service concepts and code references while preserving source wording and context.
5. Represent requirements and relationships in a **Policy Reasoning Graph**.
6. Convert supported conditions into machine-evaluable rules using an **Executable Rule Engine**.
7. Benchmark comparable payer policies and applicable Medicare baselines.
8. Explain meaningful variations as potential payment-integrity review leads.
9. Track policy versions and highlight changes in extracted rules over time.

## Three core technical contributions

### 1. Policy Reasoning Graph

Connect policy documents, services, code references, diagnosis requirements, clinical criteria, authorization rules, utilization limits, coverage decisions, payment rules and evidence spans.

Example relationships: `APPLIES_TO`, `REQUIRES`, `EXCLUDES`, `LIMITS`, `SUPPORTS`, `SUPERSEDES`.

Each node and relationship retains provenance, policy version, effective-date context and applicability metadata. **Neo4j** is the planned graph store.

### 2. Executable Rule Engine

The LLM proposes structured candidate facts; it does not make the final comparison decision. Verified criteria are represented as typed rules and evaluated deterministically using Python and Pydantic.

The rule model is intended to support:
- AND / OR conditions and nested logic
- Conditional requirements
- Exceptions and exclusions
- Missing or unknown information
- Applicability constraints
- Explicit evidence links

Unsupported or ambiguous clinical logic is flagged for human review rather than flattened into inaccurate Boolean rules. Synthetic scenarios demonstrate rule behaviour; they are not clinical advice or predictions about real claims.

### 3. Payment Integrity Insight Engine

For each verified policy difference, explain:
- What differs and between which applicable policies
- Exact supporting evidence and source versions
- Why the variation may matter to payment integrity
- What an auditor could investigate next
- What remains unknown or needs human review

Any prioritization score is a transparent review-priority heuristic—not a probability of fraud, proof of overpayment or quantified financial loss.

## System architecture

```mermaid
flowchart TD
    A["Public payer policies + CMS NCD/LCD"] --> B["Ingestion & versioning"]
    B --> C["PDF / HTML parsing + OCR"]
    C --> D["LLM structured extraction"]
    D --> E["Evidence verification"]
    E --> F["Medical entity extraction & normalization"]
    F --> G["Policy Reasoning Graph"]
    G --> H["Executable Rule Engine"]
    H --> I["Cross-payer benchmarking"]
    I --> J["Applicable Medicare comparison"]
    I --> K["Policy version diff"]
    J --> L["Payment Integrity Insight Engine"]
    K --> L
    L --> M["Analyst dashboard & evidence viewer"]
    M --> N["Human validation and feedback"]
```

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for component responsibilities and data flow.

## Technology stack

| Category | Technologies | Purpose |
|---|---|---|
| Frontend | React.js, TypeScript, Vite | Interactive analyst dashboard |
| UI & Visualization | Tailwind CSS, React Flow, Recharts | Interface, reasoning graph and comparison charts |
| Backend | Python, FastAPI | APIs and application logic |
| PDF Processing | PyMuPDF, pdfplumber | Text, table and page extraction |
| OCR | Tesseract OCR | Text extraction from scanned policy documents |
| LLM | Groq API | AI-assisted policy understanding and structured extraction |
| NLP & Embeddings | Sentence Transformers | Semantic matching and policy comparison |
| Medical Entity Extraction | spaCy, medical terminology/code dictionaries | Medical terms, procedures and diagnosis-code references |
| Rule Engine | Python, Pydantic | Structured policy rules and deterministic evaluation |
| Knowledge Graph | Neo4j | Relationships among clinical conditions, coverage and payment rules |
| Database | PostgreSQL | Structured policy data and comparison results |
| Vector Index | FAISS | Semantic embedding index and passage retrieval |
| Document Storage | Local file storage / cloud object storage | Original PDFs and processed documents |
| Background Processing | Celery, Redis | Asynchronous document-processing tasks |
| Version Control | Git, GitHub | Source management and collaboration |
| Testing | Pytest, Vitest | Backend and frontend testing |

See [`docs/TECH_STACK.md`](docs/TECH_STACK.md).

## Key capabilities planned

- **Payer comparison heatmap:** coverage, authorization, clinical criteria, limits and selected payment rules.
- **Evidence viewer:** exact supporting passage, page/section, source URL and policy version.
- **Policy reasoning graph:** explore how requirements connect to coverage and payment decisions.
- **Rule evaluation view:** inspect structured conditions and deterministic outcomes for synthetic scenarios.
- **Payment-integrity review queue:** potential leads, rationale, evidence and investigation questions.
- **Policy timeline:** compare versions and distinguish wording changes from changes to extracted rules.
- **Validation panel:** measured extraction, evidence and rule-evaluation results.

## Data, evidence and responsible use

- Use publicly accessible policy material only.
- Respect source-site terms, robots.txt, rate limits and applicable licensing restrictions.
- Do not access login-gated content or bypass access controls.
- Do not reproduce licensed CPT descriptions or proprietary InterQual/MCG clinical criteria. Use code identifiers only where permitted.
- Record source URL, retrieval date, document version and publication/effective dates where available.
- Record payer, product/line of business, jurisdiction and population when stated.
- Compare only policies with sufficiently aligned applicability context.
- Match Medicare NCD/LCD scope, codes, jurisdiction and effective dates. If no directly applicable baseline is found, state that rather than forcing a comparison.
- Mark missing, conflicting or uncertain information as unknown and route it for review.
- Do not use real patient data; use synthetic examples for scenario demonstrations.
- Treat outputs as decision support for human review, not autonomous claim adjudication or fraud determinations.

## Validation strategy

A manually labelled reference set of **10–15 policies** is planned. The annotation sheet will capture extracted fields, evidence passages, page/section references, applicability metadata and uncertainty. Where feasible, a subset will be independently annotated by two reviewers.

| Area | Evaluation |
|---|---|
| Coverage / authorization | Exact match; precision, recall, F1 |
| Codes, dates and limits | Normalized field comparison |
| Clinical criteria | Human semantic-support review |
| Evidence traceability | Citation validity and source-page correctness |
| Rule engine | Synthetic unit and integration test cases |
| Insight quality | Human review of relevance, correctness and unsupported claims |

No accuracy result will be claimed until measured. Quote existence and semantic correctness are separate checks: a real quote may still be insufficient to support an interpretation.

## Proposed repository structure

```text
PolicyGraph/
├── README.md
├── CONTRIBUTING.md
├── docs/
│   ├── ARCHITECTURE.md
│   ├── TECH_STACK.md
│   └── DATA_AND_VALIDATION.md
├── frontend/
├── backend/
├── ingestion/
├── rule-engine/
├── graph/
├── data/
│   ├── source-registry/
│   └── annotations/
├── infrastructure/
└── scripts/
```

This is a proposed structure, not a claim that these directories already exist.

## Getting started (local development)

### Prerequisites
- Python `3.12+`
- Node.js `20+` and npm
- Optional production services: PostgreSQL, Neo4j, Redis, Tesseract OCR, and a valid Groq API key (for live Member 2 extraction)

### 1. Environment setup
Copy `.env.example` to `.env` (gitignored — **never commit secrets or real API keys**):

```powershell
Copy-Item .env.example .env
```

Set `GROQ_API_KEY` locally via a masked prompt (do not paste keys into shared chats):

```powershell
$sec = Read-Host "Enter GROQ_API_KEY" -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
$key = [Runtime.InteropServices.Marshal]::PtrToStringAuto($ptr)
[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
$text = (Get-Content .env -Raw) -replace '(?m)^GROQ_API_KEY=.*$', "GROQ_API_KEY=$key"
[IO.File]::WriteAllText((Resolve-Path .env).Path, $text, [Text.UTF8Encoding]::new($false))
Remove-Variable key, sec, ptr, text
```

### 2. Run Backend & Frontend (Demo / Mock Mode)
```powershell
# Backend (FastAPI)
Set-Location backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000

# Frontend (Vite, separate terminal)
Set-Location frontend
$env:VITE_API_BASE_URL = "http://127.0.0.1:8000/api"
npm run dev -- --port 5173
```

### 3. Run Real-Data Ingestion (Member 1)
```powershell
python -m ingestion.pipeline --registry data/source-registry/sources.json
```

For real-data backend file mode, set `MEMBER1_ADAPTER_MODE=file`, `MEMBER1_BUNDLES_PATH`, `MEMBER2_ADAPTER_MODE=file`, `MEMBER2_OUTPUTS_DIR`, and `AUTO_SEED_MOCK_DATA=false` (see [`docs/API_CONTRACTS.md`](docs/API_CONTRACTS.md)).

### 4. Run Tests & Checks
```powershell
# Member 1 ingestion tests
python -m pytest -q tests/ingestion

# Member 2 + Chunker tests (using root requirements.txt venv)
python -m pytest -q tests --ignore=tests/ingestion

# Member 3 backend lint + tests
Set-Location backend
.\.venv\Scripts\ruff.exe check app tests scripts alembic
.\.venv\Scripts\pytest.exe -q tests

# Frontend checks
Set-Location ..\frontend
npm run typecheck
npm run test
npm run build
```

### 5. Submission Pack & Pilot Reports
- [`submission/ARCHITECTURE.md`](submission/ARCHITECTURE.md)
- [`submission/PROBLEM_SOLUTION.md`](submission/PROBLEM_SOLUTION.md)
- [`submission/DEMO_SCRIPT.md`](submission/DEMO_SCRIPT.md)
- [`submission/VALIDATION_REPORT.md`](submission/VALIDATION_REPORT.md)
- [`submission/PRESENTATION_OUTLINE.md`](submission/PRESENTATION_OUTLINE.md)
- [`submission/FINAL_EXECUTION_REPORT.md`](submission/FINAL_EXECUTION_REPORT.md)
- [`docs/API_CONTRACTS.md`](docs/API_CONTRACTS.md)
- [`docs/FULL_REAL_DATA_PILOT_REPORT.md`](docs/FULL_REAL_DATA_PILOT_REPORT.md)

### Known limitations
- Live Groq Modules 1–7 extraction requires a valid `gsk_...` key in local `.env`.
- Member 2 currently outputs NetworkX `SerializedPolicyGraph` JSON (`graph_source="networkx_adapter"`), not live Neo4j persistence.
- CMS LCD/Billing Article detail APIs require AMA/CPT license-agreement auth tokens (`HTTP 401`) and are intentionally not bypassed.
- Local tests use SQLite in-memory/file fallback when PostgreSQL/Docker are unavailable.
- No extraction accuracy/precision/recall score is claimed until the manually labelled 10–15 policy reference set is evaluated.

Never commit API keys, passwords, personal data or restricted policy documents.

## Team workstreams

| Workstream | Primary ownership |
|---|---|
| Data ingestion & document processing | Source registry, PDF/HTML parsing, OCR, snapshots and version metadata |
| AI extraction & evidence graph | Extraction schemas, evidence verification, medical entity extraction and reasoning graph |
| Rule engine & benchmarking | Executable rules, applicability matching, payer/Medicare comparisons and integrity insights |
| Frontend & integration | Dashboard, React Flow graph, evidence viewer, policy timeline and API integration |

All members contribute to annotation, testing, integration and the final demonstration.

## Roadmap

1. **Scope and source verification:** select one service category, identify comparable payer policies and determine applicable Medicare documents.
2. **Ingestion and extraction:** parse an initial document set and produce schema-based records with evidence references.
3. **Verification and normalization:** validate evidence, preserve unknowns and align comparable concepts.
4. **Reasoning graph and rule engine:** represent policy relationships and evaluate selected criteria deterministically.
5. **Benchmarking and insights:** generate criterion-level comparisons and explainable potential review leads.
6. **Dashboard and evaluation:** demonstrate evidence navigation, policy changes and measured validation results.

## Disclaimer

PolicyGraph Sentinel is a hackathon prototype concept. It is not a clinical decision-support system, legal interpretation service, claims adjudication system or fraud-detection authority. All findings require source verification and appropriate human review.
