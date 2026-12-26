"""Regression tests for the per-scanner audit fixes."""
from __future__ import annotations
from tests.secret_fixtures import synthetic

import asyncio
import json
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from onyx_cli.scanning.scanners import lynis_scanner as lynis_scanner_module
from onyx_cli.scanning.base.config import ScanConfig
from onyx_cli.scanning.base.exceptions import ScannerError
from onyx_cli.scanning.base.models import Severity
from onyx_cli.scanning.scanners.checkov_scanner import CheckovScanner
from onyx_cli.scanning.scanners.codeql_scanner import CodeQLScanner
from onyx_cli.scanning.scanners.dependency_governance_scanner import (
    DependencyGovernanceScanner,
)
from onyx_cli.scanning.scanners.lynis_scanner import LynisScanner
from onyx_cli.scanning.scanners.nuclei_scanner import NucleiScanner
from onyx_cli.scanning.scanners.safety_scanner import (
    SafetyScanner,
    parse_safety_output,
)
from onyx_cli.scanning.scanners.sops_scanner import SopsScanner
from onyx_cli.scanning.scanners.zap_scanner import ZAPScanner


def _completed(returncode=0, stdout="", stderr=""):
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


def _tmp_output(name: str) -> str:
    return str(Path(tempfile.gettempdir()) / "onyx-tests" / name)


