"""Write paths resolve shared project tokens and keep them out of URLs/argv."""
from tests.secret_fixtures import synthetic
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from models.project import CredentialSource
from models.report import GitMetadata
from services.infrastructure.repository_credentials import (
    INVALID_STORED_TOKEN_MESSAGE,
    WRITE_READ_ONLY_MESSAGE,
    ResolvedCredential,
)
from services.scm import auto_fix_service as auto_fix_module
from services.scm.auto_fix_service import AutoFixError, AutoFixService


def _scan_report(
    project_id="proj-1",
    repo_url="https://github.com/owner/test-repo",
):
    return SimpleNamespace(
        project_id=project_id,
        git_metadata=GitMetadata(
            repository_url=repo_url,
            branch="main",
            commit_hash="abc123",
            event_type="push",
        ),
    )


def _project(
    url="https://github.com/owner/test-repo",
    token=None,
    source="token",
):
    return SimpleNamespace(
        repository=SimpleNamespace(
            url=url,
            access_token=token,
            credential_source=CredentialSource(source),
        ),
    )


class TestAutoFixWriteCredential:
    async def test_uses_shared_write_resolver_for_project_token(self):
        project = _project(token=synthetic('proje', 'ct-to', 'ken'))
        resolver = AsyncMock(
            return_value=ResolvedCredential(
                token=synthetic('proje', 'ct-to', 'ken'), source="saved_token"
            )
        )
        with (
            patch.object(
                auto_fix_module.Project,
                "find_one",
                AsyncMock(return_value=project),
            ) as lookup,
            patch.object(
                auto_fix_module,
                "resolve_project_write_credential",
                new=resolver,
            ),
        ):
            token = await AutoFixService()._resolve_token(_scan_report())

        assert token == synthetic('proje', 'ct-to', 'ken')
        lookup.assert_awaited_once_with({"project_id": "proj-1"})
        resolver.assert_awaited_once_with(project)

    async def test_rejects_connection_backed_project_with_read_only_message(self):
        project = _project(token=None, source="github_connection")
        with patch.object(
            auto_fix_module.Project,
            "find_one",
            AsyncMock(return_value=project),
        ):
            with pytest.raises(AutoFixError) as excinfo:
                await AutoFixService()._resolve_token(_scan_report())

        assert str(excinfo.value) == WRITE_READ_ONLY_MESSAGE

    async def test_rejects_undecryptable_saved_token_without_ciphertext(
        self,
    ):
        ciphertext = "enc:v1:not-a-valid-fernet-token"
        project = _project(token=ciphertext, source="token")
        with patch.object(
            auto_fix_module.Project,
            "find_one",
            AsyncMock(return_value=project),
        ):
            with pytest.raises(AutoFixError) as excinfo:
                await AutoFixService()._resolve_token(_scan_report())

        assert str(excinfo.value) == INVALID_STORED_TOKEN_MESSAGE
        assert "not-a-valid-fernet-token" not in str(excinfo.value)

    def test_clone_rejects_http_url_with_token_and_cleans_temp_dir(
        self, tmp_path, caplog
    ):
        service = AutoFixService()
        local_path = tmp_path / "clone"
        local_path.mkdir()
        token = synthetic('ghp_s', 'ecret', '_writ', 'e_tok', 'en')
        with (
            patch("git.Repo.clone_from") as clone,
            patch.object(
                auto_fix_module.tempfile,
                "mkdtemp",
                return_value=str(local_path),
            ),
            caplog.at_level(logging.WARNING),
        ):
            with pytest.raises(AutoFixError) as excinfo:
                service._clone_repo(
                    "http://github.com/owner/repo.git", "main", token
                )

        assert str(excinfo.value) == (
            "Repository access tokens require an HTTPS clone URL"
        )
        clone.assert_not_called()
        assert not local_path.exists()
        assert token not in caplog.text
