"""Tests for managed ONYX Git hooks."""
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from cli import hooks


@pytest.fixture(autouse=True)
def _isolate_git_discovery(monkeypatch, tmp_path):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))


def _run_git(root: Path, *args: str) -> str:
    git = shutil.which("git") or "git"
    result = subprocess.run(
        [git, "-C", str(root), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def _init_repo(root: Path) -> None:
    if shutil.which("git") is None:
        pytest.skip("git is unavailable on this host")
    _run_git(root, "init", "-q")
    hook_path = root / ".git" / "hooks" / "pre-push"
    if hook_path.exists():
        hook_path.unlink()


class TestValidateFailOn:
    def test_defaults_are_preserved(self):
        assert hooks.validate_fail_on("critical,high") == "critical,high"

    def test_none_is_allowed(self):
        assert hooks.validate_fail_on("none") == "none"

    def test_invalid_severity_raises(self):
        with pytest.raises(hooks.HookError):
            hooks.validate_fail_on("urgent")

    def test_dedupes(self):
        assert hooks.validate_fail_on("HIGH,high") == "high"


class TestHookScript:
    def test_script_is_marker_owned_and_uses_the_repo_root(self):
        content = hooks.build_pre_push_hook("critical,high", False)
        assert content.startswith("#!/bin/sh")
        assert hooks.HOOK_MARKER in content
        assert "REPO_ROOT=$(git rev-parse --show-toplevel)" in content
        assert 'export PYTHONPATH="$ONYX_BACKEND"' in content
        assert "0000000000000000000000000000000000000000" in content
        assert "--fail-on critical,high" in content
        assert "-m cli.onyx scan" in content
        assert "--allow-scan-errors" not in content

    def test_allow_scan_errors_is_recorded(self):
        content = hooks.build_pre_push_hook("none", True)
        assert "--fail-on none" in content
        assert "--allow-scan-errors" in content

    def test_allow_incomplete_is_recorded_when_requested(self):
        default = hooks.build_pre_push_hook("critical,high", False)
        assert "--allow-incomplete" not in default

        content = hooks.build_pre_push_hook(
            "critical,high", False, allow_incomplete=True
        )
        assert "--fail-on critical,high" in content
        assert "--allow-incomplete" in content

    def test_installed_hook_uses_isolated_interpreter_without_checkout(self):
        content = hooks.build_pre_push_hook(source_checkout=False)
        assert '"$ONYX_PYTHON" -I -m onyx_cli scan' in content
        assert "PYTHONPATH" not in content

    def test_standalone_hook_invokes_the_executable_directly(self, monkeypatch):
        monkeypatch.setattr(hooks.sys, "frozen", True, raising=False)

        content = hooks.build_pre_push_hook(source_checkout=False)

        assert '"$ONYX_BIN" scan --path "$REPO_ROOT"' in content
        assert "PYTHONPATH" not in content
        assert "-m onyx_cli" not in content

    def test_script_skips_deletions_and_full_scans_unsafe_ranges(self):
        content = hooks.build_pre_push_hook()
        assert 'if [ "$local_sha" = "' + "0" * 40 + '" ]' in content
        assert 'if [ "$remote_sha" = "' + "0" * 40 + '" ]' in content
        assert 'elif [ "$BASE" != "$remote_sha" ]' in content
        assert 'git cat-file -e "$BASE^{commit}"' in content
        assert 'if [ "$PUSHED" -eq 0 ]' in content

    def test_single_existing_ref_uses_the_remote_base(self):
        content = hooks.build_pre_push_hook()
        assert '--path "$REPO_ROOT" --base "$BASE"' in content
        assert content.index('--base "$BASE"') < content.index(
            '--path "$REPO_ROOT" $ONYX_FLAGS'
        )


class TestInstall:
    def test_installs_a_managed_executable_hook(self, tmp_path, capsys):
        _init_repo(tmp_path)

        result = hooks.install_hook(tmp_path, "critical,high")

        hook_path = Path(result["path"])
        assert hook_path == tmp_path / ".git" / "hooks" / "pre-push"
        assert result["replaced"] is False
        content = hook_path.read_text(encoding="utf-8")
        assert hooks.HOOK_MARKER in content
        assert hooks.hook_status(tmp_path)["installed"] is True

    def test_install_hook_records_allow_incomplete(self, tmp_path):
        _init_repo(tmp_path)

        result = hooks.install_hook(
            tmp_path, "critical,high", allow_incomplete=True
        )

        content = Path(result["path"]).read_text(encoding="utf-8")
        assert "--allow-incomplete" in content

    def test_reinstall_is_idempotent(self, tmp_path):
        _init_repo(tmp_path)
        hooks.install_hook(tmp_path)

        result = hooks.install_hook(tmp_path)

        assert result["replaced"] is True

    def test_foreign_hook_requires_force(self, tmp_path):
        _init_repo(tmp_path)
        hook_path = tmp_path / ".git" / "hooks" / "pre-push"
        hook_path.write_text("#!/bin/sh\necho foreign\n", encoding="utf-8")

        with pytest.raises(hooks.HookError):
            hooks.install_hook(tmp_path)
        assert "echo foreign" in hook_path.read_text(encoding="utf-8")

        result = hooks.install_hook(tmp_path, force=True)

        assert result["replaced"] is True
        assert hooks.HOOK_MARKER in hook_path.read_text(encoding="utf-8")

    def test_respects_core_hookspath(self, tmp_path):
        _init_repo(tmp_path)
        _run_git(tmp_path, "config", "core.hooksPath", "custom-hooks")

        result = hooks.install_hook(tmp_path)

        assert Path(result["path"]) == tmp_path / "custom-hooks" / "pre-push"
        assert Path(result["path"]).exists()

    def test_installs_from_a_subdirectory_at_the_repo_root(self, tmp_path):
        _init_repo(tmp_path)
        subdirectory = tmp_path / "src"
        subdirectory.mkdir()

        result = hooks.install_hook(subdirectory)

        assert Path(result["repository"]) == tmp_path.resolve()
        assert Path(result["path"]).exists()

    def test_non_git_path_raises(self, tmp_path):
        with pytest.raises(hooks.HookError):
            hooks.install_hook(tmp_path)

    def test_missing_path_raises(self, tmp_path):
        with pytest.raises(hooks.HookError):
            hooks.install_hook(tmp_path / "missing")


class TestStatusAndUninstall:
    def test_status_reports_not_installed(self, tmp_path):
        _init_repo(tmp_path)
        assert hooks.hook_status(tmp_path)["installed"] is False

    def test_status_reports_foreign_hook(self, tmp_path):
        _init_repo(tmp_path)
        (tmp_path / ".git" / "hooks" / "pre-push").write_text(
            "#!/bin/sh\n", encoding="utf-8"
        )

        status = hooks.hook_status(tmp_path)

        assert status["installed"] is False
        assert status["foreign"] is True

    def test_uninstall_removes_only_a_managed_hook(self, tmp_path):
        _init_repo(tmp_path)
        hooks.install_hook(tmp_path)

        result = hooks.uninstall_hook(tmp_path)

        assert result["removed"] is True
        assert not Path(result["path"]).exists()
        assert hooks.uninstall_hook(tmp_path)["removed"] is False

    def test_uninstall_refuses_a_foreign_hook(self, tmp_path):
        _init_repo(tmp_path)
        hook_path = tmp_path / ".git" / "hooks" / "pre-push"
        hook_path.write_text("#!/bin/sh\necho keep\n", encoding="utf-8")

        with pytest.raises(hooks.HookError):
            hooks.uninstall_hook(tmp_path)

        assert "echo keep" in hook_path.read_text(encoding="utf-8")


class TestCommand:
    def test_install_status_uninstall_flow(self, tmp_path, capsys):
        _init_repo(tmp_path)

        install = SimpleNamespace(
            hooks_command="install",
            path=str(tmp_path),
            fail_on="critical,high",
            allow_scan_errors=False,
            force=False,
        )
        assert hooks.run_hooks_command(install) == 0
        assert "installed" in capsys.readouterr().out

        status = SimpleNamespace(
            hooks_command="status", path=str(tmp_path)
        )
        assert hooks.run_hooks_command(status) == 0
        assert "installed" in capsys.readouterr().out

        uninstall = SimpleNamespace(
            hooks_command="uninstall", path=str(tmp_path)
        )
        assert hooks.run_hooks_command(uninstall) == 0
        assert "removed" in capsys.readouterr().out

        assert hooks.run_hooks_command(status) == 1

    def test_error_returns_two(self, tmp_path, capsys):
        install = SimpleNamespace(
            hooks_command="install",
            path=str(tmp_path),
            fail_on="critical",
            allow_scan_errors=False,
            force=False,
        )
        assert hooks.run_hooks_command(install) == 2
        assert "ONYX hooks error" in capsys.readouterr().err

    def test_unknown_command_returns_two(self, tmp_path, capsys):
        args = SimpleNamespace(hooks_command="bogus", path=str(tmp_path))
        assert hooks.run_hooks_command(args) == 2
        assert "Unknown hooks command" in capsys.readouterr().err

    def test_cli_parser_exposes_allow_incomplete_for_hooks_install(self):
        from onyx_cli.cli import build_parser

        args = build_parser().parse_args(
            ["hooks", "install", "--allow-incomplete"]
        )
        assert args.allow_incomplete is True
