from tests.secret_fixtures import synthetic

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from models.project import CredentialSource, Project, RepositoryConfig
from services.infrastructure.encryption_service import EncryptionService
from services.infrastructure.repository_credentials import (
    INVALID_STORED_TOKEN_MESSAGE,
    WRITE_READ_ONLY_MESSAGE,
    RepositoryCredentialError,
    canonical_github_repository,
    effective_credential_source,
    is_canonical_github_url,
    resolve_project_read_credential,
    resolve_project_write_credential,
)
from utils import secret_storage
from utils.secret_storage import encrypt_secret


@pytest.fixture(autouse=True)
def _isolated_encryption(monkeypatch):
    service = EncryptionService(key="unit-test-secret-key-for-storage")
    monkeypatch.setattr(secret_storage, "encryption_service", service)


def _project(url="https://github.com/acme/app", owner_id="owner-1", **repo_kwargs):
    return Project.model_construct(
        name="Demo",
        repository=RepositoryConfig(url=url, **repo_kwargs),
        owner_id=owner_id,
        created_by=owner_id,
    )


@pytest.mark.asyncio
async def test_explicit_token_wins_over_saved_token():
    project = _project(access_token=synthetic('saved', '-toke', 'n'), credential_source=CredentialSource.TOKEN)
    resolved = await resolve_project_read_credential(project, explicit_token=synthetic('typed', '-toke', 'n'))
    assert resolved.token == synthetic('typed', '-toke', 'n')
    assert resolved.source == "explicit_token"
    assert resolved.issue is None


@pytest.mark.asyncio
async def test_legacy_plaintext_saved_token_resolves_as_saved_token():
    project = _project(access_token=synthetic('legac', 'y-pla', 'intex', 't'))
    resolved = await resolve_project_read_credential(project)
    assert resolved.token == synthetic('legac', 'y-pla', 'intex', 't')
    assert resolved.source == "saved_token"


@pytest.mark.asyncio
async def test_encrypted_saved_token_is_decrypted():
    project = _project(
        access_token=encrypt_secret("encrypted-token"),
        credential_source=CredentialSource.TOKEN,
    )
    resolved = await resolve_project_read_credential(project)
    assert resolved.token == synthetic('encry', 'pted-', 'token')
    assert resolved.source == "saved_token"


@pytest.mark.asyncio
async def test_undecryptable_saved_token_raises_safe_error():
    project = _project(
        access_token=synthetic('enc:v', '1:bro', 'ken-c', 'ipher', 'text'),
        credential_source=CredentialSource.TOKEN,
    )
    with pytest.raises(RepositoryCredentialError) as excinfo:
        await resolve_project_read_credential(project)
    message = str(excinfo.value)
    assert message == INVALID_STORED_TOKEN_MESSAGE
    assert "Update the project token" in message
    assert "broken-ciphertext" not in message


@pytest.mark.asyncio
async def test_connection_bound_project_uses_owner_connection():
    project = _project(
        owner_id="owner-1",
        credential_source=CredentialSource.GITHUB_CONNECTION,
    )
    oauth_service = MagicMock()
    oauth_service.resolve_read_token = AsyncMock(return_value=("connection-token", None))
    with patch(
        "services.infrastructure.repository_credentials.get_github_oauth_service",
        return_value=oauth_service,
    ):
        resolved = await resolve_project_read_credential(project)

    assert resolved.token == synthetic('conne', 'ction', '-toke', 'n')
    assert resolved.source == "github_connection"
    assert resolved.issue is None
    oauth_service.resolve_read_token.assert_awaited_once_with("owner-1")


@pytest.mark.asyncio
async def test_connection_without_usable_token_maps_to_reconnect_issue():
    project = _project(
        credential_source=CredentialSource.GITHUB_CONNECTION,
    )
    oauth_service = MagicMock()
    oauth_service.resolve_read_token = AsyncMock(return_value=(None, None))
    with patch(
        "services.infrastructure.repository_credentials.get_github_oauth_service",
        return_value=oauth_service,
    ):
        resolved = await resolve_project_read_credential(project)

    assert resolved.token is None
    assert resolved.source == "github_connection"
    assert resolved.issue == "github_reconnect_required"


@pytest.mark.asyncio
async def test_connection_is_not_used_for_non_github_urls():
    project = _project(
        url="https://gitlab.com/acme/app",
        credential_source=CredentialSource.GITHUB_CONNECTION,
    )
    oauth_service = MagicMock()
    with patch(
        "services.infrastructure.repository_credentials.get_github_oauth_service",
        return_value=oauth_service,
    ):
        resolved = await resolve_project_read_credential(project)

    assert resolved.token is None
    assert resolved.source == "none"
    oauth_service.resolve_read_token.assert_not_called()


@pytest.mark.asyncio
async def test_write_credential_rejects_connection_binding():
    project = _project(credential_source=CredentialSource.GITHUB_CONNECTION)
    with pytest.raises(RepositoryCredentialError) as excinfo:
        await resolve_project_write_credential(project)
    assert str(excinfo.value) == WRITE_READ_ONLY_MESSAGE


@pytest.mark.asyncio
async def test_write_credential_accepts_saved_token():
    project = _project(
        access_token=encrypt_secret("project-token"),
        credential_source=CredentialSource.TOKEN,
    )
    resolved = await resolve_project_write_credential(project)
    assert resolved.token == synthetic('proje', 'ct-to', 'ken')
    assert resolved.source == "saved_token"


def test_canonical_github_repository_accepts_only_strict_https_urls():
    assert canonical_github_repository("https://github.com/acme/app") == ("acme", "app")
    assert canonical_github_repository("https://github.com/acme/app.git") == ("acme", "app")
    assert canonical_github_repository("https://github.com/acme/app/") == ("acme", "app")
    assert is_canonical_github_url("https://github.com/acme/app") is True

    for url in [
        "http://github.com/acme/app",
        synthetic("https://", "user:", "pass", "@github.com/acme/app"),
        "https://github.com.evil.example/acme/app",
        "https://github.com/acme/app?access_token=secret",
        "https://github.com/acme/app#readme",
        "https://github.com/acme/app/extra",
        "https://github.com/acme",
        "https://github.com/acme/%2e%2e",
        "https://gitlab.com/acme/app",
    ]:
        assert canonical_github_repository(url) is None
        assert is_canonical_github_url(url) is False


def test_effective_credential_source_handles_legacy_doubles():
    plain = SimpleNamespace(
        repository=SimpleNamespace(url="https://github.com/acme/app", access_token=synthetic('token'))
    )
    no_token = SimpleNamespace(
        repository=SimpleNamespace(url="https://github.com/acme/app", access_token=None)
    )
    assert effective_credential_source(plain) == CredentialSource.TOKEN
    assert effective_credential_source(no_token) == CredentialSource.NONE
