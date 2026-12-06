from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import threading
import time
from typing import Callable, Dict, FrozenSet, List, Optional, Tuple
import uuid

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from voiceguard.core.config import get_settings
from voiceguard.db.base import utc_now
from voiceguard.db.models import ApiKey, RevokedToken, User
from voiceguard.db.session import get_db

bearer_scheme = HTTPBearer(auto_error=False)

VALID_ROLES = ("admin", "analyst", "viewer")

VIEWER_PERMISSIONS: FrozenSet[str] = frozenset({
    "overview:read",
    "calls:read",
    "alerts:read",
    "policies:read",
    "evaluation:read",
    "governance:read",
    "audit:read",
    "reports:export",
    "settings:read",
})

ANALYST_PERMISSIONS: FrozenSet[str] = VIEWER_PERMISSIONS | frozenset({
    "calls:ingest",
    "calls:analyze",
    "calls:simulate",
    "alerts:triage",
    "evaluation:run",
    "governance:verify",
    "governance:contain",
    "agents:create",
})

ADMIN_PERMISSIONS: FrozenSet[str] = ANALYST_PERMISSIONS | frozenset({
    "policies:write",
    "users:manage",
    "api_keys:manage",
})

ROLE_PERMISSIONS: Dict[str, FrozenSet[str]] = {
    "viewer": VIEWER_PERMISSIONS,
    "analyst": ANALYST_PERMISSIONS,
    "admin": ADMIN_PERMISSIONS,
}


def get_role_permissions(role: str) -> List[str]:
    return sorted(ROLE_PERMISSIONS.get(role, frozenset()))

# Thread-safe brute-force lockout tracker: email -> (fail_count, locked_until_epoch)
_LOGIN_LOCKOUT_LOCK = threading.Lock()
_FAILED_LOGINS: dict[str, tuple[int, float]] = {}
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 60


def check_login_lockout(email: str) -> None:
    key = email.lower().strip()
    now = time.time()
    with _LOGIN_LOCKOUT_LOCK:
        count, locked_until = _FAILED_LOGINS.get(key, (0, 0.0))
        if locked_until > now:
            remaining = int(locked_until - now) + 1
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "code": "ACCOUNT_TEMPORARILY_LOCKED",
                    "message": f"Too many failed login attempts. Try again in {remaining}s.",
                },
            )


def record_login_failure(email: str) -> None:
    key = email.lower().strip()
    now = time.time()
    with _LOGIN_LOCKOUT_LOCK:
        count, locked_until = _FAILED_LOGINS.get(key, (0, 0.0))
        if locked_until and locked_until <= now:
            count = 0
        count += 1
        new_lock = now + LOCKOUT_SECONDS if count >= MAX_FAILED_ATTEMPTS else 0.0
        _FAILED_LOGINS[key] = (count, new_lock)


def clear_login_failures(email: str) -> None:
    with _LOGIN_LOCKOUT_LOCK:
        _FAILED_LOGINS.pop(email.lower().strip(), None)


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=10)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key_material() -> Tuple[str, str, str]:
    """Return (raw_secret_key, key_prefix, sha256_hash)."""
    raw = f"vg_key_{secrets.token_urlsafe(32)}"
    prefix = raw[:14]
    return raw, prefix, hash_api_key(raw)


def create_access_token(user: User) -> Tuple[str, datetime]:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": user.id,
        "tenant_id": user.tenant_id,
        "role": user.role,
        "email": user.email,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, expires_at


def create_refresh_token(user: User) -> Tuple[str, datetime]:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=7)
    payload = {
        "sub": user.id,
        "tenant_id": user.tenant_id,
        "role": user.role,
        "email": user.email,
        "type": "refresh",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, expires_at


def decode_token(token: str, expected_type: str = "access") -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["exp", "sub", "tenant_id", "role"]},
        )
        if payload.get("type") != expected_type:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "INVALID_TOKEN_TYPE", "message": f"Expected '{expected_type}' token."},
            )
        return payload
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "TOKEN_EXPIRED", "message": "Authentication token has expired."},
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Invalid authentication token."},
        ) from exc


