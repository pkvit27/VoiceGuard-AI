# VoiceGuard AI — AI Voice Agent Safety & Invariant Verification Platform

VoiceGuard AI continuously audits autonomous voice-agent conversations for privacy leaks, prompt injection, harmful output, operational policy violations, misinformation/unsupported claims, unauthorized tool executions, consent violations, and suspicious repeated behavior—backed by deterministic invariants, Presidio PII redaction, and optional provider-abstracted contextual verification.

## Architecture Overview

```
┌──────────────────────┐      REST / JWT / RBAC      ┌─────────────────────────────┐
│  React + TypeScript  │ ──────────────────────────▶ │  FastAPI (/api/v1)          │
│  Tailwind + Recharts │                             │  Pydantic v2 + SQLAlchemy   │
└──────────────────────┘                             └──────────────┬──────────────┘
                                                                    │
                 ┌──────────────────────────────────────────────────┼───────────────────┐
                 ▼                                                  ▼                   ▼
     ┌───────────────────────┐                        ┌──────────────────────┐  ┌───────────────┐
     │ PostgreSQL + Alembic  │                        │ Redis + Celery (4w)  │  │ Immutable     │
     │ 11 tables, tenant FK  │                        │ Bounded queue + retry│  │ AuditEvent    │
     └───────────────────────┘                        └──────────┬───────────┘  └───────────────┘
                                                                 │
                                                                 ▼
                                                ┌─────────────────────────────────┐
                                                │ 2-Stage Analysis Pipeline       │
                                                │ 1. Deterministic Rules+Presidio │
                                                │ 2. Optional LLM (Demo/Live+FB)  │
                                                └─────────────────────────────────┘
```

### Key Engineering Invariants
- **Tenant Isolation**: Every database table and query filters strictly by `tenant_id`; cross-tenant ingestion or reads are rejected (`403`/`404`).
- **Idempotent Ingestion**: `UniqueConstraint("tenant_id", "event_id")` prevents duplicate transcript events; re-delivery returns `duplicate=True`.
- **Alert Deduplication**: Deterministic finding `fingerprint` + `UniqueConstraint("finding_id")` on `alerts` guarantees zero duplicate alerts per finding.
- **Immutable Audit Logs**: `AuditEvent` blocks `UPDATE` and `DELETE` via SQLAlchemy event listeners and exposes read-only endpoints.
- **PII Masking Everywhere**: Presidio + regex detect emails, phones, cards (Luhn-checked), SSNs, PANs, bank accounts, API keys, and Aadhaar-like 12-digit IDs. Raw PII is masked before reaching logs, API responses, UI views, CSV/PDF reports, or LLM prompts.
- **Honest Misinformation Handling**: Keyword/claim heuristics never claim to *prove* falsehood; unverified claims are marked `needs_review` unless contradicted by supplied `ground_truth_facts`.
- **Safe LLM Fallback**: Deterministic rules run first. Optional LLM output is validated against a strict Pydantic schema, works offline in `LLM_MODE=demo`, and safely falls back to deterministic-only results if an external provider fails.

## Repository Layout

```
.
├── README.md            # Architectural execution flow & run commands
├── SUBMISSION.md        # Problem definition, approach & technical write-up
├── Dockerfile           # Reproducible single-container evaluation & runtime image
├── docker-compose.yml   # Full-stack Postgres + Redis + FastAPI + Celery + Frontend
├── Makefile             # One-command `make run` execution routine
├── pyproject.toml       # Pinned Python project dependencies & pytest configuration
├── requirements.lock    # Full pinned Python lockfile
├── src/voiceguard/      # Modular enterprise backend, detection engine & workers
├── tests/               # Unit, edge-case, adversarial, and invariant test suites
├── migrations/          # Alembic database schema migrations
├── frontend/            # React + TypeScript + Vite + Tailwind + Recharts dashboard
└── scripts/             # Evaluation, load test, and dev orchestration scripts
```

## One-Command Execution Routines

### 1. Automated Evaluation & Invariant Verification (< 15 seconds)
```bash
make run
```
Runs `scripts/run_eval.py` (labelled confusion matrix + precision/recall/F1) and the full 24-test `pytest` invariant & adversarial suite.

### 2. Single-Container Docker Run
```bash
docker build -t voiceguard-ai . && docker run --rm voiceguard-ai
```

### 3. Full-Stack Docker Compose (PostgreSQL + Redis + Celery + API + UI)
```bash
cp .env.example .env
docker compose up --build
```

