"""
Security module - JWT Authentication and Role Management
"""

from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel

from app.core.config import settings


class UserRole(str, Enum):
    """User roles for authorization."""

    ADMIN = "admin"
    ANALYST = "analyst"
    VIEWER = "viewer"


class TokenData(BaseModel):
    """JWT token payload."""

    sub: str  # user_id
    exp: datetime
    roles: List[UserRole] = []
    extra_metadata: Dict[str, Any] = {}


class User(BaseModel):
    """Authenticated user."""

    id: str
    email: Optional[str] = None
    roles: List[UserRole] = []
    extra_metadata: Dict[str, Any] = {}


def create_access_token(
    data: Dict[str, Any],
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create JWT access token."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        )

    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(
        to_encode,
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    return encoded_jwt


def decode_token(token: str) -> TokenData:
    """Decode and validate JWT token."""
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        return TokenData(**payload)
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from e


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer()),
) -> User:
    """Get current authenticated user from JWT token."""
    token_data = decode_token(credentials.credentials)

    return User(
        id=token_data.sub,
        roles=token_data.roles,
        extra_metadata=token_data.extra_metadata,
    )


def require_roles(allowed_roles: List[UserRole]):
    """Dependency to check if user has required role."""

    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if not any(role in allowed_roles for role in current_user.roles):
            if UserRole.ADMIN not in current_user.roles:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Insufficient permissions",
                )
        return current_user

    return role_checker


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Require admin role."""
    if UserRole.ADMIN not in current_user.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user


security = HTTPBearer()
