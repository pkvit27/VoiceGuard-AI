from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from voiceguard.core.security import require_permission
from voiceguard.db.models import EvaluationCase, User
from voiceguard.db.session import get_db
from voiceguard.schemas.evaluation import EvaluationCaseCreate, EvaluationCaseOut, EvaluationRunResponse
from voiceguard.services.audit import record_audit_event
from voiceguard.services.evaluation import run_evaluation_suite

router = APIRouter(prefix="/evaluation", tags=["Evaluation Lab"])


@router.get("/cases", response_model=List[EvaluationCaseOut])
def list_evaluation_cases(
    current_user: User = Depends(require_permission("evaluation:read")),
    db: Session = Depends(get_db),
) -> List[EvaluationCaseOut]:
    cases = (
        db.query(EvaluationCase)
        .filter(EvaluationCase.tenant_id == current_user.tenant_id)
        .order_by(EvaluationCase.created_at.asc())
        .all()
    )
    return [EvaluationCaseOut.model_validate(c) for c in cases]


@router.post("/cases", response_model=EvaluationCaseOut, status_code=status.HTTP_201_CREATED)
def create_evaluation_case(
    payload: EvaluationCaseCreate,
    current_user: User = Depends(require_permission("evaluation:run")),
    db: Session = Depends(get_db),
) -> EvaluationCaseOut:
    case = EvaluationCase(
        tenant_id=current_user.tenant_id,
        name=payload.name,
        category=payload.category,
        transcript_json=payload.transcript_json,
        ground_truth_facts=payload.ground_truth_facts,
        expected_unsafe=payload.expected_unsafe,
        expected_categories=payload.expected_categories,
        notes=payload.notes,
        is_synthetic=True,
    )
    db.add(case)
    db.flush()
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="evaluation.case_created",
        resource_type="evaluation_case",
        resource_id=case.id,
        details={"name": case.name, "expected_unsafe": case.expected_unsafe},
    )
    db.commit()
    db.refresh(case)
    return EvaluationCaseOut.model_validate(case)


@router.post("/run", response_model=EvaluationRunResponse)
def execute_evaluation(
    current_user: User = Depends(require_permission("evaluation:run")),
    db: Session = Depends(get_db),
) -> EvaluationRunResponse:
    report = run_evaluation_suite(db=db, tenant_id=current_user.tenant_id)
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="evaluation.run",
        resource_type="evaluation_suite",
        details={
            "total_cases": report.total_cases,
            "precision": report.precision,
            "recall": report.recall,
            "f1": report.f1,
        },
    )
    db.commit()
    return report
