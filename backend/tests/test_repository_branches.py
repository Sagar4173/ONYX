"""Tests for remote repository branch discovery."""
from tests.secret_fixtures import synthetic
import subprocess
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app import app
from routes.dependencies import get_current_user
from services.infrastructure.repository_credentials import ResolvedCredential
from utils.repo_branches import list_remote_branches, parse_ls_remote_branches
from utils.repo_clone import RepoCloneError

LS_REMOTE_OUTPUT = (
    "ref: refs/heads/master\tHEAD\n"
    "3e5ec4f1ce4e216dd9ea01fd8fe2d52f44d7a049\tHEAD\n"
    "aaa\trefs/heads/develop\n"
    "bbb\trefs/heads/main\n"
    "ccc\trefs/heads/feature/x\n"
    "ddd\trefs/tags/v1.0\n"
)


class TestParseLsRemoteBranches:
    def test_detects_default_branch_and_puts_it_first(self):
        default_branch, branches, truncated = parse_ls_remote_branches(LS_REMOTE_OUTPUT)

        assert default_branch == "master"
        assert branches == ["master", "develop", "feature/x", "main"]
        assert truncated is False

    def test_deduplicates_branch_refs_and_ignores_non_branch_refs(self):
        output = (
            "ref: refs/heads/main\tHEAD\n"
            "sha\tHEAD\n"
            "sha\trefs/heads/main\n"
            "sha\trefs/heads/main\n"
            "sha\trefs/heads/a\n"
            "sha\trefs/tags/v1\n"
        )

        default_branch, branches, truncated = parse_ls_remote_branches(output)

        assert default_branch == "main"
        assert branches == ["main", "a"]
        assert truncated is False

    def test_returns_none_when_symref_is_missing(self):
        default_branch, branches, truncated = parse_ls_remote_branches(
            "sha\trefs/heads/main\nsha\trefs/heads/dev\n"
        )

        assert default_branch is None
        assert branches == ["dev", "main"]
        assert truncated is False

    def test_marks_truncated_when_branch_count_exceeds_cap(self):
        lines = ["ref: refs/heads/main\tHEAD", "sha\trefs/heads/main"]
        lines += [f"{i:040x}\trefs/heads/b{i:04d}" for i in range(2000)]
        default_branch, branches, truncated = parse_ls_remote_branches("\n".join(lines))

        assert default_branch == "main"
        assert len(branches) == 2000
        assert branches[0] == "main"
        assert branches[-1] == "b1998"
        assert truncated is True

    def test_not_truncated_at_exact_cap(self):
        lines = ["ref: refs/heads/main\tHEAD", "sha\trefs/heads/main"]
        lines += [f"{i:040x}\trefs/heads/b{i:04d}" for i in range(1999)]
        default_branch, branches, truncated = parse_ls_remote_branches("\n".join(lines))

        assert default_branch == "main"
        assert len(branches) == 2000
        assert truncated is False


