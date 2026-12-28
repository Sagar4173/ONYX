"""Tests for managed ONYX Git hooks."""
import io
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from cli import hooks
from onyx_cli import scan as local_scan
from onyx_cli.gate_scanner import GateScanOutcome
from onyx_cli.scanning.base.models import Finding, Severity

_REAL_MISSING_SCANNERS = hooks._missing_scanners


@pytest.fixture(autouse=True)
def _isolate_git_discovery(monkeypatch, tmp_path):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))


@pytest.fixture(autouse=True)
def _scanners_available(monkeypatch):
    monkeypatch.setattr(hooks, "_missing_scanners", lambda scanners: [])


def _posix_shell() -> str | None:
    candidates = [shutil.which("sh")]
    git = shutil.which("git")
    if git:
        git_path = Path(git).resolve()
        for base in (git_path.parent.parent, git_path.parent):
            candidates.append(str(base / "bin" / "sh.exe"))
            candidates.append(str(base / "usr" / "bin" / "sh.exe"))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


@pytest.fixture
def posix_shell() -> str:
    shell = _posix_shell()
    if not shell:
        pytest.skip("POSIX sh is unavailable on this host")
    return shell


def _write_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8", newline="\n")
    os.chmod(path, 0o755)


def _run_hook(
    shell: str,
    hook_path: Path,
    cwd: Path,
    *,
    input_text: str = "",
    env_extra: dict[str, str] | None = None,
):
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [shell, hook_path.as_posix()],
        cwd=str(cwd),
        env=env,
        input=input_text,
        capture_output=True,
        text=True,
        timeout=90,
    )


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
    _run_git(root, "config", "user.name", "ONYX Test")
    _run_git(root, "config", "user.email", "onyx-test@example.com")
    _run_git(root, "config", "commit.gpgsign", "false")
    for name in ("pre-commit", "pre-push"):
        hook_path = root / ".git" / "hooks" / name
        if hook_path.exists() or hook_path.is_symlink():
            hook_path.unlink()


def _commit(root: Path, message: str = "initial") -> str:
    _run_git(root, "add", "-A")
    _run_git(root, "commit", "-q", "-m", message)
    return _run_git(root, "rev-parse", "HEAD").strip()


def _finding(
    severity: Severity = Severity.CRITICAL,
    file: str = "a.py",
    line: int = 3,
    rule_id: str = "R1",
) -> Finding:
    return Finding(
        id=f"finding-{rule_id}",
        source="gitleaks",
        rule_id=rule_id,
        title="Test finding",
        description="A test finding",
        severity=severity,
        confidence="high",
        location={"file": file, "line": line},
    )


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


class TestPreflightDetection:
    def test_broken_executable_counts_as_missing(self, tmp_path, monkeypatch):
        import onyx_cli.tool_paths as tool_paths

        broken = tmp_path / "broken-gitleaks"
        broken.write_text("not an executable\n", encoding="utf-8")
        original = tool_paths.resolve_tool

        def fake_resolve(name):
            if name == "gitleaks":
                return str(broken)
            return original(name)

        monkeypatch.setattr(tool_paths, "resolve_tool", fake_resolve)
        monkeypatch.setattr(hooks, "_missing_scanners", _REAL_MISSING_SCANNERS)

        assert hooks._missing_scanners(["gitleaks"]) == ["gitleaks"]

    def test_working_executable_and_module_are_available(self, monkeypatch):
        import sys
        import onyx_cli.tool_paths as tool_paths

        original = tool_paths.resolve_tool

        def fake_resolve(name):
            if name in {"bandit", "gitleaks", "semgrep"}:
                return sys.executable
            return original(name)

        monkeypatch.setattr(tool_paths, "resolve_tool", fake_resolve)
        monkeypatch.setattr(hooks, "_missing_scanners", _REAL_MISSING_SCANNERS)

        assert (
            hooks._missing_scanners(
                ["bandit", "gitleaks", "semgrep", "detect-secrets"]
            )
            == []
        )


class TestPreCommitScanners:
    def test_default_is_fast_scanners(self):
        assert hooks.validate_pre_commit_scanners(
            hooks.DEFAULT_PRE_COMMIT_SCANNERS
        ) == "detect-secrets,gitleaks"

    def test_normalizes_and_dedupes_aliases(self):
        assert hooks.validate_pre_commit_scanners(
            "detect_secrets,GIT-LEAKS,gitleaks"
        ) == "detect-secrets,gitleaks"

    def test_rejects_non_fast_scanner(self):
        with pytest.raises(hooks.HookError):
            hooks.validate_pre_commit_scanners("semgrep")

    def test_rejects_empty_value(self):
        with pytest.raises(hooks.HookError):
            hooks.validate_pre_commit_scanners(" , ")


