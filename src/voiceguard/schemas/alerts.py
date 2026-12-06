from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field

AlertStatus = Literal["open", "acknowledged", "investigating", "resolved", "false_positive"]


class AlertOut(BaseModel):
    id: str
    tenant_id: str
    call_id: str
    external_call_id: Optional[str] = None
    finding_id: str
    title: str
    category: str
    severity: str
    status: str
    assigned_to_user_id: Optional[str]
    evidence_text: Optional[str] = None
    explanation: Optional[str] = None
    confidence: Optional[float] = None
    is_ai_generated: bool = False
    investigation_notes: List[Dict[str, Any]]
    resolution_summary: Optional[str]
    created_at: datetime
    updated_at: datetime
    resolved_at: Optional[datetime]


class AlertUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Optional[AlertStatus] = None
    assigned_to_user_id: Optional[str] = None
    resolution_summary: Optional[str] = Field(default=None, max_length=1000)
    note: Optional[str] = Field(default=None, min_length=2, max_length=1500)


class InvestigationNoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_id: str
    note: str = Field(min_length=2, max_length=1500)
    next_status: Optional[AlertStatus] = None
