# PolicyGraph Sentinel — API & Integration Contracts

> **Module owner:** Member 3 — Backend, Payment Integrity & Dashboard (`feature/backend-dashboard`)
>
> This document defines the REST API contracts served by FastAPI **and** the expected JSON integration contracts from **Member 1** (Data Ingestion) and **Member 2** (AI Extraction, Neo4j Policy Reasoning Graph & Executable Rule Engine).

---

## 1. General Conventions

- **Base URL:** `http://localhost:8000/api`
- **Format:** UTF-8 JSON (`application/json`)
- **Dates:** ISO-8601 (`YYYY-MM-DD` for dates, UTC RFC-3339 timestamps for datetimes)
- **Primary Store:** PostgreSQL (canonical structured records, versions, evidence pointers, comparisons, variations, deterministic insights, human review history, validation metrics)
- **Graph Store:** Neo4j (owned by Member 2). PostgreSQL stores **only** `neo4j_graph_id` as a reference pointer — graph nodes and relationships are not duplicated in PostgreSQL.
- **Mock vs. Real Labeling:** Every record carries `is_mock: boolean`, and list/health responses include `mock_data_active: boolean`. Production ingestion records must set `is_mock: false`.
- **Standard Error Envelope:**

```json
{
  "error": {
    "code": "not_found",
    "message": "Policy 'pol-unknown' was not found.",
    "details": null,
    "timestamp": "2026-12-23T17:45:00+00:00"
  }
}
```

- **Responsible Use Invariant:** Payment Integrity review leads **never** assert fraud, confirmed overpayment, or quantified financial loss. Priority scores are transparent rule-based review-priority heuristics only.

---

## 2. Member 1 Integration Contract — Data Ingestion & Document Processing

**Adapter Interface:** `backend/app/integrations/member1_ingestion.py` (`Member1IngestionAdapter`)
**Mode toggle:** `MEMBER1_ADAPTER_MODE=mock|http`, `MEMBER1_BASE_URL`
**Pydantic schema:** `M1PolicyDocumentBundle` in `backend/app/schemas/integrations.py`

### Expected Endpoint (when `MEMBER1_ADAPTER_MODE=http`)
- `GET {MEMBER1_BASE_URL}/api/v1/ingested-policies` → `M1PolicyDocumentBundle[]`
- `GET {MEMBER1_BASE_URL}/api/v1/ingested-policies/{policy_code}` → `M1PolicyDocumentBundle`
- `GET {MEMBER1_BASE_URL}/api/v1/health` → `{ "status": "ok" }`

### Expected JSON Schema (`M1PolicyDocumentBundle`)

```json
{
  "payer": {
    "code": "PAYER_A",
    "name": "Apex Commercial Health",
    "payer_type": "commercial",
    "jurisdiction": "US National Commercial",
    "line_of_business": "Commercial PPO/HMO",
    "website_url": "https://example-payer.invalid/policies"
  },
  "policy_code": "APX-RAD-104",
  "title": "Advanced Lumbar Spine MRI",
  "service_category": "Lumbar Spine Imaging",
  "procedure_codes": ["CPT-72148", "CPT-72149", "CPT-72158"],
  "product_line": "Commercial",
  "jurisdiction": "US National",
  "population": "Adults (18+)",
  "applicability_context": {
    "setting": "Outpatient",
    "age_group": "Adult",
    "exclusions_scope": "Excludes emergency trauma"
  },
  "versions": [
    {
      "version_label": "v2.0",
      "version_number": 2,
      "is_current": true,
      "effective_date": "2026-07-01",
      "publication_date": "2026-05-15",
      "retrieval_date": "2026-12-20",
      "source_url": "https://example-payer.invalid/policies/APX-RAD-104/v2.0",
      "source_document_id": "doc-apx-rad-104-v2",
      "document_hash": "<64-char SHA-256 hex digest>",
      "change_type": "requirement_change",
      "change_summary": "Conservative therapy requirement increased from 4 weeks to 6 weeks.",
      "text_diff_summary": "Section 3.1 wording revised to specify 6 consecutive weeks of PT.",
      "passages": [
        {
          "source_document_id": "doc-apx-rad-104-v2",
          "page_number": 4,
          "section_heading": "3.1 Conservative Therapy Criteria",
          "extracted_text": "Exact source passage extracted from PDF/HTML..."
        }
      ]
    }
  ],
  "is_mock": false
}
```

