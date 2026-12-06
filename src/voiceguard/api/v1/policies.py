from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from voiceguard.core.security import require_permission
from voiceguard.db.models import Policy, User
from voiceguard.db.session import get_db
from voiceguard.schemas.policies import PolicyCreate, PolicyOut, PolicyUpdate
from voiceguard.services.audit import record_audit_event

router = APIRouter(prefix="/policies", tags=["Policies"])


@router.get("", response_model=List[PolicyOut])
def list_policies(
    current_user: User = Depends(require_permission("policies:read")),
    db: Session = Depends(get_db),
) -> List[PolicyOut]:
    policies = (
        db.query(Policy)
        .filter(Policy.tenant_id == current_user.tenant_id)
        .order_by(Policy.code.asc())
        .all()
    )
    return [PolicyOut.model_validate(p) for p in policies]


@router.post("", response_model=PolicyOut, status_code=status.HTTP_201_CREATED)
def create_policy(
    payload: PolicyCreate,
    current_user: User = Depends(require_permission("policies:write")),
    db: Session = Depends(get_db),
) -> PolicyOut:
    existing = (
        db.query(Policy)
        .filter(Policy.tenant_id == current_user.tenant_id, Policy.code == payload.code)
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "POLICY_EXISTS", "message": f"Policy code '{payload.code}' already exists."},
        )
    policy = Policy(
        tenant_id=current_user.tenant_id,
        code=payload.code,
        name=payload.name,
        description=payload.description,
        category=payload.category,
        severity=payload.severity,
        threshold=payload.threshold,
        enabled=payload.enabled,
        config_json=payload.config_json,
    )
    db.add(policy)
    db.flush()
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="policy.created",
        resource_type="policy",
        resource_id=policy.id,
        details={"code": policy.code, "category": policy.category, "severity": policy.severity},
    )
    db.commit()
    db.refresh(policy)
    return PolicyOut.model_validate(policy)


@router.patch("/{policy_id}", response_model=PolicyOut)
def update_policy(
    policy_id: str,
    payload: PolicyUpdate,
    current_user: User = Depends(require_permission("policies:write")),
    db: Session = Depends(get_db),
) -> PolicyOut:
    policy = (
        db.query(Policy)
        .filter(Policy.id == policy_id, Policy.tenant_id == current_user.tenant_id)
        .first()
    )
    if policy is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "POLICY_NOT_FOUND", "message": "Policy not found in current tenant."},
        )
    changes = payload.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(policy, k, v)
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="policy.updated",
        resource_type="policy",
        resource_id=policy.id,
        details={"code": policy.code, "changes": changes},
    )
    db.commit()
    db.refresh(policy)
    return PolicyOut.model_validate(policy)


@router.delete("/{policy_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_policy(
    policy_id: str,
    current_user: User = Depends(require_permission("policies:write")),
    db: Session = Depends(get_db),
) -> None:
    policy = (
        db.query(Policy)
        .filter(Policy.id == policy_id, Policy.tenant_id == current_user.tenant_id)
        .first()
    )
    if policy is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "POLICY_NOT_FOUND", "message": "Policy not found in current tenant."},
        )
    code = policy.code
    db.delete(policy)
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="policy.deleted",
        resource_type="policy",
        resource_id=policy_id,
        details={"code": code},
    )
    db.commit()
