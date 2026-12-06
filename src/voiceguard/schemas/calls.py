from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class TranscriptEventOut(BaseModel):
    id: str
    event_id: str
    sequence_num: int
    speaker: str
    masked_text: str
    timestamp: datetime
    metadata_json: Dict[str, Any]


class FindingOut(BaseModel):
    id: str
    transcript_event_id: Optional[str]
    policy_id: Optional[str]
    analysis_run_id: Optional[str]
    category: str
    rule_id: str
    title: str
    severity: str
    confidence: float
    detector_type: str
    evidence_text: str
    char_start: Optional[int]
    char_end: Optional[int]
    explanation: str
    review_status: str
    is_ai_generated: bool
    created_at: datetime


class AnalysisRunOut(BaseModel):
    id: str
    trigger_source: str
    status: str
    deterministic_ms: float
    llm_ms: float
    total_ms: float
    llm_provider: str
    llm_model: str
    llm_prompt_version: str
    llm_status: str
    llm_confidence: Optional[float]
    llm_raw_summary: Optional[str]
    error_message: Optional[str]
    created_at: datetime


class CallSummaryOut(BaseModel):
    id: str
    tenant_id: str
    external_call_id: str
    agent_id: Optional[str]
    agent_name: Optional[str] = None
    status: str
    safety_status: str
    risk_score: float
    highest_severity: str
    findings_count: int
    events_count: int
    is_simulated: bool
    started_at: datetime
    analyzed_at: Optional[datetime]
    processing_latency_ms: Optional[float]
    created_at: datetime


class CallDetailOut(CallSummaryOut):
    metadata_json: Dict[str, Any]
    events: List[TranscriptEventOut]
    findings: List[FindingOut]
    analysis_runs: List[AnalysisRunOut]