class TestHookScript:
    def test_pre_push_script_is_marker_owned_and_buffers_stdin(self):
        content = hooks.build_pre_push_hook("critical,high", False)
        assert content.startswith("#!/bin/sh")
        assert hooks.HOOK_MARKER in content
        assert "REPO_ROOT=$(git rev-parse --show-toplevel)" in content
        assert 'export PYTHONPATH="$ONYX_BACKEND"' in content
        assert "0000000000000000000000000000000000000000" not in content
        assert "--fail-on critical,high" in content
        assert "-m cli.onyx hooks run pre-push" in content
        assert "--allow-scan-errors" not in content
        assert "mktemp" in content
        assert 'cat > "$ONYX_INPUT"' in content
        assert 'pre-push.onyx-backup' in content
        assert 'hooks run pre-push --path "$REPO_ROOT" $ONYX_FLAGS < "$ONYX_INPUT"' in content
        assert '"$CHAINED_HOOK" "$@" < "$ONYX_INPUT"' in content

    def test_pre_commit_script_uses_fast_scanners(self):
        content = hooks.build_pre_commit_hook("critical,high", False)
        assert content.startswith("#!/bin/sh")
        assert hooks.HOOK_MARKERS["pre-commit"] in content
        assert "hooks run pre-commit" in content
        assert "--pre-commit-scanners detect-secrets,gitleaks" in content
        assert "--fail-on critical,high" in content
        assert "pre-commit.onyx-backup" in content
        assert "--allow-scan-errors" not in content

    def test_allow_scan_errors_is_recorded(self):
        content = hooks.build_pre_push_hook("none", True)
        assert "--fail-on none" in content
        assert "--allow-scan-errors" in content

        pre_commit = hooks.build_pre_commit_hook("none", True)
        assert "--fail-on none" in pre_commit
        assert "--allow-scan-errors" in pre_commit

    def test_allow_incomplete_is_recorded_when_requested(self):
        default = hooks.build_pre_push_hook("critical,high", False)
        assert "--allow-incomplete" not in default

        content = hooks.build_pre_push_hook(
            "critical,high", False, allow_incomplete=True
        )
        assert "--fail-on critical,high" in content
        assert "--allow-incomplete" in content

        pre_commit = hooks.build_pre_commit_hook(
            "critical,high", False, allow_incomplete=True
        )
        assert "--allow-incomplete" in pre_commit

    def test_custom_pre_commit_scanners_are_recorded(self):
        content = hooks.build_pre_commit_hook(
            "critical,high", False, pre_commit_scanners="detect-secrets"
        )
        assert "--pre-commit-scanners detect-secrets" in content
        assert "detect-secrets,gitleaks" not in content

    def test_installed_hook_uses_isolated_interpreter_without_checkout(self):
        content = hooks.build_pre_push_hook(source_checkout=False)
        assert '"$ONYX_PYTHON" -I -m onyx_cli hooks run pre-push' in content
        assert "PYTHONPATH" not in content

    def test_standalone_hook_invokes_the_executable_directly(self, monkeypatch):
        monkeypatch.setattr(hooks.sys, "frozen", True, raising=False)

        content = hooks.build_pre_push_hook(source_checkout=False)

        assert '"$ONYX_BIN" hooks run pre-push --path "$REPO_ROOT"' in content
        assert "PYTHONPATH" not in content
        assert "-m onyx_cli" not in content