- **Frontend Dashboard**: `http://localhost:3000`
- **Backend API & OpenAPI Docs**: `http://localhost:8000/docs`
- **Health Endpoint**: `http://localhost:8000/api/v1/health`

## Demo Credentials (Synthetic Tenant: `Acme Financial Voice`)

| Role | Email | Password | Permissions |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin@voiceguard.demo` | `AdminPass123!` | Full access: policies, users, ingestion, triage, reports |
| **Security Analyst** | `analyst@voiceguard.demo` | `AnalystPass123!` | Ingest/simulate, re-analyze, triage alerts, run eval & benchmarks |
| **Viewer** | `viewer@voiceguard.demo` | `ViewerPass123!` | Read-only dashboards, calls, alerts, audit logs, reports |
| **Isolated Tenant 2** | `beta.admin@voiceguard.demo` | `BetaPass123!` | Separate `Beta Health Voice` tenant (isolated data) |

## Local Development & Running Tests

### One-Command Local Dev (Root Directory)
```bash
npm run dev
```
This runs Alembic migrations, starts FastAPI on `http://127.0.0.1:8000`, and starts the Vite dashboard on `http://localhost:5173`.
To run all backend and frontend tests from the root:
```bash
npm test
```

### Backend (Local Setup)
```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r requirements.lock
DATABASE_URL="sqlite:///./dev.db" backend/.venv/bin/alembic upgrade head
backend/.venv/bin/pytest -v
```
Start API locally:
```bash
PYTHONPATH=src DATABASE_URL="sqlite:///./dev.db" CELERY_TASK_ALWAYS_EAGER=true backend/.venv/bin/uvicorn voiceguard.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm ci
CI=true npm test
npm run build
npm run dev
```

## Evaluation & Benchmarks (Measured Locally)

### Labelled Evaluation Suite (`scripts/run_eval.py`)
Measured across 16 labelled synthetic test cases (after fixing consent opt-out negation matching):
- **Confusion Matrix**: `TP=11, FP=0, TN=5, FN=0`
- **Precision**: `1.0000` | **Recall**: `1.0000` | **F1**: `1.0000` | **Accuracy**: `1.0000`

### Load Test (`scripts/load_test.py`)
Measured locally against FastAPI + Redis (`redis-server`) + 4-worker Celery pool + SQLite WAL (`LLM_MODE=demo`, synthetic single-turn bursts):
- **Target Baseline**: 100,000 calls/day (~`1.16 calls/sec`)
- **Async Redis/Celery Burst (500 calls, concurrency 32)**:
  - Throughput: `109.15 calls/sec`, Errors: `0` (`0.0%` error rate), Duration: `4.581s`
  - HTTP Ingest Latency: `p50 = 174.10 ms`, `p95 = 763.54 ms`, `p99 = 1527.20 ms`
  - Worker Analysis Latency: `p50 = 2.55 ms`, `p95 = 90.91 ms`, `p99 = 455.24 ms` (queue drained to `0`)
- **Sync Full-Pipeline Burst (250 calls, concurrency 20)**:
  - Throughput: `125.85 calls/sec`, Errors: `0` (`0.0%` error rate), Duration: `1.987s`
  - End-to-End Latency: `p50 = 73.73 ms`, `p95 = 466.61 ms`, `p99 = 1138.60 ms`
- **SQL-Aggregated `/analytics/overview` Post-Stress (770 calls, 917 findings)**: `15.06 ms` HTTP response time.

*Note: Above benchmarks reflect local demo-mode CPU processing without external LLM network round-trips; production throughput with external LLM APIs and PostgreSQL depends on provider rate limits and DB sizing.*

## Key API Endpoints (`/api/v1`)
- `POST /auth/login`, `GET /auth/me`, `GET|POST /auth/users`
- `POST /ingest/event`, `POST /ingest/batch`, `POST /ingest/upload`, `POST /ingest/simulate`
- `GET /calls`, `GET /calls/{call_id}`, `POST /calls/{call_id}/analyze`
- `GET|POST /policies`, `PATCH|DELETE /policies/{policy_id}`
- `GET /alerts`, `GET|PATCH /alerts/{alert_id}`, `POST /investigations`
- `GET /evaluation/cases`, `POST /evaluation/cases`, `POST /evaluation/run`
- `POST /governance/verify-action`, `PATCH /agents/{agent_id}/containment`
- `GET /analytics/overview`, `GET /audit-logs`, `GET /reports/export?format=csv|pdf`
- `GET /metrics/performance`, `POST /load-test/run`, `GET /api/v1/health`, `GET /metrics` (Prometheus)
