"""Regression tests for security-intelligence scanner audit fixes."""
from __future__ import annotations
from tests.secret_fixtures import synthetic

import asyncio
import json
import os
import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from onyx_cli.scanning.base.config import ScanConfig
from onyx_cli.scanning.base.exceptions import ScanTimeoutError
from onyx_cli.scanning.base.models import Finding, ScannerType, ScanType, Severity
from onyx_cli.scanning.scanners.bandit_scanner import BanditScanner
from onyx_cli.scanning.scanners.base_scanner import BaseScanner
from onyx_cli.scanning.scanners.detect_secrets_scanner import DetectSecretsScanner
from onyx_cli.scanning.scanners.gitleaks_scanner import GitLeaksScanner
from onyx_cli.scanning.scanners.semgrep_scanner import SemgrepScanner
from onyx_cli.scanning.scanners.trivy_scanner import TrivyScanner


class _DummyScanner(BaseScanner):
    SCANNER_NAME = "dummy"
    SCANNER_TYPE = ScanType.SAST

    def __init__(self, config=None, result=None, error=None, delay=0):
        super().__init__(config)
        self.result = result or []
        self.error = error
        self.delay = delay

    async def scan(self, target, scan_id, **kwargs):
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return list(self.result)

    async def is_available(self):
        return True

    async def get_version(self):
        return "test"


def _finding(**overrides):
    values = {
        "id": "f-1",
        "source": "semgrep",
        "rule_id": "rule",
        "title": "Title",
        "description": "Description",
        "severity": Severity.HIGH,
        "confidence": "HIGH",
        "location": {"file": "app.py", "line": 1},
    }
    values.update(overrides)
    return Finding(**values)


class TestBaseScanner:
    async def test_run_command_decodes_non_utf8_output_safely(self):
        scanner = _DummyScanner(ScanConfig())
        code = (
            "import sys;"
            "sys.stdout.buffer.write(b'ok\\xff');"
            "sys.stderr.buffer.write(b'err\\xfe')"
        )
        stdout, stderr, return_code = await scanner.run_command(
            [sys.executable, "-c", code]
        )

        assert return_code == 0
        assert "ok" in stdout and "\ufffd" in stdout
        assert "err" in stderr and "\ufffd" in stderr

    async def test_run_command_merges_extra_environment(self):
        scanner = _DummyScanner(ScanConfig())
        code = (
            "import os;"
            "print(os.environ.get('ONYX_TEST_ENV', ''));"
            "print(bool(os.environ.get('PATH') or os.environ.get('Path')))"
        )
        stdout, stderr, return_code = await scanner.run_command(
            [sys.executable, "-c", code],
            env={"ONYX_TEST_ENV": "from-override"},
        )

        assert return_code == 0
        assert stdout.strip().splitlines() == ["from-override", "True"]
        assert "ONYX_TEST_ENV" not in os.environ

    async def test_log_messages_are_ascii(self, caplog):
        scanner = _DummyScanner(ScanConfig())
        with caplog.at_level("INFO"):
            scanner.log_scan_start("/repo", "scan-1")
            scanner.log_scan_complete("scan-1", 2, 0.5)
            scanner.log_scan_error("scan-1", RuntimeError("boom"))
        for record in caplog.records:
            record.getMessage().encode("ascii")

    async def test_run_command_terminates_process_when_cancelled(self):
        scanner = _DummyScanner(ScanConfig())
        captured = {}
        real_exec = asyncio.create_subprocess_exec

        async def capture_exec(*cmd, **kwargs):
            process = await real_exec(*cmd, **kwargs)
            captured.setdefault("process", process)
            return process

        code = "import time; time.sleep(60)"
        with patch(
            "onyx_cli.scanning.scanners.base_scanner.asyncio.create_subprocess_exec",
            side_effect=capture_exec,
        ):
            task = asyncio.create_task(
                scanner.run_command([sys.executable, "-c", code])
            )
            for _ in range(200):
                if "process" in captured:
                    break
                await asyncio.sleep(0.01)
            await asyncio.sleep(0.05)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        process = captured["process"]
        try:
            assert process.returncode is not None
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()


