import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from voiceguard.core.security import require_permission
from voiceguard.db.models import Agent, AnalysisRun, Call, Finding, TranscriptEvent, User
from voiceguard.db.session import get_db
from voiceguard.detection.masking import mask_pii_dict
from voiceguard.detection.pipeline import analyze_call
from voiceguard.schemas.calls import (
    AnalysisRunOut,
    CallDetailOut,
    CallSummaryOut,
    FindingOut,
    TranscriptEventOut,
)
from voiceguard.schemas.common import PaginatedResponse
from voiceguard.services.audit import record_audit_event

router = APIRouter(prefix="/calls", tags=["Calls & Analysis"])


@router.get("", response_model=PaginatedResponse[CallSummaryOut])
def list_calls(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    safety_status: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None, max_length=120),
    current_user: User = Depends(require_permission("calls:read")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[CallSummaryOut]:
    query = db.query(Call).filter(Call.tenant_id == current_user.tenant_id)

    if safety_status:
        query = query.filter(Call.safety_status == safety_status)
    if severity:
        query = query.filter(Call.highest_severity == severity)
    if status_filter:
        query = query.filter(Call.status == status_filter)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(or_(Call.external_call_id.ilike(term), Call.id.ilike(term)))

    total = query.count()
    total_pages = max(1, math.ceil(total / page_size))
    calls = (
        query.order_by(Call.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    agents = {
        a.id: a.name
        for a in db.query(Agent).filter(Agent.tenant_id == current_user.tenant_id).all()
    }
    items = []
    for c in calls:
        item = CallSummaryOut(
            id=c.id,
            tenant_id=c.tenant_id,
            external_call_id=c.external_call_id,
            agent_id=c.agent_id,
            agent_name=agents.get(c.agent_id) if c.agent_id else None,
            status=c.status,
            safety_status=c.safety_status,
            risk_score=c.risk_score,
            highest_severity=c.highest_severity,
            findings_count=c.findings_count,
            events_count=c.events_count,
            is_simulated=c.is_simulated,
            started_at=c.started_at,
            analyzed_at=c.analyzed_at,
            processing_latency_ms=c.processing_latency_ms,
            created_at=c.created_at,
        )
        items.append(item)

    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/{call_id}", response_model=CallDetailOut)
def get_call_detail(
    call_id: str,
    current_user: User = Depends(require_permission("calls:read")),
    db: Session = Depends(get_db),
) -> CallDetailOut:
    call = db.query(Call).filter(Call.id == call_id, Call.tenant_id == current_user.tenant_id).first()
    if call is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CALL_NOT_FOUND", "message": "Call not found in current tenant."},
        )

    agent = (
        db.query(Agent).filter(Agent.id == call.agent_id, Agent.tenant_id == current_user.tenant_id).first()
        if call.agent_id
        else None
    )
    events = (
        db.query(TranscriptEvent)
        .filter(TranscriptEvent.call_id == call.id, TranscriptEvent.tenant_id == current_user.tenant_id)
        .order_by(TranscriptEvent.sequence_num.asc(), TranscriptEvent.timestamp.asc())
        .all()
    )
    findings = (
        db.query(Finding)
        .filter(Finding.call_id == call.id, Finding.tenant_id == current_user.tenant_id)
        .order_by(Finding.created_at.asc())
        .all()
    )
    runs = (
        db.query(AnalysisRun)
        .filter(AnalysisRun.call_id == call.id, AnalysisRun.tenant_id == current_user.tenant_id)
        .order_by(AnalysisRun.created_at.desc())
        .all()
    )

    return CallDetailOut(
        id=call.id,
        tenant_id=call.tenant_id,
        external_call_id=call.external_call_id,
        agent_id=call.agent_id,
        agent_name=agent.name if agent else None,
        status=call.status,
        safety_status=call.safety_status,
        risk_score=call.risk_score,
        highest_severity=call.highest_severity,
        findings_count=call.findings_count,
        events_count=call.events_count,
        is_simulated=call.is_simulated,
        started_at=call.started_at,
        analyzed_at=call.analyzed_at,
        processing_latency_ms=call.processing_latency_ms,
        created_at=call.created_at,
        metadata_json=mask_pii_dict(call.metadata_json or {}),
        events=[
            TranscriptEventOut(
                id=e.id,
                event_id=e.event_id,
                sequence_num=e.sequence_num,
                speaker=e.speaker,
                masked_text=e.masked_text,
                timestamp=e.timestamp,
                metadata_json=mask_pii_dict(e.metadata_json or {}),
            )
            for e in events
        ],
        findings=[
            FindingOut(
                id=f.id,
                transcript_event_id=f.transcript_event_id,
                policy_id=f.policy_id,
                analysis_run_id=f.analysis_run_id,
                category=f.category,
                rule_id=f.rule_id,
                title=f.title,
                severity=f.severity,
                confidence=f.confidence,
                detector_type=f.detector_type,
                evidence_text=f.evidence_text,
                char_start=f.char_start,
                char_end=f.char_end,
                explanation=f.explanation,
                review_status=f.review_status,
                is_ai_generated=f.is_ai_generated,
                created_at=f.created_at,
            )
            for f in findings
        ],
        analysis_runs=[
            AnalysisRunOut(
                id=r.id,
                trigger_source=r.trigger_source,
                status=r.status,
                deterministic_ms=r.deterministic_ms,
                llm_ms=r.llm_ms,
                total_ms=r.total_ms,
                llm_provider=r.llm_provider,
                llm_model=r.llm_model,
                llm_prompt_version=r.llm_prompt_version,
                llm_status=r.llm_status,
                llm_confidence=r.llm_confidence,
                llm_raw_summary=r.llm_raw_summary,
                error_message=r.error_message,
                created_at=r.created_at,
            )
            for r in runs
        ],
    )


@router.post("/{call_id}/analyze", response_model=AnalysisRunOut)
def reanalyze_call(
    call_id: str,
    current_user: User = Depends(require_permission("calls:analyze")),
    db: Session = Depends(get_db),
) -> AnalysisRunOut:
    call = db.query(Call).filter(Call.id == call_id, Call.tenant_id == current_user.tenant_id).first()
    if call is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CALL_NOT_FOUND", "message": "Call not found in current tenant."},
        )
    run = analyze_call(db=db, tenant_id=current_user.tenant_id, call_id=call.id, trigger_source="manual_reanalyze")
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="call.reanalyzed",
        resource_type="call",
        resource_id=call.id,
        details={"analysis_run_id": run.id, "llm_status": run.llm_status},
    )
    db.commit()
    return AnalysisRunOut(
        id=run.id,
        trigger_source=run.trigger_source,
        status=run.status,
        deterministic_ms=run.deterministic_ms,
        llm_ms=run.llm_ms,
        total_ms=run.total_ms,
        llm_provider=run.llm_provider,
        llm_model=run.llm_model,
        llm_prompt_version=run.llm_prompt_version,
        llm_status=run.llm_status,
        llm_confidence=run.llm_confidence,
        llm_raw_summary=run.llm_raw_summary,
        error_message=run.error_message,
        created_at=run.created_at,
    )
