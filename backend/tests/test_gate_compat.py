"""Compatibility tests for scanner and clone fixes required by the gate."""
from tests.secret_fixtures import synthetic
import base64
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from services.scanning.base.config import ScanConfig
from services.scanning.scanners.bandit_scanner import BanditScanner
from services.scanning.scanners.detect_secrets_scanner import DetectSecretsScanner
from services.scanning.scanners.gitleaks_scanner import GitLeaksScanner
from services.scanning.scanners.semgrep_scanner import SemgrepScanner
from utils.repo_clone import (
    GitRepoCloner,
    RepoCloneError,
    validate_fetch_ref,
    validate_repo_url,
)


class TestScanConfigSemgrepTimeout:
    def test_default_timeout(self):
        assert ScanConfig().semgrep_timeout == 600

    def test_semgrep_scanner_reads_config_timeout(self):
        scanner = SemgrepScanner(ScanConfig(semgrep_timeout=42))
        assert scanner.config.semgrep_timeout == 42


class TestBanditFlags:
    def test_medium_severity_high_confidence_uses_repeated_flags(self):
        scanner = BanditScanner(ScanConfig())
        cmd = scanner._build_command("/repo", severity="medium", confidence="high")
        assert "-ll" in cmd
        assert "-iii" in cmd
        assert "medium" not in cmd
        assert "high" not in cmd

    def test_low_defaults_emit_single_flags(self):
        scanner = BanditScanner(ScanConfig())
        cmd = scanner._build_command("/repo")
        assert cmd.count("-l") == 1
        assert cmd.count("-i") == 1

    def test_exclude_patterns_are_combined_in_one_flag(self):
        scanner = BanditScanner(
            ScanConfig(sast_exclude_patterns=["node_modules", ".venv"])
        )
        target = str(Path.cwd() / "repo")
        cmd = scanner._build_command(target)
        assert cmd.count("--exclude") == 1
        excluded = cmd[cmd.index("--exclude") + 1].split(",")
        assert any("node_modules" in pattern for pattern in excluded)
        assert any(".venv" in pattern for pattern in excluded)
        assert all(target in pattern for pattern in excluded)

    def test_gate_options_disable_inline_suppressions(self):
        scanner = BanditScanner(ScanConfig())
        cmd = scanner._build_command("/repo", ignore_nosec=True)
        assert "--ignore-nosec" in cmd

        semgrep_cmd = SemgrepScanner(ScanConfig())._build_command(
            "/repo", disable_nosem=True, no_git_ignore=True
        )
        assert "--disable-nosem" in semgrep_cmd
        assert "--no-git-ignore" in semgrep_cmd

        gitleaks_cmd = GitLeaksScanner(ScanConfig())._build_command(
            "/repo", no_git=True, ignore_gitleaks_allow=True
        )
        assert "--ignore-gitleaks-allow" in gitleaks_cmd


class TestScannerStrictMode:
    async def test_bandit_rejects_unexpected_exit_code(
        self, monkeypatch, tmp_path
    ):
        (tmp_path / "app.py").write_text("print('ok')\n", encoding="utf-8")
        scanner = BanditScanner(ScanConfig())
        monkeypatch.setattr(
            scanner,
            "run_command",
            AsyncMock(return_value=("", "boom", 2)),
        )
        with pytest.raises(RuntimeError, match="exited with code 2"):
            await scanner.scan(str(tmp_path), "scan-1", strict=True)

    async def test_semgrep_rejects_scan_errors(self, monkeypatch):
        scanner = SemgrepScanner(ScanConfig())
        monkeypatch.setattr(
            scanner,
            "run_command",
            AsyncMock(
                return_value=(
                    '{"results": [], "errors": [{"message": "bad file"}]}',
                    "",
                    0,
                )
            ),
        )
        with pytest.raises(RuntimeError, match="scan error"):
            await scanner.scan("/repo", "scan-1", strict=True)

    async def test_gitleaks_rejects_empty_leak_report(self, monkeypatch):
        scanner = GitLeaksScanner(ScanConfig())
        monkeypatch.setattr(
            scanner,
            "run_command",
            AsyncMock(return_value=("", "", 1)),
        )
        with pytest.raises(RuntimeError, match="without a parseable report"):
            await scanner.scan("/repo", "scan-1", no_git=True, strict=True)


