"""Tests for the local fix-first workflow."""
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from cli import local_fix
from cli import onyx as cli_onyx
from onyx_cli import cli as standalone_cli
from onyx_cli import scan as local_scan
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
        findings=list([_payload()] if findings is None else findings),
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

    def test_auto_install_can_be_disabled(self, repo, monkeypatch):
        captured = {}

        def fake_scan(**kwargs):
            captured.update(kwargs)
            return _scan_result(repo)

        monkeypatch.setattr(local_fix, "run_local_scan", fake_scan)
        self._patch_agent(monkeypatch)

        local_fix.run_local_fix(
            path=repo,
            rule_id="B101",
            file_path="a.py",
            auto_install=False,
        )

        assert captured["auto_install"] is False

    def test_defaults_to_the_highest_priority_finding(self, repo, monkeypatch):
        findings = [
            _payload(rule_id="B102", file="b.py", line=3, severity="low"),
            _payload(rule_id="B101", file="a.py", line=1, severity="high"),
        ]
        (repo / "b.py").write_text("other = 1\n", encoding="utf-8")
        self._patch_scan(monkeypatch, repo, findings)
        selected = {}

        async def fake_agent(root, finding):
            selected["rule_id"] = finding.rule_id
            return _agent_result()

        monkeypatch.setattr(local_fix, "_run_agent", fake_agent)

        result = local_fix.run_local_fix(path=repo)

        assert result.status == "proposed"
        assert result.finding["rule_id"] == "B101"
        assert result.finding["file"] == "a.py"
        assert selected["rule_id"] == "B101"

    def test_default_requires_a_finding(self, repo, monkeypatch):
        self._patch_scan(monkeypatch, repo, findings=[])

        with pytest.raises(local_fix.LocalFixError, match="No findings to fix"):
            local_fix.run_local_fix(path=repo)

    def test_requires_rule_and_file_together(self, repo):
        with pytest.raises(
            local_fix.LocalFixError, match="must be used together"
        ):
            local_fix.run_local_fix(path=repo, rule_id="B101")

    def test_line_requires_rule_and_file(self, repo):
        with pytest.raises(
            local_fix.LocalFixError, match="--line requires --rule-id and --file"
        ):
            local_fix.run_local_fix(path=repo, line=1)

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

    def _patch_tests(self, monkeypatch, outcome):
        calls = {}

        def fake_tests(root, command, timeout):
            calls.update(root=root, command=command, timeout=timeout)
            return outcome

        monkeypatch.setattr(local_fix, "_run_tests", fake_tests)
        return calls

    def test_tests_run_after_a_verified_rescan(self, repo, monkeypatch):
        self._patch_scan(monkeypatch, repo)
        self._patch_agent(monkeypatch)
        monkeypatch.setattr(
            local_fix, "_verify_fix", lambda root, payload: (True, [])
        )
        calls = self._patch_tests(
            monkeypatch,
            local_fix.TestRunResult(
                command="pytest -q", passed=True, exit_code=0, output="1 passed"
            ),
        )

        result = local_fix.run_local_fix(
            path=repo,
            rule_id="B101",
            file_path="a.py",
            apply=True,
            run_tests=True,
            test_command="pytest -q",
            test_timeout=42,
        )

        assert calls["command"] == "pytest -q"
        assert calls["timeout"] == 42
        assert calls["root"] == repo.resolve()
        assert result.status == "verified"
        assert result.applied is True
        assert result.verified is True
        assert result.tests["passed"] is True
        assert (repo / "a.py").read_text(encoding="utf-8") == "safe = 1\n"

    def test_failing_tests_restore_the_file(self, repo, monkeypatch):
        self._patch_scan(monkeypatch, repo)
        self._patch_agent(monkeypatch)
        monkeypatch.setattr(
            local_fix, "_verify_fix", lambda root, payload: (True, [])
        )
        self._patch_tests(
            monkeypatch,
            local_fix.TestRunResult(
                command="pytest -q", passed=False, exit_code=1, output="1 failed"
            ),
        )

        result = local_fix.run_local_fix(
            path=repo,
            rule_id="B101",
            file_path="a.py",
            apply=True,
            run_tests=True,
            test_command="pytest -q",
        )

        assert result.status == "failed"
        assert result.exit_code == 1
        assert result.applied is False
        assert result.verified is True
        assert result.tests["passed"] is False
        assert "Tests failed" in result.verification_error
        assert (repo / "a.py").read_text(encoding="utf-8") == "unsafe = 1\n"

    def test_timed_out_tests_restore_the_file(self, repo, monkeypatch):
        self._patch_scan(monkeypatch, repo)
        self._patch_agent(monkeypatch)
        monkeypatch.setattr(
            local_fix, "_verify_fix", lambda root, payload: (True, [])
        )
        self._patch_tests(
            monkeypatch,
            local_fix.TestRunResult(
                command="pytest -q", passed=False, timed_out=True
            ),
        )

        result = local_fix.run_local_fix(
            path=repo,
            rule_id="B101",
            file_path="a.py",
            apply=True,
            run_tests=True,
            test_command="pytest -q",
        )

        assert result.status == "failed"
        assert result.applied is False
        assert "timed out" in result.verification_error
        assert (repo / "a.py").read_text(encoding="utf-8") == "unsafe = 1\n"

    def test_failed_test_restore_is_reported(self, repo, monkeypatch):
        self._patch_scan(monkeypatch, repo)
        self._patch_agent(monkeypatch)
        monkeypatch.setattr(
            local_fix, "_verify_fix", lambda root, payload: (True, [])
        )
        self._patch_tests(
            monkeypatch,
            local_fix.TestRunResult(
                command="pytest -q", passed=False, exit_code=1, output="1 failed"
            ),
        )
        monkeypatch.setattr(local_fix, "_restore", lambda path, data: False)

        result = local_fix.run_local_fix(
            path=repo,
            rule_id="B101",
            file_path="a.py",
            apply=True,
            run_tests=True,
            test_command="pytest -q",
        )

        assert result.status == "failed"
        assert "could not be restored" in result.verification_error
        assert "was restored" not in result.verification_error
        assert (repo / "a.py").read_text(encoding="utf-8") == "safe = 1\n"

    def test_verification_error_restore_failure_is_reported(
        self, repo, monkeypatch
    ):
        self._patch_scan(monkeypatch, repo)
        self._patch_agent(monkeypatch)

        def broken_verify(root, payload):
            raise local_fix.LocalFixError("scanner unavailable")

        monkeypatch.setattr(local_fix, "_verify_fix", broken_verify)
        monkeypatch.setattr(local_fix, "_restore", lambda path, data: False)

        result = local_fix.run_local_fix(
            path=repo, rule_id="B101", file_path="a.py", apply=True
        )

        assert result.status == "error"
        assert "scanner unavailable" in result.verification_error
        assert "could not be restored" in result.verification_error
        assert (repo / "a.py").read_text(encoding="utf-8") == "safe = 1\n"

    def test_test_verification_requires_apply(self, repo):
        with pytest.raises(local_fix.LocalFixError, match="--apply"):
            local_fix.run_local_fix(
                path=repo,
                rule_id="B101",
                file_path="a.py",
                run_tests=True,
            )

    def test_missing_detected_test_command_is_an_error(
        self, repo, monkeypatch
    ):
        self._patch_scan(monkeypatch, repo)
        self._patch_agent(monkeypatch)

        with pytest.raises(local_fix.LocalFixError, match="No test command"):
            local_fix.run_local_fix(
                path=repo,
                rule_id="B101",
                file_path="a.py",
                apply=True,
                run_tests=True,
            )

        assert (repo / "a.py").read_text(encoding="utf-8") == "unsafe = 1\n"

    def test_a_rescan_failure_skips_tests(self, repo, monkeypatch):
        self._patch_scan(monkeypatch, repo)
        self._patch_agent(monkeypatch)

        def broken_verify(root, payload):
            raise local_fix.LocalFixError("scanner unavailable")

        monkeypatch.setattr(local_fix, "_verify_fix", broken_verify)
        calls = self._patch_tests(
            monkeypatch,
            local_fix.TestRunResult(command="pytest", passed=True),
        )

        result = local_fix.run_local_fix(
            path=repo,
            rule_id="B101",
            file_path="a.py",
            apply=True,
            run_tests=True,
            test_command="pytest",
        )

        assert calls == {}
        assert result.status == "error"
        assert (repo / "a.py").read_text(encoding="utf-8") == "unsafe = 1\n"

    def test_explicit_test_command_implies_verification(
        self, repo, monkeypatch
    ):
        self._patch_scan(monkeypatch, repo)
        self._patch_agent(monkeypatch)
        monkeypatch.setattr(
            local_fix, "_verify_fix", lambda root, payload: (True, [])
        )
        calls = self._patch_tests(
            monkeypatch,
            local_fix.TestRunResult(
                command="pytest -q", passed=True, exit_code=0
            ),
        )

        result = local_fix.run_local_fix(
            path=repo,
            rule_id="B101",
            file_path="a.py",
            apply=True,
            test_command="pytest -q",
        )

        assert calls["command"] == "pytest -q"
        assert result.status == "verified"


