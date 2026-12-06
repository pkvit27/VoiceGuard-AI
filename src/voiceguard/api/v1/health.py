from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from voiceguard.core.config import get_settings
from voiceguard.db.session import get_db
from voiceguard.workers.celery_app import get_queue_depth

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    redis_ok, queue_depth = get_queue_depth()
    status_str = "healthy" if db_ok else "degraded"
    return {
        "status": status_str,
        "service": settings.APP_NAME,
        "version": "1.0.0",
        "database": "connected" if db_ok else "unreachable",
        "redis": "connected" if redis_ok else "unreachable",
        "queue_depth": queue_depth,
        "llm_mode": settings.LLM_MODE,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
