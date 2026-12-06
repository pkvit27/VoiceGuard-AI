from datetime import timedelta
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from voiceguard.core.security import (
    ROLE_PERMISSIONS,
    bearer_scheme,
    check_login_lockout,
    clear_login_failures,
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_token,
    generate_api_key_material,
    get_current_user,
    get_role_permissions,
    hash_password,
    record_login_failure,
    require_permission,
    revoke_token_jti,
    verify_password,
)
from voiceguard.db.base import utc_now
from voiceguard.db.models import ApiKey, RevokedToken, Tenant, User
from voiceguard.db.session import get_db
from voiceguard.schemas.auth import (
    ApiKeyCreate,
    ApiKeyCreatedOut,
    ApiKeyOut,
    ChangePasswordRequest,
    LoginRequest,
    RefreshTokenRequest,
    TenantOut,
    TokenResponse,
    UserCreate,
    UserOut,
    UserUpdate,
)
from voiceguard.services.audit import record_audit_event

router = APIRouter(prefix="/auth", tags=["Authentication & Credentials"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    email_norm = payload.email.lower().strip()
    check_login_lockout(email_norm)

    user = db.query(User).filter(User.email == email_norm).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        record_login_failure(email_norm)
        if user is not None:
            record_audit_event(
                db,
                tenant_id=user.tenant_id,
                actor=None,
                action="auth.login_failed",
                resource_type="user",
                resource_id=user.id,
                details={"email": email_norm},
                ip_address=request.client.host if request.client else None,
                actor_email_override=email_norm,
                actor_role_override=user.role,
            )
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Invalid email or password."},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "USER_DISABLED", "message": "User account is disabled."},
        )
    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id, Tenant.is_active.is_(True)).first()
    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "TENANT_DISABLED", "message": "Tenant is inactive."},
        )

    clear_login_failures(email_norm)
    token, expires_at = create_access_token(user)
    refresh_tok, _ = create_refresh_token(user)
    record_audit_event(
        db,
        tenant_id=user.tenant_id,
        actor=user,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
        details={"role": user.role},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return TokenResponse(
        access_token=token,
        refresh_token=refresh_tok,
        expires_at=expires_at,
        user=UserOut.model_validate(user),
        tenant=TenantOut.model_validate(tenant),
        permissions=get_role_permissions(user.role),
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_session(payload: RefreshTokenRequest, db: Session = Depends(get_db)) -> TokenResponse:
    decoded = decode_token(payload.refresh_token, expected_type="refresh")
    jti = decoded.get("jti")
    if jti and db.query(RevokedToken).filter(RevokedToken.jti == jti).first() is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "REFRESH_TOKEN_REVOKED", "message": "Refresh token has been revoked."},
        )

    user = (
        db.query(User)
        .filter(User.id == decoded["sub"], User.tenant_id == decoded["tenant_id"], User.is_active.is_(True))
        .first()
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "USER_INACTIVE_OR_MISSING", "message": "User not found or inactive."},
        )
    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()

    # Rotate refresh token (revoke old refresh jti)
    revoke_token_jti(db, decoded)
    new_access, expires_at = create_access_token(user)
    new_refresh, _ = create_refresh_token(user)
    db.commit()
    return TokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        expires_at=expires_at,
        user=UserOut.model_validate(user),
        tenant=TenantOut.model_validate(tenant),
        permissions=get_role_permissions(user.role),
    )


@router.post("/logout")
def logout_session(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if credentials and credentials.credentials:
        try:
            payload = decode_access_token(credentials.credentials)
            revoke_token_jti(db, payload)
        except HTTPException:
            pass
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="auth.logout",
        resource_type="user",
        resource_id=current_user.id,
    )
    db.commit()
    return {"status": "revoked"}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if current_user.email.endswith("@voiceguard.service"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "SERVICE_ACCOUNT_UNSUPPORTED", "message": "API key principals cannot change passwords."},
        )
    db_user = db.query(User).filter(User.id == current_user.id, User.tenant_id == current_user.tenant_id).first()
    if db_user is None or not verify_password(payload.current_password, db_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_CURRENT_PASSWORD", "message": "Current password is incorrect."},
        )
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "PASSWORD_REUSE", "message": "New password must differ from current password."},
        )
    db_user.password_hash = hash_password(payload.new_password)
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="auth.password_changed",
        resource_type="user",
        resource_id=current_user.id,
    )
    db.commit()
    return {"status": "password_updated"}


