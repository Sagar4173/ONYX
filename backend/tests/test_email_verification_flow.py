"""Regression tests for the email verification lifecycle."""
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from starlette.requests import Request

from config import settings
from models.user import (
    EmailVerificationRequest,
    User,
    UserCreate,
    UserSession,
    UserStatus,
)
from routes.auth.email_verification import (
    ResendVerificationRequest,
    resend_verification_email,
    verify_email,
)
from services.auth.auth_service import auth_service
from utils.datetime_utils import utc_now


def _user(status=UserStatus.PENDING_VERIFICATION, verified=False, *, expires_in_hours=1):
    user = MagicMock()
    user.id = "user-1"
    user.email = "person@example.com"
    user.username = "person"
    user.status = status
    user.is_email_verified = verified
    user.email_verification_token = "token-1" if not verified else None
    user.email_verification_expires = (
        utc_now() + timedelta(hours=expires_in_hours) if expires_in_hours is not None else None
    )
    user.save = AsyncMock()
    return user


def _http_request():
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/auth/register",
            "headers": [],
            "query_string": b"",
            "client": ("127.0.0.1", 1234),
            "server": ("test", 80),
            "scheme": "http",
        }
    )


def _credentials():
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials="token-123")


class TestRegisterEmailVerification:
    @pytest.mark.asyncio
    async def test_register_is_rejected_when_verification_cannot_send_email(self):
        from routes.auth import registration

        user_data = UserCreate(
            email="new@example.com",
            username="new_user",
            full_name="New User",
            password="StrongPassword123!",
        )
        with (
            patch.object(settings, "allow_registration", True),
            patch.object(settings, "require_email_verification", True),
            patch.object(settings, "email_enabled", False),
            patch.object(auth_service, "create_user", new=AsyncMock()) as create,
        ):
            with pytest.raises(HTTPException) as exc_info:
                await registration.register_user(_http_request(), user_data, None)

        assert exc_info.value.status_code == 503
        assert "email verification is enabled" in exc_info.value.detail
        create.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_send_verification_email_reports_delivery_failure(self):
        with patch(
            "services.notifications.service.email_service.send_verification_email",
            new=AsyncMock(return_value=False),
        ):
            assert (
                await auth_service.send_verification_email(
                    "person@example.com", "token-1"
                )
                is False
            )


