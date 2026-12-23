# PolicyGraph Sentinel — Module 1: AI-Based Policy Extraction

**Owner:** Member 2 — AI & Policy Reasoning  
**Scope:** Module 1 only (unstructured healthcare insurance policy text -> validated, evidence-grounded structured JSON).

## Architecture Overview

- `schemas/policy_schema.py`: Pydantic v2 input and output contracts (`PolicyDocumentInput`, `ExtractedPolicy`, `PolicyMetadata`, `CoverageInformation`, `ClinicalCriteria`, `AuthorizationRequirements`, `Exclusion`, `PaymentCondition`, `Evidence`, `ManualReviewFlag`).
- `extraction/extraction_prompt.py`: Strict non-hallucination prompt templates enforcing verbatim evidence quotes, exact numerical/unit/operator retention, mandatory-vs-recommendation tagging, explicit-vs-inferred separation, Medicare-vs-private non-binding handling, and contradiction flagging.
- `extraction/policy_extractor.py`: Groq SDK inference client with `.env` configuration, `json_schema` / `json_object` structured output handling, validation-repair retries, exponential API backoff, and deterministic evidence grounding.
- `main.py`: CLI runner accepting plain-text policy files and metadata hints.
- `data/sample_policy.txt`: Realistic commercial lumbar spine MRI policy fixture for testing and demos.
- `tests/`: Unit tests using mocked Groq responses (no real API key required).

## Setup (Windows PowerShell)

1. Copy `.env.example` to `.env` and add your Groq API key:
   ```powershell
   Copy-Item .env.example .env
   ```
   Edit `.env` and set `GROQ_API_KEY=<your-real-key>`.

2. Install dependencies:
   ```powershell
   py -3.14 -m pip install -r requirements.txt
   ```

## Running Tests

Run unit tests (no Groq API key needed):

```powershell
C:\Users\subiksha\AppData\Local\Programs\Python\Python314\python.exe -m unittest discover -s tests -v
```

## Running Extraction

```powershell
C:\Users\subiksha\AppData\Local\Programs\Python\Python314\python.exe main.py --input data\sample_policy.txt --output outputs\sample_extracted.json
```

## Integration with Member 1 and Module 2

- **Member 1 (PDF Ingestion) -> Module 1:** Construct `PolicyDocumentInput(metadata=PolicyInputMetadata(...), sections=[PolicySectionChunk(section_heading=..., page_number=..., text=...), ...])` and pass it to `PolicyExtractor().extract(...)`.
- **Module 1 -> Module 2 (Evidence Verification):** Module 1 outputs `ExtractedPolicy` where every extracted rule carries `Evidence` objects (`evidence_id`, `text`, `page_number`, `section`, `source_document_name`, `char_start`, `char_end`, `verified_in_source`) plus `extraction_audit` counts (`evidence_grounded_count`, `evidence_unverified_count`) and `manual_review_flags` for Module 2 to verify against source documents.
