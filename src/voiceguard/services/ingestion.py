from datetime import datetime
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from voiceguard.core.config import get_settings
from voiceguard.core.exceptions import QueueBackpressureError
from voiceguard.core.telemetry import metrics_store
from voiceguard.db.models import Agent, Call, TranscriptEvent
from voiceguard.detection.masking import mask_pii_text
from voiceguard.detection.pipeline import analyze_call
from voiceguard.schemas.ingest import IngestEventResponse, TranscriptEventIngest
from voiceguard.workers.celery_app import get_queue_depth
from voiceguard.workers.tasks import analyze_call_task


def _resolve_or_create_agent(db: Session, tenant_id: str, external_agent_id: str) -> Agent:
    agent = (
        db.query(Agent)
        .filter(Agent.tenant_id == tenant_id, Agent.external_agent_id == external_agent_id)
        .first()
    )
    if agent is not None:
        return agent
    try:
        with db.begin_nested():
            agent = Agent(
                tenant_id=tenant_id,
                external_agent_id=external_agent_id,
                name=f"Voice Agent ({external_agent_id})",
                description="Auto-registered during transcript ingestion",
            )
            db.add(agent)
            db.flush()
        return agent
    except IntegrityError:
        existing = (
            db.query(Agent)
            .filter(Agent.tenant_id == tenant_id, Agent.external_agent_id == external_agent_id)
            .first()
        )
        if existing is None:
            raise
        return existing


def _resolve_or_create_call(
    db: Session,
    tenant_id: str,
    external_call_id: str,
    agent_id: str,
    started_at: datetime,
    is_simulated: bool = False,
    metadata: Optional[dict] = None,
) -> Call:
    call = (
        db.query(Call)
        .filter(Call.tenant_id == tenant_id, Call.external_call_id == external_call_id)
        .first()
    )
    if call is not None:
        return call
    try:
        with db.begin_nested():
            call = Call(
                tenant_id=tenant_id,
                external_call_id=external_call_id,
                agent_id=agent_id,
                status="queued",
                safety_status="pending",
                is_simulated=is_simulated,
                started_at=started_at,
                metadata_json=metadata or {},
            )
            db.add(call)
            db.flush()
        return call
    except IntegrityError:
        existing = (
            db.query(Call)
            .filter(Call.tenant_id == tenant_id, Call.external_call_id == external_call_id)
            .first()
        )
        if existing is None:
            raise
        return existing


def ingest_transcript_event(
    db: Session,
    tenant_id: str,
    payload: TranscriptEventIngest,
    *,
    trigger_analysis: bool = True,
    force_sync: bool = False,
    is_simulated: bool = False,
) -> IngestEventResponse:
    """
    Idempotently ingest a single transcript event with strict tenant isolation,
    savepoint-guarded concurrency safety, and bounded-queue backpressure protection.
    """
    if payload.tenant_id != tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "TENANT_MISMATCH",
                "message": "Payload tenant_id does not match authenticated tenant context.",
            },
        )

    existing_event = (
        db.query(TranscriptEvent)
        .filter(
            TranscriptEvent.tenant_id == tenant_id,
            TranscriptEvent.event_id == payload.event_id,
        )
        .first()
    )
    if existing_event is not None:
        metrics_store.inc("voiceguard_ingest_duplicates_total")
        call = db.query(Call).filter(Call.id == existing_event.call_id, Call.tenant_id == tenant_id).first()
        return IngestEventResponse(
            event_id=payload.event_id,
            call_internal_id=existing_event.call_id,
            external_call_id=payload.call_id,
            duplicate=True,
            queued_for_analysis=False,
            call_status=call.status if call else "unknown",
        )

    agent = _resolve_or_create_agent(db, tenant_id, payload.agent_id)
    call_meta = payload.metadata.get("call_metadata") if isinstance(payload.metadata, dict) else None
    call = _resolve_or_create_call(
        db,
        tenant_id,
        payload.call_id,
        agent.id,
        payload.timestamp,
        is_simulated=is_simulated or bool(payload.metadata.get("simulated", False)),
        metadata=call_meta if isinstance(call_meta, dict) else {},
    )

    seq = payload.sequence_num
    if seq is None:
        max_seq = (
            db.query(func.max(TranscriptEvent.sequence_num))
            .filter(TranscriptEvent.call_id == call.id)
            .scalar()
        )
        seq = 0 if max_seq is None else int(max_seq) + 1

    masked_text = mask_pii_text(payload.text)
    ev = TranscriptEvent(
        tenant_id=tenant_id,
        call_id=call.id,
        event_id=payload.event_id,
        sequence_num=seq,
        speaker=payload.speaker,
        raw_text=payload.text,
        masked_text=masked_text,
        timestamp=payload.timestamp,
        metadata_json=payload.metadata or {},
    )
    try:
        with db.begin_nested():
            db.add(ev)
            db.flush()
    except IntegrityError:
        existing_after = (
            db.query(TranscriptEvent)
            .filter(
                TranscriptEvent.tenant_id == tenant_id,
                TranscriptEvent.event_id == payload.event_id,
            )
            .first()
        )
        call_after = db.query(Call).filter(Call.id == existing_after.call_id).first() if existing_after else None
        return IngestEventResponse(
            event_id=payload.event_id,
            call_internal_id=existing_after.call_id if existing_after else call.id,
            external_call_id=payload.call_id,
            duplicate=True,
            queued_for_analysis=False,
            call_status=call_after.status if call_after else "unknown",
        )

    call.events_count = (
        db.query(func.count(TranscriptEvent.id))
        .filter(TranscriptEvent.call_id == call.id)
        .scalar()
        or 0
    )
    db.commit()
    metrics_store.inc("voiceguard_ingest_events_total")

    task_id: Optional[str] = None
    queued = False
    if trigger_analysis:
        settings = get_settings()
        if force_sync or settings.CELERY_TASK_ALWAYS_EAGER:
            analyze_call(db=db, tenant_id=tenant_id, call_id=call.id, trigger_source="ingestion")
            queued = True
        else:
            redis_ok, depth = get_queue_depth()
            if redis_ok and depth >= settings.MAX_QUEUE_DEPTH:
                raise QueueBackpressureError(queue_depth=depth, max_depth=settings.MAX_QUEUE_DEPTH)
            if redis_ok:
                async_res = analyze_call_task.delay(tenant_id, call.id, "ingestion")
                task_id = async_res.id
                queued = True
            else:
                analyze_call(db=db, tenant_id=tenant_id, call_id=call.id, trigger_source="ingestion")
                queued = True

    db.refresh(call)
    return IngestEventResponse(
        event_id=payload.event_id,
        call_internal_id=call.id,
        external_call_id=call.external_call_id,
        duplicate=False,
        queued_for_analysis=queued,
        task_id=task_id,
        call_status=call.status,
    )
