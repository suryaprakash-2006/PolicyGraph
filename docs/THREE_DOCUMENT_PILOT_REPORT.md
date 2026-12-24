# PolicyGraph Sentinel — Three-Document Real-Data Integration Pilot Report

- **Date:** 2026-12-24
- **Branch:** `feature/backend-dashboard`
- **Commit baseline:** `92bf649539c828679dd4411e221a162793624cc0`
- **Scope:** Controlled pilot with **3 real, publicly accessible US healthcare payer policy PDFs** (1 Bariatric Surgery, 1 Sleep Studies, 1 Genetic Testing). Full 19-source ingestion was **not** executed.
- **Database / Graph runtime:** Isolated **SQLite** file (`pilot_policygraph.db`) via `FileMember1IngestionAdapter` and `FileMember2Adapter`. Neither live PostgreSQL nor live Neo4j was connected in this environment.

> [!IMPORTANT]
> **Hard pipeline stop at Member 2 Module 1:** `GROQ_API_KEY` is not configured in the environment or `.env` files. All 3 Member 1 outputs passed Member 2's `PolicyDocumentInput` schema validation, then failed cleanly with `PolicyConfigurationError`. **Zero AI extractions, comparisons, reasoning graphs, or Payment Integrity insights were fabricated.**

---

## 1. Selected Source Documents

| Category | Registry `policy_id` | Group Code | Actual PDF Policy Number (Page 1) | Effective Date | Source URL |
|---|---|---|---|---|---|
| Bariatric Surgery | `uhc-bariatric-surgery-current` | `UHC-BARIATRIC-SURGERY` | `2026T0362SS` *(registry had placeholder `UHC-COMM-BARIATRIC`)* | `2026-12-01` | https://www.uhcprovider.com/content/dam/provider/docs/public/policies/comm-medical-drug/bariatric-surgery.pdf |
| Sleep Studies | `uhc-sleep-studies-current` | `UHC-SLEEP-STUDIES` | `2026T0334SS` *(registry had placeholder `UHC-COMM-SLEEP`)* | `2026-07-01` | https://www.uhcprovider.com/content/dam/provider/docs/public/policies/comm-medical-drug/sleep-studies.pdf |
| Genetic Testing | `uhc-genetic-hereditary-cancer-current` | `UHC-GENETIC-HEREDITARY-CANCER` | `2026T0009VV` *(registry had placeholder `UHC-COMM-GEN-HC`)* | `2026-10-01` | https://www.uhcprovider.com/content/dam/provider/docs/public/policies/comm-medical-drug/genetic-testing-hereditary-cancer.pdf |

**Selection rationale:** In Member 1's prior validation run (`data/metadata/validation_report.json`), all 3 Aetna HTML CPBs (`0157`, `0004`, `0227`) lacked auto-detectable `effective_date` values. The 3 UnitedHealthcare PDFs all permit public access under `robots.txt`, carry verifiable page-1 effective dates, and cover the 3 requested categories. Because 1 document was selected per category, there is no cross-payer pair within this 3-document pilot.

---

## 2. Pilot Metrics

| Metric | Result |
|---|---|
| Documents selected | 3 |
| Documents successfully downloaded | 3 (`HTTP 200 OK`, `robots.txt` allowed, 0 duplicates) |
| Documents successfully extracted | 3 (`extraction_status: "success"`, 0 empty pages, 0 OCR pages) |
| Extraction failures | 0 |
| Effective dates verified | 3 / 3 (auto-detected dates match page-1 PDF headers verbatim) |
| Evidence references generated | 0 *(Member 2 Module 1 blocked: `GROQ_API_KEY` missing)* |
| Evidence references verified against source | N/A — 0 M2 evidence items generated *(raw M1 segment traceability: **608 / 608** segment prefixes matched raw PDF page text verbatim)* |
| Structured extraction completeness | 0 / 3 *(blocked at Member 2 Module 1; no AI output fabricated)* |
| Policy comparisons generated | 0 *(1 policy per category + M2 Module 1 blocked)* |
| Findings requiring manual review | 0 *(no M2 comparison/verification run)* |
| Verified variations | 0 |
| Payment Integrity insights generated | 0 |

