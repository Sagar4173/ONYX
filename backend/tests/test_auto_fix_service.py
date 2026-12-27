import base64
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from git.exc import GitCommandError

from models.project import CredentialSource
from models.report import (
    GitMetadata,
    ScannerType,
    ScanReport,
    ScanResult,
    ScanStatus,
    SeverityLevel,
    VulnerabilityFinding,
)
from services.scm.auto_fix_service import AutoFixError, AutoFixService
from tests.secret_fixtures import synthetic


@pytest.fixture
def finding():
    return VulnerabilityFinding(
        id="finding-001",
        scanner=ScannerType.SEMGREP,
        rule_id="rule-1",
        title="SQL Injection",
        description="SQL injection in login endpoint",
        severity=SeverityLevel.CRITICAL,
        file_path="app/auth.py",
        line_start=10,
        line_end=12,
        code_snippet="cursor.execute(f'SELECT * FROM users WHERE id = {user_id}')",
        remediation="Use parameterized queries",
        remediation_code="cursor.execute('SELECT * FROM users WHERE id = ?', (user_id,))",
        fix_effort="low",
    )


@pytest.fixture
def scan_result(finding):
    return ScanResult(
        scanner=ScannerType.SEMGREP,
        status=ScanStatus.COMPLETED,
        findings=[finding],
    )


@pytest.fixture
def scan_report(scan_result):
    sr = MagicMock(spec=ScanReport)
    sr.project_name = "test-repo"
    sr.scan_id = "scan-001"
    sr.user_id = "user-1"
    sr.project_id = "proj-1"
    sr.total_findings = 1
    sr.scan_results = [scan_result]
    sr.git_metadata = GitMetadata(
        repository_url="https://github.com/owner/test-repo",
        branch="main",
        commit_hash="abc123",
        event_type="push",
    )
    sr.metadata = {}
    sr.save = AsyncMock()
    return sr


@pytest.fixture
def service():
    return AutoFixService()


class TestFindFinding:
    def test_finds_existing_finding(self, service, scan_report):
        result = service._find_finding(scan_report, "finding-001")
        assert result is not None
        assert result.id == "finding-001"

    def test_returns_none_for_missing(self, service, scan_report):
        result = service._find_finding(scan_report, "nonexistent")
        assert result is None

    def test_returns_none_for_empty_results(self, service, scan_report):
        scan_report.scan_results = []
        result = service._find_finding(scan_report, "finding-001")
        assert result is None


class TestDetectPlatform:
    def test_github(self, service):
        assert service._detect_platform("https://github.com/owner/repo") == "github"

    def test_gitlab(self, service):
        assert service._detect_platform("https://gitlab.com/owner/repo") == "gitlab"

    def test_bitbucket(self, service):
        assert service._detect_platform("https://bitbucket.org/owner/repo") == "bitbucket"

    def test_unsupported(self, service):
        with pytest.raises(AutoFixError):
            service._detect_platform("https://example.com/owner/repo")

    @pytest.mark.parametrize(
        "url",
        [
            "https://github.enterprise.example/owner/repo",
            "https://gitlab.corp.example/owner/repo",
            "https://github.com.evil.example/owner/repo",
        ],
    )
    def test_self_hosted_or_lookalike_hosts_rejected(self, service, url):
        with pytest.raises(AutoFixError):
            service._detect_platform(url)


class TestParseRepoInfo:
    def test_standard_url(self, service):
        owner, repo = service._parse_repo_info("https://github.com/owner/my-repo")
        assert owner == "owner"
        assert repo == "my-repo"

    def test_with_git_suffix(self, service):
        owner, repo = service._parse_repo_info("https://github.com/owner/repo.git")
        assert owner == "owner"
        assert repo == "repo"

    def test_too_few_parts(self, service):
        with pytest.raises(AutoFixError):
            service._parse_repo_info("https://github.com/single")


def _mock_httpx_client(status_code, text, json_data=None):
    response = MagicMock()
    response.status_code = status_code
    response.text = text
    response.json = MagicMock(return_value=json_data or {})
    client = AsyncMock()
    client.post = AsyncMock(return_value=response)
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=client)
    context.__aexit__ = AsyncMock(return_value=False)
    return context


