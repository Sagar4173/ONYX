"""
Shared dependencies for ONYX route modules.
Consolidates authentication, authorization, and common utilities
to eliminate copy-pasted boilerplate across 10 route files.
"""
import logging
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from models.user import User, UserRole
from services.auth.auth_service import AuthService

logger = logging.getLogger(__name__)

security = HTTPBearer()
auth_service = AuthService()


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> User:
    """Get current authenticated user from a JWT or API token."""
    return await auth_service.get_current_user(credentials, request)


async def get_optional_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(HTTPBearer(auto_error=False)),
) -> Optional[User]:
    """Get current user if authenticated, None otherwise."""
    if credentials is None:
        return None
    return await auth_service.get_optional_current_user(credentials, request)


async def require_admin(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> User:
    """Require admin role for access."""
    user = await auth_service.get_current_user(credentials, request)
    if user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return user


def require_role(required_role: UserRole):
    """Factory: require a specific role for access."""
    async def _check_role(
        request: Request,
        credentials: HTTPAuthorizationCredentials = Depends(security),
    ) -> User:
        user = await auth_service.get_current_user(credentials, request)
        if user.role != required_role and user.role != UserRole.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"{required_role.value} role required",
            )
        return user
    return _check_role
