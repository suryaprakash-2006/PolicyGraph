# Backend & Dashboard Setup Guide (Member 3)

> Branch: `feature/backend-dashboard`
> Primary database: **PostgreSQL 16** (SQLAlchemy 2.x + Alembic)
> Graph store: **Neo4j 5** (owned by Member 2; accessed via adapter — not duplicated in PostgreSQL)

## 1. Environment Configuration

Copy the sanitized template at repository root:

```bash
cp .env.example .env
```

Never commit `.env`, API keys, passwords, or real patient data.

## 2. Quick Start with Docker Compose (PostgreSQL + Neo4j + Redis + Backend)

```bash
docker compose up -d postgres neo4j redis backend
```

Wait for PostgreSQL health check, then seed the clearly labeled MOCK adapter dataset:

```bash
docker compose exec backend python -m scripts.seed_mock_data
```

To also start the Vite frontend inside Docker:

```bash
docker compose --profile full up -d
```

## 3. Local Backend Development (without Docker for Python)

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements-dev.txt
alembic upgrade head
python -m scripts.seed_mock_data
uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs: `http://localhost:8000/docs`

### Running Offline PostgreSQL DDL Verification

```bash
alembic upgrade head --sql
```

### Running Backend Unit & API Tests

Tests use an isolated in-memory SQLite fallback strictly for unit testing (production always runs on PostgreSQL):

```bash
pytest -v
```

## 4. Local Frontend Development

```bash
cd frontend
npm install
npm run dev
```

Dashboard URL: `http://localhost:5173` (proxies `/api` to `http://localhost:8000`).

### Frontend Verification

```bash
npm run typecheck
npm run test
npm run build
```

## 5. Switching from Mock Adapters to Live Member 1 / Member 2 Services

Update `.env`:

```env
MEMBER1_ADAPTER_MODE=http
MEMBER1_BASE_URL=http://localhost:8001

MEMBER2_ADAPTER_MODE=http
MEMBER2_BASE_URL=http://localhost:8002
```

See [`docs/API_CONTRACTS.md`](API_CONTRACTS.md) for the exact JSON schemas expected from Member 1 and Member 2.

## 6. Database Tables (PostgreSQL)

1. `payers` — commercial payers and Medicare baseline authorities
2. `policies` — canonical policy metadata with `neo4j_graph_id` pointer only
3. `policy_versions` — effective/publication/retrieval dates, SHA-256 hash, `change_type` (`initial` | `wording_only` | `requirement_change` | `mixed`), and structured diff
4. `evidence_references` — verbatim excerpts, page/section refs, and separate `quote_exists`, `quote_to_field_match`, `semantic_support` flags
5. `policy_comparisons` — applicability-aware cross-payer comparison matrices
6. `policy_variations` — rule-engine detected differences and verification status
7. `payment_integrity_insights` — deterministic review leads with transparent 0–100 priority breakdown
8. `review_statuses` — immutable audit history of human status updates
9. `validation_metrics` — honest evaluation tracking (`metric_value = NULL` until measured)

## 7. Responsible Use Guardrails

- All seed records carry `is_mock = true` and render a visible `MOCK ADAPTER DATA` banner in the UI.
- The Payment Integrity Insight Engine promotes **only** variations where `verification_status == "verified"`.
- Terminology checks block unsupported claims of fraud, confirmed overpayment, or quantified financial loss.
- No accuracy metric is reported until the manually labelled 10–15 policy reference set is evaluated.