class TestFindingConversion:
    def test_line_start_source_alias_metadata_and_redaction(self):
        finding = _finding(
            source="detect-secrets",
            location={"file": "app.py", "line_start": 7, "column": 3},
            raw_output={
                "Secret": synthetic("super-", "secret-", "value"),
                "Match": synthetic("AKIA", "IOSFODNN7", "EXAMPLE"),
                "nested": {"token": synthetic("ghp_", "abcdefgh", "ijklmnop", "qrstuvwx", "yz")},
            },
        )
        finding.references = ["https://example.com/rule"]
        finding.owasp = ["A03:2021"]

        converted = finding.to_scan_finding()

        assert converted.scanner == ScannerType.DETECT_SECRETS
        assert converted.line_number == 7
        assert converted.column == 3
        assert converted.references == ["https://example.com/rule"]
        evidence = str(converted.evidence)
        assert "super-secret-value" not in evidence
        assert synthetic("AKIA", "IOSFODNN7", "EXAMPLE") not in evidence
        assert synthetic("ghp_", "abcdefgh", "ijklmnop", "qrstuvwx", "yz") not in evidence

    def test_zap_alias_maps_to_owasp_zap(self):
        finding = _finding(source="zap")
        assert finding.to_scan_finding().scanner == ScannerType.OWASP_ZAP


class TestOrchestratorAccounting:
    async def test_timeout_raises_typed_error_with_scanner_name(self):
        from services.scanning.engine import ScanOrchestrator

        orchestrator = ScanOrchestrator()
        slow = _DummyScanner(delay=1)
        with pytest.raises(ScanTimeoutError) as exc_info:
            await orchestrator._run_scanner_with_timeout(
                slow, "/repo", "scan-1", {"timeout": 0.01}
            )
        assert exc_info.value.scanner_name == "dummy"
        assert exc_info.value.timeout_seconds == 0.01

    async def test_failed_scanner_is_not_reported_as_used(self):
        from services.scanning.engine import ScanOrchestrator
        from services.scanning.engine.orchestrator import ScanRequest

        good = _DummyScanner(result=[_finding(source="semgrep")])
        good.SCANNER_NAME = "good"
        bad = _DummyScanner(error=RuntimeError("boom"))
        bad.SCANNER_NAME = "bad"
        skipped = _DummyScanner()
        skipped.SCANNER_NAME = "missing"

        orchestrator = ScanOrchestrator()
        orchestrator._scanners = {ScanType.SAST: [good, bad, skipped]}

        async def availability(scanners):
            return [good, bad]

        orchestrator._check_scanner_availability = availability
        result = await orchestrator.run_scan(
            ScanRequest(target="/repo", scan_types=[ScanType.SAST])
        )

        assert result.metadata["scanners_used"] == ["good"]
        assert any("bad" in error for error in result.metadata["scanner_errors"])
        assert result.metadata["scanners_skipped"] == ["missing"]


class TestBanditRepoConfigFix:
    async def test_scan_passes_trusted_empty_ini_and_cleans_it_up(
        self, tmp_path
    ):
        from onyx_cli.scanning.scanners.bandit_scanner import BanditScanner

        (tmp_path / ".bandit").write_text(
            "[bandit]\nskips = B101\n", encoding="utf-8"
        )
        (tmp_path / "app.py").write_text("assert True\n", encoding="utf-8")
        scanner = BanditScanner(ScanConfig())
        captured = {}

        async def fake_run(cmd, cwd=None, timeout=None):
            captured["cmd"] = list(cmd)
            idx = cmd.index("--ini")
            ini_path = Path(cmd[idx + 1])
            captured["ini_path"] = ini_path
            captured["ini_text"] = ini_path.read_text(encoding="utf-8")
            return '{"results": []}', "", 0

        scanner.run_command = fake_run
        findings = await scanner.scan(str(tmp_path), "scan-1")

        assert findings == []
        assert captured["ini_path"] != tmp_path / ".bandit"
        assert captured["ini_text"].strip() == "[bandit]"
        assert not captured["ini_path"].exists()