class TestSafetyScannerAudit:
    def _write_req(self, root: Path) -> Path:
        req = root / "requirements.txt"
        req.write_text("requests==2.25.1\n", encoding="utf-8")
        return req

    async def test_safety3_uses_scan_command_and_parses_nested_report(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.delenv("SAFETY_API_KEY", raising=False)
        req = self._write_req(tmp_path)
        report = {
            "scan_results": {
                "files": [
                    {
                        "location": str(req),
                        "type": "requirements.txt",
                        "results": {
                            "dependencies": [
                                {
                                    "name": "requests",
                                    "found": "2.25.1",
                                    "specifications": [
                                        {
                                            "raw": "requests==2.25.1",
                                            "vulnerabilities": {
                                                "known_vulnerabilities": [
                                                    {
                                                        "id": "SAFETY-123",
                                                        "vulnerable_spec": "<2.31.0",
                                                    }
                                                ]
                                            },
                                        }
                                    ],
                                }
                            ]
                        },
                    }
                ]
            }
        }
        scanner = SafetyScanner(ScanConfig())
        scanner.api_key = synthetic("test-", "key")
        scanner.run_command = AsyncMock(
            side_effect=[
                ("Safety CLI 3.8.1", "", 0),
                (json.dumps(report), "", 64),
            ]
        )

        findings = await scanner.scan(str(tmp_path), "scan-1")

        assert len(findings) == 1
        finding = findings[0]
        assert finding.rule_id == "SAFETY-123"
        assert finding.location["package"] == "requests"
        assert finding.location["installed_version"] == "2.25.1"
        cmd = scanner.run_command.await_args_list[1].args[0]
        assert cmd[0] == "safety"
        assert "scan" in cmd
        assert "--disable-optional-telemetry" in cmd
        assert "--target" in cmd
        assert "--output" in cmd and "json" in cmd
        assert "check" not in cmd
        assert "--key" not in cmd
        assert "test-key" not in " ".join(cmd)
        call_kwargs = scanner.run_command.await_args_list[1].kwargs
        assert call_kwargs["env"] == {"SAFETY_API_KEY": synthetic("test-", "key")}

    async def test_safety3_without_key_uses_unauthenticated_check_fallback(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.delenv("SAFETY_API_KEY", raising=False)
        req = self._write_req(tmp_path)
        report = {
            "vulnerabilities": [
                {
                    "vulnerability_id": "SAFETY-456",
                    "package_name": "requests",
                    "analyzed_version": "2.25.1",
                    "advisory": "Vulnerable requests release",
                    "CVE": "CVE-2023-0001",
                }
            ]
        }
        scanner = SafetyScanner(ScanConfig())
        scanner.run_command = AsyncMock(
            side_effect=[
                ("Safety CLI 3.8.1", "", 0),
                ("DEPRECATION NOTICE\n" + json.dumps(report), "", 64),
            ]
        )

        findings = await scanner.scan(str(tmp_path), "scan-1")

        assert len(findings) == 1
        assert findings[0].rule_id == "SAFETY-456"
        assert findings[0].location["file"] == str(req.resolve())
        cmd = scanner.run_command.await_args_list[1].args[0]
        assert "check" in cmd
        assert "--file" in cmd and str(req.resolve()) in cmd
        assert "--json" in cmd
        assert "scan" not in cmd

    async def test_safety_env_api_key_is_inherited_not_repeated(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("SAFETY_API_KEY", "env-key")
        self._write_req(tmp_path)
        report = {
            "vulnerabilities": [
                {
                    "vulnerability_id": "SAFETY-789",
                    "package_name": "requests",
                    "analyzed_version": "2.25.1",
                    "advisory": "Vulnerable requests release",
                }
            ]
        }
        scanner = SafetyScanner(ScanConfig())
        assert scanner.api_key == synthetic("env-", "key")
        scanner.run_command = AsyncMock(
            side_effect=[
                ("Safety CLI 3.8.1", "", 0),
                (json.dumps(report), "", 64),
            ]
        )

        findings = await scanner.scan(str(tmp_path), "scan-1")

        assert len(findings) == 1
        cmd = scanner.run_command.await_args_list[1].args[0]
        assert "scan" in cmd
        assert "env-key" not in " ".join(cmd)
        assert scanner.run_command.await_args_list[1].kwargs.get("env") is None

    async def test_safety_auth_failure_raises_honest_scanner_error(self, tmp_path):
        self._write_req(tmp_path)
        scanner = SafetyScanner(ScanConfig())
        scanner.run_command = AsyncMock(
            side_effect=[
                ("Safety CLI 3.8.1", "", 0),
                ("", "Authentication required. Run safety auth login.", 1),
            ]
        )

        with pytest.raises(ScannerError, match="Safety"):
            await scanner.scan(str(tmp_path), "scan-1")

    async def test_safety_error_ignores_leading_python_warning(self, tmp_path):
        self._write_req(tmp_path)
        warning = (
            "/usr/local/lib/python3.13/site-packages/safety/auth/main.py:5: "
            "AuthlibDeprecationWarning: authlib.jose module is deprecated, "
            "please use joserfc instead.\n"
            "It will be compatible before version 2.0.0.\n"
            "  from authlib.jose.errors import ExpiredTokenError\n"
        )
        scanner = SafetyScanner(ScanConfig())
        scanner.run_command = AsyncMock(
            side_effect=[
                ("Safety CLI 3.8.1", "", 0),
                (
                    "",
                    warning
                    + "Check your network connection, unable to reach the server.\n",
                    1,
                ),
            ]
        )

        with pytest.raises(ScannerError) as exc_info:
            await scanner.scan(str(tmp_path), "scan-1")

        message = str(exc_info.value)
        assert "exit 1" in message
        assert "unable to reach the server" in message
        assert "AuthlibDeprecationWarning" not in message

    async def test_safety_rejects_exit_one_even_with_parsed_findings(self, tmp_path):
        self._write_req(tmp_path)
        report = {
            "vulnerabilities": [
                {
                    "vulnerability_id": "SAFETY-999",
                    "package_name": "requests",
                    "analyzed_version": "2.25.1",
                    "advisory": "Vulnerable requests release",
                }
            ]
        }
        scanner = SafetyScanner(ScanConfig())
        scanner.run_command = AsyncMock(
            side_effect=[
                ("Safety CLI 3.8.1", "", 0),
                (json.dumps(report), "database lookup failed", 1),
            ]
        )

        with pytest.raises(ScannerError, match="exit 1"):
            await scanner.scan(str(tmp_path), "scan-1")

    async def test_safety_invalid_auth_exit_code_is_actionable(self, tmp_path):
        self._write_req(tmp_path)
        warning = (
            "/usr/local/lib/python3.13/site-packages/safety/auth/main.py:5: "
            "AuthlibDeprecationWarning: authlib.jose module is deprecated.\n"
            "  from authlib.jose.errors import ExpiredTokenError\n"
        )
        scanner = SafetyScanner(ScanConfig())
        scanner.run_command = AsyncMock(
            side_effect=[
                ("Safety CLI 3.8.1", "", 0),
                ("", warning, 65),
            ]
        )

        with pytest.raises(ScannerError) as exc_info:
            await scanner.scan(str(tmp_path), "scan-1")

        message = str(exc_info.value)
        assert "exit 65" in message
        assert "authentication" in message.lower()

    async def test_safety_vulnerability_db_exit_code_is_actionable(self, tmp_path):
        self._write_req(tmp_path)
        warning = (
            "/usr/local/lib/python3.13/site-packages/safety/auth/main.py:5: "
            "AuthlibDeprecationWarning: authlib.jose module is deprecated.\n"
            "  from authlib.jose.errors import ExpiredTokenError\n"
        )
        scanner = SafetyScanner(ScanConfig())
        scanner.run_command = AsyncMock(
            side_effect=[
                ("Safety CLI 3.8.1", "", 0),
                ("", warning, 68),
            ]
        )

        with pytest.raises(ScannerError) as exc_info:
            await scanner.scan(str(tmp_path), "scan-1")

        message = str(exc_info.value)
        assert "exit 68" in message
        assert "vulnerability database" in message.lower()
        assert "AuthlibDeprecationWarning" not in message

    async def test_safety_unparseable_output_keeps_stdout_tail(self, tmp_path):
        self._write_req(tmp_path)
        warning = (
            "/usr/local/lib/python3.13/site-packages/safety/auth/main.py:5: "
            "AuthlibDeprecationWarning: authlib.jose module is deprecated.\n"
            "  from authlib.jose.errors import ExpiredTokenError\n"
        )
        scanner = SafetyScanner(ScanConfig())
        scanner.run_command = AsyncMock(
            side_effect=[
                ("Safety CLI 3.8.1", "", 0),
                (
                    "banner\n{\"unexpected\": \"payload\"}\nfinal parser failure",
                    warning,
                    0,
                ),
            ]
        )

        with pytest.raises(ScannerError) as exc_info:
            await scanner.scan(str(tmp_path), "scan-1")

        message = str(exc_info.value)
        assert "unparseable JSON output" in message
        assert "final parser failure" in message
        assert "AuthlibDeprecationWarning" not in message

    def test_safety_requirements_pin_compatible_authlib(self):
        from packaging.requirements import Requirement
        from packaging.version import Version

        requirements_path = (
            Path(__file__).resolve().parents[1] / "requirements.txt"
        )
        authlib_requirement = None
        for raw_line in requirements_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.split("#", 1)[0].strip()
            if not line or line.startswith("-"):
                continue
            candidate = Requirement(line)
            if candidate.name.lower() == "authlib":
                authlib_requirement = candidate
                break

        assert authlib_requirement is not None
        # Safety 3.8.1 passes httpx.Timeout into Authlib's OAuth client.
        # Authlib >=1.8 switches to httpx2 when present and fails at startup.
        assert Version("1.7.2") in authlib_requirement.specifier
        assert Version("1.8.0") not in authlib_requirement.specifier
        assert Version("1.10.0") not in authlib_requirement.specifier

    async def test_safety_legacy_list_and_cvss_dict_severity(self):
        scanner = SafetyScanner(ScanConfig())
        legacy = [
            ["django", "<3.0", "2.2.0", "Old vulnerability", "25815"],
        ]
        findings = scanner._parse_safety_output(
            json.dumps(legacy), "scan-1", "requirements.txt", 0
        )
        assert len(findings) == 1
        assert findings[0].severity == Severity.HIGH

        modern = [
            {
                "package_name": "flask",
                "installed_version": "1.0",
                "advisory": "Test",
                "vulnerability_id": "V-1",
                "severity": {"cvssv3": {"base_score": 9.8}},
            }
        ]
        findings = scanner._parse_safety_output(
            json.dumps(modern), "scan-1", "requirements.txt", 0
        )
        assert findings[0].severity == Severity.CRITICAL
        entries = parse_safety_output(
            "DEPRECATED banner with [brackets]\n"
            + json.dumps({"vulnerabilities": modern})
            + "\ntrailing deprecation banner"
        )
        assert entries[0]["id"] == "V-1"
        assert entries[0]["severity"]["cvssv3"]["base_score"] == 9.8

    def test_safety_parser_skips_banner_fragments_before_report(self):
        modern = [
            {
                "package_name": "flask",
                "installed_version": "1.0",
                "advisory": "Test",
                "vulnerability_id": "V-2",
            }
        ]
        report = json.dumps({"vulnerabilities": modern})
        for prefix in ("{}\n", "[1, 2]\n", "NOTICE\n{}\n[1,2]\n"):
            entries = parse_safety_output(
                prefix + report + "\ntrailing notice"
            )
            assert entries[0]["id"] == "V-2"

    def test_safety_parser_handles_empty_reports_and_rejects_noise(self):
        assert parse_safety_output("[]") == []
        assert parse_safety_output("NOTICE\n[]\n") == []
        with pytest.raises(ValueError, match="Unrecognized"):
            parse_safety_output("[1, 2]\n")
        with pytest.raises(ValueError, match="Unrecognized"):
            parse_safety_output("NOTICE\n{}\n")

    def test_safety_recursive_requirements_discovery_excludes_noise(self, tmp_path):
        (tmp_path / "requirements.txt").write_text("a\n")
        (tmp_path / "requirements").mkdir()
        (tmp_path / "requirements" / "base.txt").write_text("b\n")
        (tmp_path / "services").mkdir()
        (tmp_path / "services" / "requirements-dev.txt").write_text("c\n")
        (tmp_path / ".venv").mkdir()
        (tmp_path / ".venv" / "requirements.txt").write_text("noise\n")
        (tmp_path / "node_modules" / "pkg").mkdir(parents=True)
        (tmp_path / "node_modules" / "pkg" / "requirements.txt").write_text("noise\n")

        scanner = SafetyScanner(ScanConfig())
        found = {p.relative_to(tmp_path).as_posix() for p in scanner._find_requirements_files(str(tmp_path))}

        assert found == {
            "requirements.txt",
            "requirements/base.txt",
            "services/requirements-dev.txt",
        }


class TestCheckovScannerAudit:
    def test_checkov_command_writes_direct_output_file(self):
        scanner = CheckovScanner(ScanConfig())
        cmd = scanner._build_command("repo", _tmp_output("results.json"))
        idx = cmd.index("--output-file-path")
        assert cmd[idx + 1] == _tmp_output("results.json")

    def test_checkov_command_normalizes_docker_framework_alias(self):
        scanner = CheckovScanner(ScanConfig())
        cmd = scanner._build_command("repo", _tmp_output("results.json"))
        framework_idx = cmd.index("--framework")
        assert cmd[framework_idx + 1:] == [
            "terraform",
            "cloudformation",
            "kubernetes",
            "dockerfile",
        ]
        assert "docker" not in cmd

        cmd = scanner._build_command(
            "repo",
            _tmp_output("results.json"),
            frameworks=["Docker", "terraform", "dockerfile"],
        )
        framework_idx = cmd.index("--framework")
        assert cmd[framework_idx + 1:] == ["dockerfile", "terraform"]

    def test_checkov_reads_directory_output_file(self, tmp_path):
        output = tmp_path / "results.json"
        output.mkdir()
        (output / "results_json.json").write_text(
            json.dumps(
                [
                    {
                        "check_type": "terraform",
                        "results": {
                            "failed_checks": [
                                {
                                    "check_id": "CKV_AWS_1",
                                    "check_name": "S3 encryption",
                                    "file_path": "main.tf",
                                    "file_line_range": [3, 7],
                                }
                            ]
                        },
                    }
                ]
            ),
            encoding="utf-8",
        )
        scanner = CheckovScanner(ScanConfig())
        findings = scanner._parse_checkov_output(str(output), "scan-1")
        assert len(findings) == 1
        assert findings[0].rule_id == "CKV_AWS_1"

    async def test_checkov_scan_runs_command_in_target_directory(self, tmp_path):
        scanner = CheckovScanner(ScanConfig())
        captured = {}

        async def fake_run(cmd, cwd=None, timeout=None):
            captured["cwd"] = cwd
            out = Path(cmd[cmd.index("--output-file-path") + 1])
            out.mkdir(parents=True, exist_ok=True)
            (out / "results_json.json").write_text(
                json.dumps([{"check_type": "terraform", "results": {}}]),
                encoding="utf-8",
            )
            return "", "", 0

        scanner.run_command = fake_run
        findings = await scanner.scan(str(tmp_path), "scan-1")
        assert findings == []
        assert captured["cwd"] == str(tmp_path.resolve())

    async def test_checkov_scan_uses_trusted_explicit_config(self, tmp_path):
        scanner = CheckovScanner(ScanConfig())
        captured = {}

        async def fake_run(cmd, cwd=None, timeout=None):
            captured["cmd"] = list(cmd)
            config_idx = cmd.index("--config-file")
            config_path = Path(cmd[config_idx + 1])
            captured["config_path"] = config_path
            captured["config_text"] = config_path.read_text(encoding="utf-8")
            output_idx = cmd.index("--output-file-path")
            Path(cmd[output_idx + 1]).write_text("[]", encoding="utf-8")
            return "", "", 0

        scanner.run_command = fake_run
        findings = await scanner.scan(str(tmp_path), "scan-1")

        assert findings == []
        assert captured["config_path"].name == "onyx-checkov-config.yaml"
        assert "{}" in captured["config_text"]
        assert not captured["config_path"].exists()

    async def test_checkov_cleanup_and_error_on_nonzero_exit(self, tmp_path):
        work = tmp_path / "checkov-tmp"
        scanner = CheckovScanner(ScanConfig())
        scanner.run_command = AsyncMock(return_value=("", "checkov exploded", 2))
        with patch(
            "onyx_cli.scanning.scanners.checkov_scanner.tempfile.mkdtemp",
            side_effect=lambda *a, **k: str(work),
        ):
            work.mkdir()
            with pytest.raises(ScannerError, match="Checkov"):
                await scanner.scan(str(tmp_path), "scan-1")
        assert not work.exists()

    def test_checkov_parses_multi_framework_list_and_fallbacks(self, tmp_path):
        output = tmp_path / "results.json"
        payload = [
            {
                "check_type": "terraform",
                "results": {
                    "failed_checks": [
                        {
                            "check_id": "CKV_AWS_1",
                            "check_name": "S3 encryption",
                            "file_path": "main.tf",
                            "file_line_range": [3, 7],
                        }
                    ]
                },
            },
            {
                "check_type": "kubernetes",
                "results": {
                    "failed_checks": [
                        {
                            "check_id": "CKV_K8S_1",
                            "check_name": "Privileged container",
                            "file_path": "pod.yaml",
                            "line_start": 10,
                            "line_end": 12,
                        }
                    ]
                },
            },
        ]
        output.write_text(json.dumps(payload), encoding="utf-8")
        scanner = CheckovScanner(ScanConfig())
        findings = scanner._parse_checkov_output(str(output), "scan-1")

        assert len(findings) == 2
        assert findings[0].location["line"] == 3
        assert findings[1].location["line"] == 10
        assert findings[1].location["end_line"] == 12
        assert findings[0].confidence == "HIGH"

    def test_checkov_parse_error_raises(self, tmp_path):
        output = tmp_path / "results.json"
        output.write_text("not-json", encoding="utf-8")
        scanner = CheckovScanner(ScanConfig())
        with pytest.raises(ScannerError, match="Checkov"):
            scanner._parse_checkov_output(str(output), "scan-1")


class TestCodeQLScannerAudit:
    async def test_codeql_analysis_uses_canonical_query_suite(self, tmp_path):
        db = tmp_path / "db"
        (db / "python").mkdir(parents=True)
        scanner = CodeQLScanner(ScanConfig())

        async def fake_run(cmd, cwd=None, timeout=None):
            out = Path(cmd[cmd.index("--output") + 1])
            out.write_text(json.dumps({"runs": []}), encoding="utf-8")
            return "", "", 0

        scanner.run_command = AsyncMock(side_effect=fake_run)
        findings = await scanner._analyze_database(str(db), "python", "scan-1")

        assert findings == []
        cmd = scanner.run_command.await_args.args[0]
        assert (
            "codeql/python-queries:codeql-suites/python-security-and-quality.qls"
            in cmd
        )
        assert "python-security-and-quality" not in [
            part
            for part in cmd
            if part == "python-security-and-quality"
        ]

    async def test_codeql_database_failure_raises_and_cleans_up(self, tmp_path):
        scanner = CodeQLScanner(ScanConfig())
        scanner._detect_languages = lambda _root: ["python"]
        scanner.run_command = AsyncMock(return_value=("", "database failed", 1))
        scanner._cleanup_database = AsyncMock()

        with pytest.raises(ScannerError, match="CodeQL"):
            await scanner.scan(str(tmp_path), "scan-1")

        scanner._cleanup_database.assert_awaited_once()

    async def test_codeql_database_cancellation_cleans_up(self, tmp_path):
        scanner = CodeQLScanner(ScanConfig())
        scanner._detect_languages = lambda _root: ["python"]
        scanner.run_command = AsyncMock(side_effect=asyncio.CancelledError())
        scanner._cleanup_database = AsyncMock()

        with pytest.raises(asyncio.CancelledError):
            await scanner.scan(str(tmp_path), "scan-1")

        scanner._cleanup_database.assert_awaited_once()

    async def test_codeql_analysis_passes_explicit_ram_limit(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("ONYX_CODEQL_RAM_MB", "2560")
        db = tmp_path / "db"
        (db / "python").mkdir(parents=True)
        scanner = CodeQLScanner(ScanConfig())

        async def fake_run(cmd, cwd=None, timeout=None):
            out = Path(cmd[cmd.index("--output") + 1])
            out.write_text(json.dumps({"runs": []}), encoding="utf-8")
            return "", "", 0

        scanner.run_command = AsyncMock(side_effect=fake_run)
        await scanner._analyze_database(str(db), "python", "scan-1")

        cmd = scanner.run_command.await_args.args[0]
        ram_index = cmd.index("--ram")
        assert cmd[ram_index + 1] == "2560"

    def test_codeql_ram_limit_respects_container_memory_bound(self, monkeypatch):
        from onyx_cli.scanning.scanners import codeql_scanner

        monkeypatch.delenv("ONYX_CODEQL_RAM_MB", raising=False)
        monkeypatch.setattr(
            codeql_scanner, "_detect_container_memory_mb", lambda: 4096
        )
        assert codeql_scanner._resolve_codeql_ram_mb() == 3072

        monkeypatch.setattr(
            codeql_scanner, "_detect_container_memory_mb", lambda: 8192
        )
        assert codeql_scanner._resolve_codeql_ram_mb() == 6144

        monkeypatch.setattr(
            codeql_scanner, "_detect_container_memory_mb", lambda: None
        )
        assert codeql_scanner._resolve_codeql_ram_mb() == 3072

    def test_codeql_reads_cgroup_memory_limit(self, tmp_path, monkeypatch):
        from onyx_cli.scanning.scanners import codeql_scanner

        cgroup_file = tmp_path / "memory.max"
        cgroup_file.write_text(str(4096 * 1024 * 1024), encoding="utf-8")
        monkeypatch.setattr(
            codeql_scanner, "_CGROUP_MEMORY_FILES", (cgroup_file,)
        )
        assert codeql_scanner._detect_container_memory_mb() == 4096

        cgroup_file.write_text("max", encoding="utf-8")
        assert codeql_scanner._detect_container_memory_mb() is None

    async def test_codeql_error_includes_failure_tail_not_warning_prefix(
        self, tmp_path
    ):
        db = tmp_path / "db"
        (db / "javascript").mkdir(parents=True)
        scanner = CodeQLScanner(ScanConfig())
        stderr = (
            "Not caching stages during query-loading, since max heap size is only 1154 MB.\n"
            + "\n".join(
                f"Evaluating query batch {index} of 400..." for index in range(30)
            )
            + "\nCodeQL is out of memory. Try increasing the memory available to "
            "CodeQL using the --ram option.\n"
        )
        scanner.run_command = AsyncMock(return_value=("", stderr, 99))

        with pytest.raises(ScannerError) as exc_info:
            await scanner._analyze_database(str(db), "javascript", "scan-1")

        message = str(exc_info.value)
        assert "exit 99" in message
        assert "CodeQL is out of memory" in message
        assert "max heap size is only" not in message

    async def test_codeql_error_tail_prefers_stdout_over_stderr_warning(
        self, tmp_path
    ):
        db = tmp_path / "db"
        (db / "javascript").mkdir(parents=True)
        scanner = CodeQLScanner(ScanConfig())
        scanner.run_command = AsyncMock(
            return_value=(
                "CodeQL is out of memory. Try increasing the memory available "
                "to CodeQL using the --ram option.\n",
                "Not caching stages during query-loading, since max heap size "
                "is only 1154 MB.\n",
                99,
            )
        )

        with pytest.raises(ScannerError) as exc_info:
            await scanner._analyze_database(str(db), "javascript", "scan-1")

        message = str(exc_info.value)
        assert "exit 99" in message
        assert "CodeQL is out of memory" in message
        assert "Not caching stages" not in message

    def test_codeql_language_detection_ignores_node_modules(self, tmp_path):
        (tmp_path / "app.py").write_text("print(1)\n")
        (tmp_path / "node_modules" / "x").mkdir(parents=True)
        (tmp_path / "node_modules" / "x" / "index.js").write_text("let x = 1;\n")
        scanner = CodeQLScanner(ScanConfig())
        assert scanner._detect_languages(str(tmp_path)) == ["python"]

    def test_codeql_sarif_uri_normalization(self):
        scanner = CodeQLScanner(ScanConfig())
        result = {
            "ruleId": "py/sql-injection",
            "message": {"text": "SQL injection"},
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {"uri": "file:///repo/app.py"},
                        "region": {"startLine": 4, "startColumn": 1},
                    }
                }
            ],
        }
        finding = scanner._create_finding_from_sarif(result, {}, "scan-1", "python", 0)
        assert finding.location["file"] == "/repo/app.py"
        assert finding.location["line"] == 4


class TestSopsScannerAudit:
    async def test_sops_absent_config_returns_no_findings(self, tmp_path):
        (tmp_path / "README.md").write_text("hello\n")
        scanner = SopsScanner(ScanConfig())
        scanner.is_available = AsyncMock(return_value=True)
        assert await scanner.scan(str(tmp_path), "scan-1") == []

    async def test_sops_unavailable_tool_raises(self, tmp_path):
        scanner = SopsScanner(ScanConfig())
        scanner.is_available = AsyncMock(return_value=False)
        with pytest.raises(ScannerError, match="SOPS"):
            await scanner.scan(str(tmp_path), "scan-1")

    def test_sops_config_parent_walk_and_yaml_list_key_provider(self, tmp_path):
        repo = tmp_path / "repo"
        sub = repo / "infra" / "sub"
        sub.mkdir(parents=True)
        (repo / ".sops.yaml").write_text(
            "creation_rules:\n"
            "  - path_regex: .*\\.enc\\.yaml$\n"
            "    age:\n"
            "      - age1abcdef123456\n",
            encoding="utf-8",
        )
        scanner = SopsScanner(ScanConfig())
        config = scanner._find_sops_config(sub)
        assert config == repo / ".sops.yaml"
        assert scanner._validate_sops_config(config, "scan-1", repo) == []

    def test_sops_compound_extension_plaintext_and_binary_skip(self, tmp_path):
        (tmp_path / "secret.enc.yaml").write_text("password: hunter2\n")
        (tmp_path / "binary.enc.json").write_bytes(b"\x00\x01\x02")
        scanner = SopsScanner(ScanConfig())
        findings = scanner._check_encrypted_files(tmp_path, "scan-1")

        assert len(findings) == 1
        assert findings[0].location["file"] == "secret.enc.yaml"
        assert findings[0].location["line"] == 1

    def test_sops_multiple_files_have_unique_finding_ids(self, tmp_path):
        (tmp_path / "a.enc.yaml").write_text("plain: true\n")
        (tmp_path / "b.enc.yaml").write_text("plain: true\n")
        scanner = SopsScanner(ScanConfig())
        findings = scanner._check_encrypted_files(tmp_path, "scan-1")
        assert len(findings) == 2
        assert len({f.id for f in findings}) == 2

    def test_sops_unencrypted_secret_line_and_comment_skip(self, tmp_path):
        secrets = tmp_path / "config"
        secrets.mkdir()
        (secrets / "app.yaml").write_text(
            "# password: commented\n"
            "name: demo\n"
            "password: hunter2\n",
            encoding="utf-8",
        )
        scanner = SopsScanner(ScanConfig())
        findings = scanner._find_unencrypted_secrets(tmp_path, "scan-1")
        assert len(findings) == 1
        assert findings[0].location["line"] == 3


class TestZapScannerAudit:
    def test_zap_daemon_command_uses_key_and_loopback_only(self):
        scanner = ZAPScanner(ScanConfig())
        cmd = scanner._build_daemon_command(12345, "secret-key")
        assert cmd[cmd.index("-port") + 1] == "12345"
        assert "api.disablekey=true" not in cmd
        assert "api.disablekey=false" in cmd
        assert any("api.key" in arg for arg in cmd)
        assert "api.addrs.addr.name=.*" not in cmd
        assert any("127.0.0.1" in arg for arg in cmd)
        assert "api.addrs.addr.regex=true" not in cmd

    async def test_zap_api_calls_encode_target_as_params(self):
        scanner = ZAPScanner(ScanConfig())
        scanner._api_call = AsyncMock(return_value={"scan": "1"})
        await scanner._spider_target("http://127.0.0.1:9/JSON", "https://example.com/?a=1&b=2")

        args, kwargs = scanner._api_call.await_args
        assert "https://example.com" not in args[1]
        assert kwargs["params"]["url"] == "https://example.com/?a=1&b=2"

    def test_zap_allowlist_validates_scheme_and_port(self):
        scanner = ZAPScanner(ScanConfig(dast_target_allowlist=["example.com"]))
        assert scanner._is_target_allowed("https://example.com/")
        assert scanner._is_target_allowed("https://sub.example.com/path")
        assert not scanner._is_target_allowed("https://example.com.evil.com/")
        assert not scanner._is_target_allowed("ftp://example.com/")
        assert not scanner._is_target_allowed(synthetic("https://", "user:", "pass", "@example.com/"))

        port_scanner = ZAPScanner(
            ScanConfig(dast_target_allowlist=["https://example.com:8443"])
        )
        assert port_scanner._is_target_allowed("https://example.com:8443/a")
        assert not port_scanner._is_target_allowed("https://example.com:8444/a")
        assert not port_scanner._is_target_allowed("http://example.com:8443/a")

    async def test_zap_unavailable_daemon_raises(self, tmp_path):
        scanner = ZAPScanner(ScanConfig(dast_target_allowlist=["example.com"]))
        scanner.is_available = AsyncMock(return_value=False)
        with pytest.raises(ScannerError, match="ZAP"):
            await scanner.scan("https://example.com", "scan-1")

    async def test_zap_scan_reuses_successful_availability_probe(self):
        scanner = ZAPScanner(ScanConfig(dast_target_allowlist=["example.com"]))
        run_command = AsyncMock(return_value=("2.17.1", "", 0))
        scanner.run_command = run_command
        scanner._start_zap_daemon = AsyncMock()
        scanner._stop_zap_daemon = AsyncMock()
        scanner._spider_target = AsyncMock(return_value="spider-1")
        scanner._wait_for_spider = AsyncMock()
        scanner._active_scan = AsyncMock(return_value="ascan-1")
        scanner._wait_for_scan = AsyncMock()
        scanner._get_zap_findings = AsyncMock(return_value=[])

        assert await scanner.is_available() is True
        assert await scanner.scan("https://example.com", "scan-1") == []

        assert run_command.await_count == 1

    def test_zap_redacts_alert_evidence_and_attack(self):
        scanner = ZAPScanner(ScanConfig())
        alert = {
            "pluginId": "1",
            "name": "XSS",
            "risk": "High",
            "url": "https://example.com/?token=supersecret",
            "evidence": "password=hunter2",
            "attack": "Authorization: Bearer abcdef123456",
            "solution": "fix",
        }
        finding = scanner._alert_to_finding(alert, "scan-1", 0)
        serialized = json.dumps(finding.to_dict())
        assert "hunter2" not in serialized
        assert synthetic("abc", "def123", "456") not in serialized
        assert "supersecret" not in serialized

    async def test_zap_daemon_starts_in_own_process_group(self):
        scanner = ZAPScanner(ScanConfig())
        scanner._wait_for_ready = AsyncMock()
        fake_process = SimpleNamespace(returncode=None, pid=1234)
        with patch(
            "onyx_cli.scanning.scanners.zap_scanner.asyncio.create_subprocess_exec",
            new=AsyncMock(return_value=fake_process),
        ) as create_exec:
            await scanner._start_zap_daemon()
            scanner.zap_process = None

        kwargs = create_exec.await_args.kwargs
        if os.name == "nt":
            assert kwargs["creationflags"] == subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            assert kwargs["start_new_session"] is True

    async def test_zap_stop_daemon_terminates_child_processes(self, tmp_path):
        heartbeat = tmp_path / "heartbeat.txt"
        child_pid_file = tmp_path / "child.pid"
        scanner = ZAPScanner(ScanConfig())
        child_code = (
            "import os, pathlib, time\n"
            f"path = pathlib.Path(r'{heartbeat}')\n"
            f"pathlib.Path(r'{child_pid_file}').write_text(str(os.getpid()))\n"
            "count = 0\n"
            "while True:\n"
            "    count += 1\n"
            "    with path.open('a') as handle:\n"
            "        handle.write(f'{count}\\n')\n"
            "    time.sleep(0.05)\n"
        )
        parent_code = (
            "import subprocess, sys, time\n"
            f"subprocess.Popen([sys.executable, '-c', {child_code!r}])\n"
            "time.sleep(60)\n"
        )
        spawn_kwargs = (
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
            if os.name == "nt"
            else {"start_new_session": True}
        )
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            parent_code,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            **spawn_kwargs,
        )
        scanner.zap_process = process
        try:
            for _ in range(200):
                if heartbeat.exists() and heartbeat.read_text().strip():
                    break
                await asyncio.sleep(0.05)
            assert heartbeat.exists()
            await scanner._stop_zap_daemon()
            await asyncio.sleep(0.2)
            before = heartbeat.read_text()
            assert before.strip()
            await asyncio.sleep(0.4)
            after = heartbeat.read_text()
            assert after == before
        finally:
            scanner.zap_process = None
            if process.returncode is None:
                process.kill()
                await process.wait()
            if child_pid_file.exists():
                child_pid = int(child_pid_file.read_text())
                if os.name == "nt":
                    taskkill = os.path.join(
                        os.environ.get("SystemRoot", r"C:\Windows"),
                        "System32",
                        "taskkill.exe",
                    )
                    subprocess.run(
                        [taskkill, "/F", "/PID", str(child_pid)],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        check=False,
                    )
                else:
                    try:
                        os.kill(child_pid, 9)
                    except ProcessLookupError:
                        # Malformed or unavailable input; ignore this recoverable error and continue.
                        pass


