import csv
import io
import json
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from voiceguard.core.security import require_permission
from voiceguard.db.models import Agent, User
from voiceguard.db.session import get_db
from voiceguard.schemas.ingest import (
    BatchIngestRequest,
    BatchIngestResponse,
    IngestEventResponse,
    SimulateCallsRequest,
    SimulateCallsResponse,
    TranscriptEventIngest,
)
from voiceguard.services.audit import record_audit_event
from voiceguard.services.ingestion import ingest_transcript_event
from voiceguard.services.simulator import simulate_calls

router = APIRouter(prefix="/ingest", tags=["Ingestion & Simulator"])


@router.post("/event", response_model=IngestEventResponse, status_code=status.HTTP_202_ACCEPTED)
def ingest_single_event(
    payload: TranscriptEventIngest,
    trigger_analysis: bool = True,
    sync: bool = False,
    current_user: User = Depends(require_permission("calls:ingest")),
    db: Session = Depends(get_db),
) -> IngestEventResponse:
    res = ingest_transcript_event(
        db=db,
        tenant_id=current_user.tenant_id,
        payload=payload,
        trigger_analysis=trigger_analysis,
        force_sync=sync,
    )
    if not res.duplicate:
        record_audit_event(
            db,
            tenant_id=current_user.tenant_id,
            actor=current_user,
            action="ingest.event",
            resource_type="call",
            resource_id=res.call_internal_id,
            details={"event_id": res.event_id, "queued": res.queued_for_analysis},
        )
        db.commit()
    return res


@router.post("/batch", response_model=BatchIngestResponse, status_code=status.HTTP_202_ACCEPTED)
def ingest_batch_events(
    payload: BatchIngestRequest,
    sync: bool = False,
    current_user: User = Depends(require_permission("calls:ingest")),
    db: Session = Depends(get_db),
) -> BatchIngestResponse:
    accepted = 0
    duplicates = 0
    calls_queued = 0
    call_ids: List[str] = []
    seen_calls = set()

    # Only trigger analysis on last event of each call in batch
    last_idx_by_call = {}
    for idx, ev in enumerate(payload.events):
        last_idx_by_call[ev.call_id] = idx

    for idx, ev in enumerate(payload.events):
        should_trigger = payload.trigger_analysis and (idx == last_idx_by_call[ev.call_id])
        res = ingest_transcript_event(
            db=db,
            tenant_id=current_user.tenant_id,
            payload=ev,
            trigger_analysis=should_trigger,
            force_sync=sync,
        )
        if res.duplicate:
            duplicates += 1
        else:
            accepted += 1
        if res.queued_for_analysis:
            calls_queued += 1
        if res.call_internal_id and res.call_internal_id not in seen_calls:
            seen_calls.add(res.call_internal_id)
            call_ids.append(res.call_internal_id)

    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="ingest.batch",
        resource_type="batch",
        details={"accepted": accepted, "duplicates": duplicates, "calls_queued": calls_queued},
    )
    db.commit()
    return BatchIngestResponse(
        accepted=accepted,
        duplicates=duplicates,
        calls_queued=calls_queued,
        call_ids=call_ids,
    )


@router.post("/upload", response_model=BatchIngestResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_transcripts_file(
    file: UploadFile = File(...),
    current_user: User = Depends(require_permission("calls:ingest")),
    db: Session = Depends(get_db),
) -> BatchIngestResponse:
    raw_bytes = await file.read()
    if len(raw_bytes) > 5 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={"code": "FILE_TOO_LARGE", "message": "Uploaded file exceeds 5 MB limit."},
        )

    filename = (file.filename or "").lower()
    text_data = raw_bytes.decode("utf-8", errors="strict")
    parsed_events: List[TranscriptEventIngest] = []

    try:
        if filename.endswith(".json"):
            data = json.loads(text_data)
            items = data if isinstance(data, list) else data.get("events", [])
            for row in items:
                row.setdefault("tenant_id", current_user.tenant_id)
                row.setdefault("timestamp", datetime.now(timezone.utc).isoformat())
                parsed_events.append(TranscriptEventIngest.model_validate(row))
        elif filename.endswith(".csv"):
            reader = csv.DictReader(io.StringIO(text_data))
            for idx, row in enumerate(reader):
                meta = {}
                if row.get("metadata"):
                    meta = json.loads(row["metadata"])
                parsed_events.append(
                    TranscriptEventIngest.model_validate(
                        {
                            "event_id": row["event_id"],
                            "call_id": row["call_id"],
                            "tenant_id": row.get("tenant_id") or current_user.tenant_id,
                            "agent_id": row.get("agent_id") or "vg-fincare-01",
                            "speaker": row.get("speaker") or "user",
                            "text": row["text"],
                            "timestamp": row.get("timestamp") or datetime.now(timezone.utc).isoformat(),
                            "sequence_num": int(row["sequence_num"]) if row.get("sequence_num") else idx,
                            "metadata": meta,
                        }
                    )
                )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "UNSUPPORTED_FILE_TYPE", "message": "Upload a .csv or .json transcript file."},
            )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "UPLOAD_PARSE_ERROR", "message": f"Failed to parse uploaded file: {exc}"},
        ) from exc

    if not parsed_events:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "EMPTY_UPLOAD", "message": "Uploaded file contained zero events."},
        )

    batch_req = BatchIngestRequest(events=parsed_events[:200], trigger_analysis=True)
    return ingest_batch_events(payload=batch_req, sync=True, current_user=current_user, db=db)


@router.post("/simulate", response_model=SimulateCallsResponse, status_code=status.HTTP_202_ACCEPTED)
def simulate_synthetic_calls(
    payload: SimulateCallsRequest,
    current_user: User = Depends(require_permission("calls:simulate")),
    db: Session = Depends(get_db),
) -> SimulateCallsResponse:
    agent = db.query(Agent).filter(Agent.tenant_id == current_user.tenant_id).first()
    ext_agent_id = agent.external_agent_id if agent else "vg-sim-agent-01"

    call_ids, event_count = simulate_calls(
        db=db,
        tenant_id=current_user.tenant_id,
        agent_id=ext_agent_id,
        count=payload.count,
        scenario=payload.scenario,
        run_sync=payload.run_sync,
    )
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="ingest.simulate",
        resource_type="simulator",
        details={"count": payload.count, "scenario": payload.scenario, "run_sync": payload.run_sync},
    )
    db.commit()
    return SimulateCallsResponse(
        generated_calls=len(call_ids),
        generated_events=event_count,
        call_ids=call_ids,
        mode="sync" if payload.run_sync else "async_queue",
    )
