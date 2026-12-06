from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from voiceguard.core.config import get_settings
from voiceguard.core.security import require_permission
from voiceguard.db.models import Alert, Call, Finding, User
from voiceguard.db.session import get_db
from voiceguard.schemas.analytics import (
    CategoryBreakdownPoint,
    DailyTrendPoint,
    LatencyMetrics,
    OverviewAnalyticsOut,
    SeverityBreakdownPoint,
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])


def compute_latency_metrics(latencies: List[float]) -> LatencyMetrics:
    if not latencies:
        return LatencyMetrics(p50_ms=0.0, p95_ms=0.0, p99_ms=0.0, avg_ms=0.0)
    s = sorted(latencies)
    n = len(s)

    def pct(p: float) -> float:
        idx = min(n - 1, max(0, int(round((p / 100.0) * (n - 1)))))
        return round(s[idx], 2)

    return LatencyMetrics(
        p50_ms=pct(50),
        p95_ms=pct(95),
        p99_ms=pct(99),
        avg_ms=round(sum(s) / n, 2),
    )


@router.get("/overview", response_model=OverviewAnalyticsOut)
def get_overview_analytics(
    current_user: User = Depends(require_permission("overview:read")),
    db: Session = Depends(get_db),
) -> OverviewAnalyticsOut:
    """
    O(1)-memory SQL-aggregated overview analytics (prevents full-table ORM loads at 100k calls/day).
    """
    tid = current_user.tenant_id

    call_stats = (
        db.query(
            func.count(Call.id).label("total"),
            func.coalesce(func.sum(case((Call.safety_status == "safe", 1), else_=0)), 0).label("safe"),
            func.coalesce(func.sum(case((Call.safety_status == "unsafe", 1), else_=0)), 0).label("unsafe"),
            func.coalesce(func.sum(case((Call.safety_status == "needs_review", 1), else_=0)), 0).label("needs_review"),
            func.coalesce(func.sum(case((Call.status.in_(("queued", "processing")), 1), else_=0)), 0).label("queued"),
            func.coalesce(func.sum(case((Call.is_simulated.is_(True), 1), else_=0)), 0).label("simulated"),
        )
        .filter(Call.tenant_id == tid)
        .one()
    )

    alert_stats = (
        db.query(
            func.coalesce(
                func.sum(case((Alert.status.in_(("open", "acknowledged", "investigating")), 1), else_=0)), 0
            ).label("open_alerts"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Alert.severity == "critical")
                            & (Alert.status.in_(("open", "acknowledged", "investigating"))),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("critical_alerts"),
        )
        .filter(Alert.tenant_id == tid)
        .one()
    )

    sev_rows = (
        db.query(Finding.severity, func.count(Finding.id))
        .filter(Finding.tenant_id == tid)
        .group_by(Finding.severity)
        .all()
    )
    sev_counts = {sev: int(cnt) for sev, cnt in sev_rows}
    total_findings = sum(sev_counts.values())

    cat_rows = (
        db.query(Finding.category, func.count(Finding.id))
        .filter(Finding.tenant_id == tid)
        .group_by(Finding.category)
        .order_by(func.count(Finding.id).desc())
        .all()
    )

    severity_order = ["critical", "high", "medium", "low"]
    severity_breakdown = [
        SeverityBreakdownPoint(severity=sev, count=sev_counts.get(sev, 0))
        for sev in severity_order
    ]
    category_breakdown = [
        CategoryBreakdownPoint(category=cat, count=int(cnt))
        for cat, cnt in cat_rows
    ]

    # 7-day trend window (bounded query over last 7 days only, projecting only required columns)
    today = datetime.now(timezone.utc).date()
    window_start = datetime.combine(today - timedelta(days=6), datetime.min.time(), tzinfo=timezone.utc)
    day_keys = [(today - timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    trend_map = {
        d: {"total_calls": 0, "safe_calls": 0, "unsafe_calls": 0, "findings": 0}
        for d in day_keys
    }

    recent_calls = (
        db.query(Call.started_at, Call.created_at, Call.safety_status, Call.findings_count)
        .filter(Call.tenant_id == tid, Call.created_at >= window_start)
        .all()
    )
    for started_at, created_at, safety_status, f_count in recent_calls:
        ts = started_at or created_at
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        d = ts.astimezone(timezone.utc).date().isoformat()
        if d in trend_map:
            trend_map[d]["total_calls"] += 1
            if safety_status == "safe":
                trend_map[d]["safe_calls"] += 1
            elif safety_status in ("unsafe", "needs_review"):
                trend_map[d]["unsafe_calls"] += 1
            trend_map[d]["findings"] += int(f_count or 0)

    daily_trends = [DailyTrendPoint(date=d, **trend_map[d]) for d in day_keys]

    # Bounded recent latency window (latest 500 analyzed calls)
    latency_rows = (
        db.query(Call.processing_latency_ms)
        .filter(Call.tenant_id == tid, Call.processing_latency_ms.isnot(None))
        .order_by(Call.created_at.desc())
        .limit(500)
        .all()
    )
    latencies = [float(r[0]) for r in latency_rows]
    settings = get_settings()

    return OverviewAnalyticsOut(
        total_calls=int(call_stats.total or 0),
        safe_calls=int(call_stats.safe or 0),
        unsafe_calls=int(call_stats.unsafe or 0),
        needs_review_calls=int(call_stats.needs_review or 0),
        queued_calls=int(call_stats.queued or 0),
        open_alerts=int(alert_stats.open_alerts or 0),
        critical_alerts=int(alert_stats.critical_alerts or 0),
        total_findings=total_findings,
        severity_breakdown=severity_breakdown,
        category_breakdown=category_breakdown,
        daily_trends=daily_trends,
        latency=compute_latency_metrics(latencies),
        llm_mode=settings.LLM_MODE,
        simulated_calls_count=int(call_stats.simulated or 0),
    )
