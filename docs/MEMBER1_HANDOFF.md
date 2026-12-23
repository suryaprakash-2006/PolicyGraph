# Member 1 → Member 2 Handoff Guide

> **Author:** Member 1 — Data Collection & Policy Intelligence (`feature/data-ingestion`)
> **Audience:** Member 2 — AI & Policy Reasoning (`feature/ai-policy-reasoning`) (and Member 3 for integration context)
> **Status:** Complete baseline pipeline committed at `cbf1903` on `feature/data-ingestion` (`19/19` sources ingested and extracted, `0` errors, `11/11` unit tests passing).

---

## 1. What Was Built

All Member 1 code lives under `ingestion/`, tests under `tests/ingestion/`, and curated registry + validation outputs under `data/`:

| File | Purpose |
|---|---|
| `data/source-registry/sources.json` | Curated registry of **19 verified public US payer & CMS Medicare policy sources** with URLs, codes, applicability metadata, and historical version links. |
| `ingestion/config.py` | Paths, rate limits, OCR thresholds, and the 14 canonical inventory column names. |
| `ingestion/schemas.py` | Pydantic models for registry entries, ingestion records, extracted pages/tables/segments, validation reports, and **Member 3's exact `M1PolicyDocumentBundle` contract**. |
| `ingestion/downloader.py` | Polite HTTP downloader checking `robots.txt`, enforcing per-host rate limiting, retries, original filename preservation, SHA-256 hashing, and duplicate detection. |
| `ingestion/extractor.py` | Multi-format extractor: **PyMuPDF** page-by-page text, **pdfplumber** structured tables, **BeautifulSoup** HTML section/table parsing, **CMS NCD API JSON** parsing, section heading detection, date extraction, proprietary marker detection (`InterQual`/`MCG`/`CPT©`), and **Tesseract OCR** fallback. |
| `ingestion/metadata.py` | Generates 4-tab `data/metadata/policy_inventory.xlsx` and exports `data/processed/m1_policy_bundles.json` (`is_mock: false`). |
| `ingestion/validator.py` | Data quality checks: missing metadata, invalid URLs/dates, date ordering, duplicates, corrupted/empty docs, missing page references, and proprietary-criteria flags. |
| `ingestion/pipeline.py` | End-to-end CLI orchestrator (`--registry`, `--skip-download`, `--log-file`). |
| `data/metadata/validation_report.json` | Latest automated quality report (`0` errors, `8` warnings, `6` info flags) and documented limitations. |
| `ingestion/README.md` | Setup, CLI usage, and module overview. |
| `tests/ingestion/` | 11 passing Pytest unit tests covering downloader, extractor (PDF/table/HTML/CMS JSON/corruption), Excel & `M1` contract export, and validator. |

---

## 2. How to Reproduce the Local Data Files