@router.get("/me", response_model=dict)
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    return {
        "user": UserOut.model_validate(current_user),
        "tenant": TenantOut.model_validate(tenant) if tenant else None,
        "permissions": get_role_permissions(current_user.role),
    }


@router.get("/permissions", response_model=dict)
def get_rbac_matrix(current_user: User = Depends(get_current_user)) -> dict:
    """Return active user's role, granted permissions, and full platform RBAC matrix."""
    return {
        "active_role": current_user.role,
        "granted": get_role_permissions(current_user.role),
        "matrix": {role: sorted(perms) for role, perms in ROLE_PERMISSIONS.items()},
    }


@router.get("/users", response_model=List[UserOut])
def list_users(
    current_user: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
) -> List[UserOut]:
    users = (
        db.query(User)
        .filter(User.tenant_id == current_user.tenant_id)
        .order_by(User.created_at.asc())
        .all()
    )
    return [UserOut.model_validate(u) for u in users]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    current_user: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
) -> UserOut:
    existing = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "USER_EXISTS", "message": "A user with this email already exists."},
        )
    user = User(
        tenant_id=current_user.tenant_id,
        email=payload.email.lower().strip(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.flush()
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="user.created",
        resource_type="user",
        resource_id=user.id,
        details={"created_email": user.email, "assigned_role": user.role},
    )
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user_role_or_status(
    user_id: str,
    payload: UserUpdate,
    current_user: User = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
) -> UserOut:
    target = db.query(User).filter(User.id == user_id, User.tenant_id == current_user.tenant_id).first()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "message": "User not found in current tenant."},
        )
    if target.id == current_user.id:
        if payload.is_active is False or (payload.role is not None and payload.role != "admin"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "SELF_LOCKOUT_PREVENTED", "message": "Admin cannot disable or demote own account."},
            )
    changes = payload.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(target, k, v)
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="user.updated",
        resource_type="user",
        resource_id=target.id,
        details={"target_email": target.email, "changes": changes},
    )
    db.commit()
    db.refresh(target)
    return UserOut.model_validate(target)


@router.get("/api-keys", response_model=List[ApiKeyOut])
def list_api_keys(
    current_user: User = Depends(require_permission("api_keys:manage")),
    db: Session = Depends(get_db),
) -> List[ApiKeyOut]:
    keys = (
        db.query(ApiKey)
        .filter(ApiKey.tenant_id == current_user.tenant_id)
        .order_by(ApiKey.created_at.desc())
        .all()
    )
    return [ApiKeyOut.model_validate(k) for k in keys]


@router.post("/api-keys", response_model=ApiKeyCreatedOut, status_code=status.HTTP_201_CREATED)
def create_api_key(
    payload: ApiKeyCreate,
    current_user: User = Depends(require_permission("api_keys:manage")),
    db: Session = Depends(get_db),
) -> ApiKeyCreatedOut:
    raw_key, prefix, key_hash = generate_api_key_material()
    expires_at = utc_now() + timedelta(days=payload.expires_in_days) if payload.expires_in_days else None
    rec = ApiKey(
        tenant_id=current_user.tenant_id,
        created_by_user_id=current_user.id if not current_user.id.startswith("apikey:") else None,
        name=payload.name,
        key_prefix=prefix,
        key_hash=key_hash,
        role=payload.role,
        expires_at=expires_at,
    )
    db.add(rec)
    db.flush()
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="auth.api_key_created",
        resource_type="api_key",
        resource_id=rec.id,
        details={"name": rec.name, "role": rec.role, "prefix": prefix},
    )
    db.commit()
    db.refresh(rec)
    return ApiKeyCreatedOut(
        **ApiKeyOut.model_validate(rec).model_dump(),
        secret_key=raw_key,
    )


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(
    key_id: str,
    current_user: User = Depends(require_permission("api_keys:manage")),
    db: Session = Depends(get_db),
) -> None:
    rec = db.query(ApiKey).filter(ApiKey.id == key_id, ApiKey.tenant_id == current_user.tenant_id).first()
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "API_KEY_NOT_FOUND", "message": "API key not found in current tenant."},
        )
    rec.is_active = False
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        actor=current_user,
        action="auth.api_key_revoked",
        resource_type="api_key",
        resource_id=rec.id,
        details={"name": rec.name, "prefix": rec.key_prefix},
    )
    db.commit()
