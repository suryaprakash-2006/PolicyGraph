# Architecture

## Design principles

1. Evidence before inference: extracted fields retain source provenance.
2. LLMs propose; validators and deterministic code verify and evaluate.
3. Applicability-aware comparisons: policies are not comparable merely because they mention the same service.
4. Unknown is a valid result: missing or ambiguous evidence must not be fabricated.
5. Human review remains part of the workflow for uncertain clinical logic and payment-integrity leads.

## Component flow

```mermaid
flowchart TD
    A["Official public payer/CMS sources"] --> B["Source registry"]
    B --> C["Ingestion, snapshots, SHA-256"]
    C --> D["PDF/HTML parsing + Tesseract OCR"]
    D --> E["Section-aware extraction via Groq API"]
    E --> F["Pydantic schema validation"]
    F --> G["Evidence verification"]
    G --> H["spaCy medical entity extraction"]
    H --> I["Policy normalization"]
    I --> J["PostgreSQL canonical records"]
    I --> K["Neo4j policy reasoning graph"]
    I --> L["Sentence Transformers + FAISS"]
    J --> M["Python executable rule engine"]
    K --> M
    L --> M
    M --> N["Cross-payer / Medicare comparison"]
    N --> O["Policy version diff"]
    N --> P["Payment-integrity insight engine"]
    O --> Q["FastAPI"]
    P --> Q
    Q --> R["React + React Flow + Recharts dashboard"]
    R --> S["Human validation and feedback"]
```

## Data ownership

- **PostgreSQL:** canonical structured records, policy metadata, extracted fields, evidence references, applicability metadata, comparison results and validation records.
- **Neo4j:** relationships among policy requirements, concepts, decisions and evidence.
- **FAISS:** vector index for semantic passage retrieval. Retrieved passages are pointers to source passages, not authoritative evidence by themselves.
- **Document storage:** original source files and parsed artefacts, subject to source terms.

## Extraction and verification contract

Each extracted field should include, where available:
- Field name and normalized value
- Original source wording
- Source document identifier and URL
- Page number or section heading
- Policy version and effective-date context
- Extraction status and uncertainty
- Evidence verification status
- Reviewer status where human review is required

Distinguish quote existence, quote-to-field association and semantic support. These are separate validation steps.

## Rule representation

The rule engine should support nested AND/OR conditions, conditional requirements, exceptions, exclusions, applicability constraints and unknown values. Rules that cannot be represented without losing meaning are marked for human review.

## Medicare applicability

Include a Medicare baseline only when the relevant NCD/LCD applies to the service, code, jurisdiction, population and effective-date context. Otherwise explicitly state that no directly applicable baseline was identified.
