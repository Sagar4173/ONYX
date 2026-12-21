from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app import app
from models.user import User, UserRole
from routes.dependencies import get_current_user
from services.integrations.github_oauth_client import (
    GitHubRateLimitError,
    GitHubUnavailableError,
)
from services.integrations.github_oauth_service import (
    GitHubDisconnectConfirmationRequired,
    GitHubOAuthNotConfigured,
    GitHubOAuthValidationError,
    GitHubReconnectRequired,
)
from utils.rate_limit import limiter


@pytest.fixture(autouse=True)
def _clear_overrides_and_limit():
    limiter.reset()
    yield
    app.dependency_overrides.clear()
    limiter.reset()


def _client(user_id="user-1", authenticated=True):
    app.dependency_overrides.clear()
    if authenticated:
        user = MagicMock(spec=User)
        user.id = user_id
        user.role = UserRole.DEVELOPER
        user.username = "tester"

        async def override():
            return user

        app.dependency_overrides[get_current_user] = override
    return TestClient(app, follow_redirects=False)


def _patched_service():
    service = MagicMock()
    return service, patch("routes.integrations_github._service", return_value=service)


def test_status_requires_authentication():
    response = _client(authenticated=False).get("/api/integrations/github/status")

    assert response.status_code in (401, 403)


def test_unconfigured_status_and_connect_return_safe_responses():
    service, patcher = _patched_service()
    service.get_status = AsyncMock(
        return_value={
            "configured": False,
            "state": "disconnected",
            "connection": None,
            "dependent_projects": [],
        }
    )
    service.start_connect = AsyncMock(side_effect=GitHubOAuthNotConfigured("secret details"))
    with patcher:
        client = _client()
        status_response = client.get("/api/integrations/github/status")
        connect_response = client.post("/api/integrations/github/connect", json={})

    assert status_response.status_code == 200
    assert status_response.json()["configured"] is False
    assert connect_response.status_code == 503
    assert "secret details" not in connect_response.text


def test_connect_returns_authorize_url_and_rejects_invalid_return_to():
    service, patcher = _patched_service()
    service.start_connect = AsyncMock(
        side_effect=[
            (
                "https://github.com/login/oauth/authorize?state=abc",
                "browser-nonce",
            ),
            GitHubOAuthValidationError("Invalid return path."),
        ]
    )
    with patcher:
        client = _client()
        ok = client.post("/api/integrations/github/connect", json={"return_to": "/settings?tab=api"})
        bad = client.post("/api/integrations/github/connect", json={"return_to": "https://evil.example"})

    assert ok.status_code == 200
    assert ok.json() == {"authorize_url": "https://github.com/login/oauth/authorize?state=abc"}
    assert ok.cookies.get("onyx_github_oauth") == "browser-nonce"
    set_cookie = ok.headers["set-cookie"]
    assert "HttpOnly" in set_cookie
    assert "Path=/api/integrations/github/callback" in set_cookie
    assert "samesite=lax" in set_cookie.lower()
    assert "onyx_github_oauth" not in bad.cookies
    service.start_connect.assert_any_await("user-1", "/settings?tab=api")
    assert bad.status_code == 422
    assert "Invalid return path." in bad.text


def test_callback_redirects_without_bearer_auth_and_appends_query():
    service, patcher = _patched_service()
    service.handle_callback = AsyncMock(return_value=("/settings?tab=api", "connected"))
    with patcher:
        response = _client(authenticated=False).get(
            "/api/integrations/github/callback",
            params={"code": "abc", "state": "raw"},
            cookies={"onyx_github_oauth": "browser-nonce"},
        )

    assert response.status_code == 302
    assert response.headers["location"] == "http://localhost:5173/settings?tab=api&github=connected"
    service.handle_callback.assert_awaited_once_with(
        "abc", "raw", None, "browser-nonce"
    )
    assert "onyx_github_oauth=" in response.headers["set-cookie"]
    assert "Max-Age=0" in response.headers["set-cookie"]


