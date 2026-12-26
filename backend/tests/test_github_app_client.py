"""Tests for the GitHub App REST client."""
from tests.secret_fixtures import synthetic
import time
from datetime import datetime, timedelta, timezone

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from services.github_app import client as client_module
from services.github_app.client import (
    GitHubAppClient,
    GitHubAppConfigError,
    GitHubAppError,
    app_is_configured,
)


@pytest.fixture(scope="module")
def private_key_pem():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()


@pytest.fixture
def configured(monkeypatch, private_key_pem):
    from config import settings

    monkeypatch.setattr(settings, "github_app_enabled", True)
    monkeypatch.setattr(settings, "github_app_id", "12345")
    monkeypatch.setattr(settings, "github_app_private_key", private_key_pem)
    monkeypatch.setattr(settings, "github_webhook_secret", "secret")
    monkeypatch.setattr(settings, "github_api_url", "https://api.github.com")
    return settings


class FakeResponse:
    def __init__(self, status_code, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}
        self.content = b"x" if payload is not None else b""

    def json(self):
        return self._payload


class FakeHTTPClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def request(self, method, url, headers=None, json=None, params=None):
        self.requests.append(
            {
                "method": method,
                "url": url,
                "headers": headers or {},
                "json": json,
                "params": params or {},
            }
        )
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def _client_with(monkeypatch, responses):
    fake = FakeHTTPClient(responses)
    monkeypatch.setattr(client_module, "_http_client", lambda: fake)

    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr(client_module.asyncio, "sleep", no_sleep)
    return GitHubAppClient(), fake


class TestConfiguration:
    def test_requires_the_enable_flag_and_credentials(self, configured, monkeypatch):
        from config import settings

        assert app_is_configured() is True
        assert app_is_configured(require_webhook_secret=True) is True

        monkeypatch.setattr(settings, "github_app_enabled", False)
        assert app_is_configured() is False

        monkeypatch.setattr(settings, "github_app_enabled", True)
        monkeypatch.setattr(settings, "github_app_id", None)
        assert app_is_configured() is False

    def test_webhook_secret_can_be_required_separately(
        self, configured, monkeypatch
    ):
        from config import settings

        monkeypatch.setattr(settings, "github_webhook_secret", None)
        assert app_is_configured() is True
        assert app_is_configured(require_webhook_secret=True) is False


class TestAppJwt:
    def test_claim_window_and_signature(self, configured, private_key_pem):
        client = GitHubAppClient()
        token = client.build_app_jwt()
        claims = jwt.decode(
            token,
            options={"verify_signature": False, "verify_exp": False},
            algorithms=["RS256"],
        )
        assert claims["iss"] == "12345"
        assert claims["exp"] - claims["iat"] == 600
        assert claims["exp"] <= int(time.time()) + 540

    def test_missing_key_raises_a_safe_config_error(self, monkeypatch):
        from config import settings

        monkeypatch.setattr(settings, "github_app_id", None)
        monkeypatch.setattr(settings, "github_app_private_key", None)
        with pytest.raises(GitHubAppConfigError):
            GitHubAppClient().build_app_jwt()

    def test_literal_newline_escapes_are_normalized(self, configured, monkeypatch):
        from config import settings

        monkeypatch.setattr(
            settings,
            "github_app_private_key",
            settings.github_app_private_key.replace("\n", "\\n"),
        )
        assert GitHubAppClient().build_app_jwt().count(".") == 2


class TestInstallationTokens:
    async def test_token_cache_hit_avoids_a_second_exchange(self, configured, monkeypatch):
        expires = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        client, fake = _client_with(
            monkeypatch, [FakeResponse(201, {"token": synthetic('tok'), "expires_at": expires})]
        )
        assert await client.get_installation_token(7) == "tok"
        assert await client.get_installation_token(7) == "tok"
        assert len(fake.requests) == 1

    async def test_expired_token_is_refreshed(self, configured, monkeypatch):
        expires = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        client, fake = _client_with(
            monkeypatch,
            [
                FakeResponse(201, {"token": synthetic('old'), "expires_at": expires}),
                FakeResponse(201, {"token": synthetic('new'), "expires_at": expires}),
            ],
        )
        await client.get_installation_token(7)
        client._token_cache[7] = ("old", time.time() - 1)
        assert await client.get_installation_token(7) == "new"
        assert len(fake.requests) == 2

    async def test_concurrent_callers_exchange_once(self, configured, monkeypatch):
        import asyncio

        expires = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        client, fake = _client_with(
            monkeypatch, [FakeResponse(201, {"token": synthetic('tok'), "expires_at": expires})]
        )
        results = await asyncio.gather(
            client.get_installation_token(7), client.get_installation_token(7)
        )
        assert results == ["tok", "tok"]
        assert len(fake.requests) == 1

    async def test_404_exchange_invalidates_the_cache(self, configured, monkeypatch):
        client, _ = _client_with(monkeypatch, [FakeResponse(404, {"message": "Not Found"})])
        client._token_cache[7] = ("cached", time.time() - 1)
        with pytest.raises(GitHubAppError) as exc:
            await client.get_installation_token(7)
        assert exc.value.status_code == 404
        assert 7 not in client._token_cache

    async def test_invalidate_installation_token(self, configured):
        client = GitHubAppClient()
        client._token_cache[7] = ("tok", time.time() + 3600)
        client.invalidate_installation_token(7)
        assert 7 not in client._token_cache


