"""API token authentication, scope, expiration, and IP allowlist tests."""
from tests.secret_fixtures import synthetic
import hashlib
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from starlette.requests import Request

from config import settings
from models.user import UserStatus
from services.auth.auth_service import auth_service
from utils.datetime_utils import utc_now


def _request(
    path: str,
    method: str = "GET",
    client_ip: str = "203.0.113.10",
    headers: dict[str, str] | None = None,
) -> Request:
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": method,
        "scheme": "https",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [
            (key.lower().encode(), value.encode())
            for key, value in (headers or {}).items()
        ],
        "client": (client_ip, 12345),
        "server": ("testserver", 443),
    }
    return Request(scope)


def _credentials(token: str = synthetic('onyx_', 'test_', 'token')) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def _token(**overrides) -> MagicMock:
    values = {
        "user_id": "user-1",
        "scopes": ["read:reports"],
        "allowed_ips": [],
        "expires_at": None,
        "is_active": True,
        "usage_count": 0,
        "last_used": None,
        "save": AsyncMock(),
    }
    values.update(overrides)
    token = MagicMock(**values)
    token.token_hash = hashlib.sha256(b"onyx_test_token").hexdigest()
    return token


def _user(**overrides) -> MagicMock:
    values = {"id": "user-1", "status": UserStatus.ACTIVE}
    values.update(overrides)
    return MagicMock(**values)