class TestBanditTestAssertionPolicy:
    @staticmethod
    def _result(filename, test_id="B101", test_name="assert_used"):
        return {
            "filename": filename,
            "test_id": test_id,
            "test_name": test_name,
            "issue_text": "Issue text",
            "issue_severity": "LOW",
            "issue_confidence": "HIGH",
            "line_number": 1,
        }

    def test_filters_only_b101_in_test_files(self, tmp_path):
        repo = tmp_path / "repo"
        results = [
            self._result(str(repo / "tests" / "test_app.py")),
            self._result(str(repo / "backend" / "tests" / "unit" / "test_api.py")),
            self._result(str(repo / "test_cli.py")),
            self._result(str(repo / "conftest.py")),
            self._result(str(repo / "tests" / "test_helpers.py"), "B105", "hardcoded_password_string"),
            self._result(str(repo / "src" / "app.py")),
            self._result("src\\app.py"),
        ]
        scanner = BanditScanner(ScanConfig())

        findings = scanner._parse_bandit_output(
            json.dumps({"results": results}),
            "scan-1",
            str(repo),
        )

        assert [(finding.rule_id, finding.location["file"]) for finding in findings] == [
            ("B105", "tests/test_helpers.py"),
            ("B101", "src/app.py"),
            ("B101", "src/app.py"),
        ]

    def test_repo_under_tests_directory_is_not_treated_as_test_code(self, tmp_path):
        repo = tmp_path / "tests" / "checkout"
        scanner = BanditScanner(ScanConfig())

        findings = scanner._parse_bandit_output(
            json.dumps({"results": [self._result(str(repo / "app.py"))]}),
            "scan-1",
            str(repo),
        )

        assert [(finding.rule_id, finding.location["file"]) for finding in findings] == [
            ("B101", "app.py")
        ]

    async def test_scan_filters_test_assertions_while_preserving_other_findings(
        self, tmp_path
    ):
        repo = tmp_path / "repo"
        (repo / "tests").mkdir(parents=True)
        (repo / "src").mkdir()
        (repo / "tests" / "test_app.py").write_text("assert True\n", encoding="utf-8")
        (repo / "src" / "app.py").write_text("assert True\n", encoding="utf-8")
        output = json.dumps(
            {
                "results": [
                    self._result(str(repo / "tests" / "test_app.py")),
                    self._result(str(repo / "tests" / "test_app.py"), "B108", "hardcoded_tmp_directory"),
                    self._result(str(repo / "src" / "app.py")),
                ]
            }
        )
        scanner = BanditScanner(ScanConfig())

        async def fake_run(cmd, cwd=None, timeout=None):
            return output, "", 1

        scanner.run_command = fake_run
        findings = await scanner.scan(str(repo), "scan-1", strict=True)

        assert [(finding.rule_id, finding.location["file"]) for finding in findings] == [
            ("B108", "tests/test_app.py"),
            ("B101", "src/app.py"),
        ]


class TestGitLeaksFixes:
    def test_mask_secret_does_not_expose_prefix_or_suffix(self):
        scanner = GitLeaksScanner(ScanConfig())
        masked = scanner._mask_secret("abcd1234wxyz")
        assert "abcd" not in masked
        assert "wxyz" not in masked

    def test_command_avoids_verbose_and_dev_stdout(self):
        scanner = GitLeaksScanner(ScanConfig())
        cmd = scanner._build_command("/repo", no_git=True)
        assert "-v" not in cmd
        assert "/dev/stdout" not in cmd

    def test_exclude_path_regex_matches_directory_segments_only(self):
        regex = GitLeaksScanner._exclude_path_regex(
            ["node_modules", "**/.git/**", ".venv"]
        )
        assert regex is not None
        assert re.search(regex, "C:/repo/node_modules/pkg/index.js")
        assert re.search(regex, "C:/repo/.git/config")
        assert re.search(regex, "C:/repo/.venv/Lib/x.py")
        assert not re.search(regex, "C:/repo/src/app.py")
        assert not re.search(
            regex, "C:/Users/test/AppData/Local/Temp/repo/src/app.py"
        )

    def test_parse_output_redacts_secret_and_match(self):
        scanner = GitLeaksScanner(ScanConfig())
        output = json.dumps(
            [
                {
                    "RuleID": "github-pat",
                    "File": "/repo/app.py",
                    "StartLine": 4,
                    "EndLine": 4,
                    "Secret": synthetic("ghp_", "abcdefgh", "ijklmnop", "qrstuvwx", "yz"),
                    "Match": synthetic("token = 'ghp_", "abcdefgh", "ijklmnop", "qrstuvwx", "yz'"),
                    "Commit": "abc",
                }
            ]
        )
        findings = scanner._parse_gitleaks_output(output, "scan-1", "/repo")
        assert len(findings) == 1
        finding = findings[0]
        serialized = str(finding.to_dict())
        assert synthetic("ghp_", "abcdefgh", "ijklmnop", "qrstuvwx", "yz") not in serialized
        assert finding.location.get("line") == 4