class TestListRemoteBranches:
    def test_runs_validated_ls_remote_with_symref_and_heads(self):
        completed = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=LS_REMOTE_OUTPUT, stderr=""
        )

        with patch("utils.repo_branches.subprocess.run", return_value=completed) as run:
            result = list_remote_branches("https://github.com/lirantal/daloradius")

        cmd = run.call_args.args[0]
        kwargs = run.call_args.kwargs
        assert cmd == [
            "git",
            "ls-remote",
            "--symref",
            "--",
            "https://github.com/lirantal/daloradius",
            "HEAD",
            "refs/heads/*",
        ]
        assert kwargs["timeout"] > 0
        assert kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0"
        assert result == {
            "default_branch": "master",
            "branches": ["master", "develop", "feature/x", "main"],
            "branches_truncated": False,
        }

    def test_rejects_non_public_or_local_urls_before_running_git(self):
        with patch("utils.repo_branches.subprocess.run") as run:
            with pytest.raises(RepoCloneError):
                list_remote_branches("http://127.0.0.1/private")

        run.assert_not_called()

    def test_passes_https_token_via_git_config_env_not_argv(self):
        completed = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=LS_REMOTE_OUTPUT, stderr=""
        )

        with patch("utils.repo_branches.subprocess.run", return_value=completed) as run:
            list_remote_branches(
                "https://github.com/owner/private", token=synthetic('ghp_s', 'upers', 'ecret', 'token')
            )

        cmd = run.call_args.args[0]
        env = run.call_args.kwargs["env"]
        assert "ghp_supersecrettoken" not in " ".join(cmd)
        config_keys = [
            env[f"GIT_CONFIG_KEY_{i}"]
            for i in range(int(env["GIT_CONFIG_COUNT"]))
        ]
        assert "http.followRedirects" in config_keys
        assert any(key.endswith("/.extraHeader") for key in config_keys)

    def test_timeout_raises_safe_clone_error(self):
        with patch(
            "utils.repo_branches.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="git", timeout=1),
        ):
            with pytest.raises(RepoCloneError, match="timed out"):
                list_remote_branches("https://github.com/owner/repo")

    def test_auth_failure_is_sanitized(self):
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=128,
            stdout="",
            stderr="fatal: Authentication failed for 'https://ghp_secret@github.com/owner/private'",
        )

        with patch("utils.repo_branches.subprocess.run", return_value=completed):
            with pytest.raises(RepoCloneError) as exc_info:
                list_remote_branches("https://github.com/owner/private")

        message = str(exc_info.value)
        assert "access denied" in message.lower() or "not found" in message.lower()
        assert "ghp_secret" not in message
        assert "Authentication failed" not in message

    def test_empty_repository_returns_empty_branch_list(self):
        completed = subprocess.CompletedProcess(
            args=[], returncode=0, stdout="", stderr=""
        )
        with patch("utils.repo_branches.subprocess.run", return_value=completed):
            result = list_remote_branches("https://github.com/owner/empty")
        assert result == {
            "default_branch": None,
            "branches": [],
            "branches_truncated": False,
        }

    def test_reports_truncation_from_git_output(self):
        lines = ["ref: refs/heads/main\tHEAD", "sha\trefs/heads/main"]
        lines += [f"{i:040x}\trefs/heads/b{i:04d}" for i in range(2000)]
        completed = subprocess.CompletedProcess(
            args=[], returncode=0, stdout="\n".join(lines), stderr=""
        )
        with patch("utils.repo_branches.subprocess.run", return_value=completed):
            result = list_remote_branches("https://github.com/owner/large")
        assert result["branches_truncated"] is True
        assert result["branches"][0] == "main"
        assert len(result["branches"]) == 2000


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def _client():
    user = MagicMock()
    user.id = "user-1"
    user.username = "tester"

    async def _override():
        return user

    app.dependency_overrides[get_current_user] = _override
    return TestClient(app), user


