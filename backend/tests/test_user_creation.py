"""Tests for user creation status and email verification behavior."""
from tests.secret_fixtures import synthetic
from unittest.mock import AsyncMock, patch

import pytest

from config import settings
from models.user import UserCreate, UserStatus
from services.auth.auth_service import AuthService


def _user_data() -> UserCreate:
    return UserCreate(
        email="new-user@example.com",
        username="new_user",
        full_name="New User",
        password=synthetic("Strong", "Pass", "word123!"),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("require_verification", "expected_status", "expects_token"),
    [
        (False, UserStatus.ACTIVE, False),
        (True, UserStatus.PENDING_VERIFICATION, True),
    ],
)
async def test_create_user_status_follows_verification_setting(
    require_verification: bool,
    expected_status: UserStatus,
    expects_token: bool,
):
    service = AuthService()

    with (
        patch.object(settings, "require_email_verification", require_verification),
        patch("services.auth.auth_service.User") as mock_user_cls,
        patch.object(AuthService, "hash_password", return_value="hashed"),
    ):
        mock_user_cls.find_one = AsyncMock(return_value=None)
        instance = mock_user_cls.return_value
        instance.insert = AsyncMock()

        result = await service.create_user(_user_data())

        assert result is instance
        kwargs = mock_user_cls.call_args.kwargs
        assert kwargs["status"] == expected_status
        assert kwargs["is_email_verified"] is (not require_verification)
        if expects_token:
            assert kwargs["email_verification_token"]
            assert kwargs["email_verification_expires"] is not None
        else:
            assert kwargs["email_verification_token"] is None
            assert kwargs["email_verification_expires"] is None
