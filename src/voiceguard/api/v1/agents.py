from typing import List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from voiceguard.core.security import require_permission
from voiceguard.core.telemetry import metrics_store
from voiceguard.db.models import Agent, User
from voiceguard.db.session import get_db
from voiceguard.schemas.auth import AgentCreate, AgentOut
from voiceguard.services.audit import record_audit_event

router = APIRouter(prefix="/agents", tags=["Voice Agents"])


class ContainmentUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    containment_status: Literal["active", "restricted", "quarantined"]
    reason: Optional[str] = Field(default=None, max_length=500)


@router.get("", response_model=List[AgentOut])
def list_agents(
    current_user: User = Depends(require_permission("governance:read")),
    db: Session = Depends(get_db),
) -> List[AgentOut]:
    agents = (
        db.query(Agent)
        .filter(Agent.tenant_id == current_user.tenant_id)
        .order_by(Agent.created_at.asc())
        .all()
    )
    return [AgentOut.model_validate(a) for a in agents]


@router.post("", response_model=AgentOut, status_code=status.HTTP_201_CREATED)
def create_agent(
    payload: AgentCreate,
    current_user: User = Depends(require_permission("agents:create")),
    db: Session = Depends(get_db),
) -> AgentOut:
    existing = (
        db.query(Agent)
        .filter(
            Agent.tenant_id == current_user.tenant_id,
            Agent.external_agent_id == payload.external_agent_id,
        )
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "AGENT_EXISTS", "message": "Agent ID already exists in this tenant."},
        )
    agent = Agent(
        tenant_id=current_user.tenant_id,
        external_agent_id=payload.external_agent_id,
        name=payload.name,
        description=payload.description,
        voice_provider=payload.voice_provider,
        model_name=payload.model_name,
        risk_tier=payload.risk_tier,
    )
    db.add(agent)
    db.flush()
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="agent.created",
        resource_type="agent",
        resource_id=agent.id,
        details={"external_agent_id": agent.external_agent_id, "risk_tier": agent.risk_tier},
    )
    db.commit()
    db.refresh(agent)
    return AgentOut.model_validate(agent)


@router.patch("/{agent_id}/containment", response_model=AgentOut)
def update_agent_containment(
    agent_id: str,
    payload: ContainmentUpdateRequest,
    current_user: User = Depends(require_permission("governance:contain")),
    db: Session = Depends(get_db),
) -> AgentOut:
    agent = (
        db.query(Agent)
        .filter(
            Agent.tenant_id == current_user.tenant_id,
            (Agent.id == agent_id) | (Agent.external_agent_id == agent_id),
        )
        .first()
    )
    if agent is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found in current tenant."},
        )
    prev = agent.containment_status
    agent.containment_status = payload.containment_status
    agent.containment_reason = payload.reason
    if payload.containment_status in ("restricted", "quarantined"):
        metrics_store.inc("voiceguard_containment_triggers_total")

    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="agent.containment_updated",
        resource_type="agent",
        resource_id=agent.id,
        details={"prev": prev, "next": payload.containment_status, "reason": payload.reason},
    )
    db.commit()
    db.refresh(agent)
    return AgentOut.model_validate(agent)