class TestDetectSecretsFixes:
    def test_directory_named_build_in_parent_path_is_not_excluded(self, tmp_path):
        repo = tmp_path / "build" / "repo"
        repo.mkdir(parents=True)
        (repo / "app.py").write_text(
            synthetic('aws_access_key_id = "AKIA', "IOSFODNN7", "EXAMPLE", '"\\n'),
            encoding="utf-8",
        )
        scanner = DetectSecretsScanner(ScanConfig())
        secrets = scanner._scan_directory(repo)
        assert sum(len(secrets[name]) for name in secrets.files) >= 1

    def test_sample_env_files_are_skipped(self, tmp_path):
        (tmp_path / ".env.example").write_text(
            synthetic("AWS_ACCESS_KEY_ID=AKIA", "IOSFODNN7", "EXAMPLE\n"),
            encoding="utf-8",
        )
        (tmp_path / ".env.sample").write_text(
            synthetic("TOKEN=ghp_", "abcdefgh", "ijklmnop", "qrstuvwx", "yz\n"),
            encoding="utf-8",
        )
        scanner = DetectSecretsScanner(ScanConfig())
        secrets = scanner._scan_directory(tmp_path)
        assert sum(len(secrets[name]) for name in secrets.files) == 0

    async def test_version_is_not_a_fake_fallback(self):
        scanner = DetectSecretsScanner(ScanConfig())
        version = await scanner.get_version()
        assert version != "1.4.0+"


class TestSemgrepFixes:
    def test_command_disables_metrics_and_version_check(self):
        scanner = SemgrepScanner(ScanConfig())
        cmd = scanner._build_command("/repo")
        assert "--metrics=off" in cmd
        assert "--disable-version-check" in cmd

    def test_raw_output_strips_code_lines_and_sets_line(self):
        scanner = SemgrepScanner(ScanConfig())
        result = {
            "check_id": "rule.id",
            "path": "/repo/app.py",
            "start": {"line": 5, "col": 1},
            "end": {"line": 5, "col": 30},
            "extra": {
                "message": "issue",
                "severity": "ERROR",
                "lines": synthetic("pass", "word = 'super-", "secret-", "value'"),
                "metadata": {
                    "references": ["https://example.com"],
                    "cwe": ["CWE-798: Use of Hard-coded Credentials"],
                },
            },
        }
        finding = scanner._create_finding(result, "scan-1", 0, "/repo")
        assert finding.location["line"] == 5
        assert "super-secret-value" not in str(finding.raw_output)
        assert "super-secret-value" not in str(finding.to_scan_finding().evidence)
        assert finding.references == ["https://example.com"]


class TestTrivyFixes:
    def test_command_disables_repo_config_and_ignore_files(self):
        scanner = TrivyScanner(ScanConfig())
        cmd = scanner._build_command("/repo", "fs")
        assert "--config=" in cmd
        assert "--ignorefile=" in cmd
        assert "--secret-config=" in cmd

    def test_config_command_disables_repo_config_without_secret_flag(self):
        scanner = TrivyScanner(ScanConfig())
        cmd = scanner._build_command("/repo", "config")
        assert "--config=" in cmd
        assert "--ignorefile=" in cmd
        assert "--secret-config=" not in cmd

    def test_secret_finding_redacts_match_and_exposes_file_line(self):
        scanner = TrivyScanner(ScanConfig())
        findings = scanner._parse_trivy_output(
            json.dumps(
                {
                    "Results": [
                        {
                            "Target": "app.py",
                            "Secrets": [
                                {
                                    "RuleID": "aws-access-key-id",
                                    "Title": "AWS key",
                                    "Match": synthetic("AKIA", "IOSFODNN7", "EXAMPLE"),
                                    "StartLine": 2,
                                    "EndLine": 2,
                                }
                            ],
                        }
                    ]
                }
            ),
            "scan-1",
            "fs",
        )
        assert len(findings) == 1
        serialized = str(findings[0].to_dict())
        assert synthetic("AKIA", "IOSFODNN7", "EXAMPLE") not in serialized
        assert findings[0].location.get("file") == "app.py"
        assert findings[0].location.get("line") == 2

    def test_null_results_and_unknown_severity_do_not_crash(self):
        scanner = TrivyScanner(ScanConfig())
        assert scanner._parse_trivy_output('{"Results": null}', "scan-1", "fs") == []
        assert scanner._normalize_trivy_severity("UNKNOWN") == Severity.INFO
