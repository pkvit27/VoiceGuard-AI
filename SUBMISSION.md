# [Problem Number] — AI Voice Agent Safety & Invariant Verification (VoiceGuard AI)

**Candidate Name:** Prince Kumar  
**Institution & Roll Identifier:** VIT Vellore | 23BCI0145  
**GitHub Repository Link:** https://github.com/pkvit27/VoiceGuard-AI  
**Target Commit Hash:** [PASTE FINAL IMPLEMENTATION COMMIT HASH]

## 1. Problem Definition

Autonomous voice agents handling approximately 100,000 daily calls (1.16 calls/sec average) face risks including PII leakage, prompt injection, refund/KYC policy violations, unauthorized tool execution, and multi-call probing. Passive LLM moderation can fail under adversarial obfuscation, non-determinism, and latency spikes. The system therefore requires tenant-isolated safety auditing, pre-execution security checks, deduplicated alerts, immutable audit evidence, and rapid agent containment.

## 2. Solution Approach with Use Case

**Use Case: Voice Financial Concierge Audit**

1. **RBAC Sign-In:** Users authenticate through JWT or `X-API-Key` with Admin, Security Analyst, or Viewer roles.
2. **Idempotent Ingestion:** Transcript events enter through REST APIs or CSV/JSON uploads, identified by `(tenant_id, event_id)`.
3. **Two-Stage Detection:** Text normalization, Presidio-based PII masking, deterministic rules across eight categories, cross-call correlation, and optional contextual LLM analysis inspect transcripts.
4. **Action Gate:** Before privileged actions such as `transfer_funds`, `issue_refund`, or `disable_mfa`, the governance API verifies six security invariants and can quarantine violating agents.
5. **Analyst Workflow:** Analysts investigate deduplicated alerts and export PII-redacted CSV/PDF reports.

**Trade-Off:** Deterministic rules run before optional LLM enrichment. Demo mode and fallback handling preserve core enforcement when an LLM is unavailable, improving reproducibility and reducing dependency on external inference latency.

## 3. User Interface Design

The React, TypeScript, and Tailwind CSS console provides Dark/Light themes, four accent palettes, and permission-gated navigation.

- **Overview & Live Monitoring:** KPI cards, seven-day trends, severity charts, simulator, and burst benchmarker.
- **Action Governance:** Six-step invariant diagnostics, adversarial test presets, audit stream, and agent Active/Restrict/Quarantine controls.
- **Investigation & Administration:** Calls, alerts, policies, evaluation metrics, reports, settings, and Admin RBAC controls.

## 4. System Architecture & Technical Approach

For transcript \(C=(t_1,\ldots,t_n)\), normalization function \(g(t_i)\) removes zero-width characters, applies NFKC normalization, collapses spaced letters, maps leetspeak, decodes Base64 where applicable, and converts spoken ASR digits.

The deterministic detection stage evaluates \(F_{det}(g(t_i))\) using Presidio recognizers and custom checks for payment cards, SSNs, PAN, API secrets, and Aadhaar-like identifiers. Dynamic policy thresholds are stored in `Policy.config_json`.

The action gate uses a Boolean conjunction of security conditions, including agent containment status, forbidden tools, MFA/OTP requirements, call breach status, and refund limits. The final decision is binary: allow or deny. LLM output cannot override a deterministic denial.

FastAPI and SQLAlchemy provide the API and persistence layer. Alembic manages schema migrations. Redis and Celery support background processing, with queue-depth backpressure. Tenant-indexed tables and SQL `COUNT`, `CASE`, and `GROUP BY` aggregations support efficient dashboard queries.

## 5. Invariants, Concurrency & Edge Conditions

**Non-negotiable invariants:**

- Strict tenant isolation, with unauthorized cross-tenant access rejected.
- Idempotent event ingestion using a unique `(tenant_id, event_id)` constraint.
- Alert deduplication using SHA-256 fingerprints and database uniqueness constraints.
- Immutable audit events enforced through SQLAlchemy update/delete hooks.
- Raw PII excluded from logs, exports, and LLM prompts.
- LLM responses cannot override denied privileged actions.
- Production configuration rejects insecure default JWT secrets.

**Concurrency and adversarial testing:** Nested database transactions isolate integrity conflicts. Tests cover encoded and obfuscated prompt injections, spoken-digit PII, multi-turn escalation, tainted-call action blocking, brute-force lockouts, self-demotion prevention, and Celery retry exhaustion.

## 6. Empirical Benchmarks & Performance Metrics

**Environment:** Local macOS environment, FastAPI, Redis, four Celery workers, SQLite WAL, and `LLM_MODE=demo`.

- Evaluation: 16 cases — TP=11, FP=0, TN=5, FN=0; Precision=1.00, Recall=1.00, F1=1.00.
- Backend tests: 35/35 pytest tests passed; frontend tests: 9/9 Vitest tests passed. The combined test runner also reported 35/35 backend checks.
- Frontend production build completed successfully.
- **500-call asynchronous burst**, concurrency 32: 109.15 calls/sec, 0% errors; ingestion p50=174.1 ms, p95=763.54 ms, p99=1527.2 ms. Worker p50=2.55 ms, p95=90.91 ms, p99=455.24 ms.
- **250-call synchronous burst:** 125.85 calls/sec, 0% errors; p50=73.73 ms and p95=466.61 ms.
- SQL overview query: 15.06 ms across 770 calls and 917 findings.

These are local benchmark results, not production-scale guarantees.

## 7. Trade-Off Analysis & Scalability Limits

Presidio falls back to `spacy.blank("en")` when `en_core_web_sm` is unavailable, improving offline reproducibility at the cost of reduced NER recall. Raw and masked text are retained internally for policy re-evaluation, while external serializers expose masked fields.

At ten times the workload (approximately one million calls/day), SQLite writer contention, synchronous LLM latency, and a single Redis broker may become bottlenecks. Proposed remediation includes PostgreSQL with PgBouncer and monthly partitioning, horizontally autoscaled Celery workers or Kafka-based ingestion, and Redis Cluster.

## 8. AI Assistance Audit Log (Mandatory)

**Tools Used:** Antigravity AI coding agent for architecture design, FastAPI/React implementation, RBAC, UI development, and test generation.

**Flaws diagnosed and fixed:**

1. An idempotent-ingestion test detected duplicate findings because `injection_events.append(ev)` was inside an inner loop. Per-turn deduplication fixed the issue.
2. Evaluation reported a false positive for “disabled recording” matching “record”. Opt-out negation guards corrected the detection logic.
3. Adversarial tests exposed missed Base64 injections padded with `==`. Non-alphanumeric lookarounds in normalization corrected the pattern matching.