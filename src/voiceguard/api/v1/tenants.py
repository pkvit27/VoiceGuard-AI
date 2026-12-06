from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from voiceguard.core.security import require_permission
from voiceguard.db.models import Tenant, User
from voiceguard.db.session import get_db
from voiceguard.schemas.auth import TenantOut

router = APIRouter(prefix="/tenants", tags=["Tenants"])


@router.get("/current", response_model=TenantOut)
def get_current_tenant(
    current_user: User = Depends(require_permission("settings:read")),
    db: Session = Depends(get_db),
) -> TenantOut:
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    return TenantOut.model_validate(tenant)