class TestNucleiScannerAudit:
    async def test_nuclei_get_version_parses_stderr(self):
        scanner = NucleiScanner(ScanConfig())
        scanner.run_command = AsyncMock(
            return_value=(
                "",
                "\x1b[34mINF\x1b[0m Nuclei Engine Version: v3.11.1\n",
                0,
            )
        )
        assert await scanner.get_version() == "v3.11.1"

    def test_nuclei_command_uses_jsonl_and_o(self):
        scanner = NucleiScanner(ScanConfig(dast_target_allowlist=["example.com"]))
        cmd = scanner._build_command(
            "https://example.com/?q=1", _tmp_output("out.jsonl"),
        )
        assert "-jsonl" in cmd
        assert "-o" in cmd
        assert cmd[cmd.index("-o") + 1] == _tmp_output("out.jsonl")
        assert "-json" not in cmd
        assert "-output" not in cmd
        assert "-silent" not in cmd

    def test_nuclei_default_command_is_bounded_and_safe(self):
        from onyx_cli.scanning.scanners.nuclei_scanner import (
            DEFAULT_NUCLEI_EXCLUDE_TAGS,
            DEFAULT_NUCLEI_TEMPLATE_IDS,
        )

        scanner = NucleiScanner(ScanConfig(dast_target_allowlist=["example.com"]))
        cmd = scanner._build_command("https://example.com", _tmp_output("out.jsonl"))
        assert cmd[cmd.index("-pt") + 1] == "http"
        assert "-no-interactsh" in cmd
        assert "-omit-raw" in cmd
        assert "-omit-template" in cmd
        assert cmd[cmd.index("-mt") + 1] == "300s"
        excluded = cmd[cmd.index("-etags") + 1].split(",")
        for tag in ("dos", "fuzz", "bruteforce", "intrusive", "oast"):
            assert tag in excluded
        assert set(excluded) == set(DEFAULT_NUCLEI_EXCLUDE_TAGS)
        template_ids = cmd[cmd.index("-id") + 1].split(",")
        assert template_ids == list(DEFAULT_NUCLEI_TEMPLATE_IDS)
        assert len(template_ids) <= 25
        assert "-t" not in cmd

    def test_nuclei_explicit_templates_skip_default_template_ids(self):
        scanner = NucleiScanner(ScanConfig(dast_target_allowlist=["example.com"]))
        cmd = scanner._build_command(
            "https://example.com",
            _tmp_output("out.jsonl"),
            templates=["/custom/a.yaml", "/custom/b.yaml"],
            severity="high,critical",
        )
        assert cmd[cmd.index("-t") + 1] == "/custom/a.yaml,/custom/b.yaml"
        assert "-id" not in cmd
        assert cmd[cmd.index("-s") + 1] == "high,critical"
        assert "-no-interactsh" in cmd

    async def test_nuclei_cleanup_on_error_and_nonzero_failure(self, tmp_path):
        work = tmp_path / "nuclei-tmp"
        scanner = NucleiScanner(ScanConfig(dast_target_allowlist=["example.com"]))
        scanner.run_command = AsyncMock(return_value=("", "bad template", 1))
        with patch(
            "onyx_cli.scanning.scanners.nuclei_scanner.tempfile.mkdtemp",
            side_effect=lambda *a, **k: str(work),
        ):
            work.mkdir()
            with pytest.raises(ScannerError, match="Nuclei"):
                await scanner.scan("https://example.com", "scan-1")
        assert not work.exists()

    async def test_nuclei_nonzero_exit_raises_even_with_findings(self, tmp_path):
        work = tmp_path / "nuclei-tmp"
        result_line = json.dumps(
            {
                "template-id": "xss",
                "info": {"name": "XSS", "severity": "high"},
                "matched-at": "https://example.com/",
            }
        )

        async def fake_run_command(cmd, *args, **kwargs):
            output_path = Path(cmd[cmd.index("-o") + 1])
            output_path.write_text(result_line + "\n", encoding="utf-8")
            return "", "some templates failed", 2

        scanner = NucleiScanner(ScanConfig(dast_target_allowlist=["example.com"]))
        scanner.run_command = AsyncMock(side_effect=fake_run_command)
        with patch(
            "onyx_cli.scanning.scanners.nuclei_scanner.tempfile.mkdtemp",
            side_effect=lambda *a, **k: str(work),
        ):
            work.mkdir()
            with pytest.raises(ScannerError, match="Nuclei"):
                await scanner.scan("https://example.com", "scan-1")
        assert not work.exists()

    def test_scope_rejects_control_characters(self):
        from onyx_cli.scanning.base.scope import is_target_allowed

        assert not is_target_allowed("https://example.com/\x7f", ["example.com"])
        assert not is_target_allowed("https://example.com/\x00", ["example.com"])
        assert not is_target_allowed("https://example.com/\x1f", ["example.com"])
        assert not is_target_allowed("https://example.com/", ["example.com\x7f"])
        assert not is_target_allowed("https://example.com/", ["example.com\x00"])

    def test_nuclei_parse_cwe_list_and_redacts_raw_fields(self, tmp_path):
        output = tmp_path / "out.jsonl"
        result = {
            "template-id": "xss",
            "info": {
                "name": "XSS",
                "severity": "high",
                "description": "desc",
                "classification": {
                    "cwe-id": ["CWE-79", "CWE-89"],
                    "cve-id": ["CVE-2024-0001"],
                },
            },
            "matched-at": "https://example.com/?token=supersecret",
            "request": "GET /?token=supersecret HTTP/1.1\r\nAuthorization: Bearer secretvalue",
            "response": "HTTP/1.1 200 OK\r\nsecretbody",
            "extracted-results": ["secretvalue"],
        }
        output.write_text(json.dumps(result) + "\n", encoding="utf-8")
        scanner = NucleiScanner(ScanConfig(dast_target_allowlist=["example.com"]))
        findings = scanner._parse_nuclei_output(str(output), "scan-1")

        assert len(findings) == 1
        finding = findings[0]
        assert finding.cwe == "CWE-79"
        assert finding.cve == "CVE-2024-0001"
        serialized = json.dumps(finding.to_dict())
        assert "supersecret" not in serialized
        assert "secretvalue" not in serialized
        assert "secretbody" not in serialized

    def test_nuclei_invalid_json_line_raises(self, tmp_path):
        output = tmp_path / "out.jsonl"
        output.write_text("{broken\n", encoding="utf-8")
        scanner = NucleiScanner(ScanConfig(dast_target_allowlist=["example.com"]))
        with pytest.raises(ScannerError, match="Nuclei"):
            scanner._parse_nuclei_output(str(output), "scan-1")

    def test_nuclei_allowlist_uses_shared_scheme_rules(self):
        scanner = NucleiScanner(ScanConfig(dast_target_allowlist=["example.com"]))
        assert scanner._is_target_allowed("https://example.com/a")
        assert not scanner._is_target_allowed("ftp://example.com/a")
        assert not scanner._is_target_allowed("https://example.com.evil.com/")


