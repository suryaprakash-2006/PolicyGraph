# PolicyGraph Sentinel — Full Real-Data Integration Pilot Report (M1 → M2 → M3)

- **Date:** 2026-12-24
- **Workspace:** `d:/ACADEMICS/exl-hacl`
- **Branch:** `feature/backend-dashboard` (ahead 13 commits of `origin/feature/backend-dashboard`, nothing pushed)
- **HEAD Commit:** `92bf649539c828679dd4411e221a162793624cc0`
- **Runtime Mode:** SQLite file (`scratch/full_pilot_policygraph.db`), `MEMBER1_ADAPTER_MODE=file`, `MEMBER2_ADAPTER_MODE=file`, `AUTO_SEED_MOCK_DATA=false` (live PostgreSQL, Docker, Neo4j, and Tesseract OCR are **not** installed locally)

---

## A. Executive Summary

- **Baseline & Secret Safety (Phase 0):** Verified clean secret hygiene (`.env` ignored by `.gitignore:2:.env`, `.env.example` `GROQ_API_KEY=` blank). Prior uncommitted docs (`docs/API_CONTRACTS.md`, `docs/THREE_DOCUMENT_PILOT_REPORT.md`) were preserved untouched.
- **Document Chunking (Phase 1):** Implemented section-aware, page-aware chunking and deduplicating merge in `extraction/chunker.py` (`4/4` unit tests passing) plus optional Groq token-usage capture (`last_usage`) in `extraction/policy_extractor.py`.
- **CMS Medicare Baselines (Phase 2):** Ingested 3 official public CMS NCD baselines from `api.coverage.cms.gov` (`CMS-NCD-100.1 v5`, `CMS-NCD-240.4.1 v1`, `CMS-NCD-90.2 v2`) alongside the 3 existing UnitedHealthcare PDFs — forming **6 real public documents** across 3 service categories (1 commercial + 1 Medicare baseline per category).
- **Member 2 Live Execution Status (Module 1 Done, Modules 2–7 Paused on Quota):** `.env` was configured with a real Groq key (`.env` stays gitignored). Account default `llama-3.3-70b-versatile` returned `404 model_not_found`, so extraction used active account model `qwen/qwen3.8-27b`. Module 1 succeeded on **`6 / 6` documents** (`49,441` tokens in the final 6 cached extractions across `18` cumulative Module 1 API calls, `92 / 97` verbatim-grounded quotes, `5` unverified quotes). Module 2 (`EvidenceVerifier`, requiring `81` statement-level calls across `85` statements) paused before completing any `VerificationReport` due to Groq individual quota exhaustion (resets in ~2 hours). **`extractions.json` (`[]`), `comparisons.json` (`[]`), and `graphs.json` (`{}`) remain empty; zero Module 2–7 outputs are claimed completed or fabricated.**
- **Adapter Health & Integration Fixes (Phase 4):** Upgraded `FileMember2Adapter.health()` to distinguish missing directory, unextracted directory, empty `[]`, failed processing logs, invalid JSON, and healthy/mock states. Updated `ReasoningGraphService` 404 wording to remove stale `"Neo4j"` wording.
- **Backend, Payment Integrity & Dashboard (Phases 5–7):** Loaded all 6 real documents into SQLite (`payers=2, policies=6, variations=0, insights=0, mock_data_active=false`), confirmed `GET /api/health` honestly returns `status="degraded"`, validated all 12+ FastAPI endpoints, and verified all 9 dashboard routes in browser QA with **0 console errors**, **0 mock records**, and **0 horizontal overflow** at desktop (`1280×900`) and mobile (`390×844`).
- **Regression Suites (Phase 8):** All executed suites passed — Ruff (`0` errors), Member 3 (`34/34`), Member 1 (`11/11`), Member 2 + chunker (`149/149`), frontend `tsc --noEmit` (`0`), Vitest (`5/5`), Vite build (`0`), and `git diff --check` (`0`).

---

## B. Source Inventory (6 Real Public Documents)

