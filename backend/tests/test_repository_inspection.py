from tests.secret_fixtures import synthetic

import subprocess
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app import app
from models.project import CredentialSource, Project, RepositoryConfig
from models.user import User
from routes.dependencies import get_current_user
from services.infrastructure.encryption_service import EncryptionService
from services.infrastructure.repository_credentials import (
    INVALID_STORED_TOKEN_MESSAGE,
    ResolvedCredential,
    RepositoryCredentialError,
)
from services.infrastructure.repository_inspection import inspect_repository
from services.integrations.github_oauth_client import (
    GitHubAuthError,
    GitHubOAuthError,
    GitHubRateLimitError,
    GitHubRepository,
    GitHubUnavailableError,
)
from utils import secret_storage
from utils.rate_limit import limiter
from utils.repo_branches import RepoAuthenticationRequiredError, list_remote_branches
from utils.repo_clone import RepoCloneError
from utils.secret_storage import encrypt_secret

GITHUB_URL = "https://github.com/acme/demo-app"
GITLAB_URL = "https://gitlab.com/acme/platform"

EXPECTED_WEB_SUGGESTION = {
    "category": "web_application",
    "custom_category": None,
    "label": "Web Application",
    "reason": "Suggested from topic react and topic frontend",
}

READY_RESPONSE = {
    "status": "ready",
    "provider": "github",
    "visibility": "public",
    "credential_used": "none",
    "default_branch": "main",
    "branches": ["main"],
    "branches_truncated": False,
    "repository": {
        "name": "demo-app",
        "full_name": "acme/demo-app",
        "description": "Customer portal",
        "language": "TypeScript",
        "topics": ["react", "frontend"],
        "is_private": False,
    },
    "category_suggestion": EXPECTED_WEB_SUGGESTION,
}


@pytest.fixture(autouse=True)
def _isolated_encryption(monkeypatch):
    service = EncryptionService(key="unit-test-secret-key-for-storage")
    monkeypatch.setattr(secret_storage, "encryption_service", service)


@pytest.fixture(autouse=True)
def _clear_overrides_and_limit():
    limiter.reset()
    yield
    app.dependency_overrides.clear()
    limiter.reset()


def _github_metadata(**overrides):
    values = {
        "id": "1",
        "full_name": "acme/demo-app",
        "html_url": GITHUB_URL,
        "description": "Customer portal",
        "private": False,
        "default_branch": "main",
        "language": "TypeScript",
        "topics": ["react", "frontend"],
        "archived": False,
        "updated_at": "2026-12-01T00:00:00Z",
    }
    values.update(overrides)
    return GitHubRepository(**values)


def _github_client(metadata=None, *, error=None):
    client = MagicMock()
    if error is not None:
        client.get_repository = AsyncMock(side_effect=error)
    else:
        client.get_repository = AsyncMock(return_value=metadata)
    return client


def _branches(default="main", branches=None, truncated=False):
    return {
        "default_branch": default,
        "branches": list(branches if branches is not None else ["main"]),
        "branches_truncated": truncated,
    }


def _oauth(token=None, issue=None):
    service = MagicMock()
    service.resolve_read_token = AsyncMock(return_value=(token, issue))
    return service


def _project(
    url=GITHUB_URL,
    *,
    owner_id="owner-1",
    access_token=None,
    source=CredentialSource.NONE,
):
    return Project.model_construct(
        name="Demo",
        repository=RepositoryConfig(
            url=url,
            access_token=access_token,
            credential_source=source,
        ),
        owner_id=owner_id,
        created_by=owner_id,
    )


