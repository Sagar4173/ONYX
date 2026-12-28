"""Tests for local gate-profile scans and change discovery."""
import json
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from onyx_cli import scan as local_scan
from onyx_cli import cli as cli_onyx
from services.gate.scanner import GateScanOutcome
from services.scanning.base.models import Finding, Severity


@pytest.fixture(autouse=True)
def _isolate_git_discovery(monkeypatch, tmp_path):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    git = shutil.which("git") or "git"
    return subprocess.run(
        [git, "-C", str(root), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _run_git(root: Path, *args: str) -> str:
    result = _git(root, *args)
    assert result.returncode == 0, result.stderr
    return result.stdout


def _init_repo(root: Path) -> None:
    if shutil.which("git") is None:
        pytest.skip("git is unavailable on this host")
    _run_git(root, "init", "-q")
    _run_git(root, "config", "user.name", "ONYX Test")
    _run_git(root, "config", "user.email", "onyx-test@example.com")


def _commit(root: Path, message: str = "initial") -> None:
    _run_git(root, "add", "-A")
    _run_git(root, "commit", "-q", "-m", message)


def _finding(
    severity: Severity = Severity.CRITICAL,
    file: str = "a.py",
    line: int = 3,
    rule_id: str = "R1",
) -> Finding:
    return Finding(
        id="finding-1",
        source="semgrep",
        rule_id=rule_id,
        title="Test finding",
        description="A test finding",
        severity=severity,
        confidence="high",
        location={"file": file, "line": line},
    )


class TestParseFailOn:
    def test_default_is_critical_and_high(self):
        assert local_scan.parse_fail_on(None) == ["critical", "high"]

    def test_none_disables_failure(self):
        assert local_scan.parse_fail_on("none") == []

    def test_dedupes_and_lowercases(self):
        assert local_scan.parse_fail_on("HIGH,critical,high") == [
            "high",
            "critical",
        ]

    def test_invalid_severity_raises(self):
        with pytest.raises(local_scan.LocalScanError):
            local_scan.parse_fail_on("critical,urgent")

    def test_empty_value_raises(self):
        with pytest.raises(local_scan.LocalScanError):
            local_scan.parse_fail_on("  ")


class TestGitChangedFiles:
    def test_base_diff_includes_modified_and_staged_files(self, tmp_path):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        (tmp_path / "b.py").write_text("b = 1\n", encoding="utf-8")
        _commit(tmp_path)

        (tmp_path / "a.py").write_text("a = 2\n", encoding="utf-8")
        (tmp_path / "c.py").write_text("c = 1\n", encoding="utf-8")
        _run_git(tmp_path, "add", "c.py")

        assert local_scan.git_changed_files(tmp_path, base="HEAD") == {
            "a.py",
            "c.py",
        }

    def test_staged_diff_excludes_working_tree_only_changes(self, tmp_path):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        (tmp_path / "b.py").write_text("b = 1\n", encoding="utf-8")
        _commit(tmp_path)

        (tmp_path / "a.py").write_text("a = 2\n", encoding="utf-8")
        (tmp_path / "b.py").write_text("b = 2\n", encoding="utf-8")
        _run_git(tmp_path, "add", "b.py")

        assert local_scan.git_changed_files(tmp_path, staged=True) == {"b.py"}

    def test_deletions_are_not_scanned(self, tmp_path):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        (tmp_path / "b.py").write_text("b = 1\n", encoding="utf-8")
        _commit(tmp_path)

        (tmp_path / "b.py").unlink()
        _run_git(tmp_path, "add", "-A")

        assert local_scan.git_changed_files(tmp_path, staged=True) == set()

    def test_base_and_staged_conflict(self, tmp_path):
        _init_repo(tmp_path)
        with pytest.raises(local_scan.LocalScanError):
            local_scan.git_changed_files(tmp_path, base="HEAD", staged=True)

    def test_missing_base_raises(self, tmp_path):
        _init_repo(tmp_path)
        with pytest.raises(local_scan.LocalScanError):
            local_scan.git_changed_files(tmp_path)

    def test_option_like_base_is_rejected(self, tmp_path):
        _init_repo(tmp_path)
        with pytest.raises(local_scan.LocalScanError):
            local_scan.git_changed_files(tmp_path, base="--cached")

    def test_non_git_directory_raises(self, tmp_path):
        with pytest.raises(local_scan.LocalScanError):
            local_scan.git_changed_files(tmp_path, base="HEAD")


class TestRunLocalScan:
    def test_changed_mode_passes_paths_to_the_gate_scanner(
        self, tmp_path, monkeypatch
    ):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        _commit(tmp_path)
        (tmp_path / "a.py").write_text("a = 2\n", encoding="utf-8")

        outcome = GateScanOutcome(
            findings=[_finding()],
            scanners_used=["semgrep"],
        )
        runner = AsyncMock(return_value=outcome)
        monkeypatch.setattr(local_scan, "run_gate_scan", runner)

        result = local_scan.run_local_scan(
            tmp_path, base="HEAD", fail_on=["critical", "high"]
        )

        assert result.status == "failed"
        assert result.exit_code == 1
        assert result.changed_files == 1
        assert result.findings[0]["file"] == "a.py"
        assert result.findings[0]["line"] == 3
        assert runner.await_args.kwargs["include_paths"] == {"a.py"}
        assert result.root == str(tmp_path.resolve())

    def test_full_scan_passes_no_include_paths(self, tmp_path, monkeypatch):
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        outcome = GateScanOutcome(findings=[], scanners_used=["semgrep"])
        runner = AsyncMock(return_value=outcome)
        monkeypatch.setattr(local_scan, "run_gate_scan", runner)

        result = local_scan.run_local_scan(tmp_path)

        assert result.status == "passed"
        assert result.changed_files is None
        assert runner.await_args.kwargs["include_paths"] is None

    def test_staged_scan_uses_exact_index_snapshot_and_suppression(
        self, tmp_path, monkeypatch
    ):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        _commit(tmp_path)
        staged_suppression = (
            "suppressions:\n"
            "  - id: accept-r1\n"
            "    description: staged\n"
            "    rule_ids:\n"
            "      - R1\n"
        )
        live_suppression = (
            "suppressions:\n"
            "  - id: accept-r2\n"
            "    description: live\n"
            "    rule_ids:\n"
            "      - R2\n"
        )
        (tmp_path / "a.py").write_text("a = 2\n", encoding="utf-8")
        (tmp_path / ".security-suppressions.yaml").write_text(
            staged_suppression, encoding="utf-8"
        )
        _run_git(tmp_path, "add", "a.py", ".security-suppressions.yaml")
        (tmp_path / "a.py").write_text("dirty = 1\n", encoding="utf-8")
        (tmp_path / ".security-suppressions.yaml").write_text(
            live_suppression, encoding="utf-8"
        )
        (tmp_path / "unstaged.py").write_text("dirty = 2\n", encoding="utf-8")

        outcome = GateScanOutcome(
            findings=[_finding(file="a.py")],
            scanners_used=["detect-secrets", "gitleaks"],
        )
        runner = AsyncMock(return_value=outcome)
        monkeypatch.setattr(local_scan, "run_gate_scan", runner)

        result = local_scan.run_local_scan(tmp_path, staged=True)

        kwargs = runner.await_args.kwargs
        assert kwargs["snapshot_files"] == {
            "a.py": b"a = 2\n",
            ".security-suppressions.yaml": staged_suppression.encode("utf-8"),
        }
        assert kwargs["snapshot_suppression"] == staged_suppression.encode(
            "utf-8"
        )
        assert result.staged is True
        assert result.changed_files == 2
        assert result.status == "failed"

    def test_staged_scan_with_no_index_changes_passes(
        self, tmp_path, monkeypatch
    ):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        _commit(tmp_path)
        (tmp_path / "a.py").write_text("dirty = 1\n", encoding="utf-8")
        runner = AsyncMock(return_value=GateScanOutcome())
        monkeypatch.setattr(local_scan, "run_gate_scan", runner)

        result = local_scan.run_local_scan(tmp_path, staged=True)

        assert runner.await_args.kwargs["snapshot_files"] == {}
        assert result.status == "passed"
        assert result.changed_files == 0

    def test_staged_snapshot_error_is_a_local_scan_error(
        self, tmp_path, monkeypatch
    ):
        _init_repo(tmp_path)
        (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
        _commit(tmp_path)
        (tmp_path / "a.py").write_text("a = 2\n", encoding="utf-8")
        _run_git(tmp_path, "add", "a.py")

        def broken(*args, **kwargs):
            from onyx_cli.git_snapshot import SnapshotError

            raise SnapshotError("unmerged index entry")

        monkeypatch.setattr(local_scan, "index_snapshot", broken)

        with pytest.raises(local_scan.LocalScanError, match="unmerged"):
            local_scan.run_local_scan(tmp_path, staged=True)

    def test_full_scan_of_a_subdirectory_stays_in_that_directory(
        self, tmp_path, monkeypatch
    ):
        _init_repo(tmp_path)
        package = tmp_path / "package"
        package.mkdir()
        (package / "a.py").write_text("a = 1\n", encoding="utf-8")
        _commit(tmp_path)

        outcome = GateScanOutcome(findings=[], scanners_used=["semgrep"])
        runner = AsyncMock(return_value=outcome)
        monkeypatch.setattr(local_scan, "run_gate_scan", runner)

        result = local_scan.run_local_scan(package)

        assert result.root == str(package.resolve())
        assert runner.await_args.args[0] == package.resolve()

    def test_medium_findings_do_not_fail_the_default_policy(
        self, tmp_path, monkeypatch
    ):
        outcome = GateScanOutcome(
            findings=[_finding(severity=Severity.MEDIUM)],
            scanners_used=["semgrep"],
        )
        monkeypatch.setattr(
            local_scan, "run_gate_scan", AsyncMock(return_value=outcome)
        )

        result = local_scan.run_local_scan(tmp_path)

        assert result.status == "passed"
        assert result.exit_code == 0

    def test_scanner_errors_fail_closed(self, tmp_path, monkeypatch):
        outcome = GateScanOutcome(
            findings=[],
            scanners_used=["semgrep"],
            scanner_errors=["semgrep: timeout"],
        )
        monkeypatch.setattr(
            local_scan, "run_gate_scan", AsyncMock(return_value=outcome)
        )

        result = local_scan.run_local_scan(tmp_path)

        assert result.status == "error"
        assert result.exit_code == 2

    def test_scanner_errors_can_be_allowed(self, tmp_path, monkeypatch):
        outcome = GateScanOutcome(
            findings=[],
            scanners_used=[],
            scanner_errors=["No gate scanners are available"],
        )
        monkeypatch.setattr(
            local_scan, "run_gate_scan", AsyncMock(return_value=outcome)
        )

        result = local_scan.run_local_scan(
            tmp_path, fail_on_scan_error=False
        )

        assert result.status == "passed"
        assert result.exit_code == 0

    def test_missing_path_raises(self, tmp_path):
        with pytest.raises(local_scan.LocalScanError):
            local_scan.run_local_scan(tmp_path / "missing")

    def test_file_path_raises(self, tmp_path):
        path = tmp_path / "file.py"
        path.write_text("x = 1\n", encoding="utf-8")
        with pytest.raises(local_scan.LocalScanError):
            local_scan.run_local_scan(path)

    def test_mirror_root_normalizes_findings(self, tmp_path, monkeypatch):
        mirror = tmp_path / ".onyx-gate-scan-test"
        mirror.mkdir()
        outcome = GateScanOutcome(
            findings=[
                _finding(file=str(mirror / "src" / "app.py"), line=9)
            ],
            scanners_used=["semgrep"],
            scan_root=str(mirror),
        )
        monkeypatch.setattr(
            local_scan, "run_gate_scan", AsyncMock(return_value=outcome)
        )

        result = local_scan.run_local_scan(tmp_path)

        assert result.findings[0]["file"] == "src/app.py"
        assert not mirror.exists()


class TestRendering:
    def test_text_output_includes_counts_and_locations(self, capsys):
        result = local_scan.LocalScanResult(
            status="failed",
            root="repo",
            findings=[
                {
                    "rule_id": "R1",
                    "title": "SQL injection",
                    "severity": "critical",
                    "file": "app.py",
                    "line": 12,
                }
            ],
            scanners_used=["semgrep"],
            changed_files=1,
            fail_on=["critical"],
        )
        local_scan.print_result(result)
        output = capsys.readouterr().out
        assert "onyx scan" in output
        assert "1 blocking finding" in output
        assert "app.py:12" in output

    def test_staged_scope_reports_exact_staged_contents(self, capsys):
        result = local_scan.LocalScanResult(
            status="passed",
            root="repo",
            staged=True,
            changed_files=2,
            scanners_used=["detect-secrets"],
            fail_on=["critical", "high"],
        )
        local_scan.print_result(result)
        output = capsys.readouterr().out
        assert "2 staged paths (exact staged contents)" in output
        assert "working-tree contents" not in output

    def test_json_command_output(self, tmp_path, monkeypatch, capsys):
        result = local_scan.LocalScanResult(
            status="failed",
            root=str(tmp_path),
            findings=[{"rule_id": "R1", "severity": "critical"}],
            changed_files=1,
            fail_on=["critical"],
        )
        monkeypatch.setattr(
            local_scan, "run_local_scan", lambda **kwargs: result
        )
        args = SimpleNamespace(
            path=str(tmp_path),
            base=None,
            staged=False,
            fail_on="critical",
            allow_scan_errors=False,
            json_output=True,
        )

        code = local_scan.run_scan_command(args)

        assert code == 1
        payload = json.loads(capsys.readouterr().out)
        assert payload["status"] == "failed"
        assert payload["findings"][0]["rule_id"] == "R1"

    def test_invalid_fail_on_returns_two(self, tmp_path, capsys):
        args = SimpleNamespace(
            path=str(tmp_path),
            base=None,
            staged=False,
            fail_on="urgent",
            allow_scan_errors=False,
            json_output=False,
        )
        assert local_scan.run_scan_command(args) == 2
        assert "ONYX scan error" in capsys.readouterr().err

    def test_missing_path_returns_two(self, tmp_path, capsys):
        args = SimpleNamespace(
            path=str(tmp_path / "missing"),
            base=None,
            staged=False,
            fail_on="critical",
            allow_scan_errors=False,
            json_output=False,
        )
        assert local_scan.run_scan_command(args) == 2
        assert "does not exist" in capsys.readouterr().err


class TestBackendEnv:
    def test_loads_missing_values_without_overriding(
        self, tmp_path, monkeypatch
    ):
        pytest.importorskip("dotenv")
        env_file = tmp_path / ".env"
        env_file.write_text(
            "ONYX_TEST_FROM_FILE=file-value\n"
            "ONYX_TEST_EXISTING=file-value\n",
            encoding="utf-8",
        )
        monkeypatch.delenv("ONYX_TEST_FROM_FILE", raising=False)
        monkeypatch.setenv("ONYX_TEST_EXISTING", "real-value")

        cli_onyx.load_backend_env(str(env_file))

        assert os.environ["ONYX_TEST_FROM_FILE"] == "file-value"
        assert os.environ["ONYX_TEST_EXISTING"] == "real-value"

    def test_missing_file_is_a_no_op(self, tmp_path):
        cli_onyx.load_backend_env(str(tmp_path / "missing.env"))


class TestCliDispatch:
    def test_scan_subcommand_returns_local_exit_code(
        self, tmp_path, monkeypatch
    ):
        result = local_scan.LocalScanResult(
            status="passed", root=str(tmp_path)
        )
        monkeypatch.setattr(
            local_scan, "run_local_scan", lambda **kwargs: result
        )
        monkeypatch.setattr(cli_onyx, "load_backend_env", lambda: None)

        code = cli_onyx.main(
            ["scan", "--path", str(tmp_path), "--fail-on", "none"]
        )

        assert code == 0

    def test_existing_gate_command_still_dispatches(self, monkeypatch):
        monkeypatch.setattr(
            cli_onyx,
            "load_backend_env",
            lambda: (_ for _ in ()).throw(AssertionError("gate loaded env")),
        )
        monkeypatch.setattr(
            cli_onyx,
            "run_gate",
            lambda *args, **kwargs: {
                "gate_id": "gate-1",
                "status": "passed",
                "summary": {},
                "new_findings": [],
            },
        )
        code = cli_onyx.main(
            [
                "gate",
                "--api-url",
                "https://onyx.example",
                "--token",
                "token",
                "--repository",
                "https://github.com/acme/app",
                "--base-sha",
                "a" * 40,
                "--head-sha",
                "b" * 40,
            ]
        )
        assert code == 0


class TestIncompleteCoverageAndValidationOrder:
    def test_skipped_selected_scanner_fails_closed_by_default(
        self, tmp_path, monkeypatch
    ):
        outcome = GateScanOutcome(
            findings=[],
            scanners_used=["bandit"],
            scanners_skipped=["gitleaks"],
            skip_reasons={"gitleaks": "not installed or not available on PATH"},
            scanner_errors=[],
        )
        monkeypatch.setattr(
            local_scan, "run_gate_scan", AsyncMock(return_value=outcome)
        )

        result = local_scan.run_local_scan(
            tmp_path, auto_install=False
        )

        assert result.status == "error"
        assert result.exit_code == 2
        assert result.as_dict()["coverage"]["complete"] is False
        assert result.scanners_skipped == ["gitleaks"]

    def test_allow_incomplete_opts_out_of_fail_closed_coverage(
        self, tmp_path, monkeypatch
    ):
        outcome = GateScanOutcome(
            findings=[],
            scanners_used=["bandit"],
            scanners_skipped=["gitleaks"],
            skip_reasons={"gitleaks": "not installed or not available on PATH"},
            scanner_errors=[],
        )
        monkeypatch.setattr(
            local_scan, "run_gate_scan", AsyncMock(return_value=outcome)
        )

        result = local_scan.run_local_scan(
            tmp_path, auto_install=False, allow_incomplete=True
        )

        assert result.status == "passed"
        assert result.exit_code == 0
        assert result.scanners_skipped == ["gitleaks"]

    def test_profile_opt_in_skips_do_not_fail_closed(
        self, tmp_path, monkeypatch
    ):
        outcome = GateScanOutcome(findings=[], scanners_used=["bandit"])
        monkeypatch.setattr(
            local_scan, "run_gate_scan", AsyncMock(return_value=outcome)
        )

        result = local_scan.run_local_scan(
            tmp_path, profile="full", auto_install=False
        )

        assert "zap" in result.scanners_skipped
        assert "lynis" in result.scanners_skipped
        assert result.status == "passed"

    @pytest.mark.parametrize(
        "kwargs, match",
        [
            ({"mode": "live"}, "--target-url"),
            (
                {
                    "mode": "live",
                    "target_url": "https://app.example.com",
                },
                "--authorize-target",
            ),
            (
                {
                    "mode": "repository",
                    "target_url": "https://app.example.com",
                    "authorize_target": True,
                },
                "static-only",
            ),
            ({"base": "HEAD"}, "Git work tree"),
        ],
    )
    def test_invalid_scan_request_does_not_provision_tools(
        self, tmp_path, monkeypatch, kwargs, match
    ):
        monkeypatch.setattr(local_scan, "install_disabled", lambda: False)
        calls = []
        monkeypatch.setattr(
            local_scan,
            "ensure_tools_for_scanners",
            lambda names, **rest: calls.append(list(names)) or {},
        )

        with pytest.raises(local_scan.LocalScanError, match=match):
            local_scan.run_local_scan(tmp_path, **kwargs)

        assert calls == []

    def test_scan_cli_forwards_allow_incomplete(
        self, tmp_path, monkeypatch
    ):
        result = local_scan.LocalScanResult(
            status="passed", root=str(tmp_path)
        )
        captured = {}

        def fake_scan(**kwargs):
            captured.update(kwargs)
            return result

        monkeypatch.setattr(local_scan, "run_local_scan", fake_scan)

        code = local_scan.run_scan_command(
            SimpleNamespace(
                path=str(tmp_path),
                base=None,
                staged=False,
                fail_on="critical",
                allow_scan_errors=False,
                allow_incomplete=True,
                json_output=True,
            )
        )

        assert code == 0
        assert captured["allow_incomplete"] is True