| Category | Policy Code | Payer / Type | Version | Effective Date | Pub Date | Retrieval Date | SHA-256 Hash | Source URL | Applicability Note |
|---|---|---|---|---|---|---|---|---|---|
| Bariatric Surgery | `UHC-BARIATRIC-SURGERY` | UnitedHealthcare (`commercial`) | `current` (`2026T0362SS` on P1) | `2026-12-01` | `None` | `2026-12-24` | `896f8a1c14bba1f06b37673aff90a595e8de45ae75f596992c2609e231c1816e` | https://www.uhcprovider.com/content/dam/provider/docs/public/policies/comm-medical-drug/bariatric-surgery.pdf | US National Commercial; references InterQual & CPT copyright (text not reproduced). |
| Bariatric Surgery | `CMS-NCD-100.1` | CMS Medicare (`medicare`) | `v5` (`ncdid=57`) | `2013-09-24` | `None` | `2026-12-24` | `e7dcdab793a58a3d2cf51f43cc8e2339cf9c70678ef455014717e81c82fb7ffb` | https://api.coverage.cms.gov/v1/data/ncd?ncdid=57&ncdver=5 | US National Medicare FFS baseline; **reference-only, non-binding** for commercial payers. |
| Sleep Studies | `UHC-SLEEP-STUDIES` | UnitedHealthcare (`commercial`) | `current` (`2026T0334SS` on P1) | `2026-07-01` | `None` | `2026-12-24` | `d50a2414f268e4b4080cf7c37374c84f0edcd2ee0a49d2f590565588402cac3c` | https://www.uhcprovider.com/content/dam/provider/docs/public/policies/comm-medical-drug/sleep-studies.pdf | US National Commercial; references InterQual & CPT copyright (text not reproduced). |
| Sleep Studies | `CMS-NCD-240.4.1` | CMS Medicare (`medicare`) | `v1` (`ncdid=330`) | `2009-03-03` | `None` | `2026-12-24` | `df39624981a9fd7b88378cde107d72c103f64b2690a9d055e85f080521aa0ee1` | https://api.coverage.cms.gov/v1/data/ncd?ncdid=330&ncdver=1 | US National Medicare FFS baseline (Type I–IV OSA sleep testing); non-binding on commercial plans. |
| Genetic Testing | `UHC-GENETIC-HEREDITARY-CANCER` | UnitedHealthcare (`commercial`) | `current` (`2026T0009VV` on P1) | `2026-10-01` | `None` | `2026-12-24` | `9b8657b35264bc0976cf9c416de736dd12880b8e7adf608aaf1c69c887cba780` | https://www.uhcprovider.com/content/dam/provider/docs/public/policies/comm-medical-drug/genetic-testing-hereditary-cancer.pdf | US National Commercial; references InterQual & CPT copyright (text not reproduced). |
| Genetic Testing | `CMS-NCD-90.2` | CMS Medicare (`medicare`) | `v2` (`ncdid=372`) | `2020-01-27` | `None` | `2026-12-24` | `1bb6d3b265c44c6db3f529c13626e84f2d010ce26f17f9c4dccaaac33a40e423` | https://api.coverage.cms.gov/v1/data/ncd?ncdid=372&ncdver=2 | **Partially aligned baseline:** covers NGS somatic advanced cancer and germline breast/ovarian cancer only; broader hereditary cancer panels fall to local MACs. |

*(Notes: `api.coverage.cms.gov/robots.txt` returned HTTP `403`, while the public unauthenticated JSON NCD endpoints returned HTTP `200 OK`. CMS LCD and Billing Article API endpoints remain excluded because they require AMA/CPT license-agreement auth tokens (`HTTP 401`).)*

---

## C. Ingestion & Chunking Results

Existing UHC raw PDFs (`data/raw/pilot/`) were reused without re-downloading. New CMS NCD snapshots were written to `data/raw/pilot_cms/` and `data/processed/pilot_cms/`, then merged into `data/processed/pilot/combined_m1_policy_bundles.json`.