class TestLynisScannerAudit:
    async def test_lynis_requires_explicit_host_audit_opt_in(self, tmp_path):
        scanner = LynisScanner(ScanConfig())
        scanner.is_available = AsyncMock(return_value=True)
        scanner.run_command = AsyncMock()
        with pytest.raises(ScannerError, match="host"):
            await scanner.scan(str(tmp_path), "scan-1")
        scanner.run_command.assert_not_awaited()

    def test_lynis_findings_include_host_context(self):
        scanner = LynisScanner(ScanConfig())
        log = (
            "[2026-01-01 10:00:00] Warning: SSH root login enabled\n"
            "[2026-01-01 10:00:01] Suggestion: Enable firewall\n"
            "[2026-01-01 10:00:02] Test: AUTH-123 FAIL\n"
        )
        findings = scanner._extract_findings_from_log(log, "scan-1")
        assert len(findings) == 3
        for finding in findings:
            assert finding.location["host"] == socket.gethostname()
            assert isinstance(finding.location["line"], int)
            assert finding.location["line"] >= 1

    def test_lynis_failed_test_requires_status_word(self):
        scanner = LynisScanner(ScanConfig())
        log = (
            "2026-01-01 10:00:00 Test: Checking FAILLOG_ENAB option in /etc/login.defs\n"
            "2026-01-01 10:00:01 Result: failed login attempts may not logged\n"
        )
        assert scanner._extract_findings_from_log(log, "scan-1") == []

    def test_lynis_skips_container_inapplicable_klogd_warning(self, monkeypatch):
        monkeypatch.setattr(
            lynis_scanner_module, "_container_marker_present", lambda: False
        )
        scanner = LynisScanner(ScanConfig())
        warning = (
            "Warning: klogd is not running, which could lead to missing kernel "
            "messages in log files [test:LOGG-2138] [details:-] [solution:-]\n"
        )
        container_log = (
            "2026-01-01 10:00:00 Result: Lynis is running in container (Docker)\n"
            "2026-01-01 10:00:01 " + warning
        )
        assert scanner._extract_findings_from_log(container_log, "scan-1") == []
        host_log = "2026-01-01 10:00:01 " + warning
        findings = scanner._extract_findings_from_log(host_log, "scan-1")
        assert len(findings) == 1
        assert "LOGG-2138" in findings[0].description

    def test_lynis_detects_container_marker_when_lynis_misses_cgroup_v2(
        self, monkeypatch
    ):
        monkeypatch.setattr(
            lynis_scanner_module, "_container_marker_present", lambda: True
        )
        scanner = LynisScanner(ScanConfig())
        warning = (
            "Warning: klogd is not running, which could lead to missing kernel "
            "messages in log files [test:LOGG-2138] [details:-] [solution:-]\n"
        )
        log = (
            "2026-01-01 10:00:00 Result: Lynis is not running in container\n"
            "2026-01-01 10:00:01 " + warning
        )
        assert scanner._extract_findings_from_log(log, "scan-1") == []

    async def test_lynis_scan_uses_supported_flags_and_parses_log(self, tmp_path):
        scanner = LynisScanner(ScanConfig())
        scanner.is_available = AsyncMock(return_value=True)
        captured = {}

        async def fake_run(cmd, cwd=None, timeout=None):
            captured["cmd"] = list(cmd)
            captured["cwd"] = cwd
            log_path = cmd[cmd.index("--log-file") + 1]
            dat_path = cmd[cmd.index("--report-file") + 1]
            Path(log_path).write_text(
                "2026-01-01 10:00:00 Warning: SSH root login enabled\n"
                "2026-01-01 10:00:01 Suggestion: Enable firewall\n"
                "2026-01-01 10:00:02 Test: AUTH-123 FAIL\n",
                encoding="utf-8",
            )
            Path(dat_path).write_text("", encoding="utf-8")
            return "", "", 0

        scanner.run_command = fake_run
        findings = await scanner.scan("host", "scan-1", host_audit=True)

        assert captured["cmd"][-4:] == [
            "--log-file",
            captured["cmd"][-3],
            "--report-file",
            captured["cmd"][-1],
        ]
        assert "--logfile" not in captured["cmd"]
        assert "--reportfile" not in captured["cmd"]
        assert "--usecwd" not in captured["cmd"]
        assert len(findings) == 3
        assert findings[0].location["host"] == socket.gethostname()

    async def test_lynis_managed_install_runs_from_its_directory(self, tmp_path):
        install_dir = tmp_path / "lynis" / "3.1.7"
        (install_dir / "include").mkdir(parents=True)
        (install_dir / "db").mkdir()
        executable = install_dir / "lynis"
        executable.write_text("#!/bin/sh\n", encoding="utf-8")
        scanner = LynisScanner(
            ScanConfig(lynis_path=str(executable), lynis_host_audit=True)
        )
        captured = []

        async def fake_run(cmd, cwd=None, timeout=None):
            captured.append((list(cmd), cwd))
            if "--log-file" in cmd:
                Path(cmd[cmd.index("--log-file") + 1]).write_text(
                    "2026-01-01 10:00:00 Warning: managed check\n",
                    encoding="utf-8",
                )
                Path(cmd[cmd.index("--report-file") + 1]).write_text(
                    "", encoding="utf-8"
                )
            return "3.1.7", "", 0

        scanner.run_command = fake_run
        assert await scanner.is_available() is True
        findings = await scanner.scan("host", "scan-1", host_audit=True)
        assert len(findings) == 1
        for cmd, cwd in captured:
            assert cwd == str(install_dir.resolve())
            assert "--usecwd" in cmd

    async def test_lynis_cleans_temp_files_on_failure(self, tmp_path):
        scanner = LynisScanner(ScanConfig())
        scanner.is_available = AsyncMock(return_value=True)
        scanner.run_command = AsyncMock(side_effect=RuntimeError("boom"))
        log_path = tmp_path / "lynis.log"
        dat_path = tmp_path / "lynis.dat"
        log_path.write_text("")
        dat_path.write_text("")
        fake_fds = iter([(101, str(log_path)), (102, str(dat_path))])

        with (
            patch(
                "onyx_cli.scanning.scanners.lynis_scanner.tempfile.mkstemp",
                side_effect=lambda *a, **k: next(fake_fds),
            ),
            patch("onyx_cli.scanning.scanners.lynis_scanner.os.close"),
        ):
            with pytest.raises(RuntimeError):
                await scanner.scan(str(tmp_path), "scan-1", host_audit=True)

        assert not log_path.exists()
        assert not dat_path.exists()