class TestBranchAuthenticationClassification:
    def test_auth_failures_raise_typed_error_without_leaking_secrets(self):
        samples = [
            "fatal: Authentication failed for 'https://github.com/owner/private'",
            "remote: Repository not found.\nfatal: repository 'https://github.com/owner/private/' not found",
            "remote: Invalid username or token.",
            "fatal: could not read Username for 'https://github.com': terminal prompts disabled",
        ]
        for stderr in samples:
            completed = subprocess.CompletedProcess(
                args=[], returncode=128, stdout="", stderr=stderr
            )
            with patch("utils.repo_branches.subprocess.run", return_value=completed):
                with pytest.raises(RepoAuthenticationRequiredError) as excinfo:
                    list_remote_branches("https://github.com/owner/private")

            assert isinstance(excinfo.value, RepoCloneError)
            message = str(excinfo.value)
            assert message == (
                "Repository not found or access denied. "
                "Check the repository URL and access token."
            )
            assert "Authentication failed" not in message
            assert "Invalid username or token" not in message

    def test_non_auth_failure_keeps_generic_clone_error(self):
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=128,
            stdout="",
            stderr=(
                "fatal: unable to access 'https://gitlab.com/acme/app': "
                "Could not resolve host: gitlab.com"
            ),
        )
        with patch("utils.repo_branches.subprocess.run", return_value=completed):
            with pytest.raises(RepoCloneError) as excinfo:
                list_remote_branches("https://gitlab.com/acme/app")

        assert type(excinfo.value) is RepoCloneError