- **Downloaded / Extracted / Failed:** `6` downloaded (`HTTP 200 OK`, `0` duplicates), `6` extracted (`extraction_status: "success"`), `0` failed, `0` OCR pages (`tesseract_available: false`).
- **Chunking Config (`extraction/chunker.py`):** `max_chars=12000`, `overlap_chars=300`, `include_relevant_only=True`, `max_substantive_chunks=1` (keeps full `Coverage Rationale` + `Definitions` on UHC PDFs without pulling `Applicable Codes` CPT description tables, and full `Item/Service Description` + `Indications and Limitations of Coverage` on all 3 CMS NCDs).

| Policy Code | Input Chars | Included Chunks | Included Chars (~est. tokens) | Pages / Headings Covered | Skipped Segments / Chunks (Recorded Reasons) |
|---|---:|---:|---:|---|---|
| `UHC-BARIATRIC-SURGERY` | 294,140 | 1 | 11,613 (~2,904) | P1–4 (`Coverage Rationale`, `Definitions`) | 184 (`clinical_evidence_literature_review`: 159, `reference_bibliography`: 13, `pilot_chunk_cap:1`: 6, `copyright_instructions_boilerplate`: 3, `table_of_contents_only`: 2, `below_min_chunk_chars`: 1) |
| `UHC-SLEEP-STUDIES` | 77,539 | 1 | 11,955 (~2,989) | P1–4 (`Coverage Rationale`, `Definitions`) | 58 (`clinical_evidence_literature_review`: 44, `reference_bibliography`: 4, `copyright_instructions_boilerplate`: 4, `pilot_chunk_cap:1`: 2, `below_min_chunk_chars`: 2, `table_of_contents_only`: 2) |
| `UHC-GENETIC-HEREDITARY-CANCER` | 161,193 | 1 | 11,924 (~2,981) | P1–4 (`Coverage Rationale`, `Definitions`) | 34 (`pilot_chunk_cap:1`: 12, `below_min_chunk_chars`: 11, `reference_bibliography`: 6, `copyright_instructions_boilerplate`: 3, `table_of_contents_only`: 2) |
| `CMS-NCD-100.1` | 14,659 | 1 | 8,388 (~2,097) | P1 (`Benefit Category`, `Item/Service Description`, `Indications and Limitations of Coverage`) | 1 (`revision_history_boilerplate`: 1) |
| `CMS-NCD-240.4.1` | 4,691 | 1 | 3,879 (~970) | P1 (`Item/Service Description`, `Indications and Limitations of Coverage`) | 2 (`below_min_chunk_chars`: 1, `revision_history_boilerplate`: 1) |
| `CMS-NCD-90.2` | 16,894 | 1 | 4,666 (~1,167) | P1 (`Benefit Category`, `Item/Service Description`, `Indications and Limitations of Coverage`) | 1 (`revision_history_boilerplate`: 1) |

*(Chunk audit saved to `data/processed/pilot/member2/chunk_audit.json`.)*

---

## D. AI Extraction Results (Module 1 Completed `6/6`; Modules 2–7 Paused on Groq Quota)

| Metric | Result |
|---|---|
| Default model check (`llama-3.3-70b-versatile`) | `HTTP 404 model_not_found` on current Groq org |
| Active model used (`qwen/qwen3.8-27b`) | Available (`temperature=0.0`, `json_object`) |
| Run 1 (`12k`-char chunks, `live_m1_summary.json`) | `10` API calls: `CMS-NCD-100.1` **OK** (`9,141` tok), 3 UHC `HTTP 413` (`ITPM > 7000`), `CMS-NCD-240.4.1` `HTTP 429` (`OTPM > 1000`), `CMS-NCD-90.2` `HTTP 429` (`TPM > 8000`) |
| Run 2 (`~5k`-char chunks + cooldowns, `live_m1_run2_summary.json`) | `8` new API calls (+ `1` cached `CMS-NCD-100.1`): **`6 / 6` Module 1 caches valid** (`49,441` cached tokens across the 6 docs; `18` cumulative M1 calls) |
| Source quote grounding in M1 (`live_m1_*.json`) | **`92 / 97`** quotes matched in source chunks (`73` exact + `19` normalized whitespace); **`5`** unverified |
| Module 2 (`EvidenceVerifier`) / Modules 3–7 | **Paused / Not completed (`0 / 6`)** — requires `81` statement calls (`85` statements); Groq individual quota exhausted (resets ~2h). `extractions.json: []`, `comparisons.json: []`, `graphs.json: {}`. |