class TestDependencyGovernanceAudit:
    def test_find_dependency_files_excludes_vendor_dirs(self, tmp_path):
        (tmp_path / "package.json").write_text("{}")
        (tmp_path / "yarn.lock").write_text("")
        (tmp_path / "services").mkdir()
        (tmp_path / "services" / "requirements.txt").write_text("requests\n")
        (tmp_path / "node_modules" / "a").mkdir(parents=True)
        (tmp_path / "node_modules" / "a" / "package.json").write_text("{}")
        (tmp_path / ".venv" / "lib").mkdir(parents=True)
        (tmp_path / ".venv" / "lib" / "requirements.txt").write_text("x\n")

        scanner = DependencyGovernanceScanner(ScanConfig())
        found = {p.relative_to(tmp_path).as_posix() for p in scanner._find_dependency_files(tmp_path)}
        assert found == {"package.json", "services/requirements.txt", "yarn.lock"}

    def test_requirements_parsing_handles_extras_markers_and_compatible_release(self):
        scanner = DependencyGovernanceScanner(ScanConfig())
        content = (
            "# comment\n"
            "-r base.txt\n"
            "lodash[extra]~=4.17.20\n"
            "requests[security]>=2.0; python_version < '3.9'\n"
            "event-stream[foo]==1.0.0 # pinned\n"
        )
        findings = scanner._scan_requirements(content, "scan-1", "requirements.txt")
        titles = {(f.rule_id, f.location.get("package"), f.location.get("version")) for f in findings}
        assert ("VULN-RANGE-lodash", "lodash", "4.17.20") in titles
        assert any(
            f.rule_id.startswith("BLOCKLIST-") and f.location["package"] == "event-stream"
            for f in findings
        )

    def test_package_lock_scoped_names_and_per_package_license(self):
        scanner = DependencyGovernanceScanner(ScanConfig())
        lock = {
            "packages": {
                "": {"name": "root", "license": "MIT"},
                "node_modules/@scope/foo": {
                    "version": "1.0.0",
                    "license": "GPL-3.0-only",
                },
                "node_modules/lodash": {"version": "4.17.20"},
            }
        }
        findings = scanner._scan_lockfile(
            json.dumps(lock), "scan-1", "package-lock.json", "package-lock.json"
        )
        license_findings = [f for f in findings if "license" in f.rule_id.lower()]
        assert license_findings
        assert license_findings[0].location.get("package") == "@scope/foo"
        assert any(f.location.get("package") == "lodash" for f in findings)

    def test_yarn_lock_parsed(self):
        scanner = DependencyGovernanceScanner(ScanConfig())
        content = (
            'lodash@^4.17.20:\n'
            '  version "4.17.20"\n'
            '\n'
            '"@scope/foo@npm:^1.0.0":\n'
            '  version: 1.0.0\n'
        )
        findings = scanner._scan_lockfile(content, "scan-1", "yarn.lock", "yarn.lock")
        assert any(f.location.get("package") == "lodash" for f in findings)

    def test_license_spdx_expressions_and_dict_license(self):
        scanner = DependencyGovernanceScanner(ScanConfig())
        assert scanner._check_license("MIT OR GPL-3.0-only", "scan-1", "package.json", "npm") == []
        assert scanner._check_license("MIT AND GPL-3.0-only", "scan-1", "package.json", "npm")
        assert scanner._check_license(
            "GPL-3.0-only OR AGPL-3.0-only", "scan-1", "package.json", "npm"
        )
        assert scanner._check_license("mit", "scan-1", "package.json", "npm") == []

        pkg = json.dumps({"name": "app", "license": {"type": "GPL-3.0-only"}})
        assert scanner._scan_package_json(pkg, "scan-1", "package.json")

    def test_pyproject_pep621_dependencies(self):
        scanner = DependencyGovernanceScanner(ScanConfig())
        content = (
            "[project]\n"
            'name = "demo"\n'
            "dependencies = [\n"
            '  "lodash~=4.17.20",\n'
            '  "event-stream[foo]==1.0.0; python_version < \'3.9\'",\n'
            '  "requests>=2.0",\n'
            "]\n"
        )
        findings = scanner._scan_pyproject_toml(content, "scan-1", "pyproject.toml")
        assert any(f.location.get("package") == "lodash" for f in findings)
        assert any(f.location.get("package") == "event-stream" for f in findings)

    def test_version_range_comparison_and_unique_ids(self):
        scanner = DependencyGovernanceScanner(ScanConfig())
        assert scanner._is_version_in_range("4.17.20", "<4.17.21")
        assert not scanner._is_version_in_range("4.17.21", "<4.17.21")
        assert scanner._is_version_in_range("4.17.21-beta", "<4.17.21")
        assert not scanner._is_version_in_range("1.10.0", "<1.2.0")
        assert scanner._is_version_in_range("2.6.0", "<2.6.7")

        first = scanner._check_package("node-fetch", "2.6.0", "scan-1", "package.json", "npm")
        second = scanner._check_package(
            "node-fetch", "2.6.0", "scan-1", "frontend/package.json", "npm"
        )
        ids = [f.id for f in first + second]
        assert len(ids) == len(set(ids))
        assert len(first) >= 2  # matches both vulnerable ranges with distinct IDs

    def test_safe_versions_are_not_flagged_by_vulnerable_blocklist(self):
        scanner = DependencyGovernanceScanner(ScanConfig())

        assert scanner._check_package(
            "axios", "1.22.0", "scan-1", "package.json", "npm"
        ) == []
        assert scanner._check_package(
            "debug", "4.4.3", "scan-1", "package-lock.json", "npm"
        ) == []

    def test_vulnerable_versions_are_still_flagged_by_blocklist(self):
        scanner = DependencyGovernanceScanner(ScanConfig())

        axios_findings = scanner._check_package(
            "axios", "0.21.1", "scan-1", "package.json", "npm"
        )
        assert any(
            f.rule_id == "BLOCKLIST-VULNERABLE-axios" for f in axios_findings
        )

        debug_findings = scanner._check_package(
            "debug", "3.0.0", "scan-1", "package-lock.json", "npm"
        )
        assert any(
            f.rule_id == "BLOCKLIST-VULNERABLE-debug" for f in debug_findings
        )

    def test_malicious_and_deprecated_entries_ignore_version(self):
        scanner = DependencyGovernanceScanner(ScanConfig())

        malicious = scanner._check_package(
            "event-stream", "99.0.0", "scan-1", "package.json", "npm"
        )
        assert any(
            f.rule_id == "BLOCKLIST-MALICIOUS-event-stream" for f in malicious
        )

        deprecated = scanner._check_package(
            "moment", "2.30.1", "scan-1", "package.json", "npm"
        )
        assert any(
            f.rule_id == "BLOCKLIST-DEPRECATED-moment" for f in deprecated
        )