class TestRestHelper:
    async def test_retries_5xx_and_429_then_succeeds(self, configured, monkeypatch):
        client, fake = _client_with(
            monkeypatch,
            [
                FakeResponse(500, {"message": "boom"}),
                FakeResponse(429, {"message": "slow"}, {"retry-after": "0"}),
                FakeResponse(200, {"ok": True}),
            ],
        )
        assert await client._request("GET", "/x", token=synthetic('t')) == {"ok": True}
        assert len(fake.requests) == 3

    async def test_does_not_retry_400(self, configured, monkeypatch):
        client, fake = _client_with(monkeypatch, [FakeResponse(400, {"message": "bad"})])
        with pytest.raises(GitHubAppError) as exc:
            await client._request("POST", "/x", token=synthetic('t'), json={})
        assert exc.value.status_code == 400
        assert len(fake.requests) == 1

    async def test_403_authorization_is_not_retried(self, configured, monkeypatch):
        client, fake = _client_with(
            monkeypatch, [FakeResponse(403, {"message": "forbidden"})]
        )
        with pytest.raises(GitHubAppError):
            await client._request("GET", "/x", token=synthetic('t'))
        assert len(fake.requests) == 1

    async def test_403_rate_limit_is_retried(self, configured, monkeypatch):
        client, fake = _client_with(
            monkeypatch,
            [
                FakeResponse(403, {"message": "rate"}, {"x-ratelimit-remaining": "0"}),
                FakeResponse(200, {"ok": True}),
            ],
        )
        assert await client._request("GET", "/x", token=synthetic('t')) == {"ok": True}
        assert len(fake.requests) == 2

    async def test_transport_error_is_retried(self, configured, monkeypatch):
        client, fake = _client_with(
            monkeypatch,
            [httpx.ConnectError("boom"), FakeResponse(200, {"ok": True})],
        )
        assert await client._request("GET", "/x", token=synthetic('t')) == {"ok": True}
        assert len(fake.requests) == 2

    async def test_safe_message_never_contains_headers_or_bodies(self, configured, monkeypatch):
        client, _ = _client_with(
            monkeypatch,
            [FakeResponse(400, {"message": "token ghp_abcdefghijklmnop should not leak"})],
        )
        with pytest.raises(GitHubAppError) as exc:
            await client._request("GET", "/x", token=synthetic('insta', 'llati', 'on-to', 'ken'))
        assert "installation-token" not in str(exc.value)
        assert "ghp_abcdefghijklmnop" not in str(exc.value)


class TestOperations:
    async def test_list_installations_paginates(self, configured, monkeypatch):
        first = [{"id": i} for i in range(100)]
        second = [{"id": 100}]
        client, fake = _client_with(
            monkeypatch, [FakeResponse(200, first), FakeResponse(200, second)]
        )
        items = await client.list_installations()
        assert len(items) == 101
        assert fake.requests[1]["params"]["page"] == 2

    async def test_list_check_runs_stops_before_the_page_cap(self, configured, monkeypatch):
        client, fake = _client_with(
            monkeypatch, [FakeResponse(200, {"check_runs": []})]
        )
        client._token_cache[7] = ("tok", time.time() + 3600)
        assert await client.list_check_runs("acme/app", 7, "a" * 40, "ONYX") == []
        assert len(fake.requests) == 1

    async def test_check_run_payloads_are_forwarded(self, configured, monkeypatch):
        expires = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        client, fake = _client_with(
            monkeypatch,
            [
                FakeResponse(201, {"token": synthetic('tok'), "expires_at": expires}),
                FakeResponse(201, {"id": 1}),
                FakeResponse(200, {"id": 1}),
            ],
        )
        await client.create_check_run("acme/app", 7, {"name": "ONYX"})
        await client.update_check_run("acme/app", 7, 1, {"status": "completed"})
        assert fake.requests[1]["url"].endswith("/repos/acme/app/check-runs")
        assert fake.requests[1]["json"] == {"name": "ONYX"}
        assert fake.requests[2]["method"] == "PATCH"
        assert fake.requests[2]["url"].endswith("/repos/acme/app/check-runs/1")
        assert fake.requests[2]["json"] == {"status": "completed"}