Valid Module 1 Pydantic-validated caches live in gitignored `data/processed/pilot/member2/cache/live_m1_*.json` alongside `doc_in_*.json` and summaries `live_m1_summary.json` / `live_m1_run2_summary.json`. *(Note: legacy `pilot_processing_status.json` predates `.env` configuration.)*

---

## E. Cross-Payer Benchmarking & Manual Source Fact Audit

**Automated cross-payer comparisons executed:** `0` (blocked at Module 1; no fabricated comparisons generated).

Three candidate commercial ↔ Medicare reference pairs are now ingested and ready for execution once a valid `GROQ_API_KEY` is supplied:
1. `UHC-BARIATRIC-SURGERY` ↔ `CMS-NCD-100.1 v5` (aligned category; Medicare non-binding baseline)
2. `UHC-SLEEP-STUDIES` ↔ `CMS-NCD-240.4.1 v1` (aligned category; Medicare non-binding baseline)
3. `UHC-GENETIC-HEREDITARY-CANCER` ↔ `CMS-NCD-90.2 v2` (**partially aligned**: NGS breast/ovarian germline + advanced somatic only)

### Manual Source Fact Audit (CMS Baselines — 5 Verifiable Facts per Document)
*(UHC 5-fact source audit is documented in `docs/THREE_DOCUMENT_PILOT_REPORT.md` §4.)*
- **`CMS-NCD-100.1 v5` (Indications & Limitations, P1):**
  1. Effective `2006-02-21`: open/laparoscopic RYGBP, BPD/DS (or BPD/GRDS), and LAGB covered for BMI `≥ 35` with at least one obesity-related comorbidity and unsuccessful prior medical treatment.
  2. Effective `2013-09-24`: facility certification requirement removed (`facilities are no longer required to be certified`).
  3. Treatments for obesity alone and supplemented fasting as general obesity treatment are nationally non-covered.
  4. Open adjustable gastric banding, open sleeve gastrectomy, and laparoscopic sleeve gastrectomy prior to `2012-06-27` are non-covered nationally.
  5. Effective `2012-06-27`: local MACs determine coverage for stand-alone laparoscopic sleeve gastrectomy for eligible BMI `≥ 35` beneficiaries.
- **`CMS-NCD-240.4.1 v1` (Indications & Limitations, P1):**
  1. Effective `2009-03-03` under Social Security Act §1862(a)(1)(A).
  2. Type I attended facility-based PSG is covered to aid OSA diagnosis with clinical signs/symptoms.
  3. Type II or Type III devices are covered unattended in or out of a sleep lab facility for OSA signs/symptoms.
  4. Type IV devices measuring `≥ 3` channels (one being airflow) are covered unattended.
  5. Devices with `≥ 3` channels including actigraphy, oximetry, and peripheral arterial tone are covered; other diagnostic sleep tests for prescribing CPAP are non-covered.
- **`CMS-NCD-90.2 v2` (Indications & Limitations, P1):**
  1. Somatic (acquired) cancer NGS effective `2018-03-16`: requires CLIA-certified lab, treating physician order, recurrent/relapsed/refractory/metastatic/advanced stage III–IV cancer, and no prior same-content NGS test.
  2. Germline (inherited) cancer NGS effective `2020-01-27`: covered nationally for eligible patients with breast or ovarian cancer meeting hereditary testing criteria.
  3. Somatic NGS is non-covered if the cancer patient does not meet listed criteria.
  4. For somatic cancer outside national criteria, local MACs may determine coverage within their jurisdictions.
  5. For germline cancer outside breast/ovarian national criteria, local MACs may determine coverage within their jurisdictions.

