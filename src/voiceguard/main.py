from contextlib import asynccontextmanager
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from voiceguard.api.v1.router import api_v1_router
from voiceguard.core.config import get_settings
from voiceguard.core.exceptions import (
    VoiceGuardError,
    http_exception_handler,
    validation_exception_handler,
    voiceguard_exception_handler,
)
from voiceguard.core.logging import configure_logging
from voiceguard.core.telemetry import metrics_store
from voiceguard.db.base import Base
from voiceguard.db.session import SessionLocal, engine
from voiceguard.services.seed import seed_initial_data
from voiceguard.workers.celery_app import get_queue_depth

logger = configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.validate_security_invariants()
    # Ensure schema exists if running directly without external migration step, then seed idempotently
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()
    logger.info("VoiceGuard AI API started env=%s llm_mode=%s", settings.APP_ENV, settings.LLM_MODE)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="VoiceGuard AI — Voice Agent Safety & Invariant Verification API",
        version="1.0.0",
        description="Continuously audits autonomous voice-agent conversations with deterministic invariants, Presidio PII redaction, and provider-abstracted contextual verification.",
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next):
        metrics_store.inc("voiceguard_http_requests_total")
        request.state.request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.get("/metrics", include_in_schema=False)
    def prometheus_metrics() -> PlainTextResponse:
        _, depth = get_queue_depth()
        return PlainTextResponse(metrics_store.render_prometheus(queue_depth=depth), media_type="text/plain")

    app.add_exception_handler(VoiceGuardError, voiceguard_exception_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)

    app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()