class TestInstall:
    def test_installs_both_managed_executable_hooks_by_default(
        self, tmp_path, capsys
    ):
        _init_repo(tmp_path)

        result = hooks.install_hook(tmp_path, "critical,high")

        hooks_dir = tmp_path / ".git" / "hooks"
        assert Path(result["path"]) == hooks_dir / "pre-push"
        assert result["replaced"] is False
        assert result["hooks"]["pre-commit"]["path"] == str(
            hooks_dir / "pre-commit"
        )
        assert result["hooks"]["pre-push"]["path"] == str(hooks_dir / "pre-push")
        pre_commit = (hooks_dir / "pre-commit").read_text(encoding="utf-8")
        pre_push = (hooks_dir / "pre-push").read_text(encoding="utf-8")
        assert hooks.HOOK_MARKERS["pre-commit"] in pre_commit
        assert hooks.HOOK_MARKERS["pre-push"] in pre_push
        status = hooks.hook_status(tmp_path)
        assert status["installed"] is True
        assert status["hooks"]["pre-commit"]["installed"] is True
        assert status["hooks"]["pre-push"]["installed"] is True

    def test_install_hook_records_allow_incomplete(self, tmp_path):
        _init_repo(tmp_path)

        result = hooks.install_hook(
            tmp_path, "critical,high", allow_incomplete=True
        )

        pre_push = Path(result["path"]).read_text(encoding="utf-8")
        pre_commit = Path(
            result["hooks"]["pre-commit"]["path"]
        ).read_text(encoding="utf-8")
        assert "--allow-incomplete" in pre_push
        assert "--allow-incomplete" in pre_commit

    def test_reinstall_is_idempotent(self, tmp_path):
        _init_repo(tmp_path)
        hooks.install_hook(tmp_path)

        result = hooks.install_hook(tmp_path)

        assert result["replaced"] is True
        assert hooks.HOOK_MARKERS["pre-commit"] in Path(
            result["hooks"]["pre-commit"]["path"]
        ).read_text(encoding="utf-8")
        assert hooks.HOOK_MARKERS["pre-push"] in Path(
            result["hooks"]["pre-push"]["path"]
        ).read_text(encoding="utf-8")

    def test_foreign_hook_is_chained_and_backed_up(self, tmp_path):
        _init_repo(tmp_path)
        hook_path = tmp_path / ".git" / "hooks" / "pre-push"
        hook_path.write_text("#!/bin/sh\necho foreign\n", encoding="utf-8")
        os.chmod(hook_path, 0o755)

        result = hooks.install_hook(tmp_path)

        entry = result["hooks"]["pre-push"]
        assert entry["chained"] is True
        assert entry["replaced"] is True
        backup = Path(entry["backup"])
        assert backup.is_file()
        assert "echo foreign" in backup.read_text(encoding="utf-8")
        active = hook_path.read_text(encoding="utf-8")
        assert hooks.HOOK_MARKERS["pre-push"] in active
        assert "echo foreign" not in active

        status = hooks.hook_status(tmp_path)
        assert status["hooks"]["pre-push"]["installed"] is True
        assert status["hooks"]["pre-push"]["chained"] is True
        assert status["foreign"] is False

    def test_reinstall_keeps_chained_backup(self, tmp_path):
        _init_repo(tmp_path)
        hook_path = tmp_path / ".git" / "hooks" / "pre-push"
        hook_path.write_text("#!/bin/sh\necho foreign\n", encoding="utf-8")
        first = hooks.install_hook(tmp_path)
        backup = Path(first["hooks"]["pre-push"]["backup"])

        second = hooks.install_hook(tmp_path)

        assert second["hooks"]["pre-push"]["chained"] is True
        assert "echo foreign" in backup.read_text(encoding="utf-8")

    def test_can_opt_out_of_each_hook(self, tmp_path):
        _init_repo(tmp_path)
        pre_commit_only = hooks.install_hook(tmp_path, pre_push=False)
        assert Path(pre_commit_only["path"]).name == "pre-commit"
        assert (tmp_path / ".git" / "hooks" / "pre-commit").is_file()
        assert not (tmp_path / ".git" / "hooks" / "pre-push").exists()

        hooks.uninstall_hook(tmp_path)
        pre_push_only = hooks.install_hook(tmp_path, pre_commit=False)
        assert Path(pre_push_only["path"]).name == "pre-push"
        assert not (tmp_path / ".git" / "hooks" / "pre-commit").exists()
        assert (tmp_path / ".git" / "hooks" / "pre-push").is_file()

    def test_requires_at_least_one_hook(self, tmp_path):
        _init_repo(tmp_path)
        with pytest.raises(hooks.HookError):
            hooks.install_hook(tmp_path, pre_commit=False, pre_push=False)
        assert not (tmp_path / ".git" / "hooks" / "pre-commit").exists()
        assert not (tmp_path / ".git" / "hooks" / "pre-push").exists()

    def test_records_custom_pre_commit_scanners(self, tmp_path):
        _init_repo(tmp_path)
        result = hooks.install_hook(
            tmp_path, pre_commit_scanners="detect-secrets"
        )
        content = Path(
            result["hooks"]["pre-commit"]["path"]
        ).read_text(encoding="utf-8")
        assert "--pre-commit-scanners detect-secrets" in content

    def test_invalid_pre_commit_scanners_leave_hooks_untouched(self, tmp_path):
        _init_repo(tmp_path)
        with pytest.raises(hooks.HookError):
            hooks.install_hook(tmp_path, pre_commit_scanners="semgrep")
        assert not (tmp_path / ".git" / "hooks" / "pre-commit").exists()
        assert not (tmp_path / ".git" / "hooks" / "pre-push").exists()

    def test_preflight_checks_only_enabled_hook_scanners(self, tmp_path, monkeypatch):
        _init_repo(tmp_path)
        seen = []
        monkeypatch.setattr(
            hooks,
            "_missing_scanners",
            lambda scanners: seen.append(list(scanners)) or [],
        )
        hooks.install_hook(tmp_path, pre_push=False)
        assert seen[-1] == ["detect-secrets", "gitleaks"]

        seen.clear()
        hooks.install_hook(tmp_path, pre_commit=False)
        assert seen[-1] == [
            "bandit",
            "detect-secrets",
            "gitleaks",
            "semgrep",
        ]

    def test_preflight_missing_scanner_fails_before_writing_hooks(
        self, tmp_path, monkeypatch, capsys
    ):
        _init_repo(tmp_path)
        monkeypatch.setattr(
            hooks, "_missing_scanners", lambda scanners: ["gitleaks"]
        )

        with pytest.raises(hooks.HookError, match="gitleaks"):
            hooks.install_hook(tmp_path)
        assert not (tmp_path / ".git" / "hooks" / "pre-commit").exists()
        assert not (tmp_path / ".git" / "hooks" / "pre-push").exists()

    def test_preflight_missing_scanner_allowed_with_allow_incomplete(
        self, tmp_path, monkeypatch
    ):
        _init_repo(tmp_path)
        monkeypatch.setattr(
            hooks, "_missing_scanners", lambda scanners: ["gitleaks"]
        )
        result = hooks.install_hook(tmp_path, allow_incomplete=True)
        assert result["warnings"]
        assert "gitleaks" in result["warnings"][0]
        assert (tmp_path / ".git" / "hooks" / "pre-commit").is_file()
        assert (tmp_path / ".git" / "hooks" / "pre-push").is_file()

    def test_respects_core_hookspath(self, tmp_path):
        _init_repo(tmp_path)
        _run_git(tmp_path, "config", "core.hooksPath", "custom-hooks")

        result = hooks.install_hook(tmp_path)

        assert Path(result["path"]) == tmp_path / "custom-hooks" / "pre-push"
        assert Path(result["path"]).exists()
        assert (
            tmp_path / "custom-hooks" / "pre-commit"
        ).is_file()

    def test_installs_from_a_subdirectory_at_the_repo_root(self, tmp_path):
        _init_repo(tmp_path)
        subdirectory = tmp_path / "src"
        subdirectory.mkdir()

        result = hooks.install_hook(subdirectory)

        assert Path(result["repository"]) == tmp_path.resolve()
        assert Path(result["path"]).exists()
        assert Path(result["hooks"]["pre-commit"]["path"]).exists()

    def test_non_git_path_raises(self, tmp_path):
        with pytest.raises(hooks.HookError):
            hooks.install_hook(tmp_path)

    def test_missing_path_raises(self, tmp_path):
        with pytest.raises(hooks.HookError):
            hooks.install_hook(tmp_path / "missing")