class TestInspectRepositoryService:
    @pytest.mark.asyncio
    async def test_anonymous_public_github_returns_ready_metadata_suggestion_and_branches(self):
        client = _github_client(_github_metadata())
        oauth = _oauth()
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches("main", ["main", "release"]),
            ) as lookup,
        ):
            result = await inspect_repository(
                GITHUB_URL, user_id="user-1", client=client
            )

        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token=None
        )
        lookup.assert_called_once_with(GITHUB_URL, None)
        oauth.resolve_read_token.assert_awaited_once_with("user-1")
        assert result == {
            "status": "ready",
            "provider": "github",
            "visibility": "public",
            "credential_used": "none",
            "default_branch": "main",
            "branches": ["main", "release"],
            "branches_truncated": False,
            "repository": {
                "name": "demo-app",
                "full_name": "acme/demo-app",
                "description": "Customer portal",
                "language": "TypeScript",
                "topics": ["react", "frontend"],
                "is_private": False,
            },
            "category_suggestion": EXPECTED_WEB_SUGGESTION,
        }

    @pytest.mark.asyncio
    async def test_private_github_with_saved_token_uses_saved_credential(self):
        project = _project(
            access_token=encrypt_secret("saved-token"),
            source=CredentialSource.TOKEN,
        )
        client = _github_client(_github_metadata(private=True))
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            return_value=_branches(),
        ) as lookup:
            result = await inspect_repository(GITHUB_URL, project=project, client=client)

        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token=synthetic('saved', '-toke', 'n')
        )
        lookup.assert_called_once_with(GITHUB_URL, "saved-token")
        assert result["status"] == "ready"
        assert result["visibility"] == "private"
        assert result["credential_used"] == "saved_token"
        assert result["repository"]["is_private"] is True
        assert "saved-token" not in str(result)

    @pytest.mark.asyncio
    async def test_explicit_token_wins_over_saved_token_and_connection(self):
        project = _project(
            access_token=encrypt_secret("saved-token"),
            source=CredentialSource.TOKEN,
        )
        client = _github_client(_github_metadata(private=True))
        resolver = AsyncMock()
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service"
            ) as oauth_factory,
            patch(
                "services.infrastructure.repository_inspection.resolve_project_read_credential",
                new=resolver,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches(),
            ) as lookup,
        ):
            result = await inspect_repository(
                GITHUB_URL,
                access_token=synthetic('typed', '-toke', 'n'),
                project=project,
                user_id="user-1",
                client=client,
            )

        resolver.assert_not_awaited()
        oauth_factory.assert_not_called()
        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token=synthetic('typed', '-toke', 'n')
        )
        lookup.assert_called_once_with(GITHUB_URL, "typed-token")
        assert result["credential_used"] == "explicit_token"
        assert result["visibility"] == "private"
        assert "typed-token" not in str(result)

    @pytest.mark.asyncio
    async def test_explicit_token_with_public_metadata_reports_public_visibility(self):
        client = _github_client(_github_metadata(private=False))
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            return_value=_branches(),
        ):
            result = await inspect_repository(
                GITHUB_URL, access_token=synthetic('typed', '-toke', 'n'), client=client
            )

        assert result["status"] == "ready"
        assert result["visibility"] == "public"
        assert result["credential_used"] == "explicit_token"
        assert result["repository"]["is_private"] is False

    @pytest.mark.asyncio
    async def test_changed_project_url_ignores_saved_token_and_uses_current_user_connection(self):
        project = _project(
            url="https://github.com/acme/old-app",
            access_token=encrypt_secret("old-token"),
            source=CredentialSource.TOKEN,
        )
        oauth = _oauth("connection-token")
        client = _github_client(_github_metadata(private=True))
        resolver = AsyncMock()
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.resolve_project_read_credential",
                new=resolver,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches(),
            ) as lookup,
        ):
            result = await inspect_repository(
                GITHUB_URL, project=project, user_id="user-1", client=client
            )

        resolver.assert_not_awaited()
        oauth.resolve_read_token.assert_awaited_once_with("user-1")
        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token=synthetic('conne', 'ction', '-toke', 'n')
        )
        lookup.assert_called_once_with(GITHUB_URL, "connection-token")
        assert result["credential_used"] == "github_connection"
        assert result["visibility"] == "private"
        assert "connection-token" not in str(result)

    @pytest.mark.asyncio
    async def test_changed_project_url_without_connection_falls_back_to_anonymous(self):
        project = _project(
            url="https://github.com/acme/old-app",
            access_token=encrypt_secret("old-token"),
            source=CredentialSource.TOKEN,
        )
        oauth = _oauth()
        client = _github_client(_github_metadata(private=False))
        resolver = AsyncMock()
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.resolve_project_read_credential",
                new=resolver,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches(),
            ) as lookup,
        ):
            result = await inspect_repository(
                GITHUB_URL, project=project, user_id="user-1", client=client
            )

        resolver.assert_not_awaited()
        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token=None
        )
        lookup.assert_called_once_with(GITHUB_URL, None)
        assert result["credential_used"] == "none"
        assert result["visibility"] == "public"

    @pytest.mark.asyncio
    async def test_current_user_connection_used_for_new_github_setup(self):
        oauth = _oauth("connection-token")
        client = _github_client(_github_metadata(private=True))
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches(),
            ) as lookup,
        ):
            result = await inspect_repository(GITHUB_URL, user_id="user-1", client=client)

        oauth.resolve_read_token.assert_awaited_once_with("user-1")
        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token=synthetic('conne', 'ction', '-toke', 'n')
        )
        lookup.assert_called_once_with(GITHUB_URL, "connection-token")
        assert result["credential_used"] == "github_connection"
        assert result["visibility"] == "private"

    @pytest.mark.asyncio
    async def test_current_user_connection_not_used_for_non_github_host(self):
        client = _github_client(_github_metadata())
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service"
            ) as oauth_factory,
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches(),
            ) as lookup,
        ):
            result = await inspect_repository(GITLAB_URL, user_id="user-1", client=client)

        oauth_factory.assert_not_called()
        client.get_repository.assert_not_awaited()
        lookup.assert_called_once_with(GITLAB_URL, None)
        assert result["status"] == "ready"
        assert result["provider"] == "git"
        assert result["visibility"] == "public"
        assert result["credential_used"] == "none"
        assert result["repository"] is None
        assert result["category_suggestion"] is None

    @pytest.mark.asyncio
    async def test_anonymous_github_not_found_returns_authentication_required(self):
        oauth = _oauth()
        client = _github_client(None)
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches"
            ) as lookup,
        ):
            result = await inspect_repository(GITHUB_URL, user_id="user-1", client=client)

        assert result == {
            "status": "credential_required",
            "reason": "authentication_required",
            "provider": "github",
        }
        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token=None
        )
        lookup.assert_not_called()

    @pytest.mark.asyncio
    async def test_explicit_token_github_not_found_returns_access_denied_and_skips_connection(self):
        client = _github_client(None)
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service"
            ) as oauth_factory,
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches"
            ) as lookup,
        ):
            result = await inspect_repository(
                GITHUB_URL,
                access_token=synthetic('bad-t', 'oken'),
                user_id="user-1",
                client=client,
            )

        assert result == {
            "status": "credential_required",
            "reason": "access_denied",
            "provider": "github",
        }
        oauth_factory.assert_not_called()
        lookup.assert_not_called()
        assert "bad-token" not in str(result)

    @pytest.mark.asyncio
    async def test_connection_token_github_not_found_returns_access_denied(self):
        oauth = _oauth("connection-token")
        client = _github_client(None)
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches"
            ) as lookup,
        ):
            result = await inspect_repository(GITHUB_URL, user_id="user-1", client=client)

        assert result == {
            "status": "credential_required",
            "reason": "access_denied",
            "provider": "github",
        }
        lookup.assert_not_called()

    @pytest.mark.asyncio
    async def test_explicit_token_github_auth_error_returns_access_denied(self):
        client = _github_client(error=GitHubAuthError("GitHub denied access."))
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service"
            ) as oauth_factory,
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches"
            ) as lookup,
        ):
            result = await inspect_repository(
                GITHUB_URL,
                access_token=synthetic('bad-t', 'oken'),
                user_id="user-1",
                client=client,
            )

        assert result == {
            "status": "credential_required",
            "reason": "access_denied",
            "provider": "github",
        }
        oauth_factory.assert_not_called()
        lookup.assert_not_called()

    @pytest.mark.asyncio
    async def test_connection_token_github_auth_error_returns_reconnect_required(self):
        oauth = _oauth("connection-token")
        client = _github_client(error=GitHubAuthError("GitHub denied access."))
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches"
            ) as lookup,
        ):
            result = await inspect_repository(GITHUB_URL, user_id="user-1", client=client)

        assert result == {
            "status": "credential_required",
            "reason": "github_reconnect_required",
            "provider": "github",
        }
        lookup.assert_not_called()

    @pytest.mark.asyncio
    async def test_project_bound_connection_uses_owner_token_from_shared_resolver(self):
        project = _project(source=CredentialSource.GITHUB_CONNECTION)
        resolved = ResolvedCredential(
            token=synthetic('owner', '-conn', 'ectio', 'n-tok', 'en'), source="github_connection"
        )
        resolver = AsyncMock(return_value=resolved)
        client = _github_client(_github_metadata(private=True))
        with (
            patch(
                "services.infrastructure.repository_inspection.resolve_project_read_credential",
                new=resolver,
            ),
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service"
            ) as oauth_factory,
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches(),
            ) as lookup,
        ):
            result = await inspect_repository(
                GITHUB_URL, project=project, user_id="editor-1", client=client
            )

        resolver.assert_awaited_once_with(project)
        oauth_factory.assert_not_called()
        client.get_repository.assert_awaited_once_with(
            "acme", "demo-app", access_token=synthetic('owner', '-conn', 'ectio', 'n-tok', 'en')
        )
        lookup.assert_called_once_with(GITHUB_URL, "owner-connection-token")
        assert result["credential_used"] == "github_connection"
        assert result["visibility"] == "private"

    @pytest.mark.asyncio
    async def test_project_bound_connection_issue_returns_reconnect_required_without_network(self):
        project = _project(source=CredentialSource.GITHUB_CONNECTION)
        resolved = ResolvedCredential(
            token=None,
            source="github_connection",
            issue="github_reconnect_required",
        )
        resolver = AsyncMock(return_value=resolved)
        client = _github_client(_github_metadata())
        with (
            patch(
                "services.infrastructure.repository_inspection.resolve_project_read_credential",
                new=resolver,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches"
            ) as lookup,
        ):
            result = await inspect_repository(GITHUB_URL, project=project, client=client)

        resolver.assert_awaited_once_with(project)
        client.get_repository.assert_not_awaited()
        lookup.assert_not_called()
        assert result == {
            "status": "credential_required",
            "reason": "github_reconnect_required",
            "provider": "github",
        }

    @pytest.mark.asyncio
    async def test_current_user_connection_issue_returns_reconnect_required_without_network(self):
        oauth = _oauth(issue="github_reconnect_required")
        client = _github_client(_github_metadata())
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service",
                return_value=oauth,
            ),
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches"
            ) as lookup,
        ):
            result = await inspect_repository(GITHUB_URL, user_id="user-1", client=client)

        client.get_repository.assert_not_awaited()
        lookup.assert_not_called()
        assert result == {
            "status": "credential_required",
            "reason": "github_reconnect_required",
            "provider": "github",
        }

    @pytest.mark.asyncio
    async def test_corrupt_saved_token_raises_safe_error_without_network(self):
        project = _project(
            access_token=synthetic('enc:v', '1:bro', 'ken-c', 'ipher', 'text'),
            source=CredentialSource.TOKEN,
        )
        client = _github_client(_github_metadata())
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches"
        ) as lookup:
            with pytest.raises(RepositoryCredentialError) as excinfo:
                await inspect_repository(GITHUB_URL, project=project, client=client)

        message = str(excinfo.value)
        assert message == INVALID_STORED_TOKEN_MESSAGE
        assert "Update the project token" in message
        assert "broken-ciphertext" not in message
        client.get_repository.assert_not_awaited()
        lookup.assert_not_called()

    @pytest.mark.asyncio
    async def test_invalid_or_ssrf_url_raises_before_credentials_or_network(self):
        client = _github_client(_github_metadata())
        with patch(
            "services.infrastructure.repository_inspection.get_github_oauth_service"
        ) as oauth_factory:
            with pytest.raises(RepoCloneError):
                await inspect_repository(
                    "http://127.0.0.1/private",
                    access_token=synthetic('typed', '-toke', 'n'),
                    user_id="user-1",
                    client=client,
                )

        oauth_factory.assert_not_called()
        client.get_repository.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_github_metadata_success_but_git_auth_failure_with_token_returns_access_denied(self):
        client = _github_client(_github_metadata(private=True))
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoAuthenticationRequiredError(
                "Repository not found or access denied. "
                "Check the repository URL and access token."
            ),
        ):
            result = await inspect_repository(
                GITHUB_URL, access_token=synthetic('typed', '-toke', 'n'), client=client
            )

        assert result == {
            "status": "credential_required",
            "reason": "access_denied",
            "provider": "github",
        }

    @pytest.mark.asyncio
    async def test_github_metadata_success_but_git_auth_failure_anonymous_returns_authentication_required(self):
        client = _github_client(_github_metadata())
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoAuthenticationRequiredError(
                "Repository not found or access denied."
            ),
        ):
            result = await inspect_repository(GITHUB_URL, client=client)

        assert result == {
            "status": "credential_required",
            "reason": "authentication_required",
            "provider": "github",
        }

    @pytest.mark.asyncio
    async def test_github_metadata_rate_limit_returns_unreachable_rate_limited(self):
        client = _github_client(error=GitHubRateLimitError("rate limit"))
        result = await inspect_repository(GITHUB_URL, client=client)
        assert result == {"status": "unreachable", "reason": "rate_limited"}

    @pytest.mark.asyncio
    async def test_github_metadata_timeout_returns_unreachable_timeout(self):
        client = _github_client(
            error=GitHubUnavailableError("GitHub request timed out.")
        )
        result = await inspect_repository(GITHUB_URL, client=client)
        assert result == {"status": "unreachable", "reason": "timeout"}

    @pytest.mark.asyncio
    async def test_github_metadata_unavailable_returns_provider_unavailable(self):
        client = _github_client(
            error=GitHubUnavailableError("GitHub is unavailable right now.")
        )
        result = await inspect_repository(GITHUB_URL, client=client)
        assert result == {"status": "unreachable", "reason": "provider_unavailable"}

    @pytest.mark.asyncio
    async def test_github_other_error_returns_provider_unavailable(self):
        client = _github_client(
            error=GitHubOAuthError("GitHub request could not be completed.")
        )
        result = await inspect_repository(GITHUB_URL, client=client)
        assert result == {"status": "unreachable", "reason": "provider_unavailable"}

    @pytest.mark.asyncio
    async def test_github_git_timeout_returns_unreachable_timeout(self):
        client = _github_client(_github_metadata())
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoCloneError(
                "Repository branch lookup timed out after 30 seconds"
            ),
        ):
            result = await inspect_repository(GITHUB_URL, client=client)
        assert result == {"status": "unreachable", "reason": "timeout"}

    @pytest.mark.asyncio
    async def test_github_git_network_failure_returns_unreachable_network(self):
        client = _github_client(_github_metadata())
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoCloneError(
                "fatal: unable to access 'https://github.com/acme/demo-app': "
                "Could not resolve host: github.com"
            ),
        ):
            result = await inspect_repository(GITHUB_URL, client=client)
        assert result == {"status": "unreachable", "reason": "network"}

    @pytest.mark.asyncio
    async def test_generic_git_anonymous_success_returns_public_without_metadata(self):
        client = _github_client(_github_metadata())
        with (
            patch(
                "services.infrastructure.repository_inspection.get_github_oauth_service"
            ) as oauth_factory,
            patch(
                "services.infrastructure.repository_inspection.list_remote_branches",
                return_value=_branches("main", ["main", "dev"]),
            ) as lookup,
        ):
            result = await inspect_repository(
                GITLAB_URL, user_id="user-1", client=client
            )

        oauth_factory.assert_not_called()
        client.get_repository.assert_not_awaited()
        lookup.assert_called_once_with(GITLAB_URL, None)
        assert result == {
            "status": "ready",
            "provider": "git",
            "visibility": "public",
            "credential_used": "none",
            "default_branch": "main",
            "branches": ["main", "dev"],
            "branches_truncated": False,
            "repository": None,
            "category_suggestion": None,
        }

    @pytest.mark.asyncio
    async def test_generic_git_name_cue_suggestion_uses_only_repository_name(self):
        url = "https://gitlab.com/acme/tools-api"
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            return_value=_branches(),
        ):
            result = await inspect_repository(url)

        assert result["status"] == "ready"
        assert result["provider"] == "git"
        assert result["repository"] is None
        assert result["category_suggestion"] == {
            "category": "api_service",
            "custom_category": None,
            "label": "API Service",
            "reason": "Suggested from repository name suffix -api",
        }

    @pytest.mark.asyncio
    async def test_generic_git_anonymous_auth_failure_returns_authentication_required(self):
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoAuthenticationRequiredError(
                "Repository not found or access denied. "
                "Check the repository URL and access token."
            ),
        ):
            result = await inspect_repository(GITLAB_URL)

        assert result == {
            "status": "credential_required",
            "reason": "authentication_required",
            "provider": "git",
        }

    @pytest.mark.asyncio
    async def test_generic_git_token_success_reports_private_and_explicit_credential(self):
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            return_value=_branches(),
        ) as lookup:
            result = await inspect_repository(GITLAB_URL, access_token=synthetic('git-t', 'oken'))

        lookup.assert_called_once_with(GITLAB_URL, "git-token")
        assert result["status"] == "ready"
        assert result["provider"] == "git"
        assert result["visibility"] == "private"
        assert result["credential_used"] == "explicit_token"
        assert result["repository"] is None
        assert "git-token" not in str(result)

    @pytest.mark.asyncio
    async def test_generic_git_token_auth_failure_returns_access_denied(self):
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoAuthenticationRequiredError(
                "Repository not found or access denied. "
                "Check the repository URL and access token."
            ),
        ):
            result = await inspect_repository(GITLAB_URL, access_token=synthetic('git-t', 'oken'))

        assert result == {
            "status": "credential_required",
            "reason": "access_denied",
            "provider": "git",
        }

    @pytest.mark.asyncio
    async def test_generic_git_non_auth_failure_returns_unreachable_provider_unavailable(self):
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoCloneError(
                "Repository not found or access denied. "
                "Check the repository URL and access token."
            ),
        ):
            result = await inspect_repository(GITLAB_URL)

        assert result == {"status": "unreachable", "reason": "provider_unavailable"}

    @pytest.mark.asyncio
    async def test_generic_git_network_failure_returns_unreachable_network(self):
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            side_effect=RepoCloneError(
                "fatal: unable to access 'https://gitlab.com/acme/platform': "
                "Could not resolve host: gitlab.com"
            ),
        ):
            result = await inspect_repository(GITLAB_URL)

        assert result == {"status": "unreachable", "reason": "network"}

    @pytest.mark.asyncio
    async def test_empty_github_repository_returns_ready_with_empty_branches(self):
        client = _github_client(_github_metadata())
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            return_value={
                "default_branch": None,
                "branches": [],
                "branches_truncated": False,
            },
        ):
            result = await inspect_repository(GITHUB_URL, client=client)

        assert result["status"] == "ready"
        assert result["provider"] == "github"
        assert result["default_branch"] is None
        assert result["branches"] == []
        assert result["branches_truncated"] is False
        assert result["category_suggestion"] == EXPECTED_WEB_SUGGESTION

    @pytest.mark.asyncio
    async def test_truncated_branch_result_sets_truncated_flag(self):
        client = _github_client(_github_metadata())
        with patch(
            "services.infrastructure.repository_inspection.list_remote_branches",
            return_value=_branches("main", ["main"], truncated=True),
        ):
            result = await inspect_repository(GITHUB_URL, client=client)

        assert result["status"] == "ready"
        assert result["branches"] == ["main"]
        assert result["branches_truncated"] is True