---

## F. Knowledge Graph

- **Nodes / Relationships translated:** `0 / 0` (`graphs.json: {}` — Member 2 Module 5 not executed because Module 1 was blocked).
- **Adapter configured:** `FileMember2Adapter` (`graph_source="networkx_adapter"`, live Neo4j **not** connected).
- **404 wording verified:** `GET /api/reasoning-graph/UHC-BARIATRIC-SURGERY` returned `"No reasoning graph found for policy 'UHC-BARIATRIC-SURGERY'."` (no misleading `"Neo4j"` reference).

---

## G. Payment Integrity

- **Eligible verified variations:** `0`
- **Generated leads:** `0`
- **Skipped unverified/manual-review findings:** `0`
- **Reason:** No verified cross-payer variations exist until Member 2 Modules 1–7 run with a valid `GROQ_API_KEY`. Zero artificial insights were generated, and guardrail wording (`not fraud, confirmed overpayment, improper payment, or financial loss`) remains visible on `/payment-integrity`.

---

## H. API Validation (6-Doc Real SQLite Backend)

| Endpoint | HTTP | Key Verified Output |
|---|---|---|
| `GET /api/health` | `200` | `status: "degraded"`, `database: Connected (sqlite)`, `member1_ingestion: ok (6 bundles, 6 versions)`, `member2_ai_engine: degraded (0 extractions, 6 failed)`, `neo4j_graph_store: unavailable`, `mock_data_active: false` |
| `GET /api/policies` | `200` | `total: 6` (3 UHC commercial + 3 CMS Medicare) |
| `GET /api/policies/UHC-BARIATRIC-SURGERY` | `200` | Real UHC commercial metadata & `2026-12-01` |
| `GET /api/policies/CMS-NCD-100.1` | `200` | Real CMS Medicare metadata & `2013-09-24` |
| `GET /api/policies/CMS-NCD-100.1/versions` | `200` | `v5`, `effective_date: 2013-09-24`, `sha256: e7dcdab7…` |
| `GET /api/policies/CMS-NCD-240.4.1/versions` | `200` | `v1`, `effective_date: 2009-03-03`, `sha256: df396249…` |
| `GET /api/policies/CMS-NCD-90.2/versions` | `200` | `v2`, `effective_date: 2020-01-27`, `sha256: 1bb6d3b2…` |
| `GET /api/benchmark/overview` | `200` | `payer_count: 2` (`1` commercial, `1` Medicare baseline), `policy_count: 6`, `variation_count: 0`, `insight_count: 0` |
| `GET /api/benchmark/compare` | `404` | Honest `"No matching policy comparison was found."` |
| `GET /api/benchmark/variations` | `200` | `total: 0`, `mock_data_active: false` |
| `GET /api/evidence` | `200` | `[]` |
| `GET /api/evidence/ev-nonexistent` | `404` | Honest `"Evidence reference 'ev-nonexistent' was not found."` |
| `GET /api/reasoning-graph/UHC-BARIATRIC-SURGERY` | `404` | Honest `"No reasoning graph found for policy 'UHC-BARIATRIC-SURGERY'."` |
| `GET /api/payment-integrity/insights` | `200` | `total: 0`, `mock_data_active: false` |
| `GET /api/validation/metrics` | `200` | `total: 0`, honest `evaluation_notice` |

---

## I. Dashboard Validation (`http://localhost:5174` → `http://127.0.0.1:8001/api`)

