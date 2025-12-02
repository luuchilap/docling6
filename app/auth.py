import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from passlib.context import CryptContext

from .database import (
    create_session,
    create_user,
    get_user_by_token,
    get_user_by_username,
    validate_session,
)


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security_scheme = HTTPBearer(auto_error=False)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def _session_ttl_hours() -> int:
    try:
        return int(os.getenv("SESSION_TTL_HOURS", "24"))
    except ValueError:
        return 24


def generate_token() -> str:
    """
    Generate a random token suitable for use as a bearer auth token.
    """
    return secrets.token_urlsafe(32)


def create_auth_session(user_id: int) -> Dict[str, Any]:
    """
    Create a new auth session for the given user and return token + expiry.
    """
    token = generate_token()
    expires_at_dt = _utcnow() + timedelta(hours=_session_ttl_hours())
    expires_at = expires_at_dt.isoformat()
    create_session(user_id=user_id, token=token, expires_at=expires_at)
    return {"token": token, "expires_at": expires_at}


def verify_token(token: str) -> Optional[Dict[str, Any]]:
    """
    Verify that a token corresponds to a valid, non-expired session.
    Returns the associated user dict if valid, otherwise None.
    """
    session = validate_session(token)
    if not session:
        return None
    user = get_user_by_token(token)
    return user


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
) -> Dict[str, Any]:
    """
    FastAPI dependency to get the current authenticated user.

    Expects: Authorization: Bearer <token>
    """
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    user = verify_token(token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def ensure_default_admin() -> None:
    """
    Create a default admin user if it does not already exist.
    Controlled via ADMIN_USERNAME / ADMIN_PASSWORD env vars.
    """
    username = os.getenv("ADMIN_USERNAME") or "admin"
    password = os.getenv("ADMIN_PASSWORD") or "changeme"

    existing = get_user_by_username(username)
    if existing:
        return

    password_hash = hash_password(password)
    create_user(username=username, password_hash=password_hash)


