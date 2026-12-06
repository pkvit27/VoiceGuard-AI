from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class DailyTrendPoint(BaseModel):
    date: str
    total_calls: int
    safe_calls: int
    unsafe_calls: int
    findings: int


class CategoryBreakdownPoint(BaseModel):
    category: str
    count: int


class SeverityBreakdownPoint(BaseModel):
    severity: str
    count: int


class LatencyMetrics(BaseModel):
    p50_ms: float
    p95_ms: float
    p99_ms: float
    avg_ms: float


class OverviewAnalyticsOut(BaseModel):
    total_calls: int
    safe_calls: int
    unsafe_calls: int
    needs_review_calls: int
    queued_calls: int
    open_alerts: int
    critical_alerts: int
    total_findings: int
    severity_breakdown: List[SeverityBreakdownPoint]
    category_breakdown: List[CategoryBreakdownPoint]
    daily_trends: List[DailyTrendPoint]
    latency: LatencyMetrics
    llm_mode: str
    simulated_calls_count: int


class AuditEventOut(BaseModel):
    id: str
    tenant_id: str
    actor_user_id: Optional[str]
    actor_email: str
    actor_role: str
    action: str
    resource_type: str
    resource_id: Optional[str]
    details_json: Dict[str, Any]
    ip_address: Optional[str]
    created_at: datetime


class PerformanceMetricsOut(BaseModel):
    target_daily_calls: int
    target_calls_per_sec: float
    redis_connected: bool
    queue_depth: int
    max_queue_depth: int
    backpressure_active: bool
    recent_analyzed_count: int
    measured_throughput_cps: float
    latency: LatencyMetrics
    error_rate: float
    worker_status: str
    last_benchmark: Optional[Dict[str, Any]] = None