class TestVerifyEmailRoute:
    @pytest.mark.asyncio
    async def test_pending_user_is_activated(self):
        user = _user(UserStatus.PENDING_VERIFICATION, False)
        with patch(
            "routes.auth.email_verification.User.find_one",
            new=AsyncMock(return_value=user),
        ):
            response = await verify_email(EmailVerificationRequest(token="token-1"))

        assert "now active" in response["message"]
        assert user.is_email_verified is True
        assert user.status == UserStatus.ACTIVE
        assert user.email_verification_token is None
        assert user.email_verification_expires is None
        user.save.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_active_unverified_user_can_verify_legacy_account(self):
        user = _user(UserStatus.ACTIVE, False)
        with patch(
            "routes.auth.email_verification.User.find_one",
            new=AsyncMock(return_value=user),
        ):
            response = await verify_email(EmailVerificationRequest(token="token-1"))

        assert response["message"] == "Email verified successfully."
        assert user.is_email_verified is True
        assert user.status == UserStatus.ACTIVE
        assert user.email_verification_token is None
        user.save.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_already_verified_user_gets_idempotent_success(self):
        user = _user(UserStatus.ACTIVE, True, expires_in_hours=None)
        user.email_verification_token = "stale-token"
        with patch(
            "routes.auth.email_verification.User.find_one",
            new=AsyncMock(return_value=user),
        ):
            response = await verify_email(EmailVerificationRequest(token="token-1"))

        assert "already verified" in response["message"]
        assert user.email_verification_token is None
        user.save.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_expired_token_is_rejected(self):
        user = _user(UserStatus.PENDING_VERIFICATION, False, expires_in_hours=-1)
        with patch(
            "routes.auth.email_verification.User.find_one",
            new=AsyncMock(return_value=user),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await verify_email(EmailVerificationRequest(token="token-1"))

        assert exc_info.value.status_code == 400
        assert "expired" in exc_info.value.detail.lower()
        assert user.is_email_verified is False
        user.save.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_unknown_token_is_rejected(self):
        with patch(
            "routes.auth.email_verification.User.find_one",
            new=AsyncMock(return_value=None),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await verify_email(EmailVerificationRequest(token="gone"))

        assert exc_info.value.status_code == 400
        assert "Invalid or expired" in exc_info.value.detail


class TestResendVerificationRoute:
    @pytest.mark.asyncio
    async def test_active_legacy_user_is_healed_when_verification_disabled(self):
        user = _user(UserStatus.ACTIVE, False)
        with (
            patch.object(settings, "require_email_verification", False),
            patch.object(settings, "email_enabled", False),
            patch(
                "routes.auth.email_verification.User.find_one",
                new=AsyncMock(return_value=user),
            ),
            patch.object(
                auth_service, "send_verification_email", new=AsyncMock()
            ) as send,
        ):
            response = await resend_verification_email(
                ResendVerificationRequest(email="person@example.com"),
                None,
            )

        assert response["message"] == "Email is already verified"
        assert user.is_email_verified is True
        assert user.email_verification_token is None
        user.save.assert_awaited_once()
        send.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_pending_user_is_healed_when_verification_disabled(self):
        user = _user(UserStatus.PENDING_VERIFICATION, False)
        with (
            patch.object(settings, "require_email_verification", False),
            patch.object(settings, "email_enabled", False),
            patch(
                "routes.auth.email_verification.User.find_one",
                new=AsyncMock(return_value=user),
            ),
            patch.object(
                auth_service, "send_verification_email", new=AsyncMock()
            ) as send,
        ):
            response = await resend_verification_email(
                ResendVerificationRequest(email="person@example.com"),
                None,
            )

        assert response["message"] == "Email is already verified"
        assert user.is_email_verified is True
        assert user.status == UserStatus.ACTIVE
        assert user.email_verification_token is None
        user.save.assert_awaited_once()
        send.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_required_verification_fails_truthfully_without_email_config(self):
        user = _user(UserStatus.PENDING_VERIFICATION, False)
        with (
            patch.object(settings, "require_email_verification", True),
            patch.object(settings, "email_enabled", False),
            patch(
                "routes.auth.email_verification.User.find_one",
                new=AsyncMock(return_value=user),
            ),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await resend_verification_email(
                    ResendVerificationRequest(email="person@example.com"),
                    None,
                )

        assert exc_info.value.status_code == 503
        assert "not configured" in exc_info.value.detail.lower()
        user.save.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_delivery_failure_returns_503_instead_of_claiming_sent(self):
        user = _user(UserStatus.PENDING_VERIFICATION, False)
        with (
            patch.object(settings, "require_email_verification", True),
            patch.object(settings, "email_enabled", True),
            patch(
                "routes.auth.email_verification.User.find_one",
                new=AsyncMock(return_value=user),
            ),
            patch.object(
                auth_service,
                "send_verification_email",
                new=AsyncMock(return_value=False),
            ) as send,
        ):
            with pytest.raises(HTTPException) as exc_info:
                await resend_verification_email(
                    ResendVerificationRequest(email="person@example.com"),
                    None,
                )

        assert exc_info.value.status_code == 503
        assert "could not be sent" in exc_info.value.detail.lower()
        send.assert_awaited_once()
        assert user.email_verification_token
        user.save.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_successful_resend_rotates_token_and_sends(self):
        user = _user(UserStatus.PENDING_VERIFICATION, False)
        user.email_verification_token = "old-token"
        with (
            patch.object(settings, "require_email_verification", True),
            patch.object(settings, "email_enabled", True),
            patch(
                "routes.auth.email_verification.User.find_one",
                new=AsyncMock(return_value=user),
            ),
            patch.object(
                auth_service,
                "send_verification_email",
                new=AsyncMock(return_value=True),
            ) as send,
        ):
            response = await resend_verification_email(
                ResendVerificationRequest(email="person@example.com"),
                None,
            )

        assert response["message"] == "Verification email sent successfully"
        assert user.email_verification_token not in (None, "old-token")
        assert user.email_verification_expires is not None
        user.save.assert_awaited_once()
        send.assert_awaited_once_with(
            "person@example.com", user.email_verification_token
        )


class TestImplicitVerification:
    @pytest.mark.asyncio
    async def test_current_user_self_heals_when_verification_is_disabled(self):
        user = MagicMock(id="user-1", status=UserStatus.ACTIVE, is_email_verified=False)
        user.save = AsyncMock()
        session = MagicMock(save=AsyncMock())
        with (
            patch.object(settings, "require_email_verification", False),
            patch.object(
                auth_service, "verify_token", return_value={"sub": user.id}
            ),
            patch.object(User, "get", new=AsyncMock(return_value=user)),
            patch.object(UserSession, "find_one", new=AsyncMock(return_value=session)),
        ):
            result = await auth_service.get_current_user(_credentials())

        assert result is user
        assert user.is_email_verified is True
        user.save.assert_awaited_once()
        session.save.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_pending_current_user_is_activated_when_verification_is_disabled(self):
        user = MagicMock(
            id="user-2",
            status=UserStatus.PENDING_VERIFICATION,
            is_email_verified=False,
        )
        user.save = AsyncMock()
        session = MagicMock(save=AsyncMock())
        with (
            patch.object(settings, "require_email_verification", False),
            patch.object(
                auth_service, "verify_token", return_value={"sub": user.id}
            ),
            patch.object(User, "get", new=AsyncMock(return_value=user)),
            patch.object(UserSession, "find_one", new=AsyncMock(return_value=session)),
        ):
            result = await auth_service.get_current_user(_credentials())

        assert result is user
        assert user.is_email_verified is True
        assert user.status == UserStatus.ACTIVE
        user.save.assert_awaited_once()
        session.save.assert_awaited_once()
