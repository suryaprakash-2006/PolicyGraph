# Contributing

Thanks for contributing to PolicyGraph Sentinel.

## Collaboration principles

- Keep changes focused and explain the problem they solve.
- Do not commit API keys, credentials, personal data or restricted policy documents.
- Include tests for parsing, normalization, rule evaluation and API changes where applicable.
- Preserve source provenance for every extracted policy fact.
- Prefer explicit unknown/ambiguous states over guessed values.
- Do not compare policies without checking payer, product, jurisdiction, population and effective-date applicability.

## Suggested workflow

1. Create a focused feature branch.
2. Make a small, reviewable change.
3. Run relevant backend/frontend tests.
4. Update documentation when schemas, APIs, configuration or behaviour change.
5. Open a pull request describing the change, validation performed and known limitations.

## Reporting issues

Include reproducible steps, a sanitized example and expected versus actual behaviour. Never attach secrets, real patient information or documents that cannot be redistributed.
