from tests.secret_fixtures import literal
from tests.secret_fixtures import synthetic

import base64
import hashlib
import logging
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from services.integrations.github_oauth_client import (
    GITHUB_AUTHORIZE_URL,
    GITHUB_SCOPES,
    GitHubAuthError,
    GitHubOAuthClient,
    GitHubRateLimitError,
    GitHubUnavailableError,
    build_authorize_url,
    create_pkce_pair,
)


def _client(handler):
    return GitHubOAuthClient(transport=httpx.MockTransport(handler))


def test_authorize_url_uses_fixed_host_pkce_and_scopes():
    verifier, challenge = create_pkce_pair()
    expected = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode("ascii")).digest()
    ).decode("ascii").rstrip("=")
    assert challenge == expected

    url = build_authorize_url(
        "client-123", "https://onyx.example.com/api/integrations/github/callback", "state-1", challenge
    )
    parsed = urlparse(url)
    query = parse_qs(parsed.query)

    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == GITHUB_AUTHORIZE_URL
    assert query["client_id"] == ["client-123"]
    assert query["scope"] == [GITHUB_SCOPES]
    assert query["state"] == ["state-1"]
    assert query["code_challenge"] == [challenge]
    assert query["code_challenge_method"] == ["S256"]


@pytest.mark.asyncio
async def test_exchange_code_returns_token_and_parses_scopes():
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        captured["body"] = parse_qs(request.content.decode())
        captured["accept"] = request.headers.get("accept")
        return httpx.Response(
            200,
            json={
                "access_token": synthetic('acces', 's-1'),
                "refresh_token": synthetic('refre', 'sh-1'),
                "expires_in": 3600,
                "refresh_token_expires_in": literal(7200),
                "scope": "repo,read:user,offline_access",
                "token_type": synthetic('beare', 'r'),
            },
        )

    result = await _client(handler).exchange_code(
        code="code-1",
        code_verifier="verifier-1",
        redirect_uri="https://onyx.example.com/api/integrations/github/callback",
        client_id="cid",
        client_secret=synthetic("csec", "ret"),
    )

    assert captured["url"] == "https://github.com/login/oauth/access_token"
    assert captured["body"]["code_verifier"] == ["verifier-1"]
    assert captured["body"]["client_secret"] == ["csecret"]
    assert captured["accept"] == "application/json"
    assert result.access_token == synthetic('acces', 's-1')
    assert result.refresh_token == synthetic('refre', 'sh-1')
    assert result.scopes == ["repo", "read:user", "offline_access"]
    assert result.expires_at is not None
    assert result.refresh_token_expires_at is not None


@pytest.mark.asyncio
async def test_get_repository_404_returns_none_and_errors_are_safe():
    def handler(request):
        if "missing" in request.url.path:
            return httpx.Response(404, json={"message": "Not Found"})
        if "denied" in request.url.path:
            return httpx.Response(401, json={"message": "Bad credentials"})
        if "limited" in request.url.path:
            return httpx.Response(403, headers={"x-ratelimit-remaining": "0"})
        return httpx.Response(429)

    client = _client(handler)
    assert await client.get_repository("acme", "missing") is None

    with pytest.raises(GitHubAuthError) as auth_error:
        await client.get_repository("acme", "denied", access_token=synthetic('secre', 't-tok', 'en'))
    assert "secret-token" not in str(auth_error.value)

    with pytest.raises(GitHubRateLimitError):
        await client.get_repository("acme", "limited")
    with pytest.raises(GitHubRateLimitError):
        await client.get_repository("acme", "throttled")


@pytest.mark.asyncio
async def test_list_repositories_maps_fields_and_has_more():
    def handler(request):
        assert request.url.path == "/user/repos"
        assert request.headers["authorization"] == "Bearer server-token"
        return httpx.Response(
            200,
            json=[
                {
                    "id": 7,
                    "full_name": "acme/app",
                    "html_url": "https://github.com/acme/app",
                    "description": "Demo",
                    "private": True,
                    "default_branch": "main",
                    "language": "Python",
                    "archived": False,
                    "updated_at": "2026-12-18T00:00:00Z",
                }
            ],
        )

    items, has_more = await _client(handler).list_repositories("server-token", page=1)
    assert has_more is False
    assert items[0]["full_name"] == "acme/app"
    assert items[0]["private"] is True


@pytest.mark.asyncio
async def test_revoke_grant_uses_application_grant_endpoint_and_never_leaks_token():
    captured = {}

    def handler(request):
        captured["method"] = request.method
        captured["url"] = str(request.url)
        captured["body"] = request.content.decode()
        captured["auth"] = request.headers.get("authorization")
        return httpx.Response(204)

    ok = await _client(handler).revoke_grant("secret-token", "cid", "csecret")
    assert ok is True
    assert captured["method"] == "DELETE"
    assert captured["url"] == "https://api.github.com/applications/cid/grant"
    assert '"secret-token"' in captured["body"]
    assert captured["auth"].startswith("Basic ")


@pytest.mark.asyncio
async def test_network_failure_maps_to_unavailable():
    def handler(request):
        raise httpx.ConnectError("boom secret-token")

    with pytest.raises(GitHubUnavailableError) as excinfo:
        await _client(handler).get_user("secret-token")
    assert "secret-token" not in str(excinfo.value)


@pytest.mark.asyncio
async def test_timeout_warning_omits_url_method_and_user_input(caplog):
    def handler(request):
        raise httpx.ReadTimeout("timed out", request=request)

    with caplog.at_level(logging.WARNING):
        with pytest.raises(GitHubUnavailableError):
            await _client(handler).get_user("secret-token")

    messages = " ".join(record.getMessage() for record in caplog.records)
    assert "api.github.com" not in messages
    assert "GET" not in messages
    assert "secret-token" not in messages
    assert "\n" not in messages


@pytest.mark.asyncio
async def test_error_warning_logs_only_exception_class(caplog):
    def handler(request):
        raise httpx.ConnectError("boom\nforged-line", request=request)

    with caplog.at_level(logging.WARNING):
        with pytest.raises(GitHubUnavailableError):
            await _client(handler).get_user("secret-token")

    messages = " ".join(record.getMessage() for record in caplog.records)
    assert "ConnectError" in messages
    assert "api.github.com" not in messages
    assert "GET" not in messages
    assert "forged-line" not in messages
    assert "\n" not in messages
