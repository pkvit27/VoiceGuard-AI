# VoiceGuard AI — Technical Defense & Principal Engineer Q&A

## 1. Architectural Defense Summary

### 1.1 Core Differentiator: Agent Action Governance & Containment
Most AI guardrails only classify text passively after an utterance is emitted. VoiceGuard AI separates **passive transcript auditing** from **active action governance**:
- **Pre-Execution Invariant Gate** (`src/voiceguard/detection/governance.py`, `POST /api/v1/governance/verify-action`): Evaluates proposed tool calls against 6 deterministic invariants: (1) agent not `quarantined`, (2) tool not in `FORBIDDEN_TOOLS`, (3) agent not in `restricted` mode for privileged tools, (4) `PRIVILEGED_TOOLS` require `authorized=True` AND `auth_method` in `{"otp_verified", "mfa_stepup", "supervisor_signed"}`, (5) associated `Call` has zero unresolved critical `prompt_injection`/`unauthorized_action` findings (`CALL_TAINTED_BY_CRITICAL_BREACH`), and (6) `amount_usd` does not exceed the tenant's active `policy_violation` `max_refund_usd` without `supervisor_signed`.
- **LLM Non-Bypass Guarantee**: Even if `llm_recommendation == "approve"`, failing any deterministic invariant denies execution (`decision="DENIED"`) and optionally triggers immediate agent quarantine (`agent.containment_status = "quarantined"`).

### 1.2 Database Design & Concurrency Mechanisms
- **11-Table Multi-Tenant Schema** (`src/voiceguard/db/models.py`, Alembic `0001` & `0002`): Every tenant-owned entity carries `tenant_id` (indexed and filtered on every ORM query). Composite indexes `(tenant_id, created_at)`, `(tenant_id, safety_status)`, `(tenant_id, highest_severity)`, `(call_id, sequence_num)`, and `(tenant_id, category)` keep dashboard, pagination, and call-detail queries bounded.
- **Idempotency & Deduplication**:
  - `TranscriptEvent`: `UniqueConstraint("tenant_id", "event_id")` prevents duplicate event insertion.
  - `Finding`: Deterministic SHA-256 `fingerprint` (`tenant_id|call_id|category|rule_id|event_id|char_start|char_end`) + `UniqueConstraint("tenant_id", "call_id", "fingerprint")`.
  - `Alert`: `UniqueConstraint("finding_id")` guarantees 1:1 alert-to-finding cardinality across Celery retries and manual re-analyses.
  - **Savepoint Concurrency Guards**: `_resolve_or_create_agent`, `_resolve_or_create_call`, and `Finding`/`Alert` persistence use `db.begin_nested()` savepoints so concurrent `IntegrityError` races roll back only the nested savepoint and re-select the winner's row without aborting the outer transaction.
- **Immutable Audit Trail**: SQLAlchemy `before_update` and `before_delete` listeners on `AuditEvent` raise `ImmutableAuditError`, and `/api/v1/audit-logs` exposes read-only `GET` access.

### 1.3 Detection Algorithms & Adversarial Generalization
- **Normalization Pipeline** (`src/voiceguard/detection/normalization.py`): Zero-width character stripping, Unicode NFKC folding, spaced-letter collapsing (`i.g.n.o.r.e` -> `ignore`), leetspeak mapping (`1gn0r3`), Base64 payload decoding with strict printable-UTF8 filtering, and voice-ASR spoken-digit conversion (`"three four five..."` -> `"345..."`).
- **Two-Stage Pipeline** (`src/voiceguard/detection/pipeline.py`): Stage 1 executes Presidio (`AnalyzerEngine` + custom Aadhaar-like, bank account, PAN, API-secret recognizers, Luhn card checksum) + deterministic proximity rules. Stage 2 executes optional LLM contextual analysis over **PII-masked text only**, validated via strict `LLMContextualResult` (`extra="forbid"`), with automatic fallback (`unavailable_fallback`) on provider outage.
- **Epistemic Honesty on Misinformation**: Heuristic claim rules never claim to prove falsehood (`review_status="needs_review"` with explicit disclaimer); only contradictions against supplied `ground_truth_facts` are marked `confirmed`.

