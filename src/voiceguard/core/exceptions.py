from datetime import datetime, timezone
from typing import Any, Dict, Optional
from fastapi import HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class VoiceGuardError(Exception):
    def __init__(
        self,
        message: str,
        error_code: str = "VOICEGUARD_ERROR",
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details or {}
        super().__init__(message)


class ImmutableAuditError(VoiceGuardError):
    def __init__(self, message: str = "Audit events are immutable and cannot be modified or deleted.") -> None:
        super().__init__(
            message=message,
            error_code="IMMUTABLE_AUDIT_VIOLATION",
            status_code=status.HTTP_403_FORBIDDEN,
        )


class QueueBackpressureError(VoiceGuardError):
    def __init__(self, queue_depth: int, max_depth: int) -> None:
        super().__init__(
            message=f"Ingestion queue backpressure active (depth={queue_depth}, max={max_depth}). Retry shortly.",
            error_code="QUEUE_BACKPRESSURE",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details={"queue_depth": queue_depth, "max_queue_depth": max_depth},
        )


def build_error_payload(
    error_code: str,
    message: str,
    details: Any = None,
    request_id: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "error": {
            "code": error_code,
            "message": message,
            "details": details,
            "request_id": request_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    }


async def voiceguard_exception_handler(request: Request, exc: VoiceGuardError) -> JSONResponse:
    req_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=exc.status_code,
        content=build_error_payload(exc.error_code, exc.message, exc.details, req_id),
    )


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    req_id = getattr(request.state, "request_id", None)
    detail = exc.detail
    if isinstance(detail, dict) and "code" in detail:
        code = str(detail["code"])
        msg = str(detail.get("message", "Request error"))
        extra = detail.get("details")
    else:
        code = f"HTTP_{exc.status_code}"
        msg = str(detail)
        extra = None
    return JSONResponse(
        status_code=exc.status_code,
        content=build_error_payload(code, msg, extra, req_id),
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    req_id = getattr(request.state, "request_id", None)
    safe_errors = []
    for err in exc.errors():
        safe_errors.append(
            {
                "loc": [str(p) for p in err.get("loc", [])],
                "msg": err.get("msg"),
                "type": err.get("type"),
            }
        )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=build_error_payload(
            "VALIDATION_ERROR",
            "Request payload failed strict schema validation.",
            safe_errors,
            req_id,
        ),
    )