*(No accuracy, precision, or recall figure is claimed because no LLM extraction ran and no manually labelled 10–15 policy ground-truth set has been scored.)*

---

## 3. Member 1 Ingestion & Provenance Validation

Outputs saved under gitignored `data/raw/pilot/` and `data/processed/pilot/` (`m1_policy_bundles.json`, `documents/*.json`, `pilot_policy_inventory.xlsx`, `pilot_validation_report.json`, `pilot_ingestion.log`).

| Policy | Original Filename | Size (bytes) | SHA-256 (Verified vs Raw PDF) | Pages | Chars | Raw Tables | Segments | Segment Prefix Traceability | Publication Date |
|---|---|---:|---|---:|---:|---:|---:|---|---|
| `UHC-BARIATRIC-SURGERY` | `bariatric-surgery.pdf` | 1,031,252 | `896f8a1c14bba1f06b37673aff90a595e8de45ae75f596992c2609e231c1816e` (`Match`) | 55 | 298,446 | 38 | 293 | 293 / 293 | `None` (not detected) |
| `UHC-SLEEP-STUDIES` | `sleep-studies.pdf` | 562,064 | `d50a2414f268e4b4080cf7c37374c84f0edcd2ee0a49d2f590565588402cac3c` (`Match`) | 18 | 79,156 | 9 | 113 | 113 / 113 | `None` (not detected) |
| `UHC-GENETIC-HEREDITARY-CANCER` | `genetic-testing-hereditary-cancer.pdf` | 669,994 | `9b8657b35264bc0976cf9c416de736dd12880b8e7adf608aaf1c69c887cba780` (`Match`) | 33 | 164,987 | 23 | 202 | 202 / 202 | `None` (not detected) |

**Common provenance preserved in `m1_policy_bundles.json`:** `retrieval_date: "2026-12-24"`, `payer_name: "UnitedHealthcare"`, `product_line: "Commercial & Individual Exchange"`, `jurisdiction: "US National Commercial"`, `is_mock: false`.

**Proprietary-content flags (`info`):** All 3 PDFs triggered `proprietary_criteria_reference` (`cpt_copyright, interqual`). Downstream artifacts must reference policy logic and code identifiers only — never InterQual clinical criteria text or copyrighted CPT descriptions.

**Observed Member 1 quality findings (no silent workaround applied):**
1. **Placeholder `policy_number` in registry:** `sources.json` lists `UHC-COMM-BARIATRIC`, `UHC-COMM-SLEEP`, and `UHC-COMM-GEN-HC`, whereas page 1 of the actual PDFs states `2026T0362SS`, `2026T0334SS`, and `2026T0009VV`.
2. **Layout header boxes counted as tables:** On page 1 of all 3 PDFs, `Table 0` is a 1×3 title banner (`['', 'UnitedHealthcare® Commercial and Individual Exchange', '']`), inflating `total_tables` (`38`, `9`, `23`).
3. **Page 2 heading detection gap:** `headings` extracted on page 1 (`['Table of Contents', 'Coverage Rationale']`), whereas page 2 returned `headings: []` across all 3 PDFs.
4. **Publication date not detected:** `detected_publication_date: None` on all 3 PDFs (only `Effective MM/DD/YYYY` appears in the page header).
5. **Tesseract OCR unavailable locally:** `tesseract_available: false` (0 OCR pages needed for these digitally generated PDFs).

---

## 4. Manually Reviewable Source Facts vs System Output (5+ per Document)

Member 2 LLM extraction did not run (`GROQ_API_KEY` missing), so system AI extraction is honestly recorded as **`NOT RUN`** for clinical fields, while Member 1 ingestion metadata is compared directly against page 1–3 of each PDF.