Tested all 9 routes at `1280×900` plus mobile overflow at `390×844` on `/` and `/policies`:
- **Screenshot:** `browser_evidence/4d26e62a-c8c8-4bc4-9247-3bf61ce80285/final_step_21.png` (on `/policies`).
- **Console errors:** `0` across all 9 routes.
- **Mock contamination:** `0` (`MOCK` badge absent; no Apex/Meridian/Pinnacle/`CMS-LCD-L9001`).
- **Live data verified:**
  - `/` (`200`): Live preview shows `Available Policies · 6`, `Payers Represented · 2`, `Verified Variations · 0`, `Evidence References · 0`, `Review Insights · 0`; desktop & mobile `horizontalScrollPx = 0`.
  - `/dashboard` (`200`): `Tracked Payers: 2`, `Active Policies: 6`, `0` variations, `0` reviews; sidebar shows `API Status: DEGRADED`, `DB: Connected`.
  - `/policies` (`200`): All 6 real policies (3 UHC Commercial + 3 CMS Medicare Ref) with exact dates; desktop & mobile page-level `horizontalScrollPx = 0` (`table` scrolls inside `overflow-x-auto`).
  - `/versions/CMS-NCD-100.1` (`200`): `v5`, `2013-09-24`, `e7dcdab793a5…fb7ffb`, clickable `api.coverage.cms.gov` URL.
  - `/compare`, `/evidence`, `/graph/UHC-BARIATRIC-SURGERY`, `/payment-integrity`, `/validation`: clean empty/404 states, guardrail & honest evaluation notices visible, neutral non-Neo4j 404 wording confirmed.

---

## J. Test & Quality Results

| Suite | Status | Exact Result |
|---|---|---|
| Ruff (`backend/.venv` — `app tests scripts alembic`) | **Passed** | `All checks passed!` (`RUFF_EXIT=0`) |
| Member 3 backend pytest (`backend/.venv`) | **Passed** | `34 passed, 1 warning in 10.87s` (includes 3 new `FileMember2Adapter.health()` assertions; pre-existing Starlette `httpx`/`httpx2` warning) |
| Member 1 ingestion pytest (`scratch/venv_m1`) | **Passed** | `12 passed` (`tests/ingestion/`, including new `detect_policy_number` & banner filter tests) |
| Member 2 + Chunker pytest (`scratch/venv_m2_clean`, `--ignore=tests/ingestion`) | **Passed** | `149 passed` (`145` existing + `4` new chunker tests) |
| Frontend `npm run typecheck` | **Passed** | `TSC_EXIT=0` |
| Frontend `npm run test` (Vitest) | **Passed** | `5 passed (2 files)` |
| Frontend `npm run build` (`tsc -b && vite build`) | **Passed** | `BUILD_EXIT=0` |
| `git diff --check` | **Passed** | `DIFF_CHECK_EXIT=0` (LF→CRLF warnings only) |
| Live Module 1 Groq extraction | **Completed (`6/6`)** | `6/6` cached `ExtractedPolicy` JSONs (`qwen/qwen3.8-27b`, `49,441` cached tokens) |
| Live Module 2–7 (Verification → Contradictions) | **Paused (Quota)** | Interrupted during Module 2 (`0` `VerificationReport` files written); Groq quota resets in ~2h |
| PostgreSQL / Docker / Neo4j / Tesseract OCR tests | **Not run** | Unavailable in local environment |

---

## K. Limitations & Material Code Changes

**Code changes made during this pilot (uncommitted):**
- `extraction/chunker.py` *(new)* — section/page-aware chunker preserving provenance, continuation headings, table rows, explicit `skipped_chunks` reasons, and deduplicating `merge_extracted_policies`.
- `extraction/policy_extractor.py` — added optional `self.last_usage` capturing Groq token counts without changing return types.
- `tests/test_chunker.py` *(new)* — 4 unit tests covering empty input, continuation pages, table-row boundaries/overlap, and merge dedup/conflict flagging.
- `backend/app/integrations/member2_ai_engine.py` — upgraded `FileMember2Adapter.health()` to report `degraded`/`unavailable` honestly on unextracted, empty, or failed processing logs.
- `backend/app/services/reasoning_graph_service.py` — changed 404 wording from `"No Neo4j reasoning graph found..."` to `"No reasoning graph found..."`.
- `backend/tests/test_member2_translator.py` — added assertions for unextracted, empty, and failed `FileMember2Adapter.health()` states.
- `docs/API_CONTRACTS.md` & `docs/THREE_DOCUMENT_PILOT_REPORT.md` — preserved from prior step.

