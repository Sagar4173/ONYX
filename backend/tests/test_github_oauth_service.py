from tests.secret_fixtures import synthetic
import hashlib
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlparse

import pytest

from models.github_oauth import GitHubConnectionStatus
from services.integrations.github_oauth_client import (
    GitHubAuthError,
    GitHubToken,
)
from services.integrations.github_oauth_service import (
    GitHubDisconnectConfirmationRequired,
    GitHubOAuthService,
    GitHubOAuthStateError,
    validate_return_to,
)
from utils.secret_storage import decrypt_secret, encrypt_secret


@pytest.fixture(autouse=True)
def _oauth_settings(monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "github_oauth_client_id", "cid")
    monkeypatch.setattr(settings, "github_oauth_client_secret", "csecret")
    monkeypatch.setattr(
        settings,
        "github_oauth_redirect_uri",
        "https://onyx.example.com/api/integrations/github/callback",
    )
    monkeypatch.setattr(
        "services.integrations.github_oauth_service.settings", settings
    )


def _connection(**overrides):
    now = datetime.now(timezone.utc)
    values = {
        "user_id": "user-1",
        "github_user_id": "42",
        "login": "octocat",
        "avatar_url": "https://avatars.example/u/42",
        "status": GitHubConnectionStatus.ACTIVE,
        "encrypted_access_token": encrypt_secret("access-token"),
        "encrypted_refresh_token": encrypt_secret("refresh-token"),
        "access_token_expires_at": now + timedelta(hours=1),
        "refresh_token_expires_at": now + timedelta(days=30),
        "scopes": ["repo", "read:user", "offline_access"],
        "connected_at": now,
        "updated_at": now,
        "last_refreshed_at": None,
        "refresh_version": 0,
        "refresh_lease_owner": None,
        "refresh_lease_expires_at": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _save_mock():
    return AsyncMock()


def test_return_to_allowlist_rejects_open_redirect_forms():
    assert validate_return_to(None) == "/projects/new"
    assert validate_return_to("/projects/new") == "/projects/new"
    assert validate_return_to("/settings?tab=api") == "/settings?tab=api"
    assert validate_return_to("/project/abc123?tab=settings") == "/project/abc123?tab=settings"
    for value in [
        "https://evil.example/steal",
        "//evil.example/steal",
        "/\\evil.example",
        "/projects/new#frag",
        "/settings?tab=api&next=https://evil.example",
        "/project/../../admin?tab=settings",
    ]:
        with pytest.raises(Exception):
            validate_return_to(value)


@pytest.mark.asyncio
async def test_status_reports_connected_and_dependent_projects():
    connection = _connection()
    service = GitHubOAuthService()
    with (
        patch(
            "services.integrations.github_oauth_service.GitHubConnection.find_one",
            new=AsyncMock(return_value=connection),
        ),
        patch(
            "services.integrations.github_oauth_service.Project.find",
            return_value=SimpleNamespace(to_list=AsyncMock(return_value=[
                SimpleNamespace(id="p1", name="Web App")
            ])),
        ),
    ):
        status = await service.get_status("user-1")

    assert status["configured"] is True
    assert status["state"] == "connected"
    assert status["connection"]["login"] == "octocat"
    assert "encrypted_access_token" not in status["connection"]
    assert status["dependent_projects"] == [{"id": "p1", "name": "Web App"}]


@pytest.mark.asyncio
async def test_start_connect_stores_hashed_state_and_encrypted_verifier():
    state_model = MagicMock()
    state_model.return_value.insert = AsyncMock()
    service = GitHubOAuthService()
    with patch(
        "services.integrations.github_oauth_service.GitHubOAuthState",
        state_model,
    ):
        url, browser_nonce = await service.start_connect(
            "user-1", "/settings?tab=api"
        )

    query = parse_qs(urlparse(url).query)
    raw_state = query["state"][0]
    stored_kwargs = state_model.call_args.kwargs
    assert stored_kwargs["state_hash"] == hashlib.sha256(raw_state.encode()).hexdigest()
    assert raw_state not in repr(stored_kwargs)
    assert stored_kwargs["browser_nonce_hash"] == hashlib.sha256(
        browser_nonce.encode()
    ).hexdigest()
    assert browser_nonce not in repr(stored_kwargs)
    assert decrypt_secret(stored_kwargs["encrypted_code_verifier"])
    assert stored_kwargs["return_to"] == "/settings?tab=api"
    state_model.return_value.insert.assert_awaited_once()
    assert query["code_challenge_method"] == ["S256"]
    assert "csecret" not in url


@pytest.mark.asyncio
async def test_consume_state_requires_browser_bound_nonce():
    state_model = MagicMock()
    collection = MagicMock()
    collection.find_one_and_delete = AsyncMock(return_value=None)
    state_model.get_motor_collection.return_value = collection
    service = GitHubOAuthService()
    with patch(
        "services.integrations.github_oauth_service.GitHubOAuthState",
        state_model,
    ):
        with pytest.raises(GitHubOAuthStateError):
            await service._consume_state("raw-state", None)
        collection.find_one_and_delete.assert_not_awaited()
        with pytest.raises(GitHubOAuthStateError):
            await service._consume_state("raw-state", "browser-nonce")

    query = collection.find_one_and_delete.await_args.args[0]
    assert query["state_hash"] == hashlib.sha256(b"raw-state").hexdigest()
    assert query["browser_nonce_hash"] == hashlib.sha256(
        b"browser-nonce"
    ).hexdigest()
    assert "expires_at" in query


@pytest.mark.asyncio
async def test_consume_state_returns_atomically_deleted_record():
    state_model = MagicMock()
    collection = MagicMock()
    raw_record = {"state_hash": "hash", "user_id": "user-1"}
    collection.find_one_and_delete = AsyncMock(return_value=raw_record)
    state_model.get_motor_collection.return_value = collection
    expected = SimpleNamespace(user_id="user-1", return_to="/projects/new")
    state_model.model_validate.return_value = expected
    service = GitHubOAuthService()
    with patch(
        "services.integrations.github_oauth_service.GitHubOAuthState",
        state_model,
    ):
        record = await service._consume_state("raw-state", "browser-nonce")

    assert record is expected
    state_model.model_validate.assert_called_once_with(raw_record)


@pytest.mark.asyncio
async def test_resolve_read_token_handles_naive_mongo_expiry():
    naive_expiry = (
        datetime.now(timezone.utc) + timedelta(hours=1)
    ).replace(tzinfo=None)
    connection = _connection(access_token_expires_at=naive_expiry)
    service = GitHubOAuthService()
    with patch(
        "services.integrations.github_oauth_service.GitHubConnection.find_one",
        new=AsyncMock(return_value=connection),
    ):
        token, issue = await service.resolve_read_token("user-1")

    assert token == synthetic('acces', 's-tok', 'en')
    assert issue is None


@pytest.mark.asyncio
async def test_resolve_read_token_refreshes_expired_naive_mongo_expiry():
    naive_expiry = (
        datetime.now(timezone.utc) - timedelta(minutes=1)
    ).replace(tzinfo=None)
    connection = _connection(access_token_expires_at=naive_expiry)
    service = GitHubOAuthService()
    with (
        patch(
            "services.integrations.github_oauth_service.GitHubConnection.find_one",
            new=AsyncMock(return_value=connection),
        ),
        patch.object(
            service,
            "_refresh_connection",
            new=AsyncMock(return_value=("refreshed-token", None)),
        ) as refresh,
    ):
        token, issue = await service.resolve_read_token("user-1")

    assert token == synthetic('refre', 'shed-', 'token')
    assert issue is None
    refresh.assert_awaited_once_with(connection)


@pytest.mark.asyncio
async def test_resolve_read_token_marks_undecryptable_connection_for_reauthorization():
    connection = _connection(encrypted_access_token=synthetic('enc:v', '1:bro', 'ken'), encrypted_refresh_token=None)
    service = GitHubOAuthService()
    with (
        patch(
            "services.integrations.github_oauth_service.GitHubConnection.find_one",
            new=AsyncMock(return_value=connection),
        ),
        patch.object(
            service,
            "_mark_needs_reauthorization",
            new=AsyncMock(),
        ) as mark,
    ):
        token, issue = await service.resolve_read_token("user-1")

    assert token is None
    assert issue == "github_reconnect_required"
    mark.assert_awaited_once()


@pytest.mark.asyncio
async def test_refresh_connection_handles_naive_mongo_lease_expiry():
    past = (
        datetime.now(timezone.utc) - timedelta(seconds=1)
    ).replace(tzinfo=None)
    connection = _connection(
        refresh_lease_owner="other-worker",
        refresh_lease_expires_at=past,
    )
    refreshed = _connection()
    token = GitHubToken(
        access_token=synthetic('new-a', 'ccess'),
        refresh_token=synthetic('new-r', 'efres', 'h'),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        refresh_token_expires_at=None,
        scopes=["repo"],
    )
    client = MagicMock()
    client.refresh_access_token = AsyncMock(return_value=token)
    service = GitHubOAuthService(client=client)
    with (
        patch(
            "services.integrations.github_oauth_service.GitHubConnection.find_one",
            new=AsyncMock(side_effect=[connection, refreshed]),
        ),
        patch.object(
            service,
            "_acquire_refresh_lease",
            new=AsyncMock(return_value="new-lease"),
        ),
        patch.object(service, "_complete_refresh", new=AsyncMock()),
    ):
        result = await service._refresh_connection(connection)

    assert result == ("new-access", None)
    client.refresh_access_token.assert_awaited_once()


@pytest.mark.asyncio
async def test_list_repositories_refreshes_once_on_auth_failure():
    connection = _connection()
    client = MagicMock()
    client.list_repositories = AsyncMock(
        side_effect=[GitHubAuthError("expired"), (["repo"], True)]
    )
    client.refresh_access_token = AsyncMock(
        return_value=GitHubToken(
            access_token=synthetic('new-a', 'ccess'),
            refresh_token=synthetic('new-r', 'efres', 'h'),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            refresh_token_expires_at=None,
            scopes=["repo"],
        )
    )
    service = GitHubOAuthService(client=client)
    with (
        patch(
            "services.integrations.github_oauth_service.GitHubConnection.find_one",
            new=AsyncMock(return_value=connection),
        ),
        patch.object(
            service,
            "_acquire_refresh_lease",
            new=AsyncMock(return_value="lease"),
        ),
        patch.object(service, "_complete_refresh", new=AsyncMock()) as complete,
    ):
        result = await service.list_repositories("user-1", page=2)

    assert result == {"items": ["repo"], "page": 2, "has_more": True}
    complete.assert_awaited_once()


@pytest.mark.asyncio
async def test_disconnect_requires_confirmation_with_dependent_projects():
    connection = _connection()
    service = GitHubOAuthService(client=MagicMock())
    with (
        patch(
            "services.integrations.github_oauth_service.GitHubConnection.find_one",
            new=AsyncMock(return_value=connection),
        ),
        patch.object(
            service,
            "_dependent_projects",
            new=AsyncMock(return_value=[{"id": "p1", "name": "Web App"}]),
        ),
    ):
        with pytest.raises(GitHubDisconnectConfirmationRequired) as excinfo:
            await service.disconnect("user-1", confirm=False)
    assert excinfo.value.dependent_projects == [{"id": "p1", "name": "Web App"}]


@pytest.mark.asyncio
async def test_disconnect_reports_remote_revocation_failure_but_deletes_locally():
    connection = _connection()
    client = MagicMock()
    client.revoke_grant = AsyncMock(return_value=False)
    service = GitHubOAuthService(client=client)
    service._dependent_projects = AsyncMock(return_value=[])
    connection.delete = AsyncMock()
    with patch(
        "services.integrations.github_oauth_service.GitHubConnection.find_one",
        new=AsyncMock(return_value=connection),
    ):
        result = await service.disconnect("user-1", confirm=True)

    assert result == {"disconnected": True, "remote_revoked": False}
    connection.delete.assert_awaited_once()