class TestRepositoryBranchesEndpoint:
    def test_requires_authentication(self):
        client = TestClient(app)

        response = client.post(
            "/api/projects/repository/branches",
            json={"repository_url": "https://github.com/lirantal/daloradius"},
        )

        assert response.status_code in (401, 403)

    def test_returns_default_branch_and_branch_list(self):
        client, _user = _client()
        result = {"default_branch": "master", "branches": ["master", "develop"]}

        with patch(
            "routes.projects.branches.list_remote_branches", return_value=result
        ) as lookup:
            response = client.post(
                "/api/projects/repository/branches",
                json={"repository_url": "https://github.com/lirantal/daloradius"},
            )

        assert response.status_code == 200
        assert response.json() == {**result, "branches_truncated": False}
        lookup.assert_called_once_with("https://github.com/lirantal/daloradius", None)

    @pytest.mark.parametrize(
        "url",
        [
            "https://ghp_secret@github.com/owner/repo.git",
            "https://github.com/owner/repo.git?access_token=secret",
        ],
    )
    def test_rejects_embedded_credentials(self, url):
        client, _user = _client()

        with patch("routes.projects.branches.list_remote_branches") as lookup:
            response = client.post(
                "/api/projects/repository/branches",
                json={"repository_url": url},
            )

        assert response.status_code == 422
        lookup.assert_not_called()

    def test_maps_repo_errors_to_safe_400(self):
        client, _user = _client()

        with patch(
            "routes.projects.branches.list_remote_branches",
            side_effect=RepoCloneError(
                "Repository not found or access denied. Check the repository URL and access token."
            ),
        ):
            response = client.post(
                "/api/projects/repository/branches",
                json={"repository_url": "https://github.com/owner/private"},
            )

        assert response.status_code == 400
        assert response.json()["detail"] == (
            "Repository not found or access denied. Check the repository URL and access token."
        )

    def test_uses_saved_project_token_for_matching_url(self):
        client, user = _client()
        project = SimpleNamespace(
            owner_id=str(user.id),
            team_members=[],
            repository=SimpleNamespace(
                url="https://github.com/owner/private",
                access_token=synthetic('ghp_s', 'avedt', 'oken'),
            ),
        )
        result = {"default_branch": "main", "branches": ["main"]}

        with (
            patch(
                "routes.projects.branches.project_service.get_project_by_id",
                new=AsyncMock(return_value=project),
            ),
            patch(
                "routes.projects.branches.project_service.user_has_permission",
                new=AsyncMock(return_value=True),
            ),
            patch(
                "routes.projects.branches.list_remote_branches", return_value=result
            ) as lookup,
        ):
            response = client.post(
                "/api/projects/repository/branches",
                json={
                    "repository_url": "https://github.com/owner/private",
                    "project_id": "project-1",
                },
            )

        assert response.status_code == 200
        lookup.assert_called_once_with(
            "https://github.com/owner/private", "ghp_savedtoken"
        )

    def test_does_not_reuse_saved_token_for_a_different_url(self):
        client, user = _client()
        project = SimpleNamespace(
            owner_id=str(user.id),
            team_members=[],
            repository=SimpleNamespace(
                url="https://github.com/owner/private",
                access_token=synthetic('ghp_s', 'avedt', 'oken'),
            ),
        )
        result = {"default_branch": "main", "branches": ["main"]}

        with (
            patch(
                "routes.projects.branches.project_service.get_project_by_id",
                new=AsyncMock(return_value=project),
            ),
            patch(
                "routes.projects.branches.project_service.user_has_permission",
                new=AsyncMock(return_value=True),
            ),
            patch(
                "routes.projects.branches.list_remote_branches", return_value=result
            ) as lookup,
        ):
            response = client.post(
                "/api/projects/repository/branches",
                json={
                    "repository_url": "https://github.com/other/repo",
                    "project_id": "project-1",
                },
            )

        assert response.status_code == 200
        lookup.assert_called_once_with("https://github.com/other/repo", None)

    def test_explicit_access_token_is_forwarded(self):
        client, _user = _client()
        result = {"default_branch": "main", "branches": ["main"]}

        with patch(
            "routes.projects.branches.list_remote_branches", return_value=result
        ) as lookup:
            response = client.post(
                "/api/projects/repository/branches",
                json={
                    "repository_url": "https://github.com/owner/private",
                    "access_token": synthetic('ghp_t', 'ypedt', 'oken'),
                },
            )

        assert response.status_code == 200
        lookup.assert_called_once_with(
            "https://github.com/owner/private", "ghp_typedtoken"
        )

    def test_uses_connection_token_from_shared_resolver(self):
        client, user = _client()
        url = "https://github.com/owner/private"
        project = SimpleNamespace(
            owner_id=str(user.id),
            team_members=[],
            repository=SimpleNamespace(url=url),
        )
        resolved = ResolvedCredential(token=synthetic('conne', 'ction', '-toke', 'n'), source="github_connection")
        with (
            patch(
                "routes.projects.branches.project_service.get_project_by_id",
                new=AsyncMock(return_value=project),
            ),
            patch(
                "routes.projects.branches.project_service.user_has_permission",
                new=AsyncMock(return_value=True),
            ),
            patch(
                "routes.projects.branches.resolve_project_read_credential",
                new=AsyncMock(return_value=resolved),
            ) as resolver,
            patch(
                "routes.projects.branches.list_remote_branches",
                return_value={"default_branch": "main", "branches": ["main"]},
            ) as lookup,
        ):
            response = client.post(
                "/api/projects/repository/branches",
                json={"repository_url": url, "project_id": "project-1"},
            )

        assert response.status_code == 200
        assert response.json() == {
            "default_branch": "main",
            "branches": ["main"],
            "branches_truncated": False,
        }
        lookup.assert_called_once_with(url, "connection-token")
        resolver.assert_awaited_once_with(project)

    def test_reports_reconnect_required_for_unusable_connection(self):
        client, user = _client()
        url = "https://github.com/owner/private"
        project = SimpleNamespace(
            owner_id=str(user.id),
            team_members=[],
            repository=SimpleNamespace(url=url),
        )
        resolved = ResolvedCredential(
            token=None,
            source="github_connection",
            issue="github_reconnect_required",
        )
        with (
            patch(
                "routes.projects.branches.project_service.get_project_by_id",
                new=AsyncMock(return_value=project),
            ),
            patch(
                "routes.projects.branches.project_service.user_has_permission",
                new=AsyncMock(return_value=True),
            ),
            patch(
                "routes.projects.branches.resolve_project_read_credential",
                new=AsyncMock(return_value=resolved),
            ),
            patch("routes.projects.branches.list_remote_branches") as lookup,
        ):
            response = client.post(
                "/api/projects/repository/branches",
                json={"repository_url": url, "project_id": "project-1"},
            )

        assert response.status_code == 400
        assert "Reconnect GitHub or add a project access token" in response.json()["detail"]
        lookup.assert_not_called()

    def test_undecryptable_saved_token_returns_actionable_400(self):
        client, user = _client()
        url = "https://github.com/owner/private"
        project = SimpleNamespace(
            owner_id=str(user.id),
            team_members=[],
            repository=SimpleNamespace(url=url, access_token=synthetic('enc:v', '1:bro', 'ken-c', 'ipher', 'text')),
        )
        with (
            patch(
                "routes.projects.branches.project_service.get_project_by_id",
                new=AsyncMock(return_value=project),
            ),
            patch(
                "routes.projects.branches.project_service.user_has_permission",
                new=AsyncMock(return_value=True),
            ),
            patch("routes.projects.branches.list_remote_branches") as lookup,
        ):
            response = client.post(
                "/api/projects/repository/branches",
                json={"repository_url": url, "project_id": "project-1"},
            )

        assert response.status_code == 400
        assert "Update the project token" in response.json()["detail"]
        assert "broken-ciphertext" not in response.text
        lookup.assert_not_called()

    def test_returns_branches_truncated_flag(self):
        client, _user = _client()
        result = {
            "default_branch": "main",
            "branches": ["main"],
            "branches_truncated": True,
        }
        with patch(
            "routes.projects.branches.list_remote_branches", return_value=result
        ):
            response = client.post(
                "/api/projects/repository/branches",
                json={"repository_url": "https://github.com/owner/large"},
            )
        assert response.status_code == 200
        assert response.json() == result

    def test_empty_repository_returns_ok_with_no_branches(self):
        client, _user = _client()
        with patch(
            "routes.projects.branches.list_remote_branches",
            return_value={"default_branch": None, "branches": []},
        ):
            response = client.post(
                "/api/projects/repository/branches",
                json={"repository_url": "https://github.com/owner/empty"},
            )
        assert response.status_code == 200
        assert response.json() == {
            "default_branch": None,
            "branches": [],
            "branches_truncated": False,
        }