class TestResolveToken:
    @staticmethod
    def _project(url, token):
        return SimpleNamespace(
            repository=SimpleNamespace(
                url=url,
                access_token=token,
                credential_source=CredentialSource.TOKEN,
            )
        )

    async def test_personal_report_never_uses_global_token(self, service, scan_report):
        scan_report.project_id = None
        assert await service._resolve_token(scan_report) is None

    async def test_project_token_used_for_matching_repository(
        self, service, scan_report
    ):
        scan_report.project_id = "507f1f77bcf86cd799439011"
        project = self._project("https://github.com/owner/test-repo.git", "project-token")
        with patch(
            "services.scm.auto_fix_service.Project.get",
            AsyncMock(return_value=project),
        ):
            assert await service._resolve_token(scan_report) == "project-token"

    async def test_legacy_project_lookup_uses_project_id_field(
        self, service, scan_report
    ):
        scan_report.project_id = "proj-1"
        project = self._project("https://github.com/owner/test-repo", "project-token")
        with patch(
            "services.scm.auto_fix_service.Project.find_one",
            AsyncMock(return_value=project),
        ) as find_one:
            assert await service._resolve_token(scan_report) == "project-token"
        find_one.assert_awaited_once_with({"project_id": "proj-1"})

    async def test_token_withheld_when_repository_does_not_match(
        self, service, scan_report
    ):
        scan_report.project_id = "507f1f77bcf86cd799439011"
        project = self._project("https://github.com/owner/other-repo.git", "project-token")
        with patch(
            "services.scm.auto_fix_service.Project.get",
            AsyncMock(return_value=project),
        ):
            assert await service._resolve_token(scan_report) is None

    async def test_project_without_token_does_not_fall_back(
        self, service, scan_report
    ):
        scan_report.project_id = "507f1f77bcf86cd799439011"
        project = self._project("https://github.com/owner/test-repo", None)
        with patch(
            "services.scm.auto_fix_service.Project.get",
            AsyncMock(return_value=project),
        ):
            assert await service._resolve_token(scan_report) is None