class TestSelectFindings:
    def test_orders_by_severity_then_location(self, repo):
        findings = [
            _payload(rule_id="B1", file="b.py", line=2, severity="low"),
            _payload(rule_id="B2", file="a.py", line=3, severity="critical"),
            _payload(rule_id="B3", file="a.py", line=1, severity="high"),
            _payload(rule_id="B4", file="a.py", line=1, severity="critical"),
        ]

        selected, unsupported, over = local_fix.select_findings(
            _scan_result(repo, findings), limit=3
        )

        assert [f["rule_id"] for f in selected] == ["B4", "B2", "B3"]
        assert unsupported == []
        assert over == 1

    def test_default_limit_is_five(self, repo):
        findings = [
            _payload(rule_id=f"B{index}", line=index + 1)
            for index in range(8)
        ]

        selected, _, over = local_fix.select_findings(
            _scan_result(repo, findings)
        )

        assert len(selected) == 5
        assert over == 3

    def test_filters_by_rule_and_file(self, repo):
        findings = [
            _payload(rule_id="B1", file="a.py", line=1),
            _payload(rule_id="B1", file="b.py", line=1),
            _payload(rule_id="B2", file="a.py", line=2),
        ]

        selected, _, _ = local_fix.select_findings(
            _scan_result(repo, findings), rule_id="B1", file_path="a.py"
        )

        assert [f["rule_id"] for f in selected] == ["B1"]
        assert selected[0]["file"] == "a.py"

    def test_skips_findings_without_a_file_or_line(self, repo):
        findings = [
            _payload(rule_id="B1", file="", line=1),
            _payload(rule_id="B2", file="a.py", line=0),
            _payload(rule_id="B3", file="a.py", line=2),
        ]

        selected, unsupported, over = local_fix.select_findings(
            _scan_result(repo, findings)
        )

        assert [f["rule_id"] for f in selected] == ["B3"]
        assert [f["rule_id"] for f in unsupported] == ["B1", "B2"]
        assert over == 0

    @pytest.mark.parametrize("limit", [0, -1, 11])
    def test_rejects_invalid_limits(self, repo, limit):
        with pytest.raises(local_fix.LocalFixError, match="max-fixes"):
            local_fix.select_findings(_scan_result(repo), limit=limit)

    def test_requires_a_finding_after_filtering(self, repo):
        findings = [_payload(rule_id="B1", file="a.py", line=1)]

        with pytest.raises(local_fix.LocalFixError, match="No findings"):
            local_fix.select_findings(
                _scan_result(repo, findings), rule_id="B9"
            )

    def test_rejects_paths_outside_the_root(self, repo):
        findings = [_payload(rule_id="B1", file="../outside.py", line=1)]

        with pytest.raises(local_fix.LocalFixError, match="inside"):
            local_fix.select_findings(_scan_result(repo, findings))


