from fastapi import APIRouter

from voiceguard.api.v1 import (
    agents,
    alerts,
    analytics,
    audit,
    auth,
    calls,
    evaluation,
    governance,
    health,
    ingest,
    metrics,
    policies,
    reports,
    tenants,
)

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(tenants.router)
api_v1_router.include_router(agents.router)
api_v1_router.include_router(ingest.router)
api_v1_router.include_router(calls.router)
api_v1_router.include_router(policies.router)
api_v1_router.include_router(alerts.router)
api_v1_router.include_router(audit.router)
api_v1_router.include_router(analytics.router)
api_v1_router.include_router(reports.router)
api_v1_router.include_router(evaluation.router)
api_v1_router.include_router(governance.router)
api_v1_router.include_router(metrics.router)