class TestStatusAndUninstall:
    def test_status_reports_both_hooks_not_installed(self, tmp_path):
        _init_repo(tmp_path)
        status = hooks.hook_status(tmp_path)
        assert status["installed"] is False
        assert status["foreign"] is False
        assert status["hooks"]["pre-commit"]["installed"] is False
        assert status["hooks"]["pre-push"]["installed"] is False

    def test_status_reports_foreign_hook(self, tmp_path):
        _init_repo(tmp_path)
        (tmp_path / ".git" / "hooks" / "pre-push").write_text(
            "#!/bin/sh\n", encoding="utf-8"
        )

        status = hooks.hook_status(tmp_path)

        assert status["installed"] is False
        assert status["foreign"] is True
        assert status["hooks"]["pre-push"]["foreign"] is True
        assert status["hooks"]["pre-commit"]["installed"] is False

    def test_uninstall_removes_only_managed_hooks(self, tmp_path):
        _init_repo(tmp_path)
        installed = hooks.install_hook(tmp_path)

        result = hooks.uninstall_hook(tmp_path)

        assert result["removed"] is True
        assert not Path(installed["path"]).exists()
        assert not Path(installed["hooks"]["pre-commit"]["path"]).exists()
        assert hooks.uninstall_hook(tmp_path)["removed"] is False

    def test_uninstall_restores_chained_foreign_hook(self, tmp_path):
        _init_repo(tmp_path)
        hook_path = tmp_path / ".git" / "hooks" / "pre-push"
        hook_path.write_text("#!/bin/sh\necho foreign\n", encoding="utf-8")
        installed = hooks.install_hook(tmp_path)
        backup = Path(installed["hooks"]["pre-push"]["backup"])
        assert backup.exists()

        result = hooks.uninstall_hook(tmp_path)

        assert result["removed"] is True
        assert result["restored"] is True
        assert result["hooks"]["pre-push"]["restored"] is True
        assert not backup.exists()
        assert hook_path.read_text(encoding="utf-8") == (
            "#!/bin/sh\necho foreign\n"
        )
        assert not (tmp_path / ".git" / "hooks" / "pre-commit").exists()

    def test_uninstall_refuses_a_foreign_hook(self, tmp_path):
        _init_repo(tmp_path)
        hook_path = tmp_path / ".git" / "hooks" / "pre-push"
        hook_path.write_text("#!/bin/sh\necho keep\n", encoding="utf-8")

        with pytest.raises(hooks.HookError):
            hooks.uninstall_hook(tmp_path)

        assert "echo keep" in hook_path.read_text(encoding="utf-8")