class TestRepositoryInspectEndpoint:
    @staticmethod
    def _client(user_id="user-1", authenticated=True):
        app.dependency_overrides.clear()
        if authenticated:
            user = MagicMock(spec=User)
            user.id = user_id
            user.username = "tester"

            async def _override():
                return user

            app.dependency_overrides[get_current_user] = _override
        return TestClient(app)

    def test_requires_authentication(self):
        response = self._client(authenticated=False).post(
            "/api/projects/repository/inspect",
            json={"repository_url": GITHUB_URL},
        )
        assert response.status_code in (401, 403)

    def test_rejects_embedded_credentials_with_422_before_service(self):
        service = AsyncMock(return_value=READY_RESPONSE)
        with patch("routes.projects.inspection.inspect_repository", new=service):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": synthetic("https://", "user:", "pass", "@github.com/acme/demo-app")},
            )
        assert response.status_code == 422
        assert "user:pass" not in response.text
        assert "must not embed credentials" in response.text
        service.assert_not_awaited()

    def test_validates_required_lengths_and_token_length(self):
        service = AsyncMock(return_value=READY_RESPONSE)
        client = self._client()
        long_token = "ghp_" + "x" * 1024
        with patch("routes.projects.inspection.inspect_repository", new=service):
            blank = client.post(
                "/api/projects/repository/inspect",
                json={"repository_url": "   "},
            )
            long_url = client.post(
                "/api/projects/repository/inspect",
                json={"repository_url": "https://github.com/" + "a" * 2050},
            )
            long_token_response = client.post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL, "access_token": long_token},
            )
        assert blank.status_code == 422
        assert long_url.status_code == 422
        assert long_token_response.status_code == 422
        assert long_token not in long_token_response.text
        service.assert_not_awaited()

    def test_passes_request_fields_and_returns_ready_payload(self):
        service = AsyncMock(return_value=READY_RESPONSE)
        with patch("routes.projects.inspection.inspect_repository", new=service):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL, "access_token": synthetic('typed', '-toke', 'n')},
            )
        assert response.status_code == 200
        assert response.json() == READY_RESPONSE
        service.assert_awaited_once_with(
            GITHUB_URL,
            access_token=synthetic('typed', '-toke', 'n'),
            project=None,
            user_id="user-1",
        )

    def test_project_inspection_requires_manage_settings_permission(self):
        project = _project()
        service = AsyncMock(return_value=READY_RESPONSE)
        get_project = AsyncMock(return_value=project)
        has_permission = AsyncMock(return_value=False)
        with (
            patch(
                "routes.projects.inspection.project_service.get_project_by_id",
                new=get_project,
            ),
            patch(
                "routes.projects.inspection.project_service.user_has_permission",
                new=has_permission,
            ),
            patch("routes.projects.inspection.inspect_repository", new=service),
        ):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL, "project_id": "project-1"},
            )

        assert response.status_code == 403
        get_project.assert_awaited_once_with("project-1", "user-1")
        has_permission.assert_awaited_once_with(project, "user-1", "manage_settings")
        service.assert_not_awaited()

    def test_project_inspection_missing_project_returns_404(self):
        service = AsyncMock(return_value=READY_RESPONSE)
        with (
            patch(
                "routes.projects.inspection.project_service.get_project_by_id",
                new=AsyncMock(return_value=None),
            ),
            patch("routes.projects.inspection.inspect_repository", new=service),
        ):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL, "project_id": "missing"},
            )
        assert response.status_code == 404
        service.assert_not_awaited()

    def test_project_inspection_passes_project_and_returns_credential_required(self):
        project = _project()
        service = AsyncMock(
            return_value={
                "status": "credential_required",
                "reason": "authentication_required",
                "provider": "github",
            }
        )
        with (
            patch(
                "routes.projects.inspection.project_service.get_project_by_id",
                new=AsyncMock(return_value=project),
            ),
            patch(
                "routes.projects.inspection.project_service.user_has_permission",
                new=AsyncMock(return_value=True),
            ),
            patch("routes.projects.inspection.inspect_repository", new=service),
        ):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL, "project_id": "project-1"},
            )

        assert response.status_code == 200
        assert response.json() == {
            "status": "credential_required",
            "reason": "authentication_required",
            "provider": "github",
        }
        service.assert_awaited_once_with(
            GITHUB_URL,
            access_token=None,
            project=project,
            user_id="user-1",
        )

    def test_returns_unreachable_payload_shape(self):
        service = AsyncMock(
            return_value={"status": "unreachable", "reason": "timeout"}
        )
        with patch("routes.projects.inspection.inspect_repository", new=service):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL},
            )
        assert response.status_code == 200
        assert response.json() == {"status": "unreachable", "reason": "timeout"}

    def test_credential_error_returns_safe_400(self):
        service = AsyncMock(
            side_effect=RepositoryCredentialError(INVALID_STORED_TOKEN_MESSAGE)
        )
        with patch("routes.projects.inspection.inspect_repository", new=service):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL},
            )
        assert response.status_code == 400
        assert response.json()["detail"] == INVALID_STORED_TOKEN_MESSAGE
        assert "broken" not in response.text

    def test_repo_clone_error_returns_scrubbed_400(self):
        service = AsyncMock(
            side_effect=RepoCloneError(
                "fatal: unable to access "
                "'https://ghp_secretvalue123456@github.com/acme/demo-app'"
            )
        )
        with patch("routes.projects.inspection.inspect_repository", new=service):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL},
            )
        assert response.status_code == 400
        assert response.json()["detail"]
        assert "ghp_secretvalue123456" not in response.text

    def test_unexpected_error_returns_safe_500(self):
        service = AsyncMock(side_effect=RuntimeError("internal ghp_secretvalue123456"))
        with patch("routes.projects.inspection.inspect_repository", new=service):
            response = self._client().post(
                "/api/projects/repository/inspect",
                json={"repository_url": GITHUB_URL},
            )
        assert response.status_code == 500
        assert response.json()["detail"] == (
            "Repository inspection failed. Please try again later."
        )
        assert "ghp_secretvalue123456" not in response.text

    def test_rate_limit_allows_twenty_requests_per_minute(self):
        service = AsyncMock(return_value=READY_RESPONSE)
        client = self._client()
        with patch("routes.projects.inspection.inspect_repository", new=service):
            responses = [
                client.post(
                    "/api/projects/repository/inspect",
                    json={"repository_url": GITHUB_URL},
                )
                for _ in range(21)
            ]
        assert all(r.status_code == 200 for r in responses[:20])
        assert responses[20].status_code == 429
