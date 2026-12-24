# PolicyGraph Sentinel — Technical Validation Report

> **No fabricated accuracy claims:** Extraction precision, recall, and F1 are **not yet measured**. Live Module 1 extraction succeeded (`6/6` public documents via `qwen/qwen3.8-27b`, `92/97` verbatim quotes grounded in source text), while Module 2 `EvidenceVerifier` and Modules 3–7 paused cleanly due to Groq individual quota limits before any `VerificationReport` was written, and no manually labelled 10–15 policy reference set has been scored.

---

## 1. Source Inventory & Real-Data Traceability

Six real public healthcare policy documents have been ingested (3 UnitedHealthcare commercial PDFs + 3 official CMS Medicare NCD JSON snapshots):

| Policy Code | Payer | Extracted Policy ID / Ver | Effective Date | Pub Date | SHA-256 Prefix | Ingestion Status |
|---|---|---|---|---|---|---|
| `UHC-BARIATRIC-SURGERY` | UnitedHealthcare | `2026T0362SS` (`current`) | `2026-12-01` | `None` | `896f8a1c14bb…` | `success` (55p, 293 segs) |
| `UHC-SLEEP-STUDIES` | UnitedHealthcare | `2026T0334SS` (`current`) | `2026-07-01` | `None` | `d50a2414f268…` | `success` (18p, 113 segs) |
| `UHC-GENETIC-HEREDITARY-CANCER` | UnitedHealthcare | `2026T0009VV` (`current`) | `2026-10-01` | `None` | `9b8657b35264…` | `success` (33p, 202 segs) |
| `CMS-NCD-100.1` | CMS Medicare | `NCD-100.1` (`v5`) | `2013-09-24` | `None` | `e7dcdab793a5…` | `success` (1p, 4 segs) |
| `CMS-NCD-240.4.1` | CMS Medicare | `NCD-240.4.1` (`v1`) | `2009-03-03` | `None` | `df39624981a9…` | `success` (1p, 4 segs) |
| `CMS-NCD-90.2` | CMS Medicare | `NCD-90.2` (`v2`) | `2020-01-27` | `None` | `1bb6d3b265c4…` | `success` (1p, 4 segs) |

- **Raw PDF ↔ Extracted Segment Check (UHC):** `608 / 608` extracted segment prefixes matched raw PyMuPDF text on their recorded page numbers (`293/293`, `113/113`, `202/202`).
- **SHA-256 Integrity Check:** `6 / 6` hashes matched raw downloaded files verbatim.
- **Effective Date Check:** `6 / 6` extracted ISO effective dates matched original source headers (`Effective MM/DD/YYYY` on UHC PDFs; `effective_date` in CMS NCD API).
- **Proprietary Content Check:** All 3 UHC PDFs carry `proprietary_criteria_reference` flags (`cpt_copyright, interqual`); no InterQual clinical criteria text or copyrighted CPT descriptions are reproduced.

---

## 2. Extraction Bug Fixes Verified in This Execution

Two real-data Member 1 quality defects surfaced by the pilot were fixed in `ingestion/extractor.py` (with regression tests added in `tests/ingestion/test_extractor.py`):
1. **PDF Policy Number Extraction:** Added `detect_policy_number()` so UHC headers populate real policy numbers (`2026T0362SS`, `2026T0334SS`, `2026T0009VV`) rather than leaving registry placeholders (`UHC-COMM-*`).
2. **Decorative Header-Banner Table Filter:** Skips 1-row single-cell/banner layout frames (e.g., `['', 'UnitedHealthcare® Commercial and Individual Exchange', '']`) so decorative page titles no longer inflate `total_tables`.

---

## 3. Automated Evaluation Methodology (Planned for Ground-Truth Run)

Once a valid `GROQ_API_KEY` runs Modules 1–7 and human reviewers annotate 10–15 policies:

| Evaluation Area | Metric | Status |
|---|---|---|
| Coverage / Prior Authorization | Exact match, precision, recall, F1 | `not_yet_measured` |
| Codes, Dates, Numeric Thresholds | Normalized field comparison (`>=` vs `>`, units, duration) | `not_yet_measured` |
| Clinical Criteria | Human semantic-support review (separate from quote existence) | `not_yet_measured` |
| Evidence Traceability | Citation validity & source-page accuracy | Raw M1 segments verified (`608/608`); M2 LLM citations `not_yet_measured` |
| Rule Engine & Translator | Deterministic unit + synthetic E2E integration tests | **Tested & passing** (`149` M2/chunker + `34` M3 tests) |
| Insight Quality | Human review for relevance, non-accusatory phrasing, unsupported claims | Guardrails unit-tested; real-data leads `not_yet_measured` |

---

## 4. Known Evidence & Comparison Quality Limitations

- **M1 LLM extraction (`6/6` cached, Pydantic-validated):** `92 / 97` extracted evidence quotes (`73` exact + `19` normalized whitespace) matched directly inside source chunks; `5` unverified quotes (`1` UHC Bariatric, `1` UHC Sleep, `3` CMS-NCD-90.2`) remain flagged rather than promoted.
- **M2 semantic verification & M3–M7:** Paused cleanly (`0/6` `VerificationReport` outputs written) due to Groq individual quota exhaustion (`81` statement-level LLM calls required across `85` extracted statements). Artifacts `extractions.json` (`[]`), `comparisons.json` (`[]`), and `graphs.json` (`{}`) remain empty — zero M2–M7 results claimed completed.
- **Cross-payer comparisons:** `0` automated comparisons executed; 3 real UHC ↔ CMS candidate pairs are staged (with `CMS-NCD-90.2` explicitly flagged partially aligned for genetic testing).
- **Publication dates:** `None` on all 6 pilot records (CMS API exposes `implementation_date`, which is deliberately not conflated with `publication_date`).
- **Tesseract OCR:** Not installed locally (`0` OCR pages needed on these digital documents).
- **Confidence calibration:** Always `confidence_is_calibrated = false` until empirically calibrated.

---

## 5. Reproducibility

```powershell
# Member 1 ingestion (uses isolated venv_m1)
python -m pytest -q tests/ingestion

# Member 2 + Chunker (uses clean venv from root requirements.txt)
python -m pytest -q tests --ignore=tests/ingestion

# Member 3 backend + Ruff (uses backend/.venv)
Set-Location backend
.\.venv\Scripts\ruff.exe check app tests scripts alembic
.\.venv\Scripts\pytest.exe -q tests

# Frontend checks
Set-Location ..\frontend
npm run typecheck; npm run test; npm run build
```

Exact final execution pass/fail counts are recorded in [`submission/FINAL_EXECUTION_REPORT.md`](FINAL_EXECUTION_REPORT.md).