class TestPreCommitRunner:
    def test_scans_exact_staged_snapshot(
        self, tmp_path, monkeypatch, capsys
    ):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        _commit(tmp_path)
        (tmp_path / "a.py").write_text("staged = 1\n", encoding="utf-8")
        _run_git(tmp_path, "add", "a.py")
        (tmp_path / "a.py").write_text("dirty = 1\n", encoding="utf-8")
        calls = []

        async def fake_run_gate_scan(root, **kwargs):
            calls.append((root, kwargs))
            return GateScanOutcome(
                findings=[],
                scanners_used=["detect-secrets", "gitleaks"],
            )

        monkeypatch.setattr(local_scan, "run_gate_scan", fake_run_gate_scan)

        code = hooks.run_pre_commit_hook(tmp_path)

        assert code == 0
        assert len(calls) == 1
        _, kwargs = calls[0]
        assert kwargs["snapshot_files"] == {"a.py": b"staged = 1\n"}
        assert kwargs["include_paths"] is None
        assert set(kwargs["scanners"]) == {"detect-secrets", "gitleaks"}
        assert (tmp_path / "a.py").read_text(encoding="utf-8") == "dirty = 1\n"
        assert "onyx scan" in capsys.readouterr().out

    def test_no_staged_changes_passes_without_scanning(
        self, tmp_path, monkeypatch
    ):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        _commit(tmp_path)
        (tmp_path / "a.py").write_text("dirty = 1\n", encoding="utf-8")
        calls = []

        async def fake_run_gate_scan(root, **kwargs):
            calls.append(kwargs)
            return GateScanOutcome()

        monkeypatch.setattr(local_scan, "run_gate_scan", fake_run_gate_scan)

        assert hooks.run_pre_commit_hook(tmp_path) == 0
        assert calls
        assert calls[0]["snapshot_files"] == {}

    def test_blocking_finding_returns_one(self, tmp_path, monkeypatch):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("staged = 1\n", encoding="utf-8")
        _run_git(tmp_path, "add", "a.py")

        async def fake_run_gate_scan(root, **kwargs):
            return GateScanOutcome(
                findings=[_finding()],
                scanners_used=["detect-secrets", "gitleaks"],
            )

        monkeypatch.setattr(local_scan, "run_gate_scan", fake_run_gate_scan)

        assert hooks.run_pre_commit_hook(tmp_path) == 1

    def test_unmerged_index_fails_closed(self, tmp_path, monkeypatch):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        _commit(tmp_path)
        from onyx_cli.git_snapshot import SnapshotError

        def broken(*args, **kwargs):
            raise SnapshotError("unmerged index entry")

        monkeypatch.setattr(local_scan, "index_snapshot", broken)

        with pytest.raises(hooks.HookError, match="unmerged"):
            hooks.run_pre_commit_hook(tmp_path)

    def test_allow_scan_errors_lets_scan_error_pass(
        self, tmp_path, monkeypatch
    ):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("staged = 1\n", encoding="utf-8")
        _run_git(tmp_path, "add", "a.py")

        async def fake_run_gate_scan(root, **kwargs):
            return GateScanOutcome(
                findings=[],
                scanners_used=["detect-secrets"],
                scanner_errors=["gitleaks: failed"],
            )

        monkeypatch.setattr(local_scan, "run_gate_scan", fake_run_gate_scan)

        assert hooks.run_pre_commit_hook(tmp_path) == 2
        assert hooks.run_pre_commit_hook(tmp_path, allow_scan_errors=True) == 0


