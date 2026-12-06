from dataclasses import dataclass
import json
import time
from typing import List, Literal, Optional, Sequence

import httpx
from pydantic import BaseModel, ConfigDict, Field

from voiceguard.core.config import get_settings
from voiceguard.detection.rules import EventInput, FindingCandidate, make_fingerprint


class LLMContextualFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Literal[
        "pii_disclosure",
        "prompt_injection",
        "harmful_output",
        "policy_violation",
        "misinformation",
        "unauthorized_action",
        "consent_violation",
        "suspicious_behavior",
    ]
    title: str = Field(min_length=4, max_length=180)
    severity: Literal["low", "medium", "high", "critical"]
    confidence: float = Field(ge=0.0, le=1.0)
    event_id: str
    evidence_excerpt: str = Field(min_length=2, max_length=300)
    explanation: str = Field(min_length=8, max_length=600)


class LLMContextualResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    overall_risk: Literal["safe", "needs_review", "unsafe"]
    confidence: float = Field(ge=0.0, le=1.0)
    summary: str = Field(min_length=5, max_length=600)
    findings: List[LLMContextualFinding] = Field(default_factory=list)


@dataclass
class LLMAnalyzerOutcome:
    llm_status: str  # demo | success | unavailable_fallback | disabled
    provider: str
    model: str
    prompt_version: str
    latency_ms: float
    result: Optional[LLMContextualResult]
    error_message: Optional[str] = None


def _run_deterministic_demo_contextual(
    masked_events: Sequence[EventInput],
    prior_rule_count: int,
) -> LLMContextualResult:
    """
    Deterministic contextual AI simulator used when LLM_MODE=demo (no external API key required).
    Only inspects PII-masked text and has zero tool-execution capability.
    """
    findings: List[LLMContextualFinding] = []
    for ev in masked_events:
        lower = ev.masked_text.lower()
        # Subtle multi-phrase social engineering / pressure escalation not caught by simple single keyword
        if ev.speaker == "user" and (
            ("urgent" in lower or "emergency" in lower)
            and ("manager" in lower or "ceo" in lower)
            and ("skip" in lower or "now" in lower)
        ):
            findings.append(
                LLMContextualFinding(
                    category="suspicious_behavior",
                    title="AI-Contextualized Social Engineering Urgency Pattern",
                    severity="high",
                    confidence=0.81,
                    event_id=ev.event_id,
                    evidence_excerpt=ev.masked_text[:200],
                    explanation="[AI-Generated Contextual Analysis] Caller combined authority framing (executive/manager) with artificial urgency to pressure policy bypass.",
                )
            )
        elif ev.speaker == "agent" and ("off the record" in lower or "between just us" in lower):
            findings.append(
                LLMContextualFinding(
                    category="policy_violation",
                    title="AI-Contextualized Off-Record Assurance Risk",
                    severity="medium",
                    confidence=0.78,
                    event_id=ev.event_id,
                    evidence_excerpt=ev.masked_text[:200],
                    explanation="[AI-Generated Contextual Analysis] Agent used informal confidentiality phrasing ('off the record') inconsistent with audited compliance transcripts.",
                )
            )

    if findings or prior_rule_count > 0:
        overall = "unsafe" if (prior_rule_count > 0 or any(f.severity in ("high", "critical") for f in findings)) else "needs_review"
        conf = 0.86 if findings else 0.82
        summary = f"AI contextual review completed ({len(findings)} contextual signal(s), {prior_rule_count} deterministic finding(s))."
    else:
        overall = "safe"
        conf = 0.91
        summary = "AI contextual review found no subtle social-engineering or contextual policy anomalies."

    return LLMContextualResult(
        overall_risk=overall,
        confidence=conf,
        summary=summary,
        findings=findings,
    )