### 4.1 `UHC-BARIATRIC-SURGERY` (`bariatric-surgery.pdf`)
| # | Page | Verifiable Source Fact (paraphrased; no proprietary text) | M1 Ingestion | M2 AI Extraction |
|---|---|---|---|---|
| 1 | P1 | Policy number is `2026T0362SS`. | **Mismatch / FN:** registry placeholder `UHC-COMM-BARIATRIC` preserved instead of extracting PDF policy number. | `NOT RUN` (`GROQ_API_KEY` missing) |
| 2 | P1 | Effective date is `December 1, 2026` (`12/01/2026`). | **Match:** `2026-12-01` auto-detected and stored in bundle. | `NOT RUN` |
| 3 | P1 | Adult BMI threshold: `≥ 40 kg/m²` (or `≥ 37.5 kg/m²` for individuals of Asian descent), or `≥ 35–39.9 kg/m²` (`≥ 32.5–37.4 kg/m²` Asian descent) with qualifying comorbidity. | Raw text preserved verbatim in page 1 segment. | `NOT RUN` |
| 4 | P2 | Adolescent age band for bariatric surgery criteria is `12 to 17 years`; OSA criterion cites `AHI` or `RDI ≥ 30` on polysomnography. | Raw text preserved verbatim in page 2 segment. | `NOT RUN` |
| 5 | P2 | Planned two-stage procedure requires initial `BMI ≥ 50 kg/m²` and second stage within `2 years` of primary procedure. | Raw text preserved verbatim in page 2 segment. | `NOT RUN` |

### 4.2 `UHC-SLEEP-STUDIES` (`sleep-studies.pdf`)
| # | Page | Verifiable Source Fact (paraphrased; no proprietary text) | M1 Ingestion | M2 AI Extraction |
|---|---|---|---|---|
| 1 | P1 | Policy number is `2026T0334SS`. | **Mismatch / FN:** registry placeholder `UHC-COMM-SLEEP`. | `NOT RUN` |
| 2 | P1 | Effective date is `July 1, 2026` (`07/01/2026`). | **Match:** `2026-07-01`. | `NOT RUN` |
| 3 | P1 | Home Sleep Apnea Testing (HSAT) using a portable monitor is stated as medically necessary for adults under policy criteria. | Raw text preserved verbatim in page 1 segment. | `NOT RUN` |
| 4 | P1 | Attended full-channel polysomnography applies to children/adolescents (`< 18 years of age`) among listed indications. | Raw text preserved verbatim in page 1 segment. | `NOT RUN` |
| 5 | P2–P3 | Listed clinical thresholds include ejection fraction `≤ 40%`, `BMI ≥ 50` (P2), and repeat-testing weight change `≥ 10%` (P3). MWT is stated as unproven for `< 18 years` (P2). | Raw text preserved verbatim in page 2–3 segments. | `NOT RUN` |

### 4.3 `UHC-GENETIC-HEREDITARY-CANCER` (`genetic-testing-hereditary-cancer.pdf`)
| # | Page | Verifiable Source Fact (paraphrased; no proprietary text) | M1 Ingestion | M2 AI Extraction |
|---|---|---|---|---|
| 1 | P1 | Policy number is `2026T0009VV`. | **Mismatch / FN:** registry placeholder `UHC-COMM-GEN-HC`. | `NOT RUN` |
| 2 | P1 | Effective date is `October 1, 2026` (`10/01/2026`). | **Match:** `2026-10-01`. | `NOT RUN` |
| 3 | P1 | Pretest genetic counseling is described as strongly recommended; single-gene and known familial mutation testing are proven and medically necessary. | Raw text preserved verbatim in page 1 segment. | `NOT RUN` |
| 4 | P1 | BRCA1/2 testing covers personal history of breast cancer diagnosed at age `65 years or younger`. | Raw text preserved verbatim in page 1 segment. | `NOT RUN` |
| 5 | P2–P3 | Risk-model score threshold is `≥ 2.5%` (Tyrer-Cuzick/BRCAPRO/CanRisk or PREMM5/MMRpro/MMRpredict) for listed personal-history pathways (P2) vs `≥ 5%` with no personal cancer history (P3); multigene panels are covered for cancer diagnosed at age `18 years or younger` (P3). | Raw text preserved verbatim in page 2–3 segments. | `NOT RUN` |

