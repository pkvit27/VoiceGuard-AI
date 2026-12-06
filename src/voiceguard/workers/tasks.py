from voiceguard.core.config import get_settings
from voiceguard.core.logging import configure_logging
from voiceguard.db.models import AnalysisRun, Call
from voiceguard.db.session import SessionLocal
from voiceguard.detection.pipeline import analyze_call
from voiceguard.workers.celery_app import celery_app

logger = configure_logging()
settings = get_settings()


@celery_app.task(
    bind=True,
    name="voiceguard.analyze_call",
    max_retries=settings.CELERY_MAX_RETRIES,
    acks_late=True,
)
def analyze_call_task(self, tenant_id: str, call_id: str, trigger_source: str = "ingestion") -> dict:
    """
    Bounded-retry Celery task executing the two-stage safety analysis pipeline.
    Idempotent across retries via Finding fingerprints and unique Alert constraints.
    """
    db = SessionLocal()
    try:
        run = analyze_call(db=db, tenant_id=tenant_id, call_id=call_id, trigger_source=trigger_source)
        return {
            "status": run.status,
            "analysis_run_id": run.id,
            "call_id": call_id,
            "total_ms": run.total_ms,
        }
    except Exception as exc:
        db.rollback()
        retries = getattr(self.request, "retries", 0)
        max_retries = getattr(self, "max_retries", settings.CELERY_MAX_RETRIES)
        if retries < max_retries:
            countdown = min(30, 2 ** (retries + 1))
            logger.warning(
                "Retrying analyze_call_task call=%s attempt=%d/%d error=%s",
                call_id,
                retries + 1,
                max_retries,
                type(exc).__name__,
            )
            raise self.retry(exc=exc, countdown=countdown)

        # Final failure after bounded retries exhausted
        call = db.query(Call).filter(Call.id == call_id, Call.tenant_id == tenant_id).first()
        if call is not None:
            call.status = "failed"
            db.add(
                AnalysisRun(
                    tenant_id=tenant_id,
                    call_id=call.id,
                    trigger_source="retry",
                    status="failed",
                    deterministic_ms=0.0,
                    llm_ms=0.0,
                    total_ms=0.0,
                    llm_provider=settings.LLM_PROVIDER,
                    llm_model=settings.LLM_MODEL,
                    llm_prompt_version=settings.LLM_PROMPT_VERSION,
                    llm_status="disabled",
                    error_message=f"Exhausted {max_retries} retries: {type(exc).__name__}",
                )
            )
            db.commit()
        logger.error("analyze_call_task permanently failed call=%s error=%s", call_id, type(exc).__name__)
        raise
    finally:
        db.close()
