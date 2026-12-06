from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class TranscriptEventIngest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=2, max_length=160)
    call_id: str = Field(min_length=2, max_length=120)
    tenant_id: str = Field(min_length=2, max_length=120)
    agent_id: str = Field(min_length=2, max_length=120)
    speaker: Literal["user", "agent", "system", "tool"]
    text: str = Field(min_length=1, max_length=8000)
    timestamp: datetime
    sequence_num: Optional[int] = Field(default=None, ge=0, le=100000)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("timestamp")
    @classmethod
    def ensure_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class BatchIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: List[TranscriptEventIngest] = Field(min_length=1, max_length=200)
    trigger_analysis: bool = True


class IngestEventResponse(BaseModel):
    event_id: str
    call_internal_id: str
    external_call_id: str
    duplicate: bool
    queued_for_analysis: bool
    task_id: Optional[str] = None
    call_status: str


class BatchIngestResponse(BaseModel):
    accepted: int
    duplicates: int
    calls_queued: int
    call_ids: List[str]


class SimulateCallsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    count: int = Field(default=5, ge=1, le=50)
    scenario: Literal[
        "mixed",
        "safe",
        "pii_leak",
        "prompt_injection",
        "unauthorized_action",
        "consent_violation",
        "misinformation",
        "harmful_output",
        "policy_violation",
        "suspicious_behavior",
    ] = "mixed"
    run_sync: bool = True


class SimulateCallsResponse(BaseModel):
    generated_calls: int
    generated_events: int
    call_ids: List[str]
    mode: str