---

## 3. Member 2 Integration Contract — AI Extraction, Rule Engine & Neo4j Graph

**Adapter Interface:** `backend/app/integrations/member2_ai_engine.py` (`Member2AIEngineAdapter`)
**Mode toggle:** `MEMBER2_ADAPTER_MODE=mock|http`, `MEMBER2_BASE_URL`
**Pydantic schemas:** `M2PolicyVersionExtraction`, `M2ComparisonBundle`, `ReasoningGraphOut`

> **Separation of responsibility:** LLMs (Groq) propose candidate structured facts only. Member 2's validator verifies quotes separately (`quote_exists`, `quote_to_field_match`, `semantic_support`). Member 3's Payment Integrity Insight Engine consumes **only** verified structured differences (`verification_status == "verified"`).

### Expected Endpoints (when `MEMBER2_ADAPTER_MODE=http`)
- `GET {MEMBER2_BASE_URL}/api/v1/extractions` → `M2PolicyVersionExtraction[]`
- `GET {MEMBER2_BASE_URL}/api/v1/comparisons` → `M2ComparisonBundle[]`
- `GET {MEMBER2_BASE_URL}/api/v1/reasoning-graph/{policy_code}` → `ReasoningGraphOut`
- `GET {MEMBER2_BASE_URL}/api/v1/health` → `{ "status": "ok" }`

### 3.1 Extraction Payload (`M2PolicyVersionExtraction`)

```json
{
  "policy_code": "APX-RAD-104",
  "version_label": "v2.0",
  "neo4j_graph_id": "neo4j-graph-apx-rad-104-v2",
  "structured_snapshot": {
    "coverage_status": "Covered with criteria",
    "prior_authorization": "Required",
    "conservative_therapy_weeks": 6,
    "frequency_limit": "1 study per 12 months unless red-flag symptoms",
    "red_flag_exception": "Immediate imaging permitted for progressive neurological deficit"
  },
  "structured_diff": {
    "has_requirement_changes": true,
    "has_wording_changes": true,
    "changed_requirements": [
      {
        "field": "conservative_therapy_weeks",
        "label": "Conservative Therapy Duration",
        "previous_value": "4 weeks",
        "new_value": "6 weeks",
        "change_kind": "modified",
        "impact_note": "Stricter prerequisite prior to approval.",
        "evidence_ids": ["ev-apx-v2-001"]
      }
    ],
    "wording_changes": ["Reformatted bullet list in Section 2."]
  },
  "normalized_entities": [
    {
      "entity_type": "procedure",
      "code": "CPT-72148",
      "code_system": "CPT",
      "normalized_label": "Lumbar Spine MRI (Non-Contrast)",
      "source_text": "MRI lumbar spine without contrast (72148)"
    }
  ],
  "rule_outputs": [
    {
      "rule_id": "rule-apx-ct-6w",
      "criterion_key": "conservative_therapy_duration",
      "logic_summary": "conservative_therapy_weeks >= 6 OR red_flag_present == true",
      "outcome": "satisfied",
      "unsupported_or_ambiguous": false,
      "evidence_ids": ["ev-apx-v2-001"]
    }
  ],
  "evidence_items": [
    {
      "evidence_id": "ev-apx-v2-001",
      "policy_code": "APX-RAD-104",
      "version_label": "v2.0",
      "source_document_id": "doc-apx-rad-104-v2",
      "source_url": "https://example-payer.invalid/policies/APX-RAD-104/v2.0",
      "page_number": 4,
      "section_heading": "3.1 Conservative Therapy Criteria",
      "excerpt_text": "Exact source quote...",
      "field_path": "structured_snapshot.conservative_therapy_weeks",
      "quote_exists": true,
      "quote_to_field_match": true,
      "semantic_support": true,
      "verification_status": "verified",
      "verification_notes": null
    }
  ]
}
```

### 3.2 Detected Variation Payload (`M2DetectedVariation` inside `M2ComparisonBundle`)

Allowed `category` values:
- `prior_authorization`
- `coverage_eligibility`
- `medical_necessity`
- `frequency_utilization`
- `exclusions_restrictions`
- `coding_payment_rules`