def test_callback_sanitizes_error_codes_and_unexpected_failures():
    service, patcher = _patched_service()
    service.handle_callback = AsyncMock(
        side_effect=[
            ("/projects/new", "state_invalid"),
            ("/settings?tab=api", "access_denied"),
            ("/projects/new", "raw-token-value"),
            RuntimeError("database exploded with token=abc"),
        ]
    )
    with patcher:
        client = _client(authenticated=False)
        state_invalid = client.get("/api/integrations/github/callback", params={"state": "bad"})
        denied = client.get("/api/integrations/github/callback", params={"error": "access_denied"})
        unknown = client.get("/api/integrations/github/callback", params={"code": "x"})
        crashed = client.get("/api/integrations/github/callback", params={"code": "x"})

    assert state_invalid.headers["location"].endswith("/projects/new?github=error&code=state_invalid")
    assert denied.headers["location"].endswith("/settings?tab=api&github=error&code=access_denied")
    assert unknown.headers["location"].endswith("/projects/new?github=error&code=exchange_failed")
    assert "raw-token-value" not in unknown.headers["location"]
    assert crashed.headers["location"].endswith("/projects/new?github=error&code=exchange_failed")
    assert "exploded" not in crashed.headers["location"]


def test_callback_ignores_invalid_return_path_from_service():
    service, patcher = _patched_service()
    service.handle_callback = AsyncMock(return_value=("https://evil.example/steal", "connected"))
    with patcher:
        response = _client(authenticated=False).get(
            "/api/integrations/github/callback",
            params={"code": "abc", "state": "raw"},
        )

    assert response.headers["location"] == "http://localhost:5173/projects/new?github=connected"


def test_repositories_returns_items_for_requested_page():
    service, patcher = _patched_service()
    service.list_repositories = AsyncMock(
        return_value={"items": [{"id": 1, "full_name": "acme/app"}], "page": 2, "has_more": True}
    )
    with patcher:
        response = _client().get("/api/integrations/github/repositories", params={"page": 2})

    assert response.status_code == 200
    assert response.json() == {
        "items": [{"id": 1, "full_name": "acme/app"}],
        "page": 2,
        "has_more": True,
    }
    service.list_repositories.assert_awaited_once_with("user-1", 2)


@pytest.mark.parametrize(
    ("error", "status_code"),
    [
        (GitHubReconnectRequired("Reconnect GitHub to continue."), 409),
        (GitHubRateLimitError("limit"), 429),
        (GitHubUnavailableError("down"), 503),
        (GitHubOAuthNotConfigured("missing config"), 503),
        (GitHubOAuthValidationError("Invalid return path."), 422),
    ],
)
def test_repositories_maps_errors_to_safe_status_codes(error, status_code):
    service, patcher = _patched_service()
    service.list_repositories = AsyncMock(side_effect=error)
    with patcher:
        response = _client().get("/api/integrations/github/repositories")

    assert response.status_code == status_code
    assert "missing config" not in response.text


def test_disconnect_requires_confirmation_for_dependent_projects():
    service, patcher = _patched_service()
    service.disconnect = AsyncMock(
        side_effect=[
            GitHubDisconnectConfirmationRequired([{"id": "p1", "name": "Web App"}]),
            {"disconnected": True, "remote_revoked": False},
        ]
    )
    with patcher:
        client = _client()
        conflict = client.post("/api/integrations/github/disconnect", json={"confirm": False})
        confirmed = client.post("/api/integrations/github/disconnect", json={"confirm": True})

    assert conflict.status_code == 409
    assert conflict.json() == {
        "detail": "Projects depend on this GitHub connection.",
        "code": "dependent_projects",
        "dependent_projects": [{"id": "p1", "name": "Web App"}],
    }
    assert confirmed.status_code == 200
    assert confirmed.json() == {"disconnected": True, "remote_revoked": False}
    service.disconnect.assert_any_await("user-1", False)
    service.disconnect.assert_any_await("user-1", True)


def test_connect_and_disconnect_are_rate_limited():
    service, patcher = _patched_service()
    service.start_connect = AsyncMock(
        return_value=(
            "https://github.com/login/oauth/authorize?state=x",
            "browser-nonce",
        )
    )
    service.disconnect = AsyncMock(return_value={"disconnected": False, "remote_revoked": False})
    with patcher:
        client = _client()
        for _ in range(10):
            assert client.post("/api/integrations/github/connect", json={}).status_code == 200
        eleventh_connect = client.post("/api/integrations/github/connect", json={})
        disconnect_statuses = [
            client.post("/api/integrations/github/disconnect", json={"confirm": False}).status_code
            for _ in range(6)
        ]

    assert eleventh_connect.status_code == 429
    assert disconnect_statuses[:-1] == [200] * 5
    assert disconnect_statuses[-1] == 429
