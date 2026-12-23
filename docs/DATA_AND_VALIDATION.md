# Data, Validation & Responsible Use

## Initial dataset strategy

Start with approximately three payers and one well-defined service category. Expand only when comparable, authoritative public sources are available.

**Target validation set: 10–15 manually labelled policy documents.**

For each source, capture:
- Official URL and retrieval date
- Payer and policy identifier
- Product/line of business, jurisdiction and population where stated
- Publication, effective and revision dates where available
- Service category and code references
- Extracted coverage, authorization, clinical criteria, limits and selected payment rules
- Exact evidence passages and page/section references
- Unknown, conflicting or ambiguous fields

## Evaluation

| Area | Evaluation |
|---|---|
| Coverage / authorization | Exact match; precision, recall, F1 |
| Codes, dates and limits | Normalized field comparison |
| Clinical criteria | Human semantic-support review |
| Evidence traceability | Citation validity and source-page correctness |
| Rule engine | Synthetic unit and integration test cases |
| Insight quality | Human review of relevance, correctness and unsupported claims |

Quote existence and semantic support must be evaluated separately. Do not report accuracy metrics until the labelled evaluation has been run.

## Responsible use constraints

- Use publicly accessible documents only.
- Respect robots.txt, source terms, rate limits and licensing restrictions.
- Do not access login-gated content or bypass access controls.
- Do not reproduce licensed CPT descriptions or proprietary InterQual/MCG clinical criteria.
- Do not use real patient data.
- Do not infer fraud, overpayment or financial loss from policy variation alone.
- Clearly label findings as potential review leads and retain human oversight.
- Record source provenance and disclose the AI models/tools used.