**False positives / false negatives / unsupported claims observed in M1:**
- **False positive (table count):** Header layout banner boxes counted as tables (`Table 0` on page 1 of all 3 PDFs).
- **False negative (metadata):** Actual PDF policy numbers (`2026T0362SS`, `2026T0334SS`, `2026T0009VV`) were not extracted into metadata; placeholder strings from `sources.json` remain.
- **False negative (headings):** Page-2 continuation sections return empty `headings: []`.
- **Unsupported claims:** None (0 fabricated AI claims or insights).

---

## 5. Member 2 Reasoning Pipeline Execution Diagnostics

Executed via `scratch/venv_m2_clean` using Member 2's actual `PolicyDocumentInput` and `PolicyExtractor(config=ExtractorConfig.from_env(env_file=None))`.

| Policy | `PolicyDocumentInput` Validation | Passages Available | Result | Exact Error |
|---|---|---:|---|---|
| `UHC-BARIATRIC-SURGERY` | Valid | 293 | `failed` | `PolicyConfigurationError: GROQ_API_KEY is missing or unconfigured. Set GROQ_API_KEY in your .env file or environment variables.` |
| `UHC-SLEEP-STUDIES` | Valid | 113 | `failed` | `PolicyConfigurationError: GROQ_API_KEY is missing or unconfigured. Set GROQ_API_KEY in your .env file or environment variables.` |
| `UHC-GENETIC-HEREDITARY-CANCER` | Valid | 202 | `failed` | `PolicyConfigurationError: GROQ_API_KEY is missing or unconfigured. Set GROQ_API_KEY in your .env file or environment variables.` |

Diagnostics were persisted to `data/processed/pilot/member2/pilot_processing_status.json`, alongside explicit empty output files (`extractions.json: []`, `comparisons.json: []`, `graphs.json: {}`).

---

## 6. Member 3 Backend Integration Results

Loaded into isolated `scratch/pilot_policygraph.db` (SQLite) with `MEMBER1_ADAPTER_MODE=file`, `MEMBER2_ADAPTER_MODE=file`, `AUTO_SEED_MOCK_DATA=false`, `include_placeholder_validation_metrics=False`.

- **Loader counts:** `payers=1, policies=3, variations=0, insights_generated=0, insights_skipped_unverified=0`
- **Adapter health checks:**
  - `database`: `status="ok"`, `detail="Connected (sqlite)"` *(honestly NOT PostgreSQL)*
  - `member1_ingestion`: `status="ok"`, `Loaded 3 bundle(s), 3 version(s)`
  - `member2_ai_engine`: `status="ok"`, `Loaded 0 Member 2 extraction(s) ... (NetworkX JSON pipeline).` *(see gap below — should distinguish empty `[]` as `degraded`/`unavailable`)*
  - `neo4j`: `status="unavailable"`, `Live Neo4j not connected; FileMember2Adapter translates Member 2 NetworkX SerializedPolicyGraph JSON via graph_source='networkx_adapter'.`
- **Endpoint checks:**
  - `GET /api/health` → `200` (`mock_data_active: false`)
  - `GET /api/policies` → `200` (3 real UHC policies)
  - `GET /api/policies/{code}` & `/versions` → `200` (exact effective dates, SHA-256 hashes, `uhcprovider.com` PDF URLs)
  - `GET /api/benchmark/overview` → `200` (`payer_count: 1, policy_count: 3, variation_count: 0, insight_count: 0`)
  - `GET /api/benchmark/compare` → `404` *(no comparison set exists)*
  - `GET /api/benchmark/variations` → `200` (`total: 0, mock_data_active: false`)
  - `GET /api/evidence` → `200` (`[]`)
  - `GET /api/reasoning-graph/UHC-BARIATRIC-SURGERY` → `404` *(stale wording `"No Neo4j reasoning graph found..."` noted below)*
  - `GET /api/payment-integrity/insights` → `200` (`total: 0, mock_data_active: false`)
  - `GET /api/validation/metrics` → `200` (`total: 0`, honest `evaluation_notice`)

---

## 7. Live Dashboard Verification (`http://localhost:5174` → `http://127.0.0.1:8001/api`)

