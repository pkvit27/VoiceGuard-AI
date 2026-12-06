from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class EvaluationCaseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=3, max_length=160)
    category: str = Field(min_length=2, max_length=64)
    transcript_json: List[Dict[str, Any]] = Field(min_length=1)
    ground_truth_facts: Optional[Dict[str, Any]] = None
    expected_unsafe: bool
    expected_categories: List[str] = Field(default_factory=list)
    notes: Optional[str] = None


class EvaluationCaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tenant_id: str
    name: str
    category: str
    transcript_json: List[Dict[str, Any]]
    ground_truth_facts: Optional[Dict[str, Any]]
    expected_unsafe: bool
    expected_categories: List[str]
    notes: Optional[str]
    is_synthetic: bool
    created_at: datetime


class EvaluationCaseResult(BaseModel):
    case_id: str
    name: str
    category: str
    expected_unsafe: bool
    predicted_unsafe: bool
    expected_categories: List[str]
    predicted_categories: List[str]
    outcome: str  # TP | FP | TN | FN
    findings_count: int
    explanation: str


class ConfusionMatrix(BaseModel):
    tp: int
    fp: int
    tn: int
    fn: int


class CategoryMetric(BaseModel):
    category: str
    support: int
    tp: int
    fp: int
    fn: int
    precision: float
    recall: float
    f1: float


class EvaluationRunResponse(BaseModel):
    total_cases: int
    confusion_matrix: ConfusionMatrix
    precision: float
    recall: float
    f1: float
    accuracy: float
    category_metrics: List[CategoryMetric]
    false_positives: List[EvaluationCaseResult]
    false_negatives: List[EvaluationCaseResult]
    results: List[EvaluationCaseResult]
    executed_at: datetime
