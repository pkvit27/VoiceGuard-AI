from datetime import datetime, timezone
import time
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from voiceguard.api.v1.analytics import compute_latency_metrics
from voiceguard.core.config import get_settings
from voiceguard.core.security import require_permission
from voiceguard.db.models import AnalysisRun, Agent, User
from voiceguard.db.session import get_db
from voiceguard.schemas.analytics import PerformanceMetricsOut
from voiceguard.services.audit import record_audit_event
from voiceguard.services.simulator import simulate_calls
from voiceguard.workers.celery_app import get_queue_depth

router = APIRouter(tags=["Performance & Load Testing"])

_LAST_BENCHMARK: Optional[Dict[str, Any]] = None


class LoadTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calls: int = Field(default=25, ge=5, le=100)
    run_sync: bool = True


@router.get("/metrics/performance", response_model=PerformanceMetricsOut)
def get_performance_metrics(
    current_user: User = Depends(require_permission("overview:read")),
    db: Session = Depends(get_db),
) -> PerformanceMetricsOut:
    settings = get_settings()
    redis_ok, depth = get_queue_depth()
    runs = (
        db.query(AnalysisRun)
        .filter(AnalysisRun.tenant_id == current_user.tenant_id)
        .order_by(AnalysisRun.created_at.desc())
        .limit(200)
        .all()
    )
    latencies = [float(r.total_ms) for r in runs if r.total_ms is not None]
    failed = sum(1 for r in runs if r.status == "failed")
    error_rate = round(failed / len(runs), 4) if runs else 0.0
    avg_ms = sum(latencies) / len(latencies) if latencies else 0.0
    measured_cps = round(1000.0 / avg_ms, 2) if avg_ms > 0 else 0.0

    return PerformanceMetricsOut(
        target_daily_calls=100000,
        target_calls_per_sec=1.16,
        redis_connected=redis_ok,
        queue_depth=depth,
        max_queue_depth=settings.MAX_QUEUE_DEPTH,
        backpressure_active=redis_ok and depth >= settings.MAX_QUEUE_DEPTH,
        recent_analyzed_count=len(runs),
        measured_throughput_cps=measured_cps,
        latency=compute_latency_metrics(latencies),
        error_rate=error_rate,
        worker_status="connected" if redis_ok else "eager_fallback",
        last_benchmark=_LAST_BENCHMARK,
    )


@router.post("/load-test/run")
def run_in_app_benchmark(
    payload: LoadTestRequest,
    current_user: User = Depends(require_permission("calls:simulate")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    global _LAST_BENCHMARK
    agent = db.query(Agent).filter(Agent.tenant_id == current_user.tenant_id).first()
    ext_agent_id = agent.external_agent_id if agent else "vg-bench-01"

    t0 = time.perf_counter()
    call_ids, total_events = simulate_calls(
        db=db,
        tenant_id=current_user.tenant_id,
        agent_id=ext_agent_id,
        count=payload.calls,
        scenario="mixed",
        run_sync=payload.run_sync,
    )
    elapsed_sec = max(0.001, time.perf_counter() - t0)

    runs = (
        db.query(AnalysisRun)
        .filter(AnalysisRun.tenant_id == current_user.tenant_id, AnalysisRun.call_id.in_(call_ids))
        .all()
        if call_ids
        else []
    )
    lat = compute_latency_metrics([float(r.total_ms) for r in runs])

    result = {
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "calls_submitted": len(call_ids),
        "events_ingested": total_events,
        "duration_sec": round(elapsed_sec, 3),
        "measured_calls_per_sec": round(len(call_ids) / elapsed_sec, 2),
        "projected_daily_capacity": int((len(call_ids) / elapsed_sec) * 86400),
        "latency": lat.model_dump(),
        "mode": "sync_pipeline" if payload.run_sync else "async_queue",
    }
    _LAST_BENCHMARK = result

    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="benchmark.executed",
        resource_type="performance",
        details=result,
    )
    db.commit()
    return result