class TestPrePushRunner:
    def _calls(self, monkeypatch):
        calls = []

        async def fake_run_gate_scan(root, **kwargs):
            calls.append((root, kwargs))
            return GateScanOutcome(
                findings=[],
                scanners_used=[
                    "bandit",
                    "detect-secrets",
                    "gitleaks",
                    "semgrep",
                ],
            )

        monkeypatch.setattr(local_scan, "run_gate_scan", fake_run_gate_scan)
        return calls

    def test_scans_exact_commit_snapshot_and_suppression(
        self, tmp_path, monkeypatch
    ):
        _init_repo(tmp_path)
        old_suppression = (
            "suppressions:\n"
            "  - id: accept-r1\n"
            "    description: base\n"
            "    rule_ids:\n"
            "      - R1\n"
        )
        new_suppression = (
            "suppressions:\n"
            "  - id: accept-r2\n"
            "    description: head\n"
            "    rule_ids:\n"
            "      - R2\n"
        )
        live_suppression = (
            "suppressions:\n"
            "  - id: accept-r3\n"
            "    description: live\n"
            "    rule_ids:\n"
            "      - R3\n"
        )
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        (tmp_path / "b.py").write_text("b = 1\n", encoding="utf-8")
        (tmp_path / ".security-suppressions.yaml").write_text(
            old_suppression, encoding="utf-8"
        )
        base = _commit(tmp_path, "base")

        (tmp_path / "a.py").write_text("a = 2\n", encoding="utf-8")
        (tmp_path / ".security-suppressions.yaml").write_text(
            new_suppression, encoding="utf-8"
        )
        head = _commit(tmp_path, "head")
        (tmp_path / "a.py").write_text("dirty = 1\n", encoding="utf-8")
        (tmp_path / ".security-suppressions.yaml").write_text(
            live_suppression, encoding="utf-8"
        )
        calls = self._calls(monkeypatch)

        code = hooks.run_pre_push_hook(
            tmp_path,
            stdin=io.StringIO(
                f"refs/heads/master {head} refs/heads/master {base}\n"
            ),
        )

        assert code == 0
        assert len(calls) == 1
        _, kwargs = calls[0]
        assert kwargs["snapshot_files"] == {
            "a.py": b"a = 2\n",
            ".security-suppressions.yaml": new_suppression.encode("utf-8"),
        }
        assert kwargs["snapshot_suppression"] == new_suppression.encode(
            "utf-8"
        )
        assert kwargs["include_paths"] is None
        assert set(kwargs["scanners"]) == {
            "bandit",
            "detect-secrets",
            "gitleaks",
            "semgrep",
        }
        assert (tmp_path / "a.py").read_text(encoding="utf-8") == "dirty = 1\n"

    def test_new_branch_uses_not_on_remotes_snapshot(
        self, tmp_path, monkeypatch
    ):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        (tmp_path / "b.py").write_text("b = 1\n", encoding="utf-8")
        _commit(tmp_path, "base")
        (tmp_path / "a.py").write_text("a = 2\n", encoding="utf-8")
        head = _commit(tmp_path, "change")
        (tmp_path / "a.py").write_text("dirty = 1\n", encoding="utf-8")
        calls = self._calls(monkeypatch)

        code = hooks.run_pre_push_hook(
            tmp_path,
            stdin=io.StringIO(
                f"refs/heads/new {head} refs/heads/new {'0' * 40}\n"
            ),
        )

        assert code == 0
        assert len(calls) == 1
        _, kwargs = calls[0]
        assert kwargs["snapshot_files"] == {
            "a.py": b"a = 2\n",
            "b.py": b"b = 1\n",
        }
        assert kwargs["include_paths"] is None

    def test_missing_remote_base_falls_back_to_full_tip_tree(
        self, tmp_path, monkeypatch
    ):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        (tmp_path / "b.py").write_text("b = 1\n", encoding="utf-8")
        _commit(tmp_path, "base")
        (tmp_path / "a.py").write_text("a = 2\n", encoding="utf-8")
        head = _commit(tmp_path, "change")
        calls = self._calls(monkeypatch)

        code = hooks.run_pre_push_hook(
            tmp_path,
            stdin=io.StringIO(
                f"refs/heads/master {head} refs/heads/master {'a' * 40}\n"
            ),
        )

        assert code == 0
        _, kwargs = calls[0]
        assert kwargs["snapshot_files"] == {
            "a.py": b"a = 2\n",
            "b.py": b"b = 1\n",
        }

    def test_multiple_refs_use_worst_exit_code(
        self, tmp_path, monkeypatch
    ):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        (tmp_path / "b.py").write_text("b = 1\n", encoding="utf-8")
        base = _commit(tmp_path, "base")
        default_branch = _run_git(
            tmp_path, "symbolic-ref", "--short", "HEAD"
        ).strip()
        _run_git(tmp_path, "checkout", "-q", "-b", "feature")
        (tmp_path / "b.py").write_text("b = 2\n", encoding="utf-8")
        feature = _commit(tmp_path, "feature")
        _run_git(tmp_path, "checkout", "-q", default_branch)
        (tmp_path / "a.py").write_text("a = 2\n", encoding="utf-8")
        master = _commit(tmp_path, "master")
        calls = []

        async def fake_run_gate_scan(root, **kwargs):
            calls.append(kwargs)
            if "b.py" in kwargs["snapshot_files"]:
                return GateScanOutcome(
                    findings=[],
                    scanners_used=["bandit"],
                    scanner_errors=["gitleaks: failed"],
                )
            return GateScanOutcome(
                findings=[_finding(file="a.py")],
                scanners_used=["bandit"],
            )

        monkeypatch.setattr(local_scan, "run_gate_scan", fake_run_gate_scan)

        code = hooks.run_pre_push_hook(
            tmp_path,
            stdin=io.StringIO(
                f"refs/heads/master {master} refs/heads/master {base}\n"
                f"refs/heads/feature {feature} refs/heads/feature {base}\n"
            ),
        )

        assert code == 2
        assert len(calls) == 2

    def test_deletions_and_empty_input_are_skipped_without_scanning(
        self, tmp_path, monkeypatch
    ):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        base = _commit(tmp_path, "base")
        calls = self._calls(monkeypatch)

        assert hooks.run_pre_push_hook(tmp_path, stdin=io.StringIO("")) == 0
        code = hooks.run_pre_push_hook(
            tmp_path,
            stdin=io.StringIO(
                f"refs/heads/old {'0' * 40} refs/heads/old {base}\n"
            ),
        )
        assert code == 0
        assert calls == []

    def test_annotated_tag_is_peeled_to_commit(self, tmp_path, monkeypatch):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        _commit(tmp_path, "base")
        _run_git(tmp_path, "tag", "-a", "v1", "-m", "release")
        tag_sha = _run_git(tmp_path, "rev-parse", "refs/tags/v1").strip()
        commit_sha = _run_git(tmp_path, "rev-parse", "HEAD").strip()
        assert tag_sha != commit_sha
        calls = self._calls(monkeypatch)

        code = hooks.run_pre_push_hook(
            tmp_path,
            stdin=io.StringIO(
                f"refs/tags/v1 {tag_sha} refs/tags/v1 {'0' * 40}\n"
            ),
        )

        assert code == 0
        assert len(calls) == 1
        _, kwargs = calls[0]
        assert "a.py" in kwargs["snapshot_files"]

    @pytest.mark.parametrize(
        "line",
        [
            "refs/heads/master nope refs/heads/master " + "b" * 40,
            "not-a-ref " + "a" * 40 + " refs/heads/master " + "b" * 40,
            "refs/heads/master " + "a" * 40 + " refs/heads/master",
        ],
    )
    def test_invalid_push_input_fails_closed(self, tmp_path, line):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        _commit(tmp_path)
        with pytest.raises(hooks.HookError):
            hooks.run_pre_push_hook(tmp_path, stdin=io.StringIO(line + "\n"))

    def test_unknown_commit_fails_closed(self, tmp_path, monkeypatch):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        _commit(tmp_path)
        self._calls(monkeypatch)
        with pytest.raises(hooks.HookError):
            hooks.run_pre_push_hook(
                tmp_path,
                stdin=io.StringIO(
                    f"refs/heads/master {'f' * 40} refs/heads/master {'0' * 40}\n"
                ),
            )

    def test_scan_error_fails_closed_unless_allowed(
        self, tmp_path, monkeypatch
    ):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        base = _commit(tmp_path, "base")
        (tmp_path / "a.py").write_text("a = 2\n", encoding="utf-8")
        head = _commit(tmp_path, "head")

        async def fake_run_gate_scan(root, **kwargs):
            return GateScanOutcome(
                findings=[],
                scanners_used=["bandit"],
                scanner_errors=["gitleaks: failed"],
            )

        monkeypatch.setattr(local_scan, "run_gate_scan", fake_run_gate_scan)
        line = f"refs/heads/master {head} refs/heads/master {base}\n"
        assert hooks.run_pre_push_hook(tmp_path, stdin=io.StringIO(line)) == 2
        assert (
            hooks.run_pre_push_hook(
                tmp_path,
                stdin=io.StringIO(line),
                allow_scan_errors=True,
            )
            == 0
        )