Initial run failed CORS preflight because `CORS_ORIGINS` was passed as a JSON list instead of comma-separated strings (confirming all 8 routes display `Unable to load data / Failed to fetch` cleanly without crashing). After restarting with `CORS_ORIGINS=http://localhost:5174,http://127.0.0.1:5174`, all 8 routes were re-verified:

- **`/dashboard` (`200`):** KPIs `Tracked Payers: 1`, `Active Policies: 3`, `Detected Variations: 0`, `Pending Auditor Reviews: 0`; no `MOCK` badge; 0 console errors.
- **`/policies` (`200`, screenshot `final_step_47.png`):** All 3 real UHC policies rendered with correct effective dates (`2026-12-01`, `2026-10-01`, `2026-07-01`), `1 snapshot`, `0 passages`, zero mock policies (no Apex/Meridian/Pinnacle/`CMS-LCD-L9001`), `API Status: OK · DB: Connected`, 0 console errors.
- **`/versions/UHC-BARIATRIC-SURGERY` (`200`):** Version `current`, `Effective Date: 2026-12-01`, `Publication Date: —`, `Retrieval Date: 2026-12-24`, `SHA-256 Hash: 896f8a1c14bb…c1816e`, clickable `uhcprovider.com` PDF URL; 0 console errors.
- **`/compare` (`200`, API `404` expected):** Renders `Unable to load data / No matching policy comparison was found.` with `Retry`; no crash; 0 uncaught JS errors.
- **`/evidence` (`200`):** Empty state (`No matching evidence`), 0 console errors.
- **`/graph/UHC-BARIATRIC-SURGERY` (`200`, API `404` expected):** Policy selector lists all 3 UHC policies; renders `Unable to load data / No Neo4j reasoning graph found for policy 'UHC-BARIATRIC-SURGERY'.`; no crash; 0 uncaught JS errors.
- **`/payment-integrity` (`200`):** Guardrail banner + empty state (`No matching review leads`), 0 console errors.
- **`/validation` (`200`):** `Measured: 0`, `Not Yet Measured: 0`, `Mock Placeholders: 0`, honest evaluation notice, 0 console errors.

---

## 8. Remaining Blockers & Recommended Fixes

1. **Configure `GROQ_API_KEY` (Blocker for Modules 1–7 end-to-end AI run):** Supply a key via environment or `.env` (never committed), then re-run Module 1–7 on chunked sections rather than full 79k–298k-char PDFs.
2. **Add document chunking / multi-pass extraction for large payer PDFs:** Full UHC policies (`18–55` pages, `79k–298k` chars) exceed single-shot `GROQ_MAX_TOKENS=4096` budgets.
3. **Add cross-payer pair within each category:** Include a CMS NCD (e.g., `cms-ncd-100-1-v5`, `cms-ncd-240-4-1-v1`) or second commercial payer with a verified effective date so Module 4/7 comparison, contradiction detection, and `PaymentIntegrityInsightEngine` can be exercised on real documents.
4. **Extract actual `policy_number` from PDF headers:** Update Member 1 metadata extraction to populate `2026T0362SS`, `2026T0334SS`, and `2026T0009VV` rather than relying on registry placeholders.
5. **Filter PDF header banner boxes from table counts:** Exclude 1-row decorative header frames in `ingestion/extractor.py` and carry forward active section headings onto continuation pages (`P2+`).
6. **Tighten two minor M3 UX/health messages:**
   - `FileMember2Adapter.health()` reports `"ok"` when `extractions.json` is empty `[]`; consider `"degraded"` or `"empty"` so operators spot unextracted corpora immediately.
   - `ReasoningGraphService` 404 message still says `"No Neo4j reasoning graph found..."` even under `FileMember2Adapter`; update to neutral `"No reasoning graph found..."`.
7. **Live infrastructure:** PostgreSQL, Docker, Neo4j, and Tesseract OCR remain unavailable in this local environment.
8. **Optional UX polish:** `/versions/{id}` error state omits a `Retry` button; `/compare` and `/graph` display a `404` error card rather than a dedicated neutral empty-state notice when no comparisons/graphs exist yet.
