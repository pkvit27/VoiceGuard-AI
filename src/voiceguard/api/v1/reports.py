from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from voiceguard.core.security import require_permission
from voiceguard.db.models import User
from voiceguard.db.session import get_db
from voiceguard.services.audit import record_audit_event
from voiceguard.services.reports import generate_csv_report, generate_pdf_report

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("/export")
def export_report(
    format: Literal["csv", "pdf"] = Query(default="csv"),
    severity: Optional[str] = Query(default=None),
    safety_status: Optional[str] = Query(default=None),
    current_user: User = Depends(require_permission("reports:export")),
    db: Session = Depends(get_db),
) -> Response:
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="report.exported",
        resource_type="report",
        details={"format": format, "severity": severity, "safety_status": safety_status},
    )
    db.commit()

    if format == "csv":
        csv_body = generate_csv_report(
            db=db,
            tenant_id=current_user.tenant_id,
            severity=severity,
            safety_status=safety_status,
        )
        return Response(
            content=csv_body,
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="voiceguard_audit_report.csv"'},
        )

    pdf_bytes = generate_pdf_report(
        db=db,
        tenant_id=current_user.tenant_id,
        severity=severity,
        safety_status=safety_status,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="voiceguard_audit_report.pdf"'},
    )
