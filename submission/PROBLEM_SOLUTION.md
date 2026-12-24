# PolicyGraph Sentinel — Problem & Solution

## Problem Statement

Healthcare payer medical and reimbursement policies are published across dozens of inconsistent websites, PDF manuals, HTML clinical policy bulletins, and CMS National/Local Coverage Determinations (NCD/LCD). Payment-integrity analysts, compliance teams, and health-plan benchmarking leads spend weeks manually checking whether requirements differ across payers for the same procedure.

Manual review breaks down at scale because:
- **Terminology & structure vary:** Equivalent clinical prerequisites are phrased differently across payers (e.g., *home sleep apnea testing* vs *Type II–IV unattended portable monitoring*).
- **Wording edits hide rule changes:** Version updates mix formatting changes with substantive shifts in BMI thresholds, conservative-therapy durations, or prior-authorization gates.
- **Scope mismatches create false alarms:** Comparing a commercial policy against a Medicare baseline without checking population, jurisdiction, or modality produces invalid conclusions.
- **Generic LLM summaries are untrustworthy:** Unverified prose summaries hallucinate thresholds, lose page citations, and cannot safely drive payment-integrity audits.

---

## Existing Industry Gap

| Approach | Limitation |
|---|---|
| Manual spreadsheet audits | Slow, error-prone, difficult to re-run when policies update |
| Keyword / vector similarity search | Surfaces similar sentences without checking negation, numeric operators (`≥` vs `>`), or applicability |
| Pure LLM document Q&A | No deterministic rule verification, weak citation guarantees, prone to inventing unsupported coverage claims |
| Black-box fraud scoring | Conflates benign policy differences with wrongdoing; unusable for defensible compliance review |

---

## Proposed Solution: PolicyGraph Sentinel

PolicyGraph Sentinel turns public payer policies and applicable CMS Medicare NCD baselines into **structured, versioned, evidence-verified, and explainable benchmarking intelligence**:

1. **Provenance-first ingestion:** Preserves URL, retrieval date, effective date, SHA-256 hash, policy number, page numbers, and section headings.
2. **Section-aware chunking:** Breaks 18–55 page payer PDFs cleanly at sentence/table-row boundaries, carries headings onto continuation pages, and logs skipped boilerplate reasons explicitly.
3. **Verify-before-compare pipeline:** Groq proposes typed candidate facts; deterministic matchers verify verbatim quotes separately from semantic support.
4. **Reasoning Graph + Rule Engine:** Connects policies, criteria, limits, exclusions, and evidence in a graph (NetworkX today; Neo4j target) and evaluates structured rules deterministically in Python.
5. **Explainable Payment Integrity Insight Engine:** Promotes *only* verified material differences into prioritized review leads with transparent `0–100` scoring, investigation questions, and prohibited-language guardrails.
6. **Human-in-the-loop analyst dashboard:** Side-by-side policy explorer, comparison heatmap, evidence viewer, React Flow reasoning graph, version timeline, and immutable review-status audit log.

---

## Target Users

- **Health-plan payment-integrity analysts** reviewing cross-payer policy variance and benefit-design alignment.
- **Policy operations & medical-director teams** tracking wording-only vs substantive requirement updates across policy versions.
- **Compliance & audit reviewers** requiring page-level source citations and transparent, non-accusatory decision support.

---

## Core Differentiator

> **Separation of proposal from proof:** LLMs extract candidate JSON and flag nuance; deterministic code verifies source quotes, computes structured differences, scores review priority, and blocks unverified/ambiguous findings from ever becoming review leads.

---

## Business Value

- Cuts manual policy triage time by isolating `Coverage Rationale` / `Indications & Limitations` sections from 50+ page PDFs (in the UHC Bariatric Surgery pilot, `294k` chars narrowed cleanly to an `11.6k`-char `Coverage Rationale + Definitions` chunk while logging every skipped segment).
- Reduces false-positive audit leads by gating promotion on dual-side evidence verification and applicability alignment.
- Establishes full regulatory/audit traceability from every dashboard lead back to the exact PDF SHA-256 hash, page number, section heading, and policy version.
