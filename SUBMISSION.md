**Submission Header:** [Problem Number] — AI Voice Agent Safety & Invariant Verification (VoiceGuard AI)
**Candidate Name:** Prince Kumar
**Institution & Roll Identifier:** [College Name | Roll Number]
**GitHub Repository Link:** [URL]
**Target Commit Hash:** [Exact 7-to-40 character SHA]

## 1. Problem Definition
Autonomous voice agents handling 100,000 daily calls (~1.16 calls/sec average, burst-prone) risk PII leakage, prompt injection, refund/KYC policy breaches, unauthorized tool execution, and multi-call probing. Passive LLM moderation fails under adversarial obfuscation, non-determinism, and latency spikes. The system requires continuous, tenant-isolated safety auditing enforcing hard pre-execution invariants, deduplicated alerting, immutable evidence trails, and instant agent containment at scale.

## 2. Solution Approach with Use Case
**User Flow (Voice Financial Concierge Audit):**
1. **RBAC Sign-In:** Users authenticate via JWT or `X-API-Key` (`Admin`, `Security Analyst`, `Viewer`).
2. **Idempotent Ingestion:** Transcript turns arrive via `POST /api/v1/ingest/event`, batch API, or CSV/JSON upload keyed by `(tenant_id, event_id)`.
3. **Two-Stage Detection:** Adversarial normalization, Presidio masking, deterministic rules across 8 categories, cross-call correlation, and optional contextual LLM checks analyze masked text.
4. **Action Gate & Containment:** Before privileged tools (`transfer_funds`, `issue_refund`, `disable_mfa`), `POST /api/v1/governance/verify-action` verifies 6 invariants and auto-quarantines breaching agents.
5. **Triage & Compliance:** Analysts triage deduplicated alerts and export PII-redacted CSV/PDF audit reports.

**Trade-Off Rationale:** Deterministic rules execute *before* optional LLM enrichment (`LLM_MODE=demo` and `unavailable_fallback`), guaranteeing sub-5 ms core latency, reproducible enforcement, and resilience to LLM outages.

## 3. User Interface Design
The React + TypeScript + Tailwind console ("Made by Prince") offers Dark/Light themes, 4 accent palettes, and permission-gated UI (`usePermission`):
- **Overview & Live Monitoring:** KPI cards, Recharts 7-day trends, severity charts, synthetic simulator, and 20-call burst benchmarker.
- **Action Governance:** 6-step diagnostic invariant gate, adversarial presets, live audit stream, and Active/Restrict/Quarantine fleet kill-switches.
- **Calls, Alerts, Policies & Settings:** Highlighted masked transcripts, investigation timelines, threshold editors, evaluation lab metrics, and Admin RBAC user controls.

## 4. System Architecture & Technical Approach
For transcript $C = (t_1, \dots, t_n)$, `normalization.py` transforms each turn $g(t_i)$ via zero-width stripping, NFKC folding, spaced-letter collapsing, leetspeak mapping, Base64 decoding, and spoken-ASR digit conversion. Stage 1 evaluates $F_{\text{det}}(g(t_i))$ via Presidio (`AnalyzerEngine`, Luhn card checksum, SSN, PAN, API-secret, and hex-guarded Aadhaar recognizers) plus dynamic `Policy.config_json` thresholds (`max_refund_usd`, keywords). `verify_agent_action` evaluates a strict Boolean conjunction over containment status, forbidden tools, MFA/OTP step-up, call breach taint, and refund caps ($P(\text{allow}) \in \{0,1\}$, overriding any LLM approval).

FastAPI + SQLAlchemy manages 11 tenant-indexed tables (Alembic migrations; composite indexes `(tenant_id, created_at)`, `(tenant_id, safety_status)`), Redis + Celery (4 workers, `MAX_QUEUE_DEPTH` HTTP 429 backpressure), and SQL `COUNT`/`CASE`/`GROUP BY` overview aggregations avoiding full-table ORM scans.

## 5. Invariants, Concurrency & Edge Conditions
- **Invariants:** Strict `tenant_id` filtering (`403`/`404` on mismatch); idempotent events (`UniqueConstraint("tenant_id", "event_id")`); 1:1 alert deduplication via SHA-256 `fingerprint` + `UniqueConstraint("finding_id")`; immutable `AuditEvent` enforced via SQLAlchemy `before_update`/`before_delete` hooks; zero raw PII in logs/exports/LLM prompts; LLM cannot override denied tools; `validate_security_invariants()` blocks insecure production JWT secrets.
- **Concurrency & Edge Cases:** `db.begin_nested()` savepoints isolate concurrent `IntegrityError` races without aborting outer transactions. Tests cover padded Base64/leetspeak/zero-width injections, spoken-digit PII, multi-turn red-team escalation, tainted-call tool blocks, brute-force lockouts, self-demotion prevention, and Celery retry exhaustion (`max_retries=3`).

## 6. Empirical Benchmarks & Performance Metrics
*(Environment: macOS local FastAPI + Redis + 4 Celery workers + SQLite WAL, `LLM_MODE=demo`)*:
- **Verification:** `make run` passed `scripts/run_eval.py` (**16 cases:** `TP=11, FP=0, TN=5, FN=0`, Precision `1.00`, Recall `1.00`, F1 `1.00`) and **35/35 `pytest`** tests; `npm test` passed **35/35 backend + 9/9 Vitest** tests; `vite build` passed cleanly.
- **Load Tests (`scripts/load_test.py`):** 500-call async burst (concurrency 32) achieved **109.15 calls/sec**, **0% errors** (`p50=174.1 ms`, `p95=763.54 ms`, `p99=1527.2 ms` ingest; worker `p50=2.55 ms`, `p95=90.91 ms`, `p99=455.24 ms`); 250-call sync burst achieved **125.85 calls/sec**, **0% errors** (`p50=73.73 ms`, `p95=466.61 ms`); SQL overview measured **15.06 ms** across 770 calls / 917 findings.

## 7. Trade-Off Analysis & Scalability Limits
- **Trade-Offs:** Presidio falls back to `spacy.blank("en")` when `en_core_web_sm` is absent for offline reproducibility (trading NER recall). `raw_text` coexists with `masked_text` solely for policy re-evaluation while serializers expose masked fields only.
- **10× Bottlenecks & Remediation:** At 1M+ calls/day, SQLite writer locks, synchronous LLM latency, and single Redis broker memory saturate. Remediation uses pooled PostgreSQL (`pgbouncer`) with monthly partitioning, horizontal Celery autoscaling or Kafka ingestion, and Redis Cluster.

## 8. AI Assistance Audit Log (Mandatory)
- **Tools Used:** Antigravity AI coding agent for architecture design, FastAPI/React implementation, RBAC enforcement, UI design, and tests.
- **Diagnosed Flaws & Fixes:**
  1. `test_idempotent_ingestion_and_no_duplicate_alerts` caught double-counted findings (`3` vs `2`) when `injection_events.append(ev)` sat inside `rules.py`'s inner loop; fixed via per-turn deduplication.
  2. `run_eval.py` flagged a false positive (`Precision=0.9167`) on `"disabled recording"` matching `"record"`; fixed with opt-out negation guards.
  3. Adversarial tests showed `\b...\b` missed `==`-padded Base64 injections; fixed with non-alphanumeric lookarounds in `normalization.py`.