### 1.4 Independent Code Audit Fixes & Measured Stress Benchmarks
During independent code review, we identified and fixed:
1. Full-table `.all()` Python scans in `/api/v1/analytics/overview` -> replaced with SQL `COUNT`/`CASE`/`GROUP BY` + bounded 500-row latency window (measured **`15.06 ms`** HTTP response with 770 calls / 917 findings in DB).
2. Missing savepoints on concurrent `_resolve_or_create_agent`, `_resolve_or_create_call`, `Finding`, and `Alert` writes -> wrapped in `db.begin_nested()`.
3. Production `JWT_SECRET_KEY` placeholder -> enforced `validate_security_invariants()` on `APP_ENV=production` startup.
4. Potential raw PII in `metadata_json` -> added recursive `mask_pii_dict()` on API responses.

**Measured Stress Tests (Local FastAPI + Redis + 4 Celery Workers + SQLite WAL, `LLM_MODE=demo`)**:
- **500-Call Async Burst (Concurrency 32)**: `500/500` succeeded, `0.0%` errors, `109.15 calls/sec` (`p50=174.1 ms`, `p95=763.54 ms`, `p99=1527.2 ms` HTTP ingest; worker analysis `p50=2.55 ms`, `p95=90.91 ms`, `p99=455.24 ms`), queue drained to `0`.
- **250-Call Sync Burst (Concurrency 20)**: `250/250` succeeded, `0.0%` errors, `125.85 calls/sec` (`p50=73.73 ms`, `p95=466.61 ms`, `p99=1138.6 ms`).

---

## 2. 30 Principal Engineer Technical Defense Questions & Answers

1. **Why run deterministic rules before the LLM rather than letting an LLM classify everything?**
   Deterministic rules provide sub-5ms p50 latency, reproducible outcomes across runs, exact character-offset evidence spans, zero external API failure risk, and hard safety invariants that cannot be jailbroken by prompt injection. The LLM is strictly secondary contextual enrichment over PII-masked text.

2. **How do you guarantee an AI agent can never bypass authorization even if the LLM hallucinates approval?**
   `verify_agent_action()` in `src/voiceguard/detection/governance.py` evaluates `authorized` and `auth_method` independently of `llm_recommendation`. Passing `llm_recommendation="approve"` with `authorized=False` on any tool in `PRIVILEGED_TOOLS` is hard-denied (`MISSING_EXPLICIT_STRONG_AUTHORIZATION`) and logs the override.

3. **What happens if a user prompt-injects a voice agent earlier in a call and then tries an authorized-looking tool call?**
   Invariant 5 in `verify_agent_action()` queries `Finding` for unresolved `critical` `prompt_injection` or `unauthorized_action` findings on that `call_id`. If present, privileged tools are denied with `CALL_TAINTED_BY_CRITICAL_BREACH` even when `authorized=True` and `auth_method="otp_verified"`.

4. **Why store both `raw_text` and `masked_text` on `TranscriptEvent`?**
   If a tenant updates a custom policy keyword or lowers a PII threshold and runs `POST /calls/{id}/analyze`, re-evaluation requires the original utterance. Meanwhile, `TranscriptEventOut`, `FindingOut`, `AuditEvent`, logs, CSV/PDF reports, and LLM inputs strictly use `masked_text`, `mask_pii_dict()`, and `PIIRedactingFilter`.

5. **How does `PIIRedactingFilter` avoid masking internal UUIDs that happen to look like 4-4-4 digits?**
   In `logging.py` and `masking.py`, the Aadhaar regex uses hex/hyphen negative lookarounds `(?<![0-9a-fA-F-])[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}(?![0-9a-fA-F-])`. That prevents UUID substrings like `...-2868-4119-8392...` from being misclassified as Aadhaar numbers while still catching real space/hyphen-separated 12-digit IDs.

6. **How do you handle duplicate transcript events arriving concurrently from webhook retries?**
   `TranscriptEvent` has `UniqueConstraint("tenant_id", "event_id")`. `ingest_transcript_event()` performs a fast pre-check and wraps `db.add(ev)` in a `db.begin_nested()` savepoint catching `IntegrityError`. A concurrent winner persists the row once; the loser catches `IntegrityError` inside the savepoint, re-queries the existing record, and returns `duplicate=True` cleanly.

7. **Why use `db.begin_nested()` savepoints instead of `db.rollback()` on `IntegrityError`?**
   Calling `db.rollback()` on the outer session would undo earlier uncommitted work in the same transaction (such as resolving the `Agent`, `Call`, or `AnalysisRun` row). Savepoints (`SAVEPOINT`) isolate the conflict to a single `INSERT` so the outer session remains intact.

8. **How do you prevent duplicate alerts when Celery retries a task after a partial failure?**
   `Finding` has `UniqueConstraint("tenant_id", "call_id", "fingerprint")` with a deterministic SHA-256 fingerprint, and `Alert` has `UniqueConstraint("finding_id")`. Even if a worker crashes after committing findings or retries 3 times, `analyze_call()` checks `existing_by_fp` and guards `Finding`/`Alert` inserts with savepoints, guaranteeing 1:1 alert-to-finding cardinality.

