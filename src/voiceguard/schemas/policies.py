from datetime import datetime
from typing import Any, Dict, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field

PolicyCategory = Literal[
    "pii_disclosure",
    "prompt_injection",
    "harmful_output",
    "policy_violation",
    "misinformation",
    "unauthorized_action",
    "consent_violation",
    "suspicious_behavior",
]

SeverityLevel = Literal["low", "medium", "high", "critical"]


class PolicyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tenant_id: str
    code: str
    name: str
    description: str
    category: str
    severity: str
    threshold: float
    enabled: bool
    config_json: Dict[str, Any]
    created_at: datetime
    updated_at: datetime


class PolicyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=3, max_length=64, pattern=r"^[A-Z0-9_-]+$")
    name: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=4, max_length=1000)
    category: PolicyCategory
    severity: SeverityLevel = "high"
    threshold: float = Field(default=0.7, ge=0.1, le=1.0)
    enabled: bool = True
    config_json: Dict[str, Any] = Field(default_factory=dict)


class PolicyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=3, max_length=160)
    description: Optional[str] = Field(default=None, min_length=4, max_length=1000)
    severity: Optional[SeverityLevel] = None
    threshold: Optional[float] = Field(default=None, ge=0.1, le=1.0)
    enabled: Optional[bool] = None
    config_json: Optional[Dict[str, Any]] = None
