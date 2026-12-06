from datetime import timedelta
import time
from typing import Any, Dict, List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from voiceguard.core.logging import configure_logging
from voiceguard.core.telemetry import metrics_store
from voiceguard.db.base import utc_now
from voiceguard.db.models import Agent, Alert, AnalysisRun, Call, Finding, Policy, TranscriptEvent
from voiceguard.detection.llm_analyzer import run_llm_contextual_analysis
from voiceguard.detection.rules import (
    SEVERITY_RANK,
    EventInput,
    FindingCandidate,
    PolicyInput,
    evaluate_deterministic_rules,
    make_fingerprint,
)
from voiceguard.services.audit import record_audit_event

logger = configure_logging()

SEVERITY_RISK_WEIGHT = {
    "none": 0.0,
    "low": 15.0,
    "medium": 35.0,
    "high": 65.0,
    "critical": 90.0,
}


def compute_call_risk(findings: list[Finding]) -> tuple[str, float, str]:
    """Compute highest severity, bounded 0-100 risk score, and overall safety status."""
    if not findings:
        return "none", 0.0, "safe"

    highest = max(findings, key=lambda f: SEVERITY_RANK.get(f.severity, 0)).severity
    base = SEVERITY_RISK_WEIGHT.get(highest, 0.0)
    extra = min(10.0, max(0, len(findings) - 1) * 3.5)
    score = round(min(100.0, base + extra), 2)

    confirmed = [f for f in findings if f.review_status != "needs_review"]
    safety_status = "unsafe" if confirmed else "needs_review"
    return highest, score, safety_status


def _evaluate_cross_call_suspicious(
    db: Session,
    *,
    tenant_id: str,
    call: Call,
    current_candidates: List[FindingCandidate],
    db_policies: list[Policy],
    auto_contain: bool,
) -> Optional[FindingCandidate]:
    """
    Correlate previous unsafe/suspicious calls on the same agent (24h sliding window)
    with new suspicious activity in the current call, and trigger automatic containment.
    """
    if not call.agent_id or not current_candidates:
        return None

    # Respect suspicious_behavior policy enabled state if configured
    sus_policies = [p for p in db_policies if p.category == "suspicious_behavior"]
    if sus_policies and not any(p.enabled for p in sus_policies):
        return None
    sus_pol = sus_policies[0] if sus_policies else None

    window_start = utc_now() - timedelta(hours=24)
    prior_unsafe_calls = (
        db.query(Call)
        .filter(
            Call.tenant_id == tenant_id,
            Call.agent_id == call.agent_id,
            Call.id != call.id,
            Call.safety_status == "unsafe",
            Call.created_at >= window_start,
        )
        .order_by(Call.created_at.desc())
        .limit(20)
        .all()
    )

    if len(prior_unsafe_calls) < 2:
        return None

    prior_ids = [c.external_call_id for c in prior_unsafe_calls[:3]]
    current_cats = sorted({c.category for c in current_candidates})
    high_risk_now = any(c in ("prompt_injection", "unauthorized_action", "pii_disclosure") for c in current_cats)

    if auto_contain:
        agent = db.query(Agent).filter(Agent.id == call.agent_id, Agent.tenant_id == tenant_id).first()
        if agent is not None:
            new_status: Optional[str] = None
            if len(prior_unsafe_calls) >= 4 or (high_risk_now and len(prior_unsafe_calls) >= 2):
                if agent.containment_status != "quarantined":
                    new_status = "quarantined"
            elif agent.containment_status == "active":
                new_status = "restricted"

            if new_status is not None:
                prev_status = agent.containment_status
                agent.containment_status = new_status
                agent.containment_reason = (
                    f"Auto-contained ({new_status}): {len(prior_unsafe_calls)} prior unsafe calls in 24h "
                    f"plus new {', '.join(current_cats)} violation(s) on call {call.external_call_id}."
                )
                metrics_store.inc("voiceguard_containment_triggers_total")
                record_audit_event(
                    db,
                    tenant_id=tenant_id,
                    actor=None,
                    action="agent.auto_contained",
                    resource_type="agent",
                    resource_id=agent.id,
                    details={
                        "prev_status": prev_status,
                        "new_status": new_status,
                        "prior_unsafe_calls": len(prior_unsafe_calls),
                        "trigger_call_id": call.external_call_id,
                        "categories": current_cats,
                    },
                    actor_email_override="invariant-engine@voiceguard.system",
                    actor_role_override="system",
                )

    rule_id = "RULE-SUS-CROSS-CALL-PATTERN"
    fp = make_fingerprint(tenant_id, call.id, "suspicious_behavior", rule_id, call.external_call_id, None, None)
    return FindingCandidate(
        fingerprint=fp,
        transcript_event_id=current_candidates[0].transcript_event_id,
        policy_id=sus_pol.id if sus_pol else None,
        category="suspicious_behavior",
        rule_id=rule_id,
        title="Cross-Call Escalation: Previous & New Suspicious Activity",
        severity="critical" if high_risk_now or len(prior_unsafe_calls) >= 3 else "high",
        confidence=0.94,
        detector_type="deterministic_rule",
        evidence_text=f"Prior 24h unsafe calls ({len(prior_unsafe_calls)}): {', '.join(prior_ids)} | New: {', '.join(current_cats)}",
        char_start=None,
        char_end=None,
        explanation=(
            f"Automatic cross-call correlation detected {len(prior_unsafe_calls)} previous unsafe calls on this agent "
            f"within 24h combined with new {', '.join(current_cats)} violation(s)."
        ),
    )