class TestApiTokenAuthentication:
    @pytest.mark.asyncio
    async def test_api_token_with_read_scope_can_read_reports(self):
        token = _token()
        user = _user()

        with (
            patch("services.auth.auth_service.APIToken.find_one", new=AsyncMock(return_value=token)),
            patch("services.auth.auth_service.User.get", new=AsyncMock(return_value=user)),
        ):
            result = await auth_service.get_current_user(
                _credentials(), _request("/api/reports")
            )

        assert result is user
        assert token.usage_count == 1
        token.save.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_api_token_cannot_write_with_read_only_scope(self):
        token = _token(scopes=["read:reports"])
        user = _user()

        with (
            patch("services.auth.auth_service.APIToken.find_one", new=AsyncMock(return_value=token)),
            patch("services.auth.auth_service.User.get", new=AsyncMock(return_value=user)),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await auth_service.get_current_user(
                    _credentials(), _request("/api/reports", method="POST")
                )

        assert exc_info.value.status_code == 403
        token.save.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_api_token_cannot_access_management_endpoints(self):
        token = _token(scopes=["read:reports", "write:reports"])
        user = _user()

        with (
            patch("services.auth.auth_service.APIToken.find_one", new=AsyncMock(return_value=token)),
            patch("services.auth.auth_service.User.get", new=AsyncMock(return_value=user)),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await auth_service.get_current_user(
                    _credentials(), _request("/api/users/me")
                )

        assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_api_token_without_scopes_is_rejected(self):
        token = _token(scopes=[])
        user = _user()

        with (
            patch("services.auth.auth_service.APIToken.find_one", new=AsyncMock(return_value=token)),
            patch("services.auth.auth_service.User.get", new=AsyncMock(return_value=user)),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await auth_service.get_current_user(
                    _credentials(), _request("/api/reports")
                )

        assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_expired_api_token_is_rejected(self):
        token = _token(expires_at=utc_now() - timedelta(minutes=1))
        user = _user()

        with (
            patch("services.auth.auth_service.APIToken.find_one", new=AsyncMock(return_value=token)),
            patch("services.auth.auth_service.User.get", new=AsyncMock(return_value=user)),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await auth_service.get_current_user(
                    _credentials(), _request("/api/reports")
                )

        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_inactive_api_token_is_rejected(self):
        with patch(
            "services.auth.auth_service.APIToken.find_one", new=AsyncMock(return_value=None)
        ):
            with pytest.raises(HTTPException) as exc_info:
                await auth_service.get_current_user(
                    _credentials(), _request("/api/reports")
                )

        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_inactive_user_is_rejected(self):
        token = _token()
        user = _user(status=UserStatus.SUSPENDED)

        with (
            patch("services.auth.auth_service.APIToken.find_one", new=AsyncMock(return_value=token)),
            patch("services.auth.auth_service.User.get", new=AsyncMock(return_value=user)),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await auth_service.get_current_user(
                    _credentials(), _request("/api/reports")
                )

        assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_ip_allowlist_exact_match(self):
        token = _token(allowed_ips=["203.0.113.10"])
        user = _user()

        with (
            patch("services.auth.auth_service.APIToken.find_one", new=AsyncMock(return_value=token)),
            patch("services.auth.auth_service.User.get", new=AsyncMock(return_value=user)),
        ):
            result = await auth_service.get_current_user(
                _credentials(), _request("/api/reports", client_ip="203.0.113.10")
            )

        assert result is user

    @pytest.mark.asyncio
    async def test_ip_allowlist_cidr_match(self):
        token = _token(allowed_ips=["203.0.113.0/24"])
        user = _user()

        with (
            patch("services.auth.auth_service.APIToken.find_one", new=AsyncMock(return_value=token)),
            patch("services.auth.auth_service.User.get", new=AsyncMock(return_value=user)),
        ):
            result = await auth_service.get_current_user(
                _credentials(), _request("/api/reports", client_ip="203.0.113.55")
            )

        assert result is user

    @pytest.mark.asyncio
    async def test_ip_allowlist_rejects_other_addresses(self):
        token = _token(allowed_ips=["198.51.100.0/24"])
        user = _user()

        with (
            patch("services.auth.auth_service.APIToken.find_one", new=AsyncMock(return_value=token)),
            patch("services.auth.auth_service.User.get", new=AsyncMock(return_value=user)),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await auth_service.get_current_user(
                    _credentials(), _request("/api/reports", client_ip="203.0.113.55")
                )

        assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_forwarded_header_is_ignored_when_proxy_trust_is_disabled(self):
        token = _token(allowed_ips=["203.0.113.10"])
        user = _user()

        with (
            patch.object(settings, "trust_proxy_headers", False),
            patch("services.auth.auth_service.APIToken.find_one", new=AsyncMock(return_value=token)),
            patch("services.auth.auth_service.User.get", new=AsyncMock(return_value=user)),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await auth_service.get_current_user(
                    _credentials(),
                    _request(
                        "/api/reports",
                        client_ip="10.0.0.5",
                        headers={"x-forwarded-for": "203.0.113.10"},
                    ),
                )

        assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_forwarded_header_uses_rightmost_proxy_appended_address(self):
        token = _token(allowed_ips=["203.0.113.10"])
        user = _user()

        with (
            patch.object(settings, "trust_proxy_headers", True),
            patch("services.auth.auth_service.APIToken.find_one", new=AsyncMock(return_value=token)),
            patch("services.auth.auth_service.User.get", new=AsyncMock(return_value=user)),
        ):
            result = await auth_service.get_current_user(
                _credentials(),
                _request(
                    "/api/reports",
                    client_ip="10.0.0.5",
                    headers={"x-forwarded-for": "1.2.3.4, 203.0.113.10"},
                ),
            )

        assert result is user

    @pytest.mark.asyncio
    async def test_forwarded_header_cannot_spoof_ip_allowlist_when_trusted(self):
        token = _token(allowed_ips=["1.2.3.4"])
        user = _user()

        with (
            patch.object(settings, "trust_proxy_headers", True),
            patch("services.auth.auth_service.APIToken.find_one", new=AsyncMock(return_value=token)),
            patch("services.auth.auth_service.User.get", new=AsyncMock(return_value=user)),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await auth_service.get_current_user(
                    _credentials(),
                    _request(
                        "/api/reports",
                        client_ip="10.0.0.5",
                        headers={"x-forwarded-for": "1.2.3.4, 203.0.113.10"},
                    ),
                )

        assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_jwt_tokens_still_use_session_path(self):
        user = _user()
        session = MagicMock(save=AsyncMock())

        with (
            patch.object(auth_service, "verify_token", return_value={"sub": user.id}),
            patch("services.auth.auth_service.User.get", new=AsyncMock(return_value=user)),
            patch("services.auth.auth_service.UserSession.find_one", new=AsyncMock(return_value=session)),
            patch("services.auth.auth_service.APIToken.find_one", new=AsyncMock()) as token_lookup,
        ):
            result = await auth_service.get_current_user(
                _credentials("header.payload.signature"), _request("/api/users/me")
            )

        assert result is user
        token_lookup.assert_not_awaited()
        session.save.assert_awaited_once()
