import logging
import secrets
from datetime import timedelta
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel

from config import is_email_delivery_configured, settings
from models.user import EmailVerificationRequest, User, UserRole, UserStatus
from services.auth.auth_service import auth_service
from services.notifications.templates.base_template import get_base_template
from utils.datetime_utils import utc_now
from utils.scrub import scrub_text

logger = logging.getLogger(__name__)

router = APIRouter()


class ResendVerificationRequest(BaseModel):
    email: str


@router.post("/verify-email")
async def verify_email(request: EmailVerificationRequest) -> Dict[str, Any]:
    from datetime import timezone

    user = await User.find_one({
        "email_verification_token": request.token
    })

    if user:
        if user.email_verification_expires:
            expires = user.email_verification_expires
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            if utc_now() > expires:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Verification link has expired. Please request a new verification email."
                )

        if user.is_email_verified:
            user.email_verification_token = None
            user.email_verification_expires = None
            await user.save()
            return {"message": "Email is already verified. Your account is active."}

        if user.status in (UserStatus.PENDING_VERIFICATION, UserStatus.ACTIVE):
            user.is_email_verified = True
            user.email_verification_token = None
            user.email_verification_expires = None
            if user.status == UserStatus.PENDING_VERIFICATION:
                user.status = UserStatus.ACTIVE
                message = "Email verified successfully. Your account is now active."
            else:
                message = "Email verified successfully."
            user.updated_at = utc_now()
            await user.save()
            try:
                await auth_service.send_welcome_email(
                    user.email,
                    user.username or user.email.split("@")[0],
                )
            except Exception as welcome_error:  # pragma: no cover - defensive
                logger.warning(
                    "Welcome email could not be sent after verification (%s)",
                    type(welcome_error).__name__,
                )
            return {"message": message}

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account verification failed. Please contact support."
        )

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Invalid or expired verification link. Please request a new verification email."
    )


@router.post("/resend-verification")
async def resend_verification_email(
    request_data: Optional[ResendVerificationRequest] = None,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(auth_service.optional_security)
):

    user = None

    if credentials and credentials.credentials:
        try:
            user = await auth_service.get_current_user_for_verification(credentials)
        except HTTPException:
            # Intentional fallback for this recoverable condition.
            pass

    if not user and request_data and request_data.email:
        user = await User.find_one({"email": request_data.email.lower()})
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No account found with this email address. Please check the email or create a new account."
            )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email is required for unauthenticated requests"
        )

    if user.is_email_verified:
        return {"message": "Email is already verified"}

    if not settings.require_email_verification and user.status in (
        UserStatus.ACTIVE,
        UserStatus.PENDING_VERIFICATION,
    ):
        # Verification is disabled for this workspace; heal legacy/pending
        # accounts created before is_email_verified was set automatically.
        user.is_email_verified = True
        user.status = UserStatus.ACTIVE
        user.email_verification_token = None
        user.email_verification_expires = None
        await user.save()
        return {"message": "Email is already verified"}

    if not is_email_delivery_configured(settings):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Email delivery is not configured on this server. Ask an "
                "administrator to configure SMTP or disable email verification."
            ),
        )

    user.email_verification_token = secrets.token_urlsafe(32)
    user.email_verification_expires = utc_now() + timedelta(hours=2)
    await user.save()

    sent = await auth_service.send_verification_email(
        user.email,
        user.email_verification_token
    )
    if not sent:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Verification email could not be sent. Check the server's "
                "email configuration or try again later."
            ),
        )

    return {"message": "Verification email sent successfully"}


@router.post("/test-email")
async def test_email_configuration(
    current_user: User = Depends(auth_service.get_current_user)
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrators can test email configuration"
        )

    try:
        from services.notifications.service import email_service

        connection_ok = await email_service.test_connection()
        if not connection_ok:
            return {
                "message": "Email connection test failed",
                "success": False,
                "error": "Could not connect to SMTP server"
            }

        timestamp = utc_now().isoformat()
        html_body = get_base_template(
            title="Email Configuration Test — ONYX",
            header_label="System test",
            header_subtitle="Email delivery is configured correctly.",
            content=f'''
            <h2 style="margin: 0 0 12px; font-family: Georgia, 'Iowan Old Style', 'Times New Roman', serif; font-size: 25px; line-height: 1.25; font-weight: 400; letter-spacing: -0.01em; color: #f4f1ea;">
                Email configuration test
            </h2>
            <p style="margin: 0 0 18px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 14px; line-height: 1.65; color: #b1ada2;">
                Your SMTP settings are working. This message confirms that ONYX can deliver account and security notifications.
            </p>
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin: 22px 0;">
                <tr>
                    <td style="padding: 18px 20px; background-color: #111314; border: 1px solid #232426; border-radius: 10px;">
                        <p style="margin: 0 0 6px; font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace; font-size: 9px; letter-spacing: 0.16em; text-transform: uppercase; color: #8b877c;">
                            Test performed at
                        </p>
                        <p style="margin: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 13px; color: #e9e7e1;">
                            {timestamp}
                        </p>
                    </td>
                </tr>
            </table>
            ''',
            footer_text="This is a configuration test sent from ONYX Security Intelligence Platform.",
        )
        success = await email_service.send_email(
            to_email=current_user.email,
            subject="Email configuration test — ONYX",
            html_body=html_body
        )

        if success:
            return {
                "message": f"Test email sent successfully to {current_user.email}",
                "success": True
            }
        else:
            return {
                "message": "Failed to send test email",
                "success": False
            }

    except Exception as e:
        logger.error(
            "Email configuration test failed: %s", scrub_text(str(e), limit=500)
        )
        return {
            "message": "Email test failed",
            "success": False,
            "error": "Email delivery failed. Check the server logs for details.",
        }
