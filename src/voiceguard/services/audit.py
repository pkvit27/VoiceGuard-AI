from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from voiceguard.core.logging import mask_sensitive_for_log
from voiceguard.db.models import AuditEvent, User


def _sanitize_details(data: Dict[str, Any]) -> Dict[str, Any]:
    cleaned: Dict[str, Any] = {}
    for k, v in data.items():
        if isinstance(v, str):
            cleaned[k] = mask_sensitive_for_log(v)
        elif isinstance(v, dict):
            cleaned[k] = _sanitize_details(v)
        else:
            cleaned[k] = v
    return cleaned


def record_audit_event(
    db: Session,
    *,
    tenant_id: str,
    actor: Optional[User],
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
    actor_email_override: Optional[str] = None,
    actor_role_override: Optional[str] = None,
) -> AuditEvent:
    """Append an immutable audit log entry (PII-masked)."""
    ev = AuditEvent(
        tenant_id=tenant_id,
        actor_user_id=actor.id if actor else None,
        actor_email=actor.email if actor else (actor_email_override or "system@voiceguard.local"),
        actor_role=actor.role if actor else (actor_role_override or "system"),
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details_json=_sanitize_details(details or {}),
        ip_address=ip_address,
    )
    db.add(ev)
    return ev