class TestRunLocalFixBulk:
    def _patch_scan(self, monkeypatch, repo, findings):
        monkeypatch.setattr(
            local_fix,
            "run_local_scan",
            lambda **kwargs: _scan_result(repo, findings),
        )

    def _patch_multi_agent(self, monkeypatch, contents, errors=None):
        errors = errors or set()
        calls = []

        async def fake_agent(root, finding):
            calls.append(finding.file_path)
            if finding.file_path in errors:
                raise RuntimeError(f"cannot fix {finding.file_path}")
            return _agent_result(
                patched=contents[finding.file_path],
                file=finding.file_path,
            )

        monkeypatch.setattr(local_fix, "_run_agent", fake_agent)
        return calls

    def _two_findings(self, repo):
        (repo / "b.py").write_text("unsafe_b = 1\n", encoding="utf-8")
        return [
            _payload(rule_id="B101", file="a.py", line=1, severity="high"),
            _payload(rule_id="B102", file="b.py", line=1, severity="critical"),
        ]

    def test_dry_run_returns_proposals_without_writing(self, repo, monkeypatch):
        findings = self._two_findings(repo)
        self._patch_scan(monkeypatch, repo, findings)
        self._patch_multi_agent(
            monkeypatch, {"a.py": "safe = 1\n", "b.py": "safe_b = 1\n"}
        )

        result = local_fix.run_local_fix_bulk(
            path=repo, apply=False, limit=2
        )

        assert result.status == "proposed"
        assert result.exit_code == 0
        assert len(result.fixes) == 2
        assert [fix.finding["file"] for fix in result.fixes] == ["b.py", "a.py"]
        assert (repo / "a.py").read_text(encoding="utf-8") == "unsafe = 1\n"
        assert (repo / "b.py").read_text(encoding="utf-8") == "unsafe_b = 1\n"

    def test_apply_verifies_every_fix(self, repo, monkeypatch):
        findings = self._two_findings(repo)
        self._patch_scan(monkeypatch, repo, findings)
        self._patch_multi_agent(
            monkeypatch, {"a.py": "safe = 1\n", "b.py": "safe_b = 1\n"}
        )
        monkeypatch.setattr(
            local_fix, "_verify_fix", lambda root, payload: (True, [])
        )

        result = local_fix.run_local_fix_bulk(
            path=repo, apply=True, limit=2
        )

        assert result.status == "verified"
        assert all(fix.status == "verified" for fix in result.fixes)
        assert (repo / "a.py").read_text(encoding="utf-8") == "safe = 1\n"
        assert (repo / "b.py").read_text(encoding="utf-8") == "safe_b = 1\n"

    def test_failed_verification_restores_only_that_file(self, repo, monkeypatch):
        findings = self._two_findings(repo)
        self._patch_scan(monkeypatch, repo, findings)
        self._patch_multi_agent(
            monkeypatch, {"a.py": "safe = 1\n", "b.py": "safe_b = 1\n"}
        )

        def verify(root, payload):
            if payload["file"] == "a.py":
                return False, [_payload(rule_id="B101", file="a.py")]
            return True, []

        monkeypatch.setattr(local_fix, "_verify_fix", verify)

        result = local_fix.run_local_fix_bulk(
            path=repo, apply=True, limit=2
        )

        assert result.status == "partial"
        assert result.exit_code == 1
        by_file = {fix.finding["file"]: fix for fix in result.fixes}
        assert by_file["b.py"].status == "verified"
        assert by_file["a.py"].status == "failed"
        assert (repo / "b.py").read_text(encoding="utf-8") == "safe_b = 1\n"
        assert (repo / "a.py").read_text(encoding="utf-8") == "unsafe = 1\n"

    def test_test_failure_restores_all_applied_files(self, repo, monkeypatch):
        findings = self._two_findings(repo)
        self._patch_scan(monkeypatch, repo, findings)
        self._patch_multi_agent(
            monkeypatch, {"a.py": "safe = 1\n", "b.py": "safe_b = 1\n"}
        )
        monkeypatch.setattr(
            local_fix, "_verify_fix", lambda root, payload: (True, [])
        )
        monkeypatch.setattr(
            local_fix,
            "_run_tests",
            lambda root, command, timeout: local_fix.TestRunResult(
                command=command, passed=False, exit_code=1, output="failed"
            ),
        )

        result = local_fix.run_local_fix_bulk(
            path=repo,
            apply=True,
            run_tests=True,
            test_command="pytest -q",
            limit=2,
        )

        assert result.status == "failed"
        assert result.exit_code == 1
        assert result.tests["passed"] is False
        assert all(fix.applied is False for fix in result.fixes)
        assert all(fix.status == "failed" for fix in result.fixes)
        assert (repo / "a.py").read_text(encoding="utf-8") == "unsafe = 1\n"
        assert (repo / "b.py").read_text(encoding="utf-8") == "unsafe_b = 1\n"

    def test_restore_failure_is_reported(self, repo, monkeypatch):
        findings = self._two_findings(repo)
        self._patch_scan(monkeypatch, repo, findings)
        self._patch_multi_agent(
            monkeypatch, {"a.py": "safe = 1\n", "b.py": "safe_b = 1\n"}
        )
        monkeypatch.setattr(
            local_fix, "_verify_fix", lambda root, payload: (True, [])
        )
        monkeypatch.setattr(
            local_fix,
            "_run_tests",
            lambda root, command, timeout: local_fix.TestRunResult(
                command=command, passed=False, exit_code=1, output="failed"
            ),
        )
        monkeypatch.setattr(
            local_fix,
            "_restore",
            lambda path, data: path.name != "a.py",
        )

        result = local_fix.run_local_fix_bulk(
            path=repo,
            apply=True,
            run_tests=True,
            test_command="pytest -q",
            limit=2,
        )

        assert result.status == "failed"
        by_file = {fix.finding["file"]: fix for fix in result.fixes}
        assert "could not be restored: a.py" in (
            by_file["a.py"].verification_error
        )
        assert "could not be restored" not in (
            by_file["b.py"].verification_error
        )
        assert by_file["b.py"].verification_error == (
            "Tests failed; bulk fixes were restored."
        )

    def test_agent_failure_is_recorded_and_processing_continues(
        self, repo, monkeypatch
    ):
        findings = self._two_findings(repo)
        self._patch_scan(monkeypatch, repo, findings)
        calls = self._patch_multi_agent(
            monkeypatch,
            {"a.py": "safe = 1\n", "b.py": "safe_b = 1\n"},
            errors={"a.py"},
        )
        monkeypatch.setattr(
            local_fix, "_verify_fix", lambda root, payload: (True, [])
        )

        result = local_fix.run_local_fix_bulk(
            path=repo, apply=True, limit=2
        )

        assert calls == ["b.py", "a.py"]
        assert result.status == "partial"
        by_file = {fix.finding["file"]: fix for fix in result.fixes}
        assert by_file["b.py"].status == "verified"
        assert by_file["a.py"].status == "error"
        assert "cannot fix a.py" in by_file["a.py"].verification_error

    def test_limit_reports_skipped_findings(self, repo, monkeypatch):
        findings = self._two_findings(repo)
        self._patch_scan(monkeypatch, repo, findings)
        calls = self._patch_multi_agent(
            monkeypatch, {"a.py": "safe = 1\n", "b.py": "safe_b = 1\n"}
        )
        monkeypatch.setattr(
            local_fix, "_verify_fix", lambda root, payload: (True, [])
        )

        result = local_fix.run_local_fix_bulk(
            path=repo, apply=True, limit=1
        )

        assert len(result.fixes) == 1
        assert result.skipped_over_limit == 1
        assert calls == ["b.py"]

    def test_test_verification_requires_apply(self, repo):
        with pytest.raises(local_fix.LocalFixError, match="--apply"):
            local_fix.run_local_fix_bulk(
                path=repo, run_tests=True, limit=2
            )

    def test_unsupported_findings_are_reported(self, repo, monkeypatch):
        findings = [
            _payload(rule_id="B101", file="a.py", line=1),
            _payload(rule_id="B102", file="a.py", line=0),
        ]
        self._patch_scan(monkeypatch, repo, findings)
        self._patch_multi_agent(monkeypatch, {"a.py": "safe = 1\n"})

        result = local_fix.run_local_fix_bulk(path=repo, limit=2)

        assert len(result.fixes) == 1
        assert [f["rule_id"] for f in result.skipped_unsupported] == ["B102"]

    def test_command_dispatches_bulk_json(self, repo, monkeypatch):
        findings = self._two_findings(repo)
        self._patch_scan(monkeypatch, repo, findings)
        self._patch_multi_agent(
            monkeypatch, {"a.py": "safe = 1\n", "b.py": "safe_b = 1\n"}
        )
        args = SimpleNamespace(
            path=repo,
            all_findings=True,
            max_fixes=2,
            rule_id=None,
            file=None,
            line=None,
            apply=False,
            base=None,
            staged=False,
            run_tests=False,
            test_command=None,
            test_timeout=300,
            json_output=True,
        )

        exit_code = local_fix.run_fix_command(args)

        assert exit_code == 0