class TestDetectSecretsGateMode:
    def test_inline_allowlist_can_be_disabled(self, tmp_path):
        (tmp_path / "app.py").write_text(
            synthetic('aws_access_key_id = "AKIA', "IOSFODNN7", "EXAMPLE", '"')
            + "  # pragma: allowlist secret\n",
            encoding="utf-8",
        )
        scanner = DetectSecretsScanner(ScanConfig())

        normal = scanner._scan_directory(tmp_path)
        strict = scanner._scan_directory(
            tmp_path, disable_inline_allowlist=True
        )

        assert sum(len(normal[name]) for name in normal.files) == 0
        assert sum(len(strict[name]) for name in strict.files) == 1

    def test_symlinks_are_not_scanned(self, tmp_path):
        target = tmp_path / "outside.py"
        target.write_text("secret = 'x'\n", encoding="utf-8")
        link = tmp_path / "link.py"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError):
            pytest.skip("symlink creation is not permitted")
        scanner = DetectSecretsScanner(ScanConfig())
        assert scanner._is_scannable_file(link) is False


class TestHostValidation:
    @pytest.mark.parametrize(
        "url",
        [
            "http://2130706433/repo.git",
            "http://0x7f000001/repo.git",
            "http://0177.0.0.1/repo.git",
            "http://127.1/repo.git",
        ],
    )
    def test_rejects_non_canonical_numeric_hosts(self, url):
        with pytest.raises(RepoCloneError, match="canonical"):
            validate_repo_url(url)

    def test_rejects_option_like_hosts(self):
        with pytest.raises(RepoCloneError):
            validate_repo_url("ssh://-oProxyCommand=evil/repo.git")

    def test_accepts_canonical_public_host(self):
        validate_repo_url("https://github.com/acme/app.git")


def _fake_repo(detached: bool = False) -> MagicMock:
    repo = MagicMock()
    repo.head.is_detached = detached
    repo.head.commit.hexsha = "a" * 40
    repo.head.commit.message = "test commit"
    repo.head.commit.author = "Test Author"
    repo.head.commit.committed_date = 0
    if not detached:
        repo.active_branch.name = "main"
    repo.git.rev_parse.return_value = "false"
    return repo


class TestCloneAuth:
    async def test_https_token_uses_a_scoped_header_not_the_url(
        self, tmp_path, monkeypatch
    ):
        cloner = GitRepoCloner(base_temp_dir=str(tmp_path))
        captured = {}

        def fake_clone(url, path, **kwargs):
            captured["url"] = url
            captured["env"] = kwargs["env"]
            return _fake_repo()

        monkeypatch.setattr("utils.repo_clone.Repo.clone_from", fake_clone)
        metadata = await cloner.clone_repository(
            "https://github.com/acme/app.git", token=synthetic('ghp_s', 'ecret')
        )
        try:
            assert captured["url"] == "https://github.com/acme/app.git"
            assert "ghp_secret" not in captured["url"]
            env = captured["env"]
            header_values = [
                env[f"GIT_CONFIG_VALUE_{index}"]
                for index in range(int(env["GIT_CONFIG_COUNT"]))
                if "extraHeader" in env[f"GIT_CONFIG_KEY_{index}"]
            ]
            assert header_values == [
                "Authorization: Basic "
                + base64.b64encode(b"ghp_secret:").decode("ascii")
            ]
            assert env["GIT_TERMINAL_PROMPT"] == "0"
            assert metadata["repository_url"] == "https://github.com/acme/app.git"
            assert "ghp_secret" not in str(metadata)
        finally:
            await cloner.cleanup_repository(metadata["local_path"])

    async def test_http_token_is_rejected(self, tmp_path):
        cloner = GitRepoCloner(base_temp_dir=str(tmp_path))
        with pytest.raises(RepoCloneError, match="HTTPS"):
            await cloner.clone_repository(
                "http://github.com/acme/app.git", token=synthetic('ghp_s', 'ecret')
            )

    async def test_gate_clone_disables_redirects(self, tmp_path, monkeypatch):
        cloner = GitRepoCloner(base_temp_dir=str(tmp_path))
        captured = {}

        def fake_clone(url, path, **kwargs):
            captured["env"] = kwargs["env"]
            return _fake_repo()

        monkeypatch.setattr("utils.repo_clone.Repo.clone_from", fake_clone)
        metadata = await cloner.clone_repository(
            "https://github.com/acme/app.git", follow_redirects=False
        )
        try:
            env = captured["env"]
            keys = [
                env[f"GIT_CONFIG_KEY_{index}"]
                for index in range(int(env["GIT_CONFIG_COUNT"]))
            ]
            assert "http.followRedirects" in keys
        finally:
            await cloner.cleanup_repository(metadata["local_path"])

    async def test_ssh_url_is_not_rewritten(self, tmp_path, monkeypatch):
        cloner = GitRepoCloner(base_temp_dir=str(tmp_path))
        captured = {}

        def fake_clone(url, path, **kwargs):
            captured["url"] = url
            captured["env"] = kwargs["env"]
            return _fake_repo()

        monkeypatch.setattr("utils.repo_clone.Repo.clone_from", fake_clone)
        metadata = await cloner.clone_repository(
            "git@github.com:acme/app.git", token=synthetic('ghp_s', 'ecret')
        )
        try:
            assert captured["url"] == "git@github.com:acme/app.git"
            assert "ghp_secret" not in str(captured["env"])
        finally:
            await cloner.cleanup_repository(metadata["local_path"])

    async def test_detached_head_returns_none_branch(self, tmp_path, monkeypatch):
        cloner = GitRepoCloner(base_temp_dir=str(tmp_path))
        captured = {}

        def fake_clone(url, path, **kwargs):
            captured["url"] = url
            return _fake_repo(detached=True)

        monkeypatch.setattr("utils.repo_clone.Repo.clone_from", fake_clone)
        metadata = await cloner.clone_repository(
            "https://github.com/acme/app.git", commit_hash="b" * 40
        )
        try:
            assert metadata["branch"] is None
        finally:
            await cloner.cleanup_repository(metadata["local_path"])