class TestCredentialHygiene:
    def test_clone_failure_message_is_generic(self, service, tmp_path, caplog):
        secret_url = synthetic("https://", "ghp_", "leakedtoken", "123456", "@github.com/owner/repo.git")
        error = GitCommandError(
            "git clone", 128, stderr=f"fatal: unable to access '{secret_url}': 403"
        )
        with (
            patch("git.Repo.clone_from", side_effect=error),
            patch(
                "services.scm.auto_fix_service.tempfile.mkdtemp",
                return_value=str(tmp_path / "clone"),
            ),
            caplog.at_level(logging.WARNING),
        ):
            with pytest.raises(AutoFixError) as excinfo:
                service._clone_repo("https://github.com/owner/repo.git", "main", None)

        message = str(excinfo.value)
        assert message == "Git clone failed - check repository access and try again"
        assert "ghp_leakedtoken123456" not in message
        assert secret_url not in message
        assert "ghp_leakedtoken123456" not in caplog.text
        assert "[REDACTED]" in caplog.text

    def test_push_failure_message_is_generic(self, service, caplog):
        secret_url = synthetic("https://", "ghp_", "leakedtoken", "123456", "@github.com/owner/repo.git")
        error = GitCommandError(
            "git push", 128, stderr=f"fatal: authentication failed for '{secret_url}'"
        )
        repo = MagicMock()
        repo.remote.return_value.push.side_effect = error
        with patch("git.Repo", return_value=repo), caplog.at_level(logging.WARNING):
            with pytest.raises(AutoFixError) as excinfo:
                service._push_branch(
                    "tmp", "branch", None, "https://github.com/owner/repo.git"
                )

        message = str(excinfo.value)
        assert message == "Git push failed - check repository access and try again"
        assert "ghp_leakedtoken123456" not in message
        assert "ghp_leakedtoken123456" not in caplog.text
        assert "[REDACTED]" in caplog.text

    @pytest.mark.asyncio
    async def test_github_pr_failure_hides_response_body(self, service, caplog):
        context = _mock_httpx_client(
            401, "token ghp_leakedtoken123456 is invalid"
        )
        with patch(
            "services.scm.auto_fix_service.httpx.AsyncClient", return_value=context
        ):
            with caplog.at_level(logging.WARNING):
                with pytest.raises(AutoFixError) as excinfo:
                    await service._create_github_pr(
                        "owner", "repo", "main", "branch", "title", "body", "ghp_token"
                    )

        message = str(excinfo.value)
        assert message == "GitHub PR creation failed (HTTP 401)"
        assert "ghp_leakedtoken123456" not in message
        assert "ghp_leakedtoken123456" not in caplog.text
        assert "[REDACTED]" in caplog.text

    @pytest.mark.asyncio
    async def test_gitlab_mr_failure_hides_response_body(self, service, caplog):
        context = _mock_httpx_client(
            500, synthetic("glpat-", "leakedtoken", "1234567890", " rejected")
        )
        with patch(
            "services.scm.auto_fix_service.httpx.AsyncClient", return_value=context
        ):
            with caplog.at_level(logging.WARNING):
                with pytest.raises(AutoFixError) as excinfo:
                    await service._create_gitlab_pr(
                        "https://gitlab.com/owner/repo.git",
                        "main",
                        "branch",
                        "title",
                        "body",
                        "glpat-token",
                    )

        message = str(excinfo.value)
        assert message == "GitLab MR creation failed (HTTP 500)"
        assert synthetic("glpat-", "leakedtoken", "1234567890") not in message
        assert synthetic("glpat-", "leakedtoken", "1234567890") not in caplog.text
        assert "[REDACTED]" in caplog.text

    @pytest.mark.asyncio
    async def test_bitbucket_pr_failure_hides_response_body(self, service, caplog):
        context = _mock_httpx_client(
            401, "Bearer ATBBleakedtoken123456 is invalid"
        )
        with patch(
            "services.scm.auto_fix_service.httpx.AsyncClient", return_value=context
        ):
            with caplog.at_level(logging.WARNING):
                with pytest.raises(AutoFixError) as excinfo:
                    await service._create_bitbucket_pr(
                        "owner",
                        "repo",
                        "main",
                        "branch",
                        "title",
                        "body",
                        "ATBBleakedtoken123456",
                    )

        message = str(excinfo.value)
        assert message == "Bitbucket PR creation failed (HTTP 401)"
        assert "ATBBleakedtoken123456" not in message
        assert "ATBBleakedtoken123456" not in caplog.text
        assert "[REDACTED]" in caplog.text

    def test_detect_platform_error_omits_url(self, service):
        url = "https://ghp_leakedtoken123456@example.com/owner/repo.git"
        with pytest.raises(AutoFixError) as excinfo:
            service._detect_platform(url)

        assert str(excinfo.value) == "Unsupported SCM platform"
        assert "ghp_leakedtoken123456" not in str(excinfo.value)

    def test_parse_repo_info_error_omits_url(self, service):
        url = "https://ghp_leakedtoken123456@github.com/single"
        with pytest.raises(AutoFixError) as excinfo:
            service._parse_repo_info(url)

        assert str(excinfo.value) == "Could not parse repository owner/name from URL"
        assert "ghp_leakedtoken123456" not in str(excinfo.value)

    def test_clone_injects_token_for_https(self, service, tmp_path):
        clone = MagicMock()
        local_path = str(tmp_path / "clone")
        with (
            patch("git.Repo.clone_from", clone),
            patch(
                "services.scm.auto_fix_service.tempfile.mkdtemp",
                return_value=local_path,
            ),
        ):
            result = service._clone_repo(
                "https://github.com/owner/repo.git", "main", "ghp_token"
            )

        assert result == local_path
        args, kwargs = clone.call_args
        assert args == ("https://github.com/owner/repo.git", local_path)
        assert kwargs["branch"] == "main"
        assert kwargs["depth"] == 1
        env = kwargs["env"]
        assert env["GIT_TERMINAL_PROMPT"] == "0"
        assert env["GIT_CONFIG_COUNT"] == "3"
        assert env["GIT_CONFIG_KEY_0"] == "http.followRedirects"
        assert env["GIT_CONFIG_VALUE_0"] == "false"
        encoded = base64.b64encode(b"ghp_token:").decode()
        assert env["GIT_CONFIG_KEY_1"] == (
            "http.https://github.com/.extraHeader"
        )
        assert env["GIT_CONFIG_VALUE_1"] == f"Authorization: Basic {encoded}"
        assert env["GIT_CONFIG_KEY_2"] == "credential.helper"
        assert env["GIT_CONFIG_VALUE_2"] == ""
        assert "ghp_token" not in repr(clone.call_args)

    @pytest.mark.parametrize(
        "url",
        [
            "ssh://git@github.com/owner/repo.git",
            "git@github.com:owner/repo.git",
        ],
    )
    def test_clone_does_not_rewrite_non_http_urls(self, service, tmp_path, url):
        clone = MagicMock()
        local_path = str(tmp_path / "clone")
        with (
            patch("git.Repo.clone_from", clone),
            patch(
                "services.scm.auto_fix_service.tempfile.mkdtemp",
                return_value=local_path,
            ),
        ):
            service._clone_repo(url, "main", "ghp_token")

        args, kwargs = clone.call_args
        assert args == (url, local_path)
        assert kwargs["branch"] == "main"
        assert kwargs["depth"] == 1
        assert kwargs["env"] == {
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.followRedirects",
            "GIT_CONFIG_VALUE_0": "false",
        }
        assert "ghp_token" not in repr(clone.call_args)

    def test_push_injects_token_only_for_https(self, service):
        repo = MagicMock()
        with patch("git.Repo", return_value=repo):
            service._push_branch(
                "tmp",
                "branch",
                "ghp_token",
                "https://github.com/owner/repo.git",
            )
        push = repo.remote.return_value.push
        kwargs = push.call_args.kwargs
        assert kwargs["refspec"] == "branch:branch"
        assert "push_url" not in kwargs
        env = kwargs["env"]
        assert env["GIT_TERMINAL_PROMPT"] == "0"
        assert env["GIT_CONFIG_COUNT"] == "3"
        assert env["GIT_CONFIG_KEY_0"] == "http.followRedirects"
        assert env["GIT_CONFIG_VALUE_0"] == "false"
        encoded = base64.b64encode(b"ghp_token:").decode()
        assert env["GIT_CONFIG_VALUE_1"] == f"Authorization: Basic {encoded}"
        assert "ghp_token" not in repr(push.call_args)

        repo = MagicMock()
        with patch("git.Repo", return_value=repo):
            service._push_branch(
                "tmp",
                "branch",
                "ghp_token",
                "ssh://git@github.com/owner/repo.git",
            )
        push = repo.remote.return_value.push
        kwargs = push.call_args.kwargs
        assert kwargs["refspec"] == "branch:branch"
        assert "push_url" not in kwargs
        assert kwargs["env"] == {
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.followRedirects",
            "GIT_CONFIG_VALUE_0": "false",
        }
        assert "ghp_token" not in repr(push.call_args)

    def test_pushes_to_origin_with_real_git_cli(self, tmp_path, service):
        from git import Repo

        bare = tmp_path / "remote.git"
        Repo.init(bare, bare=True)
        seed = tmp_path / "seed"
        seed_repo = Repo.init(seed)
        with seed_repo.config_writer() as config:
            config.set_value("user", "name", "ONYX Test")
            config.set_value("user", "email", "onyx-test@example.com")
        (seed / "README.md").write_text("seed\n", encoding="utf-8")
        seed_repo.index.add(["README.md"])
        seed_repo.index.commit("seed")
        seed_repo.create_remote("origin", str(bare)).push(
            "HEAD:refs/heads/main"
        )

        clone = tmp_path / "clone"
        Repo.clone_from(str(bare), clone, branch="main")
        clone_repo = Repo(clone)
        with clone_repo.config_writer() as config:
            config.set_value("user", "name", "ONYX Test")
            config.set_value("user", "email", "onyx-test@example.com")
        clone_repo.create_head("onyx-live-test").checkout()
        (clone / "probe.txt").write_text("probe\n", encoding="utf-8")
        clone_repo.index.add(["probe.txt"])
        clone_repo.index.commit("probe")

        service._push_branch(str(clone), "onyx-live-test", None, str(bare))

        remote_heads = {head.name for head in Repo(bare).refs}
        assert "onyx-live-test" in remote_heads


