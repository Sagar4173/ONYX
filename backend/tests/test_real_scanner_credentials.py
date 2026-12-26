"""Credential isolation for real repository scanner clones."""
from tests.secret_fixtures import synthetic
import base64
from unittest.mock import AsyncMock, patch

import pytest
from git import GitCommandError

from services.scanning.scanners.real_scanner import RealSecurityScanner
from utils.repo_clone import RepoCloneError


async def test_scan_forwards_access_token_to_clone(tmp_path):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    with (
        patch.object(
            scanner, "_clone_repository", AsyncMock(return_value=str(tmp_path))
        ) as clone,
        patch.object(scanner, "_cleanup", AsyncMock()),
        patch.object(scanner, "_run_sast_scan", AsyncMock(return_value=[])),
        patch.object(scanner, "_run_secrets_scan", AsyncMock(return_value=[])),
        patch.object(scanner, "_run_dependency_scan", AsyncMock(return_value=[])),
        patch.object(scanner, "_run_code_quality_scan", AsyncMock(return_value=[])),
        patch.object(scanner, "_run_ai_app_scan", AsyncMock(return_value=[])),
        patch.object(scanner, "_get_repo_metadata", AsyncMock(return_value={})),
        patch.object(scanner, "_count_files", return_value={}),
    ):
        await scanner.scan_repository(
            "https://github.com/acme/private.git",
            "main",
            scan_types=["secrets"],
            access_token=synthetic('scan-', 'token'),
        )

    clone.assert_awaited_once_with(
        "https://github.com/acme/private.git", "main", "scan-token"
    )


async def test_clone_uses_credential_isolated_environment_and_no_url_embedding(
    tmp_path,
):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    token = synthetic('ghp_s', 'can_s', 'ecret')
    url = "https://github.com/acme/private.git"

    with patch("services.scanning.scanners.real_scanner.Repo.clone_from") as clone:
        await scanner._clone_repository(url, "main", token)

    args, kwargs = clone.call_args
    assert args[0] == url
    assert "@" not in args[0]
    assert kwargs["branch"] == "main"
    assert kwargs["depth"] == 1
    env = kwargs["env"]
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert env["GIT_CONFIG_COUNT"] == "3"
    assert env["GIT_CONFIG_KEY_0"] == "http.followRedirects"
    assert env["GIT_CONFIG_VALUE_0"] == "false"
    assert env["GIT_CONFIG_KEY_1"] == "http.https://github.com/.extraHeader"
    encoded = base64.b64encode(f"{token}:".encode()).decode()
    assert env["GIT_CONFIG_VALUE_1"] == f"Authorization: Basic {encoded}"
    assert env["GIT_CONFIG_KEY_2"] == "credential.helper"
    assert env["GIT_CONFIG_VALUE_2"] == ""
    assert token not in repr(clone.call_args)


async def test_retry_reuses_token_environment_and_passes_token_to_branch_lookup(
    tmp_path,
):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    missing_branch = GitCommandError(
        "git clone",
        128,
        stderr="fatal: Remote branch main not found in upstream origin",
    )
    token = synthetic('ghp_s', 'can_s', 'ecret')

    with (
        patch(
            "services.scanning.scanners.real_scanner.Repo.clone_from",
            side_effect=[missing_branch, None],
        ) as clone,
        patch(
            "services.scanning.scanners.real_scanner.list_remote_branches",
            return_value={
                "default_branch": "master",
                "branches": ["master"],
                "branches_truncated": False,
            },
        ) as lookup,
    ):
        await scanner._clone_repository(
            "https://github.com/acme/private.git", "main", token
        )

    lookup.assert_called_once_with("https://github.com/acme/private.git", token)
    assert clone.call_count == 2
    first_env = clone.call_args_list[0].kwargs["env"]
    second_env = clone.call_args_list[1].kwargs["env"]
    assert second_env == first_env
    assert second_env["GIT_CONFIG_COUNT"] == "3"
    assert clone.call_args_list[1].kwargs["branch"] == "master"
    assert all(
        token not in str(call.args[0]) for call in clone.call_args_list
    )


async def test_clone_rejects_control_characters_in_token_before_git(tmp_path):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))

    with patch("services.scanning.scanners.real_scanner.Repo.clone_from") as clone:
        with pytest.raises(
            RepoCloneError, match="Repository access token is invalid"
        ):
            await scanner._clone_repository(
                "https://github.com/acme/private.git", "main", "bad\ntoken"
            )

    clone.assert_not_called()
    assert list(tmp_path.iterdir()) == []


async def test_clone_rejects_http_url_with_token_before_git(tmp_path):
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))

    with patch("services.scanning.scanners.real_scanner.Repo.clone_from") as clone:
        with pytest.raises(
            RepoCloneError, match="require an HTTPS clone URL"
        ):
            await scanner._clone_repository(
                "http://github.com/acme/private.git", "main", "secret-token"
            )

    clone.assert_not_called()
    assert list(tmp_path.iterdir()) == []
