import math
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from voiceguard.core.security import require_permission
from voiceguard.db.models import AuditEvent, User
from voiceguard.db.session import get_db
from voiceguard.schemas.analytics import AuditEventOut
from voiceguard.schemas.common import PaginatedResponse

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])


@router.get("", response_model=PaginatedResponse[AuditEventOut])
def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    action: Optional[str] = Query(default=None),
    resource_type: Optional[str] = Query(default=None),
    current_user: User = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AuditEventOut]:
    query = db.query(AuditEvent).filter(AuditEvent.tenant_id == current_user.tenant_id)
    if action:
        query = query.filter(AuditEvent.action.ilike(f"%{action.strip()}%"))
    if resource_type:
        query = query.filter(AuditEvent.resource_type == resource_type)

    total = query.count()
    total_pages = max(1, math.ceil(total / page_size))
    events = (
        query.order_by(AuditEvent.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return PaginatedResponse(
        items=[
            AuditEventOut(
                id=e.id,
                tenant_id=e.tenant_id,
                actor_user_id=e.actor_user_id,
                actor_email=e.actor_email,
                actor_role=e.actor_role,
                action=e.action,
                resource_type=e.resource_type,
                resource_id=e.resource_id,
                details_json=e.details_json or {},
                ip_address=e.ip_address,
                created_at=e.created_at,
            )
            for e in events
        ],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