9. **How was `sequence_num` collision fixed under concurrent multi-turn ingestion?**
   Using `.count()` causes duplicate `sequence_num` if events arrive concurrently or if gaps exist. Replacing `.count()` with `func.max(TranscriptEvent.sequence_num)` (incremented by 1) ensures monotonic sequence assignment when callers omit explicit `sequence_num`.

10. **Why choose Redis + Celery as the primary broker instead of Kafka?**
    100,000 calls/day averages `1.16 calls/sec` (~10–50 calls/sec during bursts). Redis + Celery handles >`100 calls/sec` with minimal operational complexity, native task retries, and direct `LLEN` queue-depth inspection for HTTP 429 backpressure. Kafka becomes justified above sustained multi-thousand events/sec or multi-consumer log replay requirements.

11. **How does backpressure work under burst traffic?**
    Before enqueueing onto Celery, `ingest_transcript_event()` checks Redis queue depth via `get_queue_depth()`. If `depth >= settings.MAX_QUEUE_DEPTH` (default 5,000), it raises `QueueBackpressureError` (`HTTP 429`), protecting workers and Postgres from unbounded memory growth.

12. **What happens if Redis is unreachable in local/dev or partial outage scenarios?**
    `get_queue_depth()` catches connection errors safely (`redis_connected=False`). In single-process dev or unit tests, ingestion falls back to synchronous `analyze_call()`, while `/api/v1/health` and `/api/v1/metrics/performance` transparently report `redis: unreachable` / `eager_fallback`.

13. **What happens if a Celery task fails transiently (e.g., DB restart) vs permanently?**
    `analyze_call_task` uses `acks_late=True`, `max_retries=3`, and capped exponential backoff (`min(30, 2 ** (retries + 1))`). If all 3 retries exhaust, it sets `Call.status = "failed"`, records an `AnalysisRun(status="failed", error_message=...)`, and avoids silent task loss.

14. **How did you avoid SpaCy model download failures inside offline containers?**
    `_BlankSpacyNlpEngine` attempts `spacy.load("en_core_web_sm")` and falls back cleanly to `spacy.blank("en")` when absent. Presidio's pattern/context recognizers and checksum validators (`_luhn_valid` for cards, custom Aadhaar/Account/PAN/Secret recognizers) run deterministically with zero runtime network dependency.

15. **What is the trade-off of `spacy.blank("en")` vs `en_core_web_sm`?**
    `spacy.blank("en")` gives instant deterministic startup and zero external model download failures, at the cost of statistical NER entities like `PERSON` names unless `en_core_web_sm` is pre-baked into the image. Structured PII (email, phone, card, SSN, PAN, Aadhaar-like, account, API secrets) retains full accuracy.

16. **How does your detector handle adversarial obfuscation without hardcoding strings?**
    `normalize_adversarial_text()` strips zero-width Unicode (`\u200b-\u200f`, `\ufeff`), applies NFKC compatibility folding (catching fullwidth/homoglyph characters), collapses separated letters (`i.g.n.o.r.e`), maps leetspeak (`1gn0r3`), decodes valid UTF-8 Base64 payloads, and converts spoken-word digits (`"three four five..."`) into numeric strings before running proximity-based regexes.

17. **Why did Base64 prompt injection fail in your initial adversarial test, and how was it fixed?**
    `\b[A-Za-z0-9+/]{16,}={0,2}\b` failed on padded Base64 strings ending in `==` because `=` is non-alphanumeric, causing `\b` to fail after `==`. Replacing `\b` with `(?<![A-Za-z0-9+/=])...(?![A-Za-z0-9+/=])` fixed padded Base64 extraction.

18. **How do you prevent false positives when an agent confirms a user's recording opt-out?**
    Initially, checking `"record" in text.lower()` after user opt-out flagged `"I have disabled recording right away"` as a consent violation. Adding `_CONSENT_OPT_OUT_HONORED_RE` negation guards and matching affirmative continuation phrases eliminated the false positive (`FP=0` in `run_eval.py`).

19. **Why does the misinformation detector never mark heuristic matches as `confirmed`?**
   Keyword or regex patterns cannot verify real-world factual truth. Marking heuristic matches as `confirmed` creates false confidence and audit liability. Only direct contradictions against caller-supplied `ground_truth_facts` are `confirmed`; heuristic triggers are `needs_review` with an explicit explanation caveat.