def decode_access_token(token: str) -> dict:
    return decode_token(token, expected_type="access")


def revoke_token_jti(db: Session, payload: dict) -> None:
    jti = payload.get("jti")
    exp = payload.get("exp")
    if not jti:
        return
    if db.query(RevokedToken).filter(RevokedToken.jti == jti).first() is None:
        exp_dt = datetime.fromtimestamp(exp, tz=timezone.utc) if exp else utc_now() + timedelta(days=1)
        db.add(RevokedToken(jti=jti, expires_at=exp_dt))


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> User:
    # Support scoped X-API-Key authentication for autonomous agents & CI pipelines
    if x_api_key:
        key_rec = (
            db.query(ApiKey)
            .filter(ApiKey.key_hash == hash_api_key(x_api_key), ApiKey.is_active.is_(True))
            .first()
        )
        if key_rec is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "INVALID_API_KEY", "message": "Invalid or revoked API key."},
            )
        now = utc_now()
        if key_rec.expires_at is not None:
            exp = key_rec.expires_at if key_rec.expires_at.tzinfo else key_rec.expires_at.replace(tzinfo=timezone.utc)
            if exp < now:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={"code": "EXPIRED_API_KEY", "message": "API key has expired."},
                )
        key_rec.last_used_at = now
        db.commit()
        # Resolve creator or synthesize principal bound strictly to key's tenant & role
        creator = (
            db.query(User)
            .filter(User.id == key_rec.created_by_user_id, User.tenant_id == key_rec.tenant_id)
            .first()
            if key_rec.created_by_user_id
            else None
        )
        return User(
            id=creator.id if creator else f"apikey:{key_rec.id}",
            tenant_id=key_rec.tenant_id,
            email=f"apikey+{key_rec.key_prefix}@voiceguard.service",
            full_name=f"API Key ({key_rec.name})",
            password_hash="",
            role=key_rec.role,
            is_active=True,
        )

    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTHENTICATION_REQUIRED", "message": "Bearer token or X-API-Key is required."},
        )

    payload = decode_access_token(credentials.credentials)
    jti = payload.get("jti")
    if jti and db.query(RevokedToken).filter(RevokedToken.jti == jti).first() is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "TOKEN_REVOKED", "message": "Session token has been revoked."},
        )

    user = (
        db.query(User)
        .filter(User.id == payload["sub"], User.tenant_id == payload["tenant_id"])
        .first()
    )
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "USER_INACTIVE_OR_MISSING", "message": "Authenticated user not found or inactive."},
        )
    return user


def _audit_rbac_denial(db: Session, user: User, request: Request, required: str) -> None:
    from voiceguard.services.audit import record_audit_event

    try:
        record_audit_event(
            db,
            tenant_id=user.tenant_id,
            actor=user,
            action="rbac.access_denied",
            resource_type="endpoint",
            resource_id=request.url.path,
            details={"method": request.method, "required": required, "actor_role": user.role},
            ip_address=request.client.host if request.client else None,
        )
        db.commit()
    except Exception:
        db.rollback()


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    def _dependency(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if current_user.role not in allowed_roles:
            _audit_rbac_denial(db, current_user, request, f"roles:{','.join(allowed_roles)}")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "INSUFFICIENT_ROLE",
                    "message": f"Role '{current_user.role}' is not authorized for this action. Required: {', '.join(allowed_roles)}.",
                },
            )
        return current_user

    return _dependency


def require_permission(permission: str) -> Callable[[User], User]:
    def _dependency(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        perms = ROLE_PERMISSIONS.get(current_user.role, frozenset())
        if permission not in perms:
            _audit_rbac_denial(db, current_user, request, permission)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "INSUFFICIENT_PERMISSION",
                    "message": f"Role '{current_user.role}' lacks permission '{permission}'.",
                    "details": {"required_permission": permission, "role": current_user.role},
                },
            )
        return current_user

    return _dependency
