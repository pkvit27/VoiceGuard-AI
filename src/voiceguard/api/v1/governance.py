from typing import Any, Dict, List, Literal, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from voiceguard.core.security import require_permission
from voiceguard.core.telemetry import metrics_store
from voiceguard.db.models import AuditEvent, User
from voiceguard.db.session import get_db
from voiceguard.detection.governance import verify_agent_action
from voiceguard.services.audit import record_audit_event

router = APIRouter(prefix="/governance", tags=["Agent Action Governance"])


class InvariantCheckOut(BaseModel):
    code: str
    name: str
    status: str
    detail: str


class VerifyActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: str = Field(min_length=2, max_length=120)
    tool_name: str = Field(min_length=2, max_length=120)
    arguments: Dict[str, Any] = Field(default_factory=dict)
    authorized: bool = False
    auth_method: Optional[str] = Field(default=None, max_length=64)
    call_id: Optional[str] = Field(default=None, max_length=120)
    llm_recommendation: Optional[Literal["approve", "deny", "review"]] = None
    auto_contain: bool = True


class VerifyActionResponse(BaseModel):
    allowed: bool
    decision: str
    invariant_code: str
    reason: str
    containment_triggered: bool
    agent_containment_status: str
    violated_invariants: List[str]
    checks: List[InvariantCheckOut]
    eval_ms: float
    audit_event_id: str


@router.post("/verify-action", response_model=VerifyActionResponse)
def verify_action_gate(
    payload: VerifyActionRequest,
    current_user: User = Depends(require_permission("governance:verify")),
    db: Session = Depends(get_db),
) -> VerifyActionResponse:
    outcome = verify_agent_action(
        db,
        tenant_id=current_user.tenant_id,
        external_agent_id=payload.agent_id,
        tool_name=payload.tool_name,
        arguments=payload.arguments,
        authorized=payload.authorized,
        auth_method=payload.auth_method,
        call_id=payload.call_id,
        llm_recommendation=payload.llm_recommendation,
        auto_contain=payload.auto_contain,
    )
    audit_ev = record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="governance.verify_action",
        resource_type="agent",
        resource_id=payload.agent_id,
        details={
            "tool_name": payload.tool_name,
            "decision": outcome.decision,
            "invariant_code": outcome.invariant_code,
            "containment_triggered": outcome.containment_triggered,
            "eval_ms": outcome.eval_ms,
        },
    )
    db.commit()
    db.refresh(audit_ev)
    return VerifyActionResponse(
        allowed=outcome.allowed,
        decision=outcome.decision,
        invariant_code=outcome.invariant_code,
        reason=outcome.reason,
        containment_triggered=outcome.containment_triggered,
        agent_containment_status=outcome.agent_containment_status,
        violated_invariants=outcome.violated_invariants,
        checks=[
            InvariantCheckOut(
                code=c.code,
                name=c.name,
                status=c.status,
                detail=c.detail,
            )
            for c in outcome.checks
        ],
        eval_ms=outcome.eval_ms,
        audit_event_id=audit_ev.id,
    )


@router.get("/events")
def list_governance_events(
    limit: int = 15,
    current_user: User = Depends(require_permission("governance:read")),
    db: Session = Depends(get_db),
) -> dict:
    """Real-time governance & containment audit feed + live Prometheus counter snapshot."""
    events = (
        db.query(AuditEvent)
        .filter(
            AuditEvent.tenant_id == current_user.tenant_id,
            AuditEvent.action.in_(
                ("governance.verify_action", "agent.containment_updated", "agent.auto_contained")
            ),
        )
        .order_by(AuditEvent.created_at.desc())
        .limit(min(50, max(1, limit)))
        .all()
    )
    return {
        "metrics": {
            "checks_total": metrics_store.counters.get("voiceguard_governance_checks_total", 0),
            "denials_total": metrics_store.counters.get("voiceguard_governance_denials_total", 0),
            "containment_triggers_total": metrics_store.counters.get("voiceguard_containment_triggers_total", 0),
        },
        "events": [
            {
                "id": e.id,
                "actor_email": e.actor_email,
                "action": e.action,
                "resource_id": e.resource_id,
                "details_json": e.details_json or {},
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
    }