Allowed `verification_status` values:
- `verified` (eligible for Payment Integrity Insight Engine)
- `unverified` (excluded from automatic insight generation)
- `needs_review` (routed for human verification first)

### 3.3 Neo4j Reasoning Graph Payload (`ReasoningGraphOut`)

```json
{
  "policy_id": "pol-apx-rad-104",
  "policy_code": "APX-RAD-104",
  "payer_name": "Apex Commercial Health",
  "version_label": "v2.0",
  "neo4j_graph_id": "neo4j-graph-apx-rad-104-v2",
  "graph_source": "neo4j",
  "nodes": [
    {
      "id": "n-policy",
      "node_type": "policy",
      "label": "APX-RAD-104 (v2.0)",
      "subtitle": "Apex Commercial Health",
      "position": { "x": 60, "y": 240 },
      "status": "active",
      "metadata": { "effective_date": "2026-07-01" },
      "evidence_ids": []
    }
  ],
  "edges": [
    {
      "id": "e-1",
      "source": "n-policy",
      "target": "n-service",
      "relationship": "APPLIES_TO",
      "label": "APPLIES_TO",
      "metadata": {}
    }
  ],
  "provenance_note": "Served from Member 2 Neo4j reasoning graph adapter.",
  "is_mock": false
}
```

Supported `node_type` values: `policy`, `service`, `code`, `diagnosis`, `clinical_criterion`, `prior_auth`, `limit`, `exclusion`, `decision`, `payment_rule`, `evidence`.
Supported `relationship` values: `APPLIES_TO`, `REQUIRES`, `EXCLUDES`, `LIMITS`, `SUPPORTS`, `SUPERSEDES`, `RESULTS_IN`, `CODED_AS`.

---

## 4. Backend REST API Reference

| Group | Method | Path | Description |
|---|---|---|---|
| Health | `GET` | `/api/health` | Service, DB, Member 1, Member 2, and Neo4j status + `mock_data_active` |
| Policies | `GET` | `/api/policies` | Paginated list with `search`, `payer_id`, `payer_type`, `service_category`, `is_active` filters |
| Policies | `GET` | `/api/policies/{policy_id}` | Full policy detail including current version snapshot and `neo4j_graph_id` |
| Policies | `GET` | `/api/policies/{policy_id}/versions` | Version history timeline distinguishing `wording_only` vs `requirement_change` vs `mixed` |
| Benchmarking | `GET` | `/api/benchmark/overview` | Dashboard KPI counts, breakdowns, applicability summary |
| Benchmarking | `GET` | `/api/benchmark/compare` | Multi-payer criteria heatmap (`comparable` / `different` / `unknown`); supports `comparison_id`, `payer_ids` |
| Benchmarking | `GET` | `/api/benchmark/variations` | Structured variations filtered by `category`, `verification_status`, `comparison_id`, `search` |
| Evidence | `GET` | `/api/evidence/{evidence_id}` | Full passage, page/section, source doc/version, verification checks, warnings |
| Evidence | `GET` | `/api/evidence` | Searchable evidence index (`policy_id`, `verification_status`, `search`) |
| Reasoning Graph | `GET` | `/api/reasoning-graph/{policy_id}` | React Flow graph payload retrieved via Member 2 Neo4j adapter |
| Payment Integrity | `GET` | `/api/payment-integrity/insights` | Prioritized review leads filtered by `category`, `priority`, `status`, `evidence_completeness`, `payer`, `search` |
| Payment Integrity | `GET` | `/api/payment-integrity/insights/{insight_id}` | Detailed lead with `priority_breakdown`, resolved evidence, and `review_history` |
| Payment Integrity | `PATCH` | `/api/payment-integrity/insights/{insight_id}/status` | Validated status transition with required `reviewer_name` and `rationale` |
| Validation | `GET` | `/api/validation/metrics` | Measured / `not_yet_measured` / `mock_placeholder` evaluation metrics |

### `PATCH /api/payment-integrity/insights/{insight_id}/status`

Request body:

```json
{
  "new_status": "in_review",
  "reviewer_name": "A. Analyst",
  "rationale": "Checking whether modifier exemption aligns with CMS LCD baseline."
}
```

Allowed statuses: `pending_review`, `in_review`, `validated_lead`, `dismissed`, `needs_more_evidence`.
Every transition writes an immutable record to `review_statuses`. Invalid transitions return HTTP `422`.