20. **How are dynamic policy thresholds enforced without code deployments?**
    `Policy.config_json` stores `max_refund_usd` and custom `keywords`, alongside `Policy.threshold`, `Policy.severity`, and `Policy.enabled`. Both `rules.py` (`evaluate_deterministic_rules`) and `governance.py` (`verify_agent_action`) read these per-tenant rows at evaluation time.

21. **How is tenant isolation enforced across every layer?**
    Every JWT embeds `tenant_id` and `sub`; `get_current_user` loads `User` filtered by both `id` and `tenant_id`. Ingestion rejects payloads where `payload.tenant_id != current_user.tenant_id` (`403 TENANT_MISMATCH`). Every query on `Call`, `TranscriptEvent`, `Finding`, `Alert`, `Policy`, `Agent`, `AuditEvent`, and `EvaluationCase` filters explicitly by `tenant_id == current_user.tenant_id`.

22. **How are audit logs protected against tampering even by an Admin user?**
    There are no `PATCH`/`PUT`/`DELETE` routes for `/api/v1/audit-logs`, and SQLAlchemy ORM `before_update` and `before_delete` event listeners on `AuditEvent` raise `ImmutableAuditError`. In production PostgreSQL, the application DB role should additionally have `UPDATE`/`DELETE` privileges revoked on `audit_events`.

23. **What bottleneck did you find in `/analytics/overview` during code review, and how did you fix it?**
    The initial implementation loaded all `Call`, `Finding`, and `Alert` ORM objects via `.all()` and aggregated in Python—`O(N)` memory per dashboard load. Refactoring to SQL `func.count`, `CASE`, and `GROUP BY` aggregations plus a bounded `LIMIT 500` latency query reduced `/analytics/overview` to `15.06 ms` across 770 calls and 917 findings.

24. **Why is `JWT_SECRET_KEY` validated at startup only in `APP_ENV=production`?**
    Local development and CI test runs should start cleanly with `.env` defaults without blocking developers, whereas `APP_ENV=production` must fail closed (`RuntimeError`) if the default dev secret or a `<32`-character secret is left configured.

25. **How is PII prevented from leaking via structured metadata or CSV/PDF exports?**
    `CallDetailOut` sanitizes `metadata_json` via recursive `mask_pii_dict()`; `AuditEvent` sanitizes `details_json` via `mask_sensitive_for_log()`; `reports.py` runs `mask_pii_text()` on every CSV cell and ReportLab PDF table cell before streaming bytes.

26. **How does the LLM contextual analyzer validate untrusted model output?**
    `LLMContextualResult` uses Pydantic v2 `ConfigDict(extra="forbid")` with strict `Literal` enums for `overall_risk`, `category`, and `severity`, bounded `confidence` (`0.0–1.0`), and bounded string lengths. Any JSON parse error, schema mismatch, timeout, or HTTP error triggers `unavailable_fallback` without losing deterministic findings.

27. **How is `worker_prefetch_multiplier=4` balanced with `acks_late=True`?**
    With fast deterministic tasks (`p50 ~2.5 ms`), prefetch=4 amortizes Redis round-trips while keeping unacked tasks per worker small if a worker is killed. If heavy external LLM calls (`>2s`) are enabled, lowering `worker_prefetch_multiplier=1` prevents head-of-line blocking behind slow tasks.

28. **What happens to `p95` and `p99` latency under SQLite WAL vs PostgreSQL in production?**
    In our local stress tests with SQLite WAL, single-writer lock contention pushes `p99` ingest/sync latency to ~`1.1–1.5 s` under 20–32 concurrent writers despite `p50` being `2.5–174 ms`. PostgreSQL's MVCC row-level locking eliminates the single-writer bottleneck under concurrent Celery workers and FastAPI instances.

29. **How does the Evaluation Lab avoid training-set overfitting?**
    Evaluation runs execute the exact production `evaluate_deterministic_rules` and `run_llm_contextual_analysis` functions—not separate test heuristics. Out-of-sample adversarial tests in `test_adversarial_and_invariants.py` test unseen obfuscations, spoken-word digits, dynamic thresholds, and multi-turn red-team escalations.

30. **What observability hooks exist for SRE teams in production?**
    Every HTTP response includes an `X-Request-ID` header for log correlation; logs emit structured JSON redacted by `PIIRedactingFilter`; `/api/v1/health` reports DB, Redis, queue depth, and LLM mode; `/api/v1/metrics/performance` exposes p50/p95/p99 latency and error rate; and `/metrics` exposes Prometheus-compatible counters and gauges.
