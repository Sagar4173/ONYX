import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import ValidationError

from config import is_email_delivery_configured, settings
from models.user import User, UserCreate, UserResponse, UserRole
from services.auth.auth_service import auth_service
from utils.error_handling import get_safe_error_detail
from utils.rate_limit import limiter

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/hour")
async def register_user(
    request: Request,
    user_data: UserCreate,
    current_user: Optional[User] = Depends(auth_service.get_optional_current_user)
):
    if not settings.allow_registration and not current_user:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Registration is disabled. Please contact an administrator."
        )

    if (
        settings.require_email_verification
        and not is_email_delivery_configured(settings)
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Registration is unavailable because email verification is "
                "enabled but email delivery is not configured. Contact an "
                "administrator."
            ),
        )

    if current_user:
        if current_user.role != UserRole.ADMIN and user_data.role != UserRole.VIEWER:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators can create users with elevated roles"
            )
        created_by = current_user.id
    else:
        user_data.role = UserRole.VIEWER
        created_by = None

    try:
        user = await auth_service.create_user(user_data, created_by)

        if user.email_verification_token:
            sent = await auth_service.send_verification_email(
                user.email, user.email_verification_token
            )
            if not sent:
                # Never leave an unverifiable pending account behind when
                # verification is mandatory: the user would be locked out and
                # unable to retry registration with the same address.
                try:
                    await user.delete()
                except Exception as rollback_error:  # pragma: no cover - defensive
                    logger.error(
                        "Failed to roll back pending account after verification "
                        "email failure (%s)",
                        type(rollback_error).__name__,
                    )
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=(
                        "We could not send your verification email, so your "
                        "account was not created. Email delivery is temporarily "
                        "unavailable; try again later or contact an administrator."
                    ),
                )

        # Only welcome accounts that are usable immediately. When email
        # verification is required, the welcome email is sent from the
        # verification route after the account becomes active.
        if not current_user and user.is_email_verified:
            await auth_service.send_welcome_email(
                user.email, user.username or user.email.split("@")[0]
            )

        return UserResponse(**user.dict())

    except HTTPException:
        raise
    except ValidationError as e:
        errors = []
        for error in e.errors():
            field = error['loc'][-1] if error['loc'] else 'field'
            message = error['msg']
            errors.append({"field": field, "message": message})
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"errors": errors}
        )
    except Exception as e:
        error_msg = str(e)
        if "must be at least" in error_msg or "must be less than" in error_msg:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error_msg
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=get_safe_error_detail(e)
        )