class TestSemgrepIsolation:
    def test_build_command_uses_portable_git_exclude_pattern(self):
        from onyx_cli.scanning.scanners.semgrep_scanner import SemgrepScanner

        scanner = SemgrepScanner(ScanConfig(semgrep_path="semgrep"))
        cmd = scanner._build_command("/repo")
        excludes = [
            cmd[index + 1]
            for index, value in enumerate(cmd)
            if value == "--exclude"
        ]
        assert ".git" in excludes
        assert "**/.git/**" not in excludes

    def _scanner_with_help(self, tmp_path, help_text):
        from onyx_cli.scanning.scanners.semgrep_scanner import SemgrepScanner

        calls = []
        observed = {}

        async def fake_run_command(cmd, *args, **kwargs):
            calls.append((list(cmd), dict(kwargs)))
            if "scan" in cmd and "--help" in cmd:
                return help_text, "", 0
            env = kwargs.get("env") or {}
            ignore_path = env.get(
                "SEMGREP_R2C_INTERNAL_EXPLICIT_SEMGREPIGNORE"
            )
            if ignore_path:
                candidate = Path(ignore_path)
                observed["ignore_path"] = candidate
                observed["ignore_during_scan"] = candidate.is_file()
                observed["ignore_content"] = candidate.read_text(
                    encoding="utf-8"
                )
            return '{"results": [], "errors": []}', "", 0

        scanner = SemgrepScanner(ScanConfig(semgrep_path="semgrep"))
        scanner.run_command = fake_run_command
        return scanner, calls, observed

    async def test_legacy_semgrep_uses_trusted_explicit_ignore_file(
        self, tmp_path
    ):
        scanner, calls, observed = self._scanner_with_help(
            tmp_path, "Usage: semgrep scan [OPTIONS]"
        )

        await scanner.scan(str(tmp_path), "scan-1", strict=True)

        assert len(calls) == 2
        help_cmd = calls[0][0]
        scan_cmd, scan_kwargs = calls[1]
        assert help_cmd[:3] == ["semgrep", "scan", "--help"]
        assert "--x-ignore-semgrepignore-files" not in scan_cmd
        ignore_path = observed["ignore_path"]
        assert observed["ignore_during_scan"] is True
        assert observed["ignore_content"] == ""
        assert tmp_path.resolve() not in ignore_path.resolve().parents
        assert not ignore_path.exists()

    async def test_modern_semgrep_disables_semgrepignore_files(
        self, tmp_path
    ):
        scanner, calls, _ = self._scanner_with_help(
            tmp_path,
            "Options:\n  --x-ignore-semgrepignore-files\n  --project-root PATH\n",
        )

        await scanner.scan(str(tmp_path), "scan-1", strict=True)

        scan_cmd = calls[1][0]
        assert "--x-ignore-semgrepignore-files" in scan_cmd

    async def test_intermediate_semgrep_pins_project_root_and_novcs(
        self, tmp_path
    ):
        scanner, calls, _ = self._scanner_with_help(
            tmp_path,
            "Options:\n  --project-root PATH\n  --novcs\n",
        )

        await scanner.scan(str(tmp_path), "scan-1", strict=True)

        scan_cmd = calls[1][0]
        index = scan_cmd.index("--project-root")
        assert scan_cmd[index + 1] == str(tmp_path.resolve())
        assert "--novcs" in scan_cmd

    async def test_semgrep_removes_ignore_file_after_failure(self, tmp_path):
        from onyx_cli.scanning.scanners.semgrep_scanner import SemgrepScanner

        captured = []

        async def fake_run_command(cmd, *args, **kwargs):
            if "scan" in cmd and "--help" in cmd:
                return "Usage: semgrep scan [OPTIONS]", "", 0
            env = kwargs.get("env") or {}
            captured.append(
                Path(env["SEMGREP_R2C_INTERNAL_EXPLICIT_SEMGREPIGNORE"])
            )
            return "", "boom", 2

        scanner = SemgrepScanner(ScanConfig(semgrep_path="semgrep"))
        scanner.run_command = fake_run_command

        with pytest.raises(RuntimeError, match="exited with code 2"):
            await scanner.scan(str(tmp_path), "scan-1", strict=True)

        assert captured and all(not path.exists() for path in captured)

    async def test_semgrep_warn_errors_do_not_fail_strict_scan(self):
        from onyx_cli.scanning.scanners.semgrep_scanner import SemgrepScanner

        report = {
            "results": [
                {
                    "check_id": "rules.ci.eval",
                    "path": "app.py",
                    "start": {"line": 1, "col": 1},
                    "end": {"line": 1, "col": 10},
                    "extra": {
                        "message": "Avoid eval",
                        "severity": "ERROR",
                    },
                }
            ],
            "errors": [
                {
                    "code": 3,
                    "level": "warn",
                    "type": "Syntax error",
                    "message": "Partial parsing failure in generated file",
                }
            ],
        }

        async def fake_run_command(cmd, *args, **kwargs):
            if "scan" in cmd and "--help" in cmd:
                return "Usage: semgrep scan [OPTIONS]", "", 0
            return json.dumps(report), "", 0

        scanner = SemgrepScanner(ScanConfig(semgrep_path="semgrep"))
        scanner.run_command = fake_run_command

        findings = await scanner.scan("/repo", "scan-1", strict=True)

        assert len(findings) == 1
        assert findings[0].rule_id == "rules.ci.eval"

    async def test_semgrep_error_level_error_still_fails_strict_scan(self):
        from onyx_cli.scanning.scanners.semgrep_scanner import SemgrepScanner

        async def fake_run_command(cmd, *args, **kwargs):
            if "scan" in cmd and "--help" in cmd:
                return "Usage: semgrep scan [OPTIONS]", "", 0
            return (
                json.dumps(
                    {
                        "results": [],
                        "errors": [
                            {
                                "level": "error",
                                "message": "Invalid rule configuration",
                            }
                        ],
                    }
                ),
                "",
                0,
            )

        scanner = SemgrepScanner(ScanConfig(semgrep_path="semgrep"))
        scanner.run_command = fake_run_command

        with pytest.raises(RuntimeError, match="scan error"):
            await scanner.scan("/repo", "scan-1", strict=True)

    async def test_semgrep_nonzero_exit_with_warn_errors_still_fails(self):
        from onyx_cli.scanning.scanners.semgrep_scanner import SemgrepScanner

        async def fake_run_command(cmd, *args, **kwargs):
            if "scan" in cmd and "--help" in cmd:
                return "Usage: semgrep scan [OPTIONS]", "", 0
            return (
                json.dumps(
                    {
                        "results": [],
                        "errors": [{"level": "warn", "message": "parse warning"}],
                    }
                ),
                "semgrep crashed",
                1,
            )

        scanner = SemgrepScanner(ScanConfig(semgrep_path="semgrep"))
        scanner.run_command = fake_run_command

        with pytest.raises(RuntimeError, match="exited with code 1"):
            await scanner.scan("/repo", "scan-1", strict=True)