class TestBitbucketPullRequest:
    @pytest.mark.asyncio
    async def test_creates_pull_request(self, service):
        context = _mock_httpx_client(
            201,
            "{}",
            json_data={
                "id": 7,
                "links": {
                    "html": {
                        "href": "https://bitbucket.org/owner/repo/pull-requests/7"
                    }
                },
            },
        )
        with patch(
            "services.scm.auto_fix_service.httpx.AsyncClient", return_value=context
        ):
            url, number = await service._create_bitbucket_pr(
                "owner",
                "repo",
                "main",
                "onyx-auto-fix/branch",
                "Fix SQL Injection",
                "## Body",
                "ATBBtoken",
            )

        assert url == "https://bitbucket.org/owner/repo/pull-requests/7"
        assert number == 7
        client = context.__aenter__.return_value
        client.post.assert_awaited_once_with(
            "https://api.bitbucket.org/2.0/repositories/owner/repo/pullrequests",
            json={
                "title": "Fix SQL Injection",
                "description": "## Body",
                "source": {"branch": {"name": "onyx-auto-fix/branch"}},
                "destination": {"branch": {"name": "main"}},
                "close_source_branch": False,
            },
            headers={
                "Authorization": "Bearer ATBBtoken",
                "User-Agent": "onyx-security-platform",
            },
        )

    @pytest.mark.asyncio
    async def test_create_pr_dispatches_to_bitbucket(
        self, service, scan_report, finding
    ):
        service._create_bitbucket_pr = AsyncMock(
            return_value=("https://bitbucket.org/owner/repo/pull-requests/7", 7)
        )
        url, number = await service._create_pr(
            repo_url="https://bitbucket.org/owner/repo.git",
            branch="main",
            branch_name="onyx-auto-fix/branch",
            finding=finding,
            token=synthetic('ATBBt', 'oken'),
            scan_report=scan_report,
        )

        assert url == "https://bitbucket.org/owner/repo/pull-requests/7"
        assert number == 7
        args = service._create_bitbucket_pr.await_args.args
        assert args[:4] == ("owner", "repo", "main", "onyx-auto-fix/branch")
        assert finding.title in args[4]