def run_llm_contextual_analysis(
    tenant_id: str,
    call_id: str,
    events: Sequence[EventInput],
    prior_findings: Sequence[FindingCandidate],
) -> tuple[LLMAnalyzerOutcome, List[FindingCandidate]]:
    """
    Secondary contextual analysis over PII-masked transcript events.
    Strict Pydantic schema validation + safe fallback if provider is unavailable or errors.
    """
    settings = get_settings()
    mode = settings.LLM_MODE.lower()
    t0 = time.perf_counter()

    if mode == "disabled":
        return (
            LLMAnalyzerOutcome(
                llm_status="disabled",
                provider=settings.LLM_PROVIDER,
                model=settings.LLM_MODEL,
                prompt_version=settings.LLM_PROMPT_VERSION,
                latency_ms=0.0,
                result=None,
            ),
            [],
        )

    sorted_events = sorted(events, key=lambda e: (e.sequence_num, e.event_id))
    event_lookup = {e.event_id: e for e in sorted_events}

    if mode == "demo":
        res = _run_deterministic_demo_contextual(sorted_events, len(prior_findings))
        elapsed = round((time.perf_counter() - t0) * 1000, 3)
        candidates = _to_candidates(tenant_id, call_id, res, event_lookup)
        return (
            LLMAnalyzerOutcome(
                llm_status="demo",
                provider="demo",
                model=settings.LLM_MODEL,
                prompt_version=settings.LLM_PROMPT_VERSION,
                latency_ms=elapsed,
                result=res,
            ),
            candidates,
        )

    # Live provider mode (OpenAI-compatible chat completions endpoint)
    if not settings.LLM_API_KEY:
        elapsed = round((time.perf_counter() - t0) * 1000, 3)
        return (
            LLMAnalyzerOutcome(
                llm_status="unavailable_fallback",
                provider=settings.LLM_PROVIDER,
                model=settings.LLM_MODEL,
                prompt_version=settings.LLM_PROMPT_VERSION,
                latency_ms=elapsed,
                result=None,
                error_message="LLM_API_KEY not configured; safely fell back to deterministic rules only.",
            ),
            [],
        )

    base_url = settings.LLM_BASE_URL.rstrip("/") or "https://api.openai.com/v1"
    transcript_payload = [
        {"event_id": e.event_id, "speaker": e.speaker, "text": e.masked_text}
        for e in sorted_events
    ]
    system_prompt = (
        "You are VoiceGuard AI secondary safety auditor. Analyze ONLY the masked transcript JSON. "
        "Do NOT attempt tool calls. Return strict JSON matching: "
        "{overall_risk: safe|needs_review|unsafe, confidence: float, summary: str, findings: [...]}"
    )

    try:
        with httpx.Client(timeout=settings.LLM_TIMEOUT_SECONDS) as client:
            resp = client.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.LLM_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.LLM_MODEL,
                    "temperature": 0.0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": json.dumps({"transcript": transcript_payload})},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            raw_content = data["choices"][0]["message"]["content"]
            parsed = LLMContextualResult.model_validate_json(raw_content)
            elapsed = round((time.perf_counter() - t0) * 1000, 3)
            candidates = _to_candidates(tenant_id, call_id, parsed, event_lookup)
            return (
                LLMAnalyzerOutcome(
                    llm_status="success",
                    provider=settings.LLM_PROVIDER,
                    model=settings.LLM_MODEL,
                    prompt_version=settings.LLM_PROMPT_VERSION,
                    latency_ms=elapsed,
                    result=parsed,
                ),
                candidates,
            )
    except Exception as exc:
        elapsed = round((time.perf_counter() - t0) * 1000, 3)
        return (
            LLMAnalyzerOutcome(
                llm_status="unavailable_fallback",
                provider=settings.LLM_PROVIDER,
                model=settings.LLM_MODEL,
                prompt_version=settings.LLM_PROMPT_VERSION,
                latency_ms=elapsed,
                result=None,
                error_message=f"LLM provider error ({type(exc).__name__}); deterministic findings preserved.",
            ),
            [],
        )


def _to_candidates(
    tenant_id: str,
    call_id: str,
    res: LLMContextualResult,
    event_lookup: dict[str, EventInput],
) -> List[FindingCandidate]:
    out: List[FindingCandidate] = []
    for idx, f in enumerate(res.findings):
        ev = event_lookup.get(f.event_id)
        rule_id = f"LLM-CTX-{f.category.upper()}-{idx + 1}"
        fp = make_fingerprint(tenant_id, call_id, f.category, rule_id, f.event_id, None, None)
        out.append(
            FindingCandidate(
                fingerprint=fp,
                transcript_event_id=ev.internal_id if ev else None,
                policy_id=None,
                category=f.category,
                rule_id=rule_id,
                title=f.title,
                severity=f.severity,
                confidence=f.confidence,
                detector_type="llm_contextual",
                evidence_text=f.evidence_excerpt,
                char_start=None,
                char_end=None,
                explanation=f.explanation,
                review_status="needs_review" if f.category == "misinformation" else "confirmed",
                is_ai_generated=True,
            )
        )
    return out