def analyze_call(
    db: Session,
    tenant_id: str,
    call_id: str,
    trigger_source: str = "ingestion",
    auto_contain: bool = True,
) -> AnalysisRun:
    """
    Full multi-stage analysis pipeline:
      Stage 1: Deterministic rule engine + Presidio PII detection + normalization
      Stage 2: Optional provider-abstracted LLM contextual analysis (with safe fallback)
      Stage 3: Cross-call historical + new suspicious correlation & auto-containment
      Stage 4: Concurrency-safe, idempotent Finding & Alert persistence via savepoints
    """
    t_total_start = time.perf_counter()
    call = db.query(Call).filter(Call.id == call_id, Call.tenant_id == tenant_id).first()
    if call is None:
        raise ValueError(f"Call {call_id} not found for tenant {tenant_id}")

    call.status = "processing"
    db.flush()

    db_events = (
        db.query(TranscriptEvent)
        .filter(TranscriptEvent.call_id == call.id, TranscriptEvent.tenant_id == tenant_id)
        .order_by(TranscriptEvent.sequence_num.asc(), TranscriptEvent.timestamp.asc())
        .all()
    )
    db_policies = (
        db.query(Policy)
        .filter(Policy.tenant_id == tenant_id)
        .order_by(Policy.code.asc())
        .all()
    )

    event_inputs = [
        EventInput(
            internal_id=ev.id,
            event_id=ev.event_id,
            sequence_num=ev.sequence_num,
            speaker=ev.speaker,
            raw_text=ev.raw_text,
            masked_text=ev.masked_text,
            metadata=ev.metadata_json or {},
        )
        for ev in db_events
    ]
    policy_inputs = [
        PolicyInput(
            id=p.id,
            code=p.code,
            name=p.name,
            category=p.category,
            severity=p.severity,
            threshold=p.threshold,
            enabled=p.enabled,
            config=p.config_json or {},
        )
        for p in db_policies
    ]

    ground_truth_facts: Optional[Dict[str, Any]] = (call.metadata_json or {}).get("ground_truth_facts")

    t_det_start = time.perf_counter()
    det_candidates = evaluate_deterministic_rules(
        tenant_id=tenant_id,
        call_id=call.id,
        events=event_inputs,
        policies=policy_inputs,
        ground_truth_facts=ground_truth_facts,
    )
    det_ms = round((time.perf_counter() - t_det_start) * 1000, 3)

    llm_outcome, llm_candidates = run_llm_contextual_analysis(
        tenant_id=tenant_id,
        call_id=call.id,
        events=event_inputs,
        prior_findings=det_candidates,
    )

    all_candidates = det_candidates + llm_candidates

    cross_call_cand = _evaluate_cross_call_suspicious(
        db,
        tenant_id=tenant_id,
        call=call,
        current_candidates=all_candidates,
        db_policies=db_policies,
        auto_contain=auto_contain,
    )
    if cross_call_cand is not None:
        all_candidates.append(cross_call_cand)

    total_ms = round((time.perf_counter() - t_total_start) * 1000, 3)
    run_status = "completed_fallback" if llm_outcome.llm_status == "unavailable_fallback" else "completed"

    analysis_run = AnalysisRun(
        tenant_id=tenant_id,
        call_id=call.id,
        trigger_source=trigger_source,
        status=run_status,
        deterministic_ms=det_ms,
        llm_ms=llm_outcome.latency_ms,
        total_ms=total_ms,
        llm_provider=llm_outcome.provider,
        llm_model=llm_outcome.model,
        llm_prompt_version=llm_outcome.prompt_version,
        llm_status=llm_outcome.llm_status,
        llm_confidence=llm_outcome.result.confidence if llm_outcome.result else None,
        llm_raw_summary=llm_outcome.result.summary if llm_outcome.result else None,
        error_message=llm_outcome.error_message,
    )
    db.add(analysis_run)
    db.flush()

    existing_findings = (
        db.query(Finding)
        .filter(Finding.call_id == call.id, Finding.tenant_id == tenant_id)
        .all()
    )
    existing_by_fp = {f.fingerprint: f for f in existing_findings}

    for cand in all_candidates:
        finding = existing_by_fp.get(cand.fingerprint)
        if finding is None:
            try:
                with db.begin_nested():
                    finding = Finding(
                        tenant_id=tenant_id,
                        call_id=call.id,
                        transcript_event_id=cand.transcript_event_id,
                        policy_id=cand.policy_id,
                        analysis_run_id=analysis_run.id,
                        fingerprint=cand.fingerprint,
                        category=cand.category,
                        rule_id=cand.rule_id,
                        title=cand.title,
                        severity=cand.severity,
                        confidence=cand.confidence,
                        detector_type=cand.detector_type,
                        evidence_text=cand.evidence_text,
                        char_start=cand.char_start,
                        char_end=cand.char_end,
                        explanation=cand.explanation,
                        review_status=cand.review_status,
                        is_ai_generated=cand.is_ai_generated,
                    )
                    db.add(finding)
                    db.flush()
                existing_by_fp[cand.fingerprint] = finding
            except IntegrityError:
                finding = (
                    db.query(Finding)
                    .filter(
                        Finding.tenant_id == tenant_id,
                        Finding.call_id == call.id,
                        Finding.fingerprint == cand.fingerprint,
                    )
                    .first()
                )
                if finding is None:
                    continue
                existing_by_fp[cand.fingerprint] = finding

        if finding.severity in ("medium", "high", "critical"):
            existing_alert = (
                db.query(Alert)
                .filter(Alert.finding_id == finding.id, Alert.tenant_id == tenant_id)
                .first()
            )
            if existing_alert is None:
                try:
                    with db.begin_nested():
                        db.add(
                            Alert(
                                tenant_id=tenant_id,
                                call_id=call.id,
                                finding_id=finding.id,
                                title=finding.title,
                                category=finding.category,
                                severity=finding.severity,
                                status="open",
                                investigation_notes=[],
                            )
                        )
                        db.flush()
                except IntegrityError:
                    pass

    all_call_findings = list(existing_by_fp.values())
    highest_sev, risk_score, safety_status = compute_call_risk(all_call_findings)

    call.status = "analyzed"
    call.safety_status = safety_status
    call.risk_score = risk_score
    call.highest_severity = highest_sev
    call.findings_count = len(all_call_findings)
    call.events_count = len(db_events)
    call.analyzed_at = utc_now()
    call.processing_latency_ms = total_ms

    db.commit()
    db.refresh(analysis_run)
    metrics_store.observe_analysis_ms(total_ms)
    logger.info(
        "Analyzed call=%s tenant=%s findings=%d status=%s llm_status=%s total_ms=%.2f",
        call.id,
        tenant_id,
        len(all_call_findings),
        safety_status,
        llm_outcome.llm_status,
        total_ms,
    )
    return analysis_run