def _python_command(code: str) -> str:
    return f'"{sys.executable}" -c "{code}"'


class TestDetectTestCommand:
    def test_detects_pytest_from_pyproject(self, repo):
        (repo / "pyproject.toml").write_text(
            "[tool.pytest.ini_options]\naddopts = '-q'\n",
            encoding="utf-8",
        )

        command = local_fix.detect_test_command(repo)

        assert command is not None
        assert "-m pytest -q" in command

    def test_detects_pytest_from_tests_directory(self, repo):
        (repo / "tests").mkdir()
        (repo / "requirements.txt").write_text("pytest\n", encoding="utf-8")

        command = local_fix.detect_test_command(repo)

        assert command is not None
        assert "-m pytest -q" in command

    def test_prefers_a_project_virtualenv_interpreter(self, repo):
        (repo / "pyproject.toml").write_text(
            "[tool.pytest.ini_options]\naddopts = '-q'\n",
            encoding="utf-8",
        )
        if os.name == "nt":
            interpreter = repo / ".venv" / "Scripts" / "python.exe"
        else:
            interpreter = repo / ".venv" / "bin" / "python"
        interpreter.parent.mkdir(parents=True)
        interpreter.write_bytes(b"")

        command = local_fix.detect_test_command(repo)

        assert command is not None
        assert str(interpreter) in command
        assert "-m pytest -q" in command

    def test_detects_npm_test_script(self, repo):
        (repo / "package.json").write_text(
            json.dumps({"scripts": {"test": "jest"}}), encoding="utf-8"
        )

        assert local_fix.detect_test_command(repo) == "npm test"

    def test_package_test_script_wins_over_a_generic_tests_directory(self, repo):
        (repo / "package.json").write_text(
            json.dumps({"scripts": {"test": "jest"}}), encoding="utf-8"
        )
        (repo / "tests").mkdir()

        assert local_fix.detect_test_command(repo) == "npm test"

    def test_a_javascript_tests_directory_does_not_select_pytest(self, repo):
        (repo / "a.py").unlink()
        (repo / "package.json").write_text(
            json.dumps({"scripts": {"build": "tsc"}}), encoding="utf-8"
        )
        (repo / "tests").mkdir()

        assert local_fix.detect_test_command(repo) is None

    def test_ignores_packages_without_a_test_script(self, repo):
        (repo / "package.json").write_text(
            json.dumps({"scripts": {"build": "tsc"}}), encoding="utf-8"
        )

        assert local_fix.detect_test_command(repo) is None

    @pytest.mark.parametrize(
        ("filename", "expected"),
        [
            ("go.mod", "go test ./..."),
            ("Cargo.toml", "cargo test"),
            ("pom.xml", "mvn -q test"),
            ("build.gradle", "gradle test"),
            ("app.sln", "dotnet test"),
        ],
    )
    def test_detects_common_stacks(self, repo, filename, expected):
        (repo / filename).write_text("x\n", encoding="utf-8")

        assert local_fix.detect_test_command(repo) == expected

    @pytest.mark.skipif(os.name != "nt", reason="gradlew.bat is Windows-only")
    def test_detects_a_windows_gradle_wrapper(self, repo):
        wrapper = repo / "gradlew.bat"
        wrapper.write_text("@echo off\n", encoding="utf-8")

        assert local_fix.detect_test_command(repo) == f'"{wrapper}" test'

    @pytest.mark.skipif(os.name == "nt", reason="gradlew is POSIX-only")
    def test_detects_a_posix_gradle_wrapper(self, repo):
        wrapper = repo / "gradlew"
        wrapper.write_text("#!/bin/sh\n", encoding="utf-8")

        assert local_fix.detect_test_command(repo) == f'"{wrapper}" test'

    def test_detects_a_make_test_target(self, repo):
        (repo / "Makefile").write_text(
            "build:\n\ttrue\n\ntest:\n\tpytest -q\n", encoding="utf-8"
        )

        assert local_fix.detect_test_command(repo) == "make test"

    def test_returns_none_for_an_unknown_project(self, repo):
        assert local_fix.detect_test_command(repo) is None


