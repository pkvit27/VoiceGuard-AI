import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from voiceguard.core.security import require_permission
from voiceguard.db.base import utc_now
from voiceguard.db.models import Alert, Call, Finding, User
from voiceguard.db.session import get_db
from voiceguard.schemas.alerts import AlertOut, AlertUpdateRequest, InvestigationNoteRequest
from voiceguard.schemas.common import PaginatedResponse
from voiceguard.services.audit import record_audit_event

router = APIRouter(tags=["Alerts & Investigations"])


def _to_alert_out(a: Alert, call: Optional[Call], finding: Optional[Finding]) -> AlertOut:
    return AlertOut(
        id=a.id,
        tenant_id=a.tenant_id,
        call_id=a.call_id,
        external_call_id=call.external_call_id if call else None,
        finding_id=a.finding_id,
        title=a.title,
        category=a.category,
        severity=a.severity,
        status=a.status,
        assigned_to_user_id=a.assigned_to_user_id,
        evidence_text=finding.evidence_text if finding else None,
        explanation=finding.explanation if finding else None,
        confidence=finding.confidence if finding else None,
        is_ai_generated=finding.is_ai_generated if finding else False,
        investigation_notes=a.investigation_notes or [],
        resolution_summary=a.resolution_summary,
        created_at=a.created_at,
        updated_at=a.updated_at,
        resolved_at=a.resolved_at,
    )


@router.get("/alerts", response_model=PaginatedResponse[AlertOut])
def list_alerts(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    severity: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    current_user: User = Depends(require_permission("alerts:read")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AlertOut]:
    query = db.query(Alert).filter(Alert.tenant_id == current_user.tenant_id)
    if status_filter:
        query = query.filter(Alert.status == status_filter)
    if severity:
        query = query.filter(Alert.severity == severity)
    if category:
        query = query.filter(Alert.category == category)

    total = query.count()
    total_pages = max(1, math.ceil(total / page_size))
    alerts = (
        query.order_by(Alert.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    call_ids = {a.call_id for a in alerts}
    finding_ids = {a.finding_id for a in alerts}
    calls_map = (
        {c.id: c for c in db.query(Call).filter(Call.id.in_(call_ids), Call.tenant_id == current_user.tenant_id).all()}
        if call_ids
        else {}
    )
    findings_map = (
        {f.id: f for f in db.query(Finding).filter(Finding.id.in_(finding_ids), Finding.tenant_id == current_user.tenant_id).all()}
        if finding_ids
        else {}
    )

    return PaginatedResponse(
        items=[_to_alert_out(a, calls_map.get(a.call_id), findings_map.get(a.finding_id)) for a in alerts],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/alerts/{alert_id}", response_model=AlertOut)
def get_alert(
    alert_id: str,
    current_user: User = Depends(require_permission("alerts:read")),
    db: Session = Depends(get_db),
) -> AlertOut:
    alert = db.query(Alert).filter(Alert.id == alert_id, Alert.tenant_id == current_user.tenant_id).first()
    if alert is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ALERT_NOT_FOUND", "message": "Alert not found in current tenant."},
        )
    call = db.query(Call).filter(Call.id == alert.call_id, Call.tenant_id == current_user.tenant_id).first()
    finding = db.query(Finding).filter(Finding.id == alert.finding_id, Finding.tenant_id == current_user.tenant_id).first()
    return _to_alert_out(alert, call, finding)


@router.patch("/alerts/{alert_id}", response_model=AlertOut)
def update_alert(
    alert_id: str,
    payload: AlertUpdateRequest,
    current_user: User = Depends(require_permission("alerts:triage")),
    db: Session = Depends(get_db),
) -> AlertOut:
    alert = db.query(Alert).filter(Alert.id == alert_id, Alert.tenant_id == current_user.tenant_id).first()
    if alert is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ALERT_NOT_FOUND", "message": "Alert not found in current tenant."},
        )

    prev_status = alert.status
    if payload.status is not None:
        alert.status = payload.status
        if payload.status in ("resolved", "false_positive"):
            alert.resolved_at = utc_now()
        else:
            alert.resolved_at = None
    if payload.assigned_to_user_id is not None:
        assignee = (
            db.query(User)
            .filter(User.id == payload.assigned_to_user_id, User.tenant_id == current_user.tenant_id)
            .first()
        )
        if assignee is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_ASSIGNEE", "message": "Assignee must belong to the same tenant."},
            )
        alert.assigned_to_user_id = assignee.id
    if payload.resolution_summary is not None:
        alert.resolution_summary = payload.resolution_summary
    if payload.note:
        notes = list(alert.investigation_notes or [])
        notes.append(
            {
                "author_email": current_user.email,
                "note": payload.note,
                "status_change": f"{prev_status} -> {alert.status}",
                "created_at": utc_now().isoformat(),
            }
        )
        alert.investigation_notes = notes

    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="alert.updated",
        resource_type="alert",
        resource_id=alert.id,
        details={"prev_status": prev_status, "new_status": alert.status},
    )
    db.commit()
    db.refresh(alert)
    call = db.query(Call).filter(Call.id == alert.call_id, Call.tenant_id == current_user.tenant_id).first()
    finding = db.query(Finding).filter(Finding.id == alert.finding_id, Finding.tenant_id == current_user.tenant_id).first()
    return _to_alert_out(alert, call, finding)


@router.post("/investigations", response_model=AlertOut)
def add_investigation_note(
    payload: InvestigationNoteRequest,
    current_user: User = Depends(require_permission("alerts:triage")),
    db: Session = Depends(get_db),
) -> AlertOut:
    return update_alert(
        alert_id=payload.alert_id,
        payload=AlertUpdateRequest(status=payload.next_status, note=payload.note),
        current_user=current_user,
        db=db,
    )