class TestHookExecution:
    def test_pre_push_wrapper_buffers_stdin_for_chained_hook(
        self, tmp_path, posix_shell
    ):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        commit = _commit(tmp_path)
        foreign = tmp_path / ".git" / "hooks" / "pre-push"
        _write_executable(
            foreign,
            "#!/bin/sh\n"
            'cat > "$ONYX_TEST_CAPTURE"\n'
            'exit "${ONYX_TEST_EXIT:-0}"\n',
        )
        hooks.install_hook(tmp_path, allow_incomplete=True)
        hook_path = tmp_path / ".git" / "hooks" / "pre-push"
        capture = tmp_path / "captured-stdin.txt"
        line = f"refs/heads/old {'0' * 40} refs/heads/old {commit}\n"

        result = _run_hook(
            posix_shell,
            hook_path,
            tmp_path,
            input_text=line,
            env_extra={
                "ONYX_TEST_CAPTURE": str(capture),
                "ONYX_TEST_EXIT": "0",
            },
        )

        assert result.returncode == 0, result.stderr
        assert capture.read_text(encoding="utf-8") == line

    def test_pre_push_wrapper_combines_exit_codes_and_runs_chained_hook(
        self, tmp_path, posix_shell
    ):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        commit = _commit(tmp_path)
        foreign = tmp_path / ".git" / "hooks" / "pre-push"
        _write_executable(
            foreign,
            "#!/bin/sh\n"
            'cat > "$ONYX_TEST_CAPTURE"\n'
            'exit "${ONYX_TEST_EXIT:-0}"\n',
        )
        hooks.install_hook(tmp_path, allow_incomplete=True)
        hook_path = tmp_path / ".git" / "hooks" / "pre-push"
        deletion_line = (
            f"refs/heads/old {'0' * 40} refs/heads/old {commit}\n"
        )
        malformed_line = "not-a-valid-pre-push-line\n"
        cases = [
            (deletion_line, "0", 0),
            (deletion_line, "1", 1),
            (deletion_line, "2", 2),
            (malformed_line, "0", 2),
            (malformed_line, "1", 2),
        ]
        for index, (stdin_line, backup_exit, expected) in enumerate(cases):
            capture = tmp_path / f"capture-{index}.txt"
            result = _run_hook(
                posix_shell,
                hook_path,
                tmp_path,
                input_text=stdin_line,
                env_extra={
                    "ONYX_TEST_CAPTURE": str(capture),
                    "ONYX_TEST_EXIT": backup_exit,
                },
            )
            assert result.returncode == expected, (
                stdin_line,
                backup_exit,
                result.stdout,
                result.stderr,
            )
            assert capture.read_text(encoding="utf-8") == stdin_line
        assert "Malformed pre-push line" in result.stderr

    def test_pre_commit_wrapper_scans_staged_snapshot_and_chains_foreign_hook(
        self, tmp_path, posix_shell
    ):
        _init_repo(tmp_path)
        (tmp_path / "hello.py").write_text("print('hello')\n", encoding="utf-8")
        _run_git(tmp_path, "add", "hello.py")
        foreign = tmp_path / ".git" / "hooks" / "pre-commit"
        _write_executable(
            foreign,
            "#!/bin/sh\n"
            'printf "%s\\n" "$ONYX_TEST_MARKER" >> "$ONYX_TEST_CAPTURE"\n'
            'exit "${ONYX_TEST_EXIT:-0}"\n',
        )
        hooks.install_hook(tmp_path, allow_incomplete=True)
        hook_path = tmp_path / ".git" / "hooks" / "pre-commit"
        capture = tmp_path / "captured-pre-commit.txt"

        passed = _run_hook(
            posix_shell,
            hook_path,
            tmp_path,
            env_extra={
                "ONYX_TEST_CAPTURE": str(capture),
                "ONYX_TEST_MARKER": "foreign-pre-commit",
                "ONYX_TEST_EXIT": "0",
            },
        )

        assert passed.returncode == 0, (passed.stdout, passed.stderr)
        assert "PASS" in passed.stdout
        assert "exact staged contents" in passed.stdout
        assert capture.read_text(encoding="utf-8") == "foreign-pre-commit\n"

        backup_failed = _run_hook(
            posix_shell,
            hook_path,
            tmp_path,
            env_extra={
                "ONYX_TEST_CAPTURE": str(capture),
                "ONYX_TEST_MARKER": "second-run",
                "ONYX_TEST_EXIT": "1",
            },
        )

        assert backup_failed.returncode == 1
        assert capture.read_text(encoding="utf-8") == (
            "foreign-pre-commit\nsecond-run\n"
        )


