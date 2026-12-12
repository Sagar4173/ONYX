"""Tests for the local fix-first workflow."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from cli import local_fix, local_scan
from cli import onyx as cli_onyx
from services.gate import scanner as gate_scanner
from services.scanning.base.models import Finding, Severity


def _payload(
    rule_id="B101",
    file="a.py",
    line=1,
    source="bandit",
    severity="high",
):
    return {
        "rule_id": rule_id,
        "title": "Test finding",
        "description": "A test finding",
        "severity": severity,
        "source": source,
        "file": file,
        "line": line,
    }


def _scan_result(root, findings=None):
    return local_scan.LocalScanResult(
        status="passed",
        root=str(root),
        findings=list(findings or [_payload()]),
    )


def _agent_result(
    patched="safe = 1\n",
    diff="--- a/a.py\n+++ b/a.py\n",
    file="a.py",
):
    return SimpleNamespace(
        proposal=SimpleNamespace(
            file_path=file,
            patched_content=patched,
        ),
        gate_report=SimpleNamespace(diff=diff),
        provider="fake",
        model="fake-model",
    )


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "a.py").write_text("unsafe = 1\n", encoding="utf-8")
    return tmp_path


class TestSelectFinding:
    def test_requires_a_rule_id(self, repo):
        with pytest.raises(local_fix.LocalFixError, match="rule ID"):
            local_fix.select_finding(_scan_result(repo), "", "a.py")

    def test_rejects_a_missing_finding(self, repo):
        with pytest.raises(local_fix.LocalFixError, match="No B101 finding"):
            local_fix.select_finding(
                _scan_result(repo), "B101", "other.py"
            )

    def test_rejects_multiple_matches_without_a_line(self, repo):
        findings = [
            _payload(line=1),
            _payload(line=9),
        ]
        with pytest.raises(local_fix.LocalFixError, match="Multiple B101"):
            local_fix.select_finding(
                _scan_result(repo, findings), "B101", "a.py"
            )

    def test_line_selects_one_match(self, repo):
        findings = [
            _payload(line=1),
            _payload(line=9),
        ]
        selected = local_fix.select_finding(
            _scan_result(repo, findings), "B101", "a.py", line=9
        )
        assert selected["line"] == 9

    def test_missing_line_reports_available_lines(self, repo):
        findings = [_payload(line=4)]
        with pytest.raises(local_fix.LocalFixError, match="Available lines: 4"):
            local_fix.select_finding(
                _scan_result(repo, findings), "B101", "a.py", line=9
            )

    def test_rejects_paths_outside_the_root(self, repo):
        with pytest.raises(local_fix.LocalFixError, match="inside"):
            local_fix.select_finding(
                _scan_result(repo), "B101", "../outside.py"
            )


class TestConversion:
    def test_maps_detect_secrets_alias(self):
        finding = local_fix._to_vulnerability_finding(
            _payload(source="detect-secrets", rule_id="Secret Keyword")
        )
        assert finding.scanner.value == "detect_secrets"
        assert finding.file_path == "a.py"
        assert finding.line_start == 1

    def test_rejects_unknown_scanners(self):
        with pytest.raises(local_fix.LocalFixError, match="does not support"):
            local_fix._to_vulnerability_finding(
                _payload(source="unknown")
            )

    def test_empty_line_becomes_none(self):
        finding = local_fix._to_vulnerability_finding(
            _payload(line=0)
        )
        assert finding.line_start is None


class TestRunLocalFix:
    def _patch_scan(self, monkeypatch, repo, findings=None):
        monkeypatch.setattr(
            local_fix,
            "run_local_scan",
            lambda **kwargs: _scan_result(repo, findings),
        )

    def _patch_agent(self, monkeypatch, result=None):
        async def fake_agent(root, finding):
            return result or _agent_result()

        monkeypatch.setattr(local_fix, "_run_agent", fake_agent)

    def test_dry_run_does_not_write(self, repo, monkeypatch):
        self._patch_scan(monkeypatch, repo)
        self._patch_agent(monkeypatch)

        result = local_fix.run_local_fix(
            path=repo, rule_id="B101", file_path="a.py"
        )

        assert result.status == "proposed"
        assert result.exit_code == 0
        assert result.applied is False
        assert result.verified is None
        assert result.diff
        assert result.model_used == "fake/fake-model"
        assert (repo / "a.py").read_text(encoding="utf-8") == "unsafe = 1\n"

    def test_apply_writes_and_verifies(self, repo, monkeypatch):
        self._patch_scan(monkeypatch, repo)
        self._patch_agent(monkeypatch)
        monkeypatch.setattr(
            local_fix,
            "_verify_fix",
            lambda root, payload: (True, []),
        )

        result = local_fix.run_local_fix(
            path=repo,
            rule_id="B101",
            file_path="a.py",
            apply=True,
        )

        assert result.status == "verified"
        assert result.applied is True
        assert result.verified is True
        assert (repo / "a.py").read_text(encoding="utf-8") == "safe = 1\n"

    def test_failed_verification_restores_the_file(self, repo, monkeypatch):
        self._patch_scan(monkeypatch, repo)
        self._patch_agent(monkeypatch)
        monkeypatch.setattr(
            local_fix,
            "_verify_fix",
            lambda root, payload: (False, [_payload()]),
        )

        result = local_fix.run_local_fix(
            path=repo,
            rule_id="B101",
            file_path="a.py",
            apply=True,
        )

        assert result.status == "failed"
        assert result.exit_code == 1
        assert result.applied is False
        assert result.verified is False
        assert result.remaining
        assert (repo / "a.py").read_text(encoding="utf-8") == "unsafe = 1\n"

    def test_verification_error_restores_and_fails_closed(
        self, repo, monkeypatch
    ):
        self._patch_scan(monkeypatch, repo)
        self._patch_agent(monkeypatch)

        def broken_verify(root, payload):
            raise local_fix.LocalFixError("scanner unavailable")

        monkeypatch.setattr(local_fix, "_verify_fix", broken_verify)

        result = local_fix.run_local_fix(
            path=repo,
            rule_id="B101",
            file_path="a.py",
            apply=True,
        )

        assert result.status == "error"
        assert result.exit_code == 2
        assert result.applied is False
        assert "scanner unavailable" in result.verification_error
        assert (repo / "a.py").read_text(encoding="utf-8") == "unsafe = 1\n"

    def test_apply_aborts_when_the_file_changes_mid_flight(
        self, repo, monkeypatch
    ):
        self._patch_scan(monkeypatch, repo)

        async def racing_agent(root, finding):
            (repo / "a.py").write_text("edited = 1\n", encoding="utf-8")
            return _agent_result()

        monkeypatch.setattr(local_fix, "_run_agent", racing_agent)

        with pytest.raises(local_fix.LocalFixError, match="changed while"):
            local_fix.run_local_fix(
                path=repo, rule_id="B101", file_path="a.py", apply=True
            )

        assert (repo / "a.py").read_text(encoding="utf-8") == "edited = 1\n"

    def test_oversized_files_are_rejected(self, repo, monkeypatch):
        (repo / "big.py").write_bytes(
            b"a" * (local_fix._MAX_FIX_BYTES + 1)
        )
        self._patch_scan(monkeypatch, repo, [_payload(file="big.py")])
        self._patch_agent(monkeypatch)

        with pytest.raises(local_fix.LocalFixError, match="exceeds"):
            local_fix.run_local_fix(
                path=repo, rule_id="B101", file_path="big.py"
            )

    def test_non_utf8_files_are_rejected(self, repo, monkeypatch):
        (repo / "bin.py").write_bytes(b"\xff\xfe\x00")
        self._patch_scan(monkeypatch, repo, [_payload(file="bin.py")])
        self._patch_agent(monkeypatch)

        with pytest.raises(local_fix.LocalFixError, match="UTF-8"):
            local_fix.run_local_fix(
                path=repo, rule_id="B101", file_path="bin.py"
            )

    def test_agent_failure_is_a_local_fix_error(self, repo, monkeypatch):
        self._patch_scan(monkeypatch, repo)

        async def broken_agent(root, finding):
            raise RuntimeError("no provider")

        monkeypatch.setattr(local_fix, "_run_agent", broken_agent)

        with pytest.raises(local_fix.LocalFixError, match="no provider"):
            local_fix.run_local_fix(
                path=repo, rule_id="B101", file_path="a.py"
            )

    def test_wrong_target_file_is_rejected(self, repo, monkeypatch):
        self._patch_scan(monkeypatch, repo)
        self._patch_agent(
            monkeypatch, _agent_result(file="other.py")
        )
        (repo / "other.py").write_text("x = 1\n", encoding="utf-8")

        with pytest.raises(local_fix.LocalFixError, match="different file"):
            local_fix.run_local_fix(
                path=repo, rule_id="B101", file_path="a.py"
            )

    def test_symlink_targets_are_rejected(self, repo, monkeypatch):
        outside = repo.parent / "outside.py"
        outside.write_text("x = 1\n", encoding="utf-8")
        link = repo / "link.py"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            pytest.skip("symlink creation is unavailable")
        self._patch_scan(
            monkeypatch, repo, [_payload(file="link.py")]
        )

        with pytest.raises(local_fix.LocalFixError, match="symbolic link"):
            local_fix.run_local_fix(
                path=repo, rule_id="B101", file_path="link.py"
            )


class TestVerifyFix:
    def _finding(self, rule_id="B101", file="a.py"):
        return Finding(
            id=f"{rule_id}-1",
            source="bandit",
            rule_id=rule_id,
            title="Test finding",
            description="A test finding",
            severity=Severity.HIGH,
            confidence="HIGH",
            location={"file": file, "line": 1},
        )

    def _outcome(self, findings=(), **overrides):
        values = {
            "findings": list(findings),
            "scanners_used": ["bandit"],
        }
        values.update(overrides)
        return gate_scanner.GateScanOutcome(**values)

    def _patch_scan(self, monkeypatch, outcome):
        monkeypatch.setattr(
            gate_scanner, "run_gate_scan", AsyncMock(return_value=outcome)
        )

    def test_reports_the_matching_finding(self, repo, monkeypatch):
        self._patch_scan(monkeypatch, self._outcome([self._finding()]))

        verified, remaining = local_fix._verify_fix(repo, _payload())

        assert verified is False
        assert remaining == [
            {
                "rule_id": "B101",
                "file": "a.py",
                "title": "Test finding",
            }
        ]

    def test_passes_when_the_finding_is_gone(self, repo, monkeypatch):
        self._patch_scan(monkeypatch, self._outcome([]))

        verified, remaining = local_fix._verify_fix(repo, _payload())

        assert verified is True
        assert remaining == []

    def test_other_rules_in_the_same_file_do_not_fail_verification(
        self, repo, monkeypatch
    ):
        self._patch_scan(
            monkeypatch, self._outcome([self._finding(rule_id="B102")])
        )

        verified, remaining = local_fix._verify_fix(repo, _payload())

        assert verified is True
        assert remaining == []

    def test_missing_scanner_fails_closed(self, repo, monkeypatch):
        self._patch_scan(
            monkeypatch, self._outcome([], scanners_used=[])
        )

        with pytest.raises(local_fix.LocalFixError, match="could not run"):
            local_fix._verify_fix(repo, _payload())

    def test_scanner_errors_fail_closed(self, repo, monkeypatch):
        self._patch_scan(
            monkeypatch,
            self._outcome([], scanner_errors=["bandit: timeout"]),
        )

        with pytest.raises(local_fix.LocalFixError, match="Re-scan failed"):
            local_fix._verify_fix(repo, _payload())

    def test_discards_the_scan_mirror(self, repo, monkeypatch):
        mirror = repo / ".onyx-gate-scan-test"
        mirror.mkdir()
        self._patch_scan(
            monkeypatch, self._outcome([], scan_root=str(mirror))
        )

        local_fix._verify_fix(repo, _payload())

        assert not mirror.exists()


class TestCommand:
    def _args(self, **overrides):
        values = {
            "path": ".",
            "rule_id": "B101",
            "file": "a.py",
            "line": None,
            "apply": False,
            "base": None,
            "staged": False,
            "json_output": False,
        }
        values.update(overrides)
        return SimpleNamespace(**values)

    def test_json_output(self, monkeypatch, capsys):
        result = local_fix.LocalFixResult(
            status="proposed",
            path="/repo",
            finding=_payload(),
            diff="--- a/a.py\n+++ b/a.py\n",
        )
        monkeypatch.setattr(
            local_fix, "run_local_fix", lambda **kwargs: result
        )

        code = local_fix.run_fix_command(
            self._args(json_output=True)
        )

        payload = json.loads(capsys.readouterr().out)
        assert code == 0
        assert payload["status"] == "proposed"
        assert payload["exit_code"] == 0

    def test_error_returns_exit_two(self, monkeypatch, capsys):
        def broken(**kwargs):
            raise local_fix.LocalFixError("boom")

        monkeypatch.setattr(local_fix, "run_local_fix", broken)

        code = local_fix.run_fix_command(self._args())

        captured = capsys.readouterr()
        assert code == 2
        assert "ONYX fix error: boom" in captured.err

    def test_plain_output_reports_the_diff(self, monkeypatch, capsys):
        result = local_fix.LocalFixResult(
            status="proposed",
            path="/repo",
            finding=_payload(),
            diff="--- a/a.py\n+++ b/a.py\n",
        )
        monkeypatch.setattr(
            local_fix, "run_local_fix", lambda **kwargs: result
        )

        code = local_fix.run_fix_command(self._args())

        output = capsys.readouterr().out
        assert code == 0
        assert "ONYX local fix: PROPOSED" in output
        assert "No files were changed" in output


class TestCliDispatch:
    def test_fix_command_is_dispatched_lazily(self, monkeypatch):
        monkeypatch.setattr(cli_onyx, "load_backend_env", lambda: None)
        called = {}

        def fake_command(args):
            called["rule_id"] = args.rule_id
            called["file"] = args.file
            return 7

        monkeypatch.setattr(local_fix, "run_fix_command", fake_command)

        code = cli_onyx.main(
            ["fix", "--rule-id", "B101", "--file", "a.py", "--line", "4"]
        )

        assert code == 7
        assert called == {"rule_id": "B101", "file": "a.py"}