class TestSplitTestCommand:
    def test_splits_a_quoted_executable_path(self):
        parts = local_fix._split_test_command(
            '"C:\\Program Files\\Python\\python.exe" -m pytest -q'
        )

        assert parts == [
            "C:\\Program Files\\Python\\python.exe",
            "-m",
            "pytest",
            "-q",
        ]

    def test_keeps_quoted_code_as_one_argument(self):
        parts = local_fix._split_test_command(
            'python -c "import sys; print(\'ok\')"'
        )

        assert parts == ["python", "-c", "import sys; print('ok')"]

    def test_rejects_an_unterminated_quote(self):
        with pytest.raises(local_fix.LocalFixError, match="quote"):
            local_fix._split_test_command('python -c "print(1)')

    def test_rejects_an_empty_command(self):
        with pytest.raises(local_fix.LocalFixError, match="empty"):
            local_fix._split_test_command("   ")


class TestRunTests:
    def test_records_a_passing_command(self, repo):
        outcome = local_fix._run_tests(
            repo, _python_command("print('ok')"), timeout=30
        )

        assert outcome.passed is True
        assert outcome.exit_code == 0
        assert outcome.timed_out is False
        assert "ok" in outcome.output

    def test_records_a_failing_command(self, repo):
        outcome = local_fix._run_tests(
            repo,
            _python_command("import sys; print('boom'); sys.exit(3)"),
            timeout=30,
        )

        assert outcome.passed is False
        assert outcome.exit_code == 3
        assert outcome.timed_out is False
        assert "boom" in outcome.output

    def test_reports_a_timeout(self, repo):
        outcome = local_fix._run_tests(
            repo,
            _python_command("import time; time.sleep(10)"),
            timeout=3.0,
        )

        assert outcome.passed is False
        assert outcome.timed_out is True

    def test_strips_secret_environment_variables(self, repo, monkeypatch):
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-secret-value-123")

        outcome = local_fix._run_tests(
            repo,
            _python_command(
                "import os; print(os.environ.get("
                "'OPENROUTER_API_KEY', 'absent'))"
            ),
            timeout=30,
        )

        assert "sk-or-secret-value-123" not in outcome.output
        assert "absent" in outcome.output

    def test_redacts_secret_shaped_output(self, repo):
        outcome = local_fix._run_tests(
            repo,
            _python_command("print('sk-or-v1-abcdefghijklmnop')"),
            timeout=30,
        )

        assert "sk-or-v1-abcdefghijklmnop" not in outcome.output
        assert "[REDACTED]" in outcome.output

    def test_reports_a_malformed_command_without_raising(self, repo):
        outcome = local_fix._run_tests(
            repo, 'python -c "print(1)', timeout=30
        )

        assert outcome.passed is False
        assert "quote" in outcome.output.lower()

    @pytest.mark.skipif(os.name != "nt", reason="Windows batch wrapper")
    def test_runs_a_detected_windows_gradle_wrapper(self, repo):
        (repo / "gradlew.bat").write_text(
            "@echo off\r\nexit /b 0\r\n", encoding="ascii"
        )

        command = local_fix.detect_test_command(repo)
        outcome = local_fix._run_tests(repo, command, timeout=30)

        assert outcome.passed is True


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
            "run_tests": False,
            "test_command": None,
            "test_timeout": 300,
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

    def test_forwards_test_options(self, monkeypatch, capsys):
        captured = {}
        result = local_fix.LocalFixResult(
            status="proposed",
            path="/repo",
            finding=_payload(),
        )

        def fake_fix(**kwargs):
            captured.update(kwargs)
            return result

        monkeypatch.setattr(local_fix, "run_local_fix", fake_fix)

        local_fix.run_fix_command(
            self._args(
                run_tests=True,
                test_command="pytest -q",
                test_timeout=90,
            )
        )

        assert captured["run_tests"] is True
        assert captured["test_command"] == "pytest -q"
        assert captured["test_timeout"] == 90

    def test_default_command_runs_without_rule_or_file_flags(
        self, monkeypatch, capsys
    ):
        captured = {}
        result = local_fix.LocalFixResult(
            status="proposed",
            path="/repo",
            finding=_payload(),
        )

        def fake_fix(**kwargs):
            captured.update(kwargs)
            return result

        monkeypatch.setattr(local_fix, "run_local_fix", fake_fix)

        code = local_fix.run_fix_command(
            self._args(rule_id=None, file=None)
        )

        assert code == 0
        assert captured["rule_id"] == ""
        assert captured["file_path"] == ""
        assert "ONYX local fix: PROPOSED" in capsys.readouterr().out

    def test_plain_output_reports_test_results(self, monkeypatch, capsys):
        result = local_fix.LocalFixResult(
            status="verified",
            path="/repo",
            finding=_payload(),
            applied=True,
            verified=True,
            tests={
                "command": "pytest -q",
                "passed": True,
                "exit_code": 0,
                "timed_out": False,
                "output": "1 passed",
            },
        )
        monkeypatch.setattr(
            local_fix, "run_local_fix", lambda **kwargs: result
        )

        local_fix.run_fix_command(self._args())

        output = capsys.readouterr().out
        assert "Tests: passed" in output
        assert "pytest -q" in output