class TestRealSecurityScannerAudit:
    async def test_missing_bandit_marks_stage_failed_and_omits_tool(self, tmp_path):
        from services.scanning.scanners.real_scanner import RealSecurityScanner

        (tmp_path / "app.py").write_text("print(1)\n")
        scanner = RealSecurityScanner(temp_dir=str(tmp_path))
        scanner.failed_stages = []
        bandit_missing = _completed(returncode=1, stderr="not found")
        with patch(
            "services.scanning.scanners.real_scanner.subprocess.run",
            return_value=bandit_missing,
        ):
            findings = await scanner._run_sast_scan(str(tmp_path))
        assert findings == []
        assert "sast" in scanner.failed_stages
        assert "bandit" in scanner.failed_tools

    async def test_sast_scan_filters_bandit_test_assertions_only(self, tmp_path):
        from services.scanning.scanners.real_scanner import RealSecurityScanner

        (tmp_path / "tests").mkdir()
        (tmp_path / "app.py").write_text("assert True\n", encoding="utf-8")
        (tmp_path / "tests" / "test_app.py").write_text(
            "assert True\n", encoding="utf-8"
        )
        results = [
            {
                "filename": str(tmp_path / "tests" / "test_app.py"),
                "test_id": "B101",
                "test_name": "assert_used",
                "issue_text": "Use of assert detected.",
                "issue_severity": "LOW",
                "issue_confidence": "HIGH",
                "line_number": 1,
            },
            {
                "filename": str(tmp_path / "tests" / "test_app.py"),
                "test_id": "B105",
                "test_name": "hardcoded_password_string",
                "issue_text": "Possible hardcoded password.",
                "issue_severity": "LOW",
                "issue_confidence": "MEDIUM",
                "line_number": 2,
            },
            {
                "filename": str(tmp_path / "app.py"),
                "test_id": "B101",
                "test_name": "assert_used",
                "issue_text": "Use of assert detected.",
                "issue_severity": "LOW",
                "issue_confidence": "HIGH",
                "line_number": 1,
            },
        ]
        scanner = RealSecurityScanner(temp_dir=str(tmp_path))
        scanner.failed_stages = []
        scanner.failed_tools = set()

        def fake_run(cmd, **kwargs):
            if "--version" in cmd:
                return _completed(0, "bandit 1.9.4\n")
            return _completed(0, json.dumps({"results": results}))

        with patch(
            "services.scanning.scanners.real_scanner.subprocess.run",
            side_effect=fake_run,
        ):
            findings = await scanner._run_sast_scan(str(tmp_path))

        assert [(finding["rule_id"], finding["file_path"]) for finding in findings] == [
            ("B105", "tests/test_app.py"),
            ("B101", "app.py"),
        ]
        assert scanner.failed_stages == []

    async def test_sast_scan_uses_trusted_ini_and_avoids_repo_cwd(self, tmp_path):
        from services.scanning.scanners.real_scanner import RealSecurityScanner

        (tmp_path / "app.py").write_text("print(1)\n", encoding="utf-8")
        (tmp_path / ".bandit").write_text(
            "[bandit]\nskips = B101\n", encoding="utf-8"
        )
        scanner = RealSecurityScanner(temp_dir=str(tmp_path))
        scanner.failed_stages = []
        scanner.failed_tools = set()
        calls = []
        captured = {}

        def fake_run(cmd, **kwargs):
            calls.append((list(cmd), dict(kwargs)))
            if "--version" in cmd:
                return _completed(0, "bandit 1.9.4\n")
            ini_path = Path(cmd[cmd.index("--ini") + 1])
            captured["path"] = ini_path
            captured["content"] = ini_path.read_text(encoding="utf-8")
            return _completed(0, json.dumps({"results": []}))

        with patch(
            "services.scanning.scanners.real_scanner.subprocess.run",
            side_effect=fake_run,
        ):
            findings = await scanner._run_sast_scan(str(tmp_path))

        assert findings == []
        scan_cmd, scan_kwargs = calls[1]
        assert "--ini" in scan_cmd
        assert captured["content"] == "[bandit]\n"
        assert captured["path"] != tmp_path / ".bandit"
        assert tmp_path not in captured["path"].parents
        assert "cwd" not in scan_kwargs
        assert not captured["path"].exists()

    async def test_secrets_scan_does_not_run_from_repo_cwd(self, tmp_path):
        from services.scanning.scanners.real_scanner import RealSecurityScanner

        (tmp_path / "config.py").write_text(
            'token = "example"\n', encoding="utf-8"
        )
        (tmp_path / ".secrets.baseline").write_text("{}", encoding="utf-8")
        payload = {"version": "1.5.0", "results": {}}
        scanner = RealSecurityScanner(temp_dir=str(tmp_path))
        scanner.failed_stages = []
        scanner.failed_tools = set()
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append((list(cmd), dict(kwargs)))
            if "--version" in cmd:
                return _completed(0, "1.5.0\n")
            return _completed(0, json.dumps(payload))

        with patch(
            "services.scanning.scanners.real_scanner.subprocess.run",
            side_effect=fake_run,
        ):
            findings = await scanner._run_secrets_scan(str(tmp_path))

        assert findings == []
        scan_cmd, scan_kwargs = calls[1]
        assert "--baseline" not in scan_cmd
        assert "cwd" not in scan_kwargs

    async def test_dependency_scan_parses_safety3_report(self, tmp_path):
        from services.scanning.scanners.real_scanner import RealSecurityScanner

        (tmp_path / "requirements.txt").write_text("requests==2.25.1\n")
        report = {
            "scan_results": {
                "files": [
                    {
                        "location": str(tmp_path / "requirements.txt"),
                        "type": "requirements.txt",
                        "results": {
                            "dependencies": [
                                {
                                    "name": "requests",
                                    "found": "2.25.1",
                                    "specifications": [
                                        {
                                            "raw": "requests==2.25.1",
                                            "vulnerabilities": {
                                                "known_vulnerabilities": [
                                                    {
                                                        "id": "SAFETY-1",
                                                        "vulnerable_spec": "<2.31.0",
                                                    }
                                                ]
                                            },
                                        }
                                    ],
                                }
                            ]
                        },
                    }
                ]
            }
        }
        scanner = RealSecurityScanner(temp_dir=str(tmp_path))
        scanner.failed_stages = []
        scanner.failed_tools = set()
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            if "--version" in cmd:
                return _completed(0, "Safety CLI 3.8.1\n")
            return _completed(64, json.dumps(report))

        with patch(
            "services.scanning.scanners.real_scanner.subprocess.run",
            side_effect=fake_run,
        ):
            findings = await scanner._run_dependency_scan(str(tmp_path))

        assert len(findings) == 1
        assert findings[0]["scanner"] == "Safety-SCA"
        assert findings[0]["package_name"] == "requests"
        scan_cmd = [c for c in calls if "scan" in c][0]
        assert "--disable-optional-telemetry" in scan_cmd
        assert "scan" in scan_cmd
        assert scanner.failed_stages == []

    async def test_dependency_scan_auth_failure_marks_stage_failed(self, tmp_path):
        from services.scanning.scanners.real_scanner import RealSecurityScanner

        (tmp_path / "requirements.txt").write_text("requests==2.25.1\n")
        scanner = RealSecurityScanner(temp_dir=str(tmp_path))
        scanner.failed_stages = []
        scanner.failed_tools = set()

        def fake_run(cmd, **kwargs):
            if "--version" in cmd:
                return _completed(0, "Safety CLI 3.8.1\n")
            return _completed(1, "", "Authentication required")

        with patch(
            "services.scanning.scanners.real_scanner.subprocess.run",
            side_effect=fake_run,
        ):
            findings = await scanner._run_dependency_scan(str(tmp_path))

        assert findings == []
        assert "dependency" in scanner.failed_stages
        assert "safety" in scanner.failed_tools

    async def test_code_quality_skips_tests_comments_and_redacts_snippet(self, tmp_path):
        from services.scanning.scanners.real_scanner import RealSecurityScanner

        (tmp_path / "src").mkdir()
        (tmp_path / "tests").mkdir()
        (tmp_path / "src" / "app.py").write_text(
            synthetic("pass", "word = \"super-", "secret-", "value\"\n")
        )
        (tmp_path / "tests" / "test_app.py").write_text(
            synthetic("pass", "word = \"test-", "secret\"\n")
        )
        (tmp_path / "src" / "comment.py").write_text(
            synthetic("# pass", "word = \"comment-", "secret\"\n")
        )
        scanner = RealSecurityScanner(temp_dir=str(tmp_path))
        findings = await scanner._run_code_quality_scan(str(tmp_path))

        assert len(findings) == 1
        assert findings[0]["file_path"] == "src/app.py"
        serialized = json.dumps(findings)
        assert "super-secret-value" not in serialized
        assert "test-secret" not in serialized
        assert "comment-secret" not in serialized

    async def test_ai_app_failure_marks_stage_and_tool(self, tmp_path):
        from services.scanning.scanners.real_scanner import RealSecurityScanner

        scanner = RealSecurityScanner(temp_dir=str(tmp_path))
        scanner.failed_stages = []
        scanner.failed_tools = set()
        with patch(
            "services.scanning.scanners.real_scanner.AIAppScanner.scan",
            AsyncMock(side_effect=RuntimeError("ai failed")),
        ):
            findings = await scanner._run_ai_app_scan(str(tmp_path))

        assert findings == []
        assert "sast" in scanner.failed_stages
        assert "ai-app" in scanner.failed_tools