Raw downloads and processed JSON/Excel files are **gitignored** (`.gitignore` matches Member 3's `feature/backend-dashboard` rules to prevent merge conflicts and keep the repo lightweight). Run these commands locally after pulling `feature/data-ingestion`:

```powershell
# 1. Install Member 1 dependencies
python -m pip install -r ingestion/requirements-dev.txt

# 2. Download, extract, validate, and build all outputs (~8.98 MB raw, ~5-9 min due to pdfplumber table extraction)
python -m ingestion.pipeline --registry data/source-registry/sources.json

# 3. Re-run offline without re-downloading
python -m ingestion.pipeline --registry data/source-registry/sources.json --skip-download

# 4. Run Member 1 unit tests (11/11 passing)
python -m pytest tests/ingestion -v
```

Generated local outputs:
- `data/raw/<payer>/<policy_code>/` — 19 original downloaded files (`8.98 MB` total).
- `data/processed/documents/<policy_id>.json` — **Primary input for Member 2** (full page-by-page text, tables, headings, provenance-tagged segments, and quality warnings).
- `data/processed/m1_policy_bundles.json` — Strict **Member 3 `M1PolicyDocumentBundle`** JSON (`9` bundles covering `11` document versions, `is_mock: false`).
- `data/metadata/policy_inventory.xlsx` — 4-tab workbook (`Policy_Inventory` with the 14 required columns, `Provenance_And_Technical`, `Validation_Issues`, `Summary_And_Limitations`).
- `data/metadata/ingestion.log` — Full run log.

---

## 3. Collected Policy Catalog (19 Real Public Documents)

Totals: **271 pages**, **156 extracted tables**, **1,546 provenance-tagged segments**, **2,959,095 characters**, **0 duplicates**, **0 errors**.

| `policy_id` | Payer | Category | Type | `policy_number` | Version | Effective Date | Format | Pages | Tables | Segments | In `m1_policy_bundles.json`? |
|---|---|---|---|---|---|---|---|---:|---:|---:|---|
| `uhc-bariatric-surgery-current` | UnitedHealthcare | Bariatric Surgery | `medical_coverage_policy` | `UHC-COMM-BARIATRIC` | `current` | `2026-12-01` | pdf | 55 | 38 | 293 | Yes |
| `uhc-sleep-studies-current` | UnitedHealthcare | Sleep Studies | `medical_coverage_policy` | `UHC-COMM-SLEEP` | `current` | `2026-07-01` | pdf | 18 | 9 | 113 | Yes |
| `uhc-genetic-hereditary-cancer-current` | UnitedHealthcare | Genetic Testing | `medical_coverage_policy` | `UHC-COMM-GEN-HC` | `current` | `2026-10-01` | pdf | 33 | 23 | 202 | Yes |
| `uhc-proc-to-modifier-current` | UnitedHealthcare | Modifier 25 | `reimbursement_policy` | `2026R0119A` | `current` | `unknown` | pdf | 3 | 8 | 12 | No (no effective_date) |
| `uhc-modifier-reference-current` | UnitedHealthcare | Modifier 25 | `reimbursement_policy` | `2026R0111B` | `current` | `unknown` | pdf | 10 | 16 | 44 | No (no effective_date) |
| `aetna-cpb-0157-obesity-surgery` | Aetna | Bariatric Surgery | `medical_coverage_policy` | `CPB-0157` | `current` | `unknown` | html | 1 | 3 | 80 | No (no effective_date) |
| `aetna-cpb-0004-osa-adults` | Aetna | Sleep Studies | `medical_coverage_policy` | `CPB-0004` | `current` | `unknown` | html | 1 | 5 | 84 | No (no effective_date) |
| `aetna-cpb-0227-brca` | Aetna | Genetic Testing | `medical_coverage_policy` | `CPB-0227` | `current` | `unknown` | html | 1 | 2 | 47 | No (no effective_date) |
| `aetna-cpb-0236-spine-mri` | Aetna | Spinal Procedures | `medical_coverage_policy` | `CPB-0236` | `current` | `unknown` | html | 1 | 1 | 26 | No (no effective_date) |
| `aetna-cpb-0743-spine-fusion` | Aetna | Spinal Procedures | `medical_coverage_policy` | `CPB-0743` | `current` | `unknown` | html | 1 | 4 | 63 | No (no effective_date) |
| `cigna-mm-0051-bariatric` | Cigna Healthcare | Bariatric Surgery | `medical_coverage_policy` | `0051` | `current` | `2026-07-15` | pdf | 111 | 41 | 517 | Yes |
| `cms-ncd-100-1-v4` | CMS Medicare | Bariatric Surgery | `cms_ncd` | `NCD-100.1` | `v4` | `2012-06-27` | json | 1 | 0 | 4 | Yes |
| `cms-ncd-100-1-v5` | CMS Medicare | Bariatric Surgery | `cms_ncd` | `NCD-100.1` | `v5` | `2013-09-24` | json | 1 | 0 | 4 | Yes |
| `cms-ncd-240-4-1-v1` | CMS Medicare | Sleep Studies | `cms_ncd` | `NCD-240.4.1` | `v1` | `2009-03-03` | json | 1 | 0 | 4 | Yes |
| `cms-ncd-240-4-v3` | CMS Medicare | Sleep Studies | `cms_ncd` | `NCD-240.4` | `v3` | `2008-03-13` | json | 1 | 0 | 5 | Yes |
| `cms-ncd-150-13-v1` | CMS Medicare | Spinal Procedures | `cms_ncd` | `NCD-150.13` | `v1` | `2014-01-09` | json | 1 | 0 | 4 | Yes |
| `cms-ncd-150-13-v2` | CMS Medicare | Spinal Procedures | `cms_ncd` | `NCD-150.13` | `v2` | `2016-12-07` | json | 1 | 0 | 5 | Yes |
| `cms-ncd-150-10-v2` | CMS Medicare | Spinal Procedures | `cms_ncd` | `NCD-150.10` | `v2` | `2007-08-14` | json | 1 | 0 | 4 | Yes |
| `cms-mln-006764-em` | CMS Medicare | Modifier 25 | `reimbursement_policy` | `MLN006764` | `current` | `unknown` | pdf | 29 | 6 | 35 | No (no effective_date) |

### Ready-to-Use Historical Version Pairs (for Version Diffing)
1. **CMS NCD 100.1 (Bariatric Surgery):** `cms-ncd-100-1-v4` (`2012-06-27`) → `cms-ncd-100-1-v5` (`2013-09-24`)
2. **CMS NCD 150.13 (Percutaneous Image-Guided Lumbar Decompression):** `cms-ncd-150-13-v1` (`2014-01-09`) → `cms-ncd-150-13-v2` (`2016-12-07`)

### Strongest Multi-Payer Benchmarking Categories
- **Bariatric Surgery:** All 3 commercial payers (UHC + Aetna + Cigna) + CMS Medicare baseline (`NCD 100.1` v4/v5) — best starting category for cross-payer comparison!
- **Sleep Studies:** UHC + Aetna + CMS Medicare (`NCD 240.4.1` sleep testing + `NCD 240.4` CPAP).
- **Genetic Testing:** UHC + Aetna.
- **Spinal Procedures:** Aetna (`CPB 0236` MRI + `CPB 0743` fusion) + CMS Medicare (`NCD 150.13` v1/v2 + `NCD 150.10`).
- **Modifier 25 / Reimbursement:** UHC (`2026R0119A`, `2026R0111B`) + CMS `MLN006764`.

---

## 4. Data Contracts You Will Consume

### A. Primary Extraction Output (`data/processed/documents/<policy_id>.json`)

Every document contains `pages[]`, and **pages are never concatenated without preserving `page_number`**. Each segment is formatted for direct LLM extraction and evidence citation:

```json
{
  "segment_id": "uhc-sleep-studies-current:p1:s1",
  "document_id": "uhc-sleep-studies-current",
  "page_number": 1,
  "section_heading": null,
  "source_document_ref": "sleep-studies.pdf",
  "text": "Sleep Studies\nPage 1 of 18\nUnitedHealthcare Commercial and Individual Exchange Medical Policy\nEffective 07/01/2026\n...",
  "char_count": 371,
  "extraction_method": "pymupdf"
}
```

Extracted tables live inside `pages[i].tables[]` with `table_index`, `page_number`, `section_heading`, `headers[]`, `rows[][]`, `row_count`, and `col_count`.

### B. Member 3 Integration Bundle (`data/processed/m1_policy_bundles.json`)

Strictly matches `M1PolicyDocumentBundle` in Member 3's `backend/app/schemas/integrations.py` (branch `origin/feature/backend-dashboard`), with `is_mock: false` and 64-char SHA-256 `document_hash`.

---

## 5. Recommended Next Steps for Member 2

1. **Read Member 3's contract first:** Check `docs/API_CONTRACTS.md` and `backend/app/schemas/integrations.py` on `origin/feature/backend-dashboard` so your outputs match `M2PolicyVersionExtraction`, `M2ComparisonBundle`, and `ReasoningGraphOut`.
2. **Start with Bariatric Surgery** (4/4 sources: UHC, Aetna, Cigna, CMS `NCD 100.1` v4/v5) and **Sleep Studies** (UHC, Aetna, CMS `NCD 240.4.1`).
3. **LLM extraction & schema validation:** Process `data/processed/documents/<policy_id>.json` segments using Groq API into typed Pydantic candidate facts — keep `segment_id`, `document_id`, `page_number`, `section_heading`, and exact quotes intact.
4. **Evidence verification (separate checks):** Verify `quote_exists`, `quote_to_field_match`, and `semantic_support` independently before marking evidence verified.
5. **Medical entities & reasoning graph:** Normalize procedure/diagnosis references with spaCy (do **not** reproduce licensed CPT descriptions) and populate Neo4j with provenance metadata.
6. **Executable Rule Engine:** Convert verified criteria into deterministic Python/Pydantic rules (nested AND/OR, exceptions, unknowns, human-review flags for ambiguous logic).
7. **Benchmarking & version diff:** Use the two CMS NCD version pairs (`100.1` v4→v5, `150.13` v1→v2) to validate wording vs. requirement diffs, and apply applicability checks before comparing commercial policies against Medicare baselines.

---

## 6. Known Limitations & Responsible-Use Notes

- **Missing effective dates (8 docs):** The 5 Aetna HTML CPBs, 2 UHC reimbursement PDFs, and CMS `MLN006764` did not expose a day-level effective date matching our parser; values were left `unknown` rather than fabricated. You can still extract them directly from `data/processed/documents/<policy_id>.json` (just note they are excluded from strict `m1_policy_bundles.json` until verified).
- **CMS LCDs & Billing Articles:** `/v1/data/lcd` and `/v1/data/article` API endpoints returned HTTP `401` requiring an AMA/CPT/CDT license-agreement token and were **not** bypassed.
- **Tesseract OCR:** Not installed in the Member 1 machine environment (`tesseract_available: false`); fallback logic is implemented in `ingestion/extractor.py`, and none of the 19 collected documents needed OCR.
- **Proprietary markers (6 info flags):** `validation_report.json` flags documents mentioning `InterQual`, `MCG`, or CPT copyright notices. Never copy proprietary criteria text or licensed CPT descriptions into generated outputs or prompts.
- **No synthetic data mixed in:** All 19 documents are real public sources with `is_mock: false`. Keep any synthetic rule-engine test scenarios clearly labeled.