class TestOpenPrForPatchPath:
    @pytest.mark.asyncio
    async def test_branch_push_pr_sequence(self, service, scan_report, finding, tmp_path):
        (tmp_path / "app").mkdir()
        target = tmp_path / "app" / "auth.py"
        target.write_text("x = 1\n", encoding="utf-8")
        with (
            patch.object(service, "_resolve_token", AsyncMock(return_value="ghp_token")),
            patch.object(service, "_create_branch_and_commit", return_value="onyx-auto-fix/b1"),
            patch.object(service, "_push_branch"),
            patch.object(service, "_create_pr", AsyncMock(return_value=("https://x/pull/1", 1))) as pr,
        ):
            # simulate the runner writing the file, then the service sequence
            target.write_text("x = 2\n", encoding="utf-8")
            branch_name = service._create_branch_and_commit(
                local_path=str(tmp_path), file_path="app/auth.py",
                finding=finding, branch="main",
            )
            service._push_branch(str(tmp_path), branch_name, "ghp_token", "https://github.com/o/r")
            url, num = await service._create_pr(
                repo_url="https://github.com/o/r", branch="main", branch_name=branch_name,
                finding=finding, token=synthetic('t'), scan_report=scan_report, body_extra="## Verification\n- ok",
            )
        assert url == "https://x/pull/1"
        assert pr.await_args.kwargs["body_extra"] == "## Verification\n- ok"