**Open limitations:**
1. Valid `GROQ_API_KEY` (`gsk_...`) must be placed locally in `.env` before live Modules 1–7 can execute.
2. CMS NCD effective dates (`2013-09-24`, `2009-03-03`, `2020-01-27`) differ from `last_updated` dates (`04/09/2025`, `11/17/2023`, `11/05/2026`); `publication_date` remains `None` where not distinctly provided.
3. No manually labelled 10–15 policy ground-truth set has been scored yet, so accuracy/precision/recall remain unmeasured.
4. Member 1 still carries registry placeholder `policy_number` strings for UHC PDFs and counts 1-row page-1 title banners as tables.
5. Note on `CMS-NCD-100.1` version badge: `/versions/CMS-NCD-100.1` displayed `Mixed (Wording + Rules)` because `sources.json` set `"change_type": "mixed"` on `cms-ncd-100-1-v5` (actually its only ingested version in this pilot — consider setting `initial` or ingesting `v4` alongside `v5` for version diffs).
6. Local PostgreSQL, Docker, Neo4j, and Tesseract OCR remain unavailable.
7. Policy Explorer UI wraps `EFFECTIVE DATE` (`2026-12-` / `01`) at 1280px and subtitle reads `"illustrative CMS Medicare baselines"` even in real-data mode.

---

## L. Next Actions (Prioritized)

1. **Wait for Groq quota reset (~2h) or swap in an authorized Dev/team key / OpenAI-compatible client**, then resume **from Module 2 (`EvidenceVerifier`)** using the 6 cached `data/processed/pilot/member2/cache/live_m1_*.json` + `doc_in_*.json` files (`81` statement calls needed across `85` statements; or run 1 category pair first such as Sleep Studies = `24` calls).
2. **Run Modules 2–7 and rebuild `extractions.json`, `comparisons.json`, `graphs.json`** under `data/processed/pilot/member2/`, keeping strict `verification_status="verified"` promotion guards and verifying `UHC-GENETIC-HEREDITARY-CANCER` vs `CMS-NCD-90.2` stays marked partially aligned.
3. **Add `cms-ncd-100-1-v4`** (already in `sources.json`) to test real Medicare version-diff tracking (`v4` → `v5`).
4. **Fix Member 1 UHC PDF `policy_number` extraction** (`2026T0362SS`, `2026T0334SS`, `2026T0009VV`) and filter decorative page-1 header frames from `total_tables`.
5. **Provision PostgreSQL + Neo4j** (via Docker Compose on a machine with Docker) and re-run Alembic migrations + live graph checks prior to final submission.
6. **Commit the reviewed pilot changes** on `feature/backend-dashboard` only after inspecting diffs and confirming with the team.

### Key Generated Paths (gitignored) & Reproducible Commands
- Combined 6-doc M1 bundles: `data/processed/pilot/combined_m1_policy_bundles.json`
- CMS raw/processed baselines: `data/raw/pilot_cms/`, `data/processed/pilot_cms/`
- Chunk audit & status log: `data/processed/pilot/member2/chunk_audit.json`, `data/processed/pilot/member2/pilot_processing_status.json`
- Empty honest M2 outputs: `data/processed/pilot/member2/{extractions,comparisons,graphs}.json`
- Tests: `backend/.venv/Scripts/ruff.exe check app tests scripts alembic`, `backend/.venv/Scripts/pytest.exe -q tests`, `scratch/venv_m1/Scripts/python.exe -m pytest -q tests/ingestion`, `scratch/venv_m2_clean/Scripts/python.exe -m pytest -q tests --ignore=tests/ingestion`, `npm run typecheck`, `npm run test`, `npm run build`.