class TestCommand:
    def test_install_status_uninstall_flow(self, tmp_path, capsys):
        _init_repo(tmp_path)

        install = SimpleNamespace(
            hooks_command="install",
            path=str(tmp_path),
            fail_on="critical,high",
            allow_scan_errors=False,
            allow_incomplete=False,
            force=False,
            pre_commit=True,
            pre_push=True,
            pre_commit_scanners="detect-secrets,gitleaks",
        )
        assert hooks.run_hooks_command(install) == 0
        output = capsys.readouterr().out
        assert "installed" in output
        assert "pre-commit" in output
        assert "pre-push" in output

        status = SimpleNamespace(
            hooks_command="status", path=str(tmp_path)
        )
        assert hooks.run_hooks_command(status) == 0
        output = capsys.readouterr().out
        assert "pre-commit" in output
        assert "pre-push" in output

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
            allow_incomplete=False,
            force=False,
            pre_commit=True,
            pre_push=True,
            pre_commit_scanners="detect-secrets,gitleaks",
        )
        assert hooks.run_hooks_command(install) == 2
        assert "ONYX hooks error" in capsys.readouterr().err

    def test_unknown_command_returns_two(self, tmp_path, capsys):
        args = SimpleNamespace(hooks_command="bogus", path=str(tmp_path))
        assert hooks.run_hooks_command(args) == 2
        assert "Unknown hooks command" in capsys.readouterr().err

    def test_run_pre_commit_dispatches(self, tmp_path, monkeypatch):
        calls = []
        monkeypatch.setattr(
            hooks,
            "run_pre_commit_hook",
            lambda **kwargs: calls.append(kwargs) or 1,
        )
        args = SimpleNamespace(
            hooks_command="run",
            hook_name="pre-commit",
            path=str(tmp_path),
            fail_on="critical,high",
            allow_scan_errors=False,
            allow_incomplete=False,
            scanners="detect-secrets",
        )
        assert hooks.run_hooks_command(args) == 1
        assert calls[0]["path"] == str(tmp_path)
        assert calls[0]["scanners"] == "detect-secrets"

    def test_cli_parser_exposes_install_and_run_flags(self):
        from onyx_cli.cli import build_parser

        parser = build_parser()
        args = parser.parse_args(
            [
                "hooks",
                "install",
                "--allow-incomplete",
                "--no-pre-push",
                "--pre-commit-scanners",
                "detect-secrets",
            ]
        )
        assert args.allow_incomplete is True
        assert args.pre_commit is True
        assert args.pre_push is False
        assert args.pre_commit_scanners == "detect-secrets"

        run_args = parser.parse_args(
            [
                "hooks",
                "run",
                "pre-push",
                "--path",
                ".",
                "--fail-on",
                "critical",
                "--allow-scan-errors",
            ]
        )
        assert run_args.hooks_command == "run"
        assert run_args.hook_name == "pre-push"
        assert run_args.fail_on == "critical"
        assert run_args.allow_scan_errors is True
