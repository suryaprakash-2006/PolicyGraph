# PolicyGraph Sentinel

> **Evidence-backed healthcare payer policy benchmarking and payment-integrity intelligence.**

PolicyGraph Sentinel is an AI-assisted platform concept for converting publicly accessible healthcare payer policies and applicable Medicare coverage documents into structured, versioned, explainable policy intelligence.

Developed for **EXL × IIT Madras Shaastra 2027 — Data & AI Hackathon, Problem Statement 1: Policy Benchmarking Pipeline Across Top Payers**.

The system is designed to extract policy requirements with source-level evidence, connect requirements in a reasoning graph, evaluate supported conditions through a deterministic rule engine, compare comparable payer policies, and surface potential payment-integrity review leads.

> **Project status:** Proposal / early development. Capabilities and integrations described here are planned unless explicitly marked implemented. No benchmark accuracy or real-world findings are claimed.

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

## Getting started

Implementation setup instructions will be added after the application skeleton, dependency files and environment configuration are committed.

Expected prerequisites:
- Python (version to be pinned by the team)
- Node.js and npm
- PostgreSQL
- Neo4j
- Redis
- Tesseract OCR
- Groq API key

Never commit API keys, passwords, personal data or restricted policy documents. Use an untracked `.env` file and provide a sanitized `.env.example` when configuration is implemented.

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