class TestCliDispatch:
    def test_fix_command_is_dispatched_lazily(self, monkeypatch):
        monkeypatch.setattr(standalone_cli, "load_backend_env", lambda: None)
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

    def test_fix_command_accepts_test_options(self, monkeypatch):
        monkeypatch.setattr(standalone_cli, "load_backend_env", lambda: None)
        captured = {}

        def fake_command(args):
            captured.update(vars(args))
            return 0

        monkeypatch.setattr(local_fix, "run_fix_command", fake_command)

        code = cli_onyx.main(
            [
                "fix",
                "--rule-id",
                "B101",
                "--file",
                "a.py",
                "--apply",
                "--run-tests",
                "--test-command",
                "pytest -q",
                "--test-timeout",
                "45",
            ]
        )

        assert code == 0
        assert captured["apply"] is True
        assert captured["run_tests"] is True
        assert captured["test_command"] == "pytest -q"
        assert captured["test_timeout"] == 45

    def test_fix_command_accepts_tests_alias_and_default_selection(
        self, monkeypatch
    ):
        monkeypatch.setattr(standalone_cli, "load_backend_env", lambda: None)
        captured = {}

        def fake_command(args):
            captured.update(vars(args))
            return 0

        monkeypatch.setattr(local_fix, "run_fix_command", fake_command)

        code = cli_onyx.main(["fix", "--apply", "--tests"])

        assert code == 0
        assert captured["apply"] is True
        assert captured["run_tests"] is True
        assert captured["rule_id"] is None
        assert captured["file"] is None

    def test_fix_command_accepts_no_install(self, monkeypatch):
        monkeypatch.setattr(standalone_cli, "load_backend_env", lambda: None)
        captured = {}

        def fake_command(args):
            captured.update(vars(args))
            return 0

        monkeypatch.setattr(local_fix, "run_fix_command", fake_command)

        code = cli_onyx.main(
            [
                "fix",
                "--rule-id",
                "B101",
                "--file",
                "a.py",
                "--no-install",
            ]
        )

        assert code == 0
        assert captured["no_install"] is True

    def test_detects_backend_checkout_beside_editable_package(
        self, tmp_path, monkeypatch
    ):
        (tmp_path / "pyproject.toml").touch()
        (tmp_path / "cli").mkdir()
        (tmp_path / "cli" / "local_fix.py").touch()
        (tmp_path / "services" / "ai").mkdir(parents=True)
        (tmp_path / "services" / "ai" / "fix_agent.py").touch()
        monkeypatch.setattr(
            standalone_cli, "__file__", str(tmp_path / "onyx_cli" / "cli.py")
        )

        assert standalone_cli._backend_checkout_root() == tmp_path.resolve()

        (tmp_path / "pyproject.toml").unlink()
        assert standalone_cli._backend_checkout_root() is None

    def test_installed_entrypoint_discovers_backend_checkout_fix(
        self, monkeypatch
    ):
        monkeypatch.setattr(
            standalone_cli,
            "_backend_checkout_root",
            lambda: Path(local_fix.__file__).resolve().parents[1],
        )
        monkeypatch.setattr(
            standalone_cli, "load_backend_env", lambda *args, **kwargs: None
        )
        monkeypatch.setattr(sys, "path", list(sys.path))
        captured = {}

        def fake_command(args):
            captured.update(vars(args))
            return 5

        monkeypatch.setattr(local_fix, "run_fix_command", fake_command)

        code = standalone_cli.main(["fix", "--apply", "--tests"])

        assert code == 5
        assert captured["apply"] is True
        assert captured["run_tests"] is True

    def test_fix_without_backend_checkout_reports_setup_hint(
        self, monkeypatch, capsys
    ):
        monkeypatch.setattr(
            standalone_cli, "_backend_checkout_root", lambda: None
        )

        code = standalone_cli.main(["fix"])

        captured = capsys.readouterr()
        assert code == 2
        assert "full ONYX backend checkout" in captured.err
        assert "pip install -e . --no-deps" in captured.err
        assert "onyx fix" in captured.err

    def test_fix_reports_missing_backend_dependencies(
        self, monkeypatch, capsys
    ):
        monkeypatch.setattr(
            standalone_cli, "load_backend_env", lambda *args, **kwargs: None
        )
        monkeypatch.setattr(
            standalone_cli,
            "_backend_checkout_root",
            lambda: Path(local_fix.__file__).resolve().parents[1],
        )
        monkeypatch.setitem(sys.modules, "cli.local_fix", None)

        code = standalone_cli.main(["fix"])

        captured = capsys.readouterr()
        assert code == 2
        assert "backend dependencies" in captured.err
        assert "pip install -e . --no-deps" in captured.err

    def test_mcp_command_discovers_backend_local_fix(self, monkeypatch):
        from onyx_cli import mcp as standalone_mcp

        monkeypatch.setattr(
            standalone_cli,
            "_backend_checkout_root",
            lambda: Path(local_fix.__file__).resolve().parents[1],
        )
        monkeypatch.setattr(
            standalone_cli, "load_backend_env", lambda *args, **kwargs: None
        )
        monkeypatch.setattr(sys, "path", list(sys.path))
        captured = {}

        def fake_mcp(args, *, local_fix=None):
            captured["args"] = args
            captured["local_fix"] = local_fix
            return 0

        monkeypatch.setattr(standalone_mcp, "run_mcp_command", fake_mcp)

        code = standalone_cli.main(["mcp"])

        assert code == 0
        assert captured["args"].command == "mcp"
        assert callable(captured["local_fix"])

    def test_fix_command_forwards_auto_install_false(
        self, monkeypatch, capsys
    ):
        captured = {}
        result = local_fix.LocalFixResult(
            status="proposed",
            path="/repo",
            finding=_payload(),
        )

        def fake_fix(**kwargs):
            captured.update(kwargs)
            return result

        monkeypatch.setattr(local_fix, "run_local_fix", fake_fix)
        args = SimpleNamespace(
            path="/repo",
            all_findings=False,
            rule_id="B101",
            file="a.py",
            line=None,
            apply=False,
            base=None,
            staged=False,
            run_tests=False,
            test_command=None,
            test_timeout=300,
            no_install=True,
            json_output=True,
        )

        code = local_fix.run_fix_command(args)

        assert code == 0
        assert captured["auto_install"] is False
