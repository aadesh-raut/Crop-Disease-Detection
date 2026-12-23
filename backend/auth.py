import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Callable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import User, UserRole, VerificationStatus

logger = logging.getLogger(__name__)

_password_hash = PasswordHash.recommended()
_bearer_scheme = HTTPBearer(auto_error=False)

_PLACEHOLDER_SECRETS = {
    "",
    "replace-with-a-strong-random-secret-key",
    "changeme",
    "secret",
}
_EPHEMERAL_FALLBACK_SECRET: str | None = None


def get_jwt_secret_key() -> str:
    """Return configured JWT secret, or generate a process-local fallback with a warning."""
    global _EPHEMERAL_FALLBACK_SECRET
    env_secret = os.getenv("JWT_SECRET_KEY", "").strip()
    if env_secret not in _PLACEHOLDER_SECRETS:
        return env_secret

    if _EPHEMERAL_FALLBACK_SECRET is None:
        _EPHEMERAL_FALLBACK_SECRET = secrets.token_urlsafe(48)
        logger.warning(
            "JWT_SECRET_KEY is missing or still set to a placeholder. "
            "Using an ephemeral per-process secret; set JWT_SECRET_KEY in .env "
            "for persistent tokens across restarts."
        )
    return _EPHEMERAL_FALLBACK_SECRET


def get_jwt_algorithm() -> str:
    return os.getenv("JWT_ALGORITHM", "HS256").strip() or "HS256"


def get_jwt_expire_minutes() -> int:
    raw = os.getenv("JWT_EXPIRE_MINUTES", "60").strip()
    try:
        minutes = int(raw)
    except ValueError:
        minutes = 60
    return max(minutes, 1)


def hash_password(plain_password: str) -> str:
    """Hash a password using Argon2id."""
    return _password_hash.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    if not plain_password or not password_hash:
        return False
    return _password_hash.verify(plain_password, password_hash)


def create_access_token(user: User, expires_minutes: int | None = None) -> tuple[str, int]:
    """Create a signed JWT access token and return (token, expires_in_seconds)."""
    ttl_minutes = expires_minutes if expires_minutes is not None else get_jwt_expire_minutes()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=ttl_minutes)
    payload = {
        "sub": str(user.id),
        "role": user.role.value,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    token = jwt.encode(payload, get_jwt_secret_key(), algorithm=get_jwt_algorithm())
    return token, ttl_minutes * 60


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    try:
        payload = jwt.decode(
            token,
            get_jwt_secret_key(),
            algorithms=[get_jwt_algorithm()],
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if payload.get("type") != "access" or not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve and validate the currently authenticated active user."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_role = payload.get("role")
    if token_role != user.role.value:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token role no longer matches user account.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


def require_roles(*allowed_roles: UserRole) -> Callable[..., User]:
    """Dependency factory enforcing backend role-based access control."""
    allowed_set = set(allowed_roles)

    def _dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_set:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource.",
            )
        return current_user

    return _dependency


require_farmer = require_roles(UserRole.FARMER)
require_specialist_account = require_roles(UserRole.SPECIALIST)
require_admin = require_roles(UserRole.ADMIN)


def require_approved_specialist(
    current_user: User = Depends(require_specialist_account),
) -> User:
    """Allow specialist dashboard/case endpoints only after ADMIN approval."""
    profile = current_user.specialist_profile
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Specialist profile not found. Access denied.",
        )

    if profile.verification_status != VerificationStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Specialist account is not approved for dashboard access. "
                f"Current verification status: {profile.verification_status.value}."
            ),
        )

    return current_user