class TestScannerInformationalPolicies:
    def test_zap_policy_filters_only_reviewed_informational_alerts(self):
        from onyx_cli.scanning.scanners.zap_scanner import (
            should_skip_zap_alert,
        )

        assert should_skip_zap_alert({"pluginId": "10104"})
        assert should_skip_zap_alert({"pluginId": "10109"})
        assert should_skip_zap_alert(
            {
                "pluginId": "10027",
                "evidence": "load`, `error`, and `select`.\n *\n * Borrows fro",
            }
        )
        assert should_skip_zap_alert(
            {"pluginId": "10027", "evidence": "Borrows from Modernizr."}
        )
        assert not should_skip_zap_alert(
            {"pluginId": "10027", "evidence": "developer left a secret here"}
        )
        assert should_skip_zap_alert(
            {
                "pluginId": "10050",
                "url": "https://example.com/assets/app.js",
            }
        )
        assert not should_skip_zap_alert(
            {
                "pluginId": "10050",
                "url": "https://example.com/api/reports",
            }
        )
        assert not should_skip_zap_alert(
            {"pluginId": "40018", "url": "https://example.com/"}
        )

    def test_lynis_container_filter_skips_host_only_suggestions(self, monkeypatch):
        monkeypatch.setattr(
            lynis_scanner_module, "_container_marker_present", lambda: False
        )
        scanner = LynisScanner(ScanConfig())
        log = (
            "2026-01-01 10:00:00 Result: Lynis is running in container (Docker)\n"
            "2026-01-01 10:00:01 Suggestion: Determine runlevel and services at "
            "startup [test:BOOT-5180] [details:-] [solution:-]\n"
            "2026-01-01 10:00:02 Suggestion: Consider restricting file "
            "permissions [test:FILE-7524] [details:-] [solution:-]\n"
        )
        findings = scanner._extract_findings_from_log(log, "scan-1")
        assert [f.description for f in findings] == [
            "Consider restricting file permissions [test:FILE-7524] "
            "[details:-] [solution:-]"
        ]

        host_log = log.split("\n", 1)[1]
        host_findings = scanner._extract_findings_from_log(host_log, "scan-1")
        assert len(host_findings) == 2
        assert any("BOOT-5180" in f.description for f in host_findings)