class TestFetchRef:
    @pytest.mark.parametrize(
        "value",
        ["", "-x", "pull/1/../2", "pull/1/head\n", "pull/1/head".ljust(256, "x")],
    )
    def test_invalid_fetch_refs_are_rejected(self, value):
        with pytest.raises(RepoCloneError):
            validate_fetch_ref(value)

    def test_server_built_pr_ref_is_accepted(self):
        assert validate_fetch_ref("pull/12/head") == "pull/12/head"

    async def test_fetch_ref_uses_the_scoped_environment_and_fetch_head(
        self, tmp_path, monkeypatch
    ):
        cloner = GitRepoCloner(base_temp_dir=str(tmp_path))
        repo = _fake_repo(detached=True)
        captured = {}

        def fake_clone(url, path, **kwargs):
            captured["env"] = kwargs["env"]
            return repo

        def fake_fetch(*args, **kwargs):
            captured["fetch_args"] = args
            captured["fetch_env"] = kwargs["env"]

        repo.git.fetch.side_effect = fake_fetch
        repo.git.checkout.side_effect = lambda ref: captured.update(
            checkout=ref
        )
        monkeypatch.setattr("utils.repo_clone.Repo.clone_from", fake_clone)

        metadata = await cloner.clone_repository(
            "https://github.com/acme/app.git",
            fetch_ref="pull/7/head",
            token=synthetic('ghp_s', 'ecret'),
            follow_redirects=False,
        )
        try:
            assert captured["fetch_args"] == (
                "--depth=1",
                "--no-tags",
                "origin",
                "pull/7/head",
            )
            assert captured["fetch_env"] is captured["env"]
            assert captured["checkout"] == "FETCH_HEAD"
            assert metadata["commit_hash"] == "a" * 40
            assert "ghp_secret" not in str(captured["fetch_args"])
        finally:
            await cloner.cleanup_repository(metadata["local_path"])

    async def test_fetch_ref_and_commit_hash_are_mutually_exclusive(
        self, tmp_path
    ):
        cloner = GitRepoCloner(base_temp_dir=str(tmp_path))
        with pytest.raises(RepoCloneError, match="cannot be used together"):
            await cloner.clone_repository(
                "https://github.com/acme/app.git",
                commit_hash="a" * 40,
                fetch_ref="pull/7/head",
            )
