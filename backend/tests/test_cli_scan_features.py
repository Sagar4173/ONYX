"""Contracts for local scan formats, config files, and progress output."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from onyx_cli import cli as cli_onyx
from onyx_cli import scan as local_scan
from onyx_cli.gate_scanner import GateScanOutcome
from onyx_cli.sarif import build_scan_sarif


def _result(tmp_path, **overrides):
    values = {
        "status": "failed",
        "root": str(tmp_path),
        "findings": [
            {
                "rule_id": "R-CRITICAL",
                "title": "SQL injection",
                "description": "Unsafe query",
                "severity": "critical",
                "source": "semgrep",
                "file": "src\\app.py",
                "line": 10,
            },
            {
                "rule_id": "R-MEDIUM",
                "title": "Weak cipher",
                "severity": "medium",
                "source": "bandit",
                "file": "src/crypto.py",
                "line": 4,
            },
        ],
        "scanners_used": ["bandit", "semgrep"],
        "fail_on": ["critical", "high"],
    }
    values.update(overrides)
    return local_scan.LocalScanResult(**values)


def _args(tmp_path, **overrides):
    values = {
        "path": str(tmp_path),
        "base": None,
        "staged": False,
        "profile": None,
        "scanners": None,
        "fail_on": None,
        "allow_scan_errors": False,
        "allow_incomplete": False,
        "no_install": True,
        "json_output": False,
        "format": None,
        "output": None,
        "config": None,
        "no_config": False,
        "verbose": False,
        "quiet": False,
        "no_color": True,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


class TestSarif:
    def test_build_scan_sarif_maps_findings_rules_and_coverage(self, tmp_path):
        result = _result(tmp_path)

        sarif = build_scan_sarif(result)

        assert sarif["version"] == "2.1.0"
        assert "sarif" in sarif["$schema"].lower()
        run = sarif["runs"][0]
        driver = run["tool"]["driver"]
        assert driver["name"] == "ONYX CLI"
        rule_ids = [rule["id"] for rule in driver["rules"]]
        assert rule_ids == ["R-CRITICAL", "R-MEDIUM"]
        assert [item["ruleId"] for item in run["results"]] == rule_ids
        assert [item["level"] for item in run["results"]] == ["error", "warning"]
        location = run["results"][0]["locations"][0]["physicalLocation"]
        assert location["artifactLocation"]["uri"] == "src/app.py"
        assert location["region"]["startLine"] == 10
        onyx = run["properties"]["onyx"]
        assert onyx["status"] == "failed"
        assert onyx["exitCode"] == 1
        assert onyx["profile"] == "gate"
        assert onyx["coverage"]["complete"] is True
        assert run["invocations"][0]["executionSuccessful"] is True

    def test_build_scan_sarif_records_error_notification(self, tmp_path):
        result = _result(
            tmp_path,
            status="error",
            findings=[],
            scanner_errors=["semgrep: timeout"],
        )

        sarif = build_scan_sarif(result, error="Scan failed")

        invocation = sarif["runs"][0]["invocations"][0]
        assert invocation["executionSuccessful"] is False
        messages = [
            item["message"]["text"]
            for item in invocation["toolExecutionNotifications"]
        ]
        assert "Scan failed" in messages
        assert "semgrep: timeout" in messages

    def test_scan_format_sarif_prints_one_sarif_document(
        self, tmp_path, monkeypatch, capsys
    ):
        result = _result(tmp_path, status="passed", findings=[])
        monkeypatch.setattr(
            local_scan, "run_local_scan", lambda **kwargs: result
        )

        code = local_scan.run_scan_command(
            _args(tmp_path, format="sarif")
        )

        captured = capsys.readouterr()
        payload = json.loads(captured.out)
        assert code == 0
        assert payload["version"] == "2.1.0"
        assert captured.err == ""

    def test_scan_input_error_with_sarif_format_keeps_stdout_valid(
        self, tmp_path, capsys
    ):
        missing = tmp_path / "missing"
        code = local_scan.run_scan_command(
            _args(
                tmp_path,
                path=str(missing),
                format="sarif",
                no_install=True,
            )
        )

        captured = capsys.readouterr()
        payload = json.loads(captured.out)
        assert code == 2
        assert payload["version"] == "2.1.0"
        assert (
            payload["runs"][0]["invocations"][0]["executionSuccessful"]
            is False
        )
        assert "does not exist" in captured.err


class TestOutputAndFormats:
    def test_output_file_receives_json_and_stdout_stays_empty(
        self, tmp_path, monkeypatch, capsys
    ):
        result = _result(tmp_path, status="passed", findings=[])
        monkeypatch.setattr(
            local_scan, "run_local_scan", lambda **kwargs: result
        )
        output = tmp_path / "reports" / "scan.json"
        output.parent.mkdir()

        code = local_scan.run_scan_command(
            _args(tmp_path, format="json", output=str(output))
        )

        captured = capsys.readouterr()
        assert code == 0
        assert captured.out == ""
        assert captured.err == ""
        payload = json.loads(output.read_text(encoding="utf-8"))
        assert payload["status"] == "passed"
        leftovers = [
            item.name
            for item in output.parent.iterdir()
            if item.name != "scan.json"
        ]
        assert leftovers == []

    def test_unwritable_output_path_returns_two(
        self, tmp_path, monkeypatch, capsys
    ):
        result = _result(tmp_path, status="passed", findings=[])
        monkeypatch.setattr(
            local_scan, "run_local_scan", lambda **kwargs: result
        )
        missing_dir = tmp_path / "missing-dir" / "scan.json"

        code = local_scan.run_scan_command(
            _args(tmp_path, format="json", output=str(missing_dir))
        )

        captured = capsys.readouterr()
        assert code == 2
        assert captured.out == ""
        assert "Could not write scan report" in captured.err

    def test_json_flag_conflicts_with_non_json_format(
        self, tmp_path, monkeypatch, capsys
    ):
        def fail(**kwargs):
            raise AssertionError("scan should not run")

        monkeypatch.setattr(local_scan, "run_local_scan", fail)

        code = local_scan.run_scan_command(
            _args(tmp_path, json_output=True, format="text")
        )

        captured = capsys.readouterr()
        assert code == 2
        assert "--json" in captured.err


class TestProjectConfig:
    def test_config_supplies_defaults_and_cli_flags_override(
        self, tmp_path, monkeypatch, capsys
    ):
        (tmp_path / ".onyx.yaml").write_text(
            "profile: full\n"
            "scanners:\n"
            "  - bandit\n"
            "  - trivy\n"
            "fail_on:\n"
            "  - critical\n",
            encoding="utf-8",
        )
        captured = {}

        def fake_scan(**kwargs):
            captured.update(kwargs)
            return _result(tmp_path, status="passed", findings=[])

        monkeypatch.setattr(local_scan, "run_local_scan", fake_scan)

        code = local_scan.run_scan_command(_args(tmp_path))

        assert code == 0
        assert captured["profile"] == "full"
        assert captured["scanners"] == ["bandit", "trivy"]
        assert captured["fail_on"] == ["critical"]

        code = local_scan.run_scan_command(
            _args(
                tmp_path,
                profile="gate",
                scanners="bandit",
                fail_on="high",
            )
        )

        assert code == 0
        assert captured["profile"] == "gate"
        assert captured["scanners"] == ["bandit"]
        assert captured["fail_on"] == ["high"]

    def test_no_config_skips_discovered_file(
        self, tmp_path, monkeypatch, capsys
    ):
        (tmp_path / ".onyx.yaml").write_text(
            "profile: full\n", encoding="utf-8"
        )
        captured = {}

        def fake_scan(**kwargs):
            captured.update(kwargs)
            return _result(tmp_path, status="passed", findings=[])

        monkeypatch.setattr(local_scan, "run_local_scan", fake_scan)

        assert local_scan.run_scan_command(
            _args(tmp_path, no_config=True)
        ) == 0
        assert captured["profile"] == "gate"

    def test_unknown_config_key_fails_before_scan(
        self, tmp_path, monkeypatch, capsys
    ):
        (tmp_path / ".onyx.yml").write_text(
            "profile: full\nunknown_key: true\n", encoding="utf-8"
        )

        def fail(**kwargs):
            raise AssertionError("scan should not run")

        monkeypatch.setattr(local_scan, "run_local_scan", fail)

        code = local_scan.run_scan_command(
            _args(tmp_path, json_output=True)
        )

        captured = capsys.readouterr()
        report = json.loads(captured.out)
        assert code == report["exit_code"] == 2
        assert "Unknown scan config key" in report["error"]
        assert "Unknown scan config key" in captured.err

    def test_explicit_missing_config_fails(self, tmp_path, capsys):
        code = local_scan.run_scan_command(
            _args(tmp_path, config=str(tmp_path / "missing.yaml"))
        )

        assert code == 2
        assert "Config file not found" in capsys.readouterr().err

    def test_invalid_config_value_fails(self, tmp_path, capsys):
        (tmp_path / ".onyx.yaml").write_text(
            "fail_on: [critical, 123]\n", encoding="utf-8"
        )

        code = local_scan.run_scan_command(_args(tmp_path))

        assert code == 2
        assert "fail_on" in capsys.readouterr().err


class TestProgressAndOptions:
    class _FakeStderr:
        def __init__(self, tty: bool):
            self.tty = tty
            self.data = ""

        def isatty(self):
            return self.tty

        def write(self, value):
            self.data += value
            return len(value)

        def flush(self):
            return None

    def test_parser_exposes_new_scan_options(self):
        args = cli_onyx.build_parser().parse_args(
            [
                "scan",
                "--format",
                "sarif",
                "--output",
                "out.sarif",
                "--config",
                "onyx.yaml",
                "--verbose",
            ]
        )
        assert args.format == "sarif"
        assert args.output == "out.sarif"
        assert args.config == "onyx.yaml"
        assert args.verbose is True
        assert args.quiet is False
        allow_args = cli_onyx.build_parser().parse_args(
            ["scan", "--allow-incomplete", "--quiet"]
        )
        assert allow_args.allow_incomplete is True
        assert allow_args.quiet is True

    def test_verbose_emits_tty_progress_to_stderr(
        self, tmp_path, monkeypatch, capsys
    ):
        stream = self._FakeStderr(tty=True)
        monkeypatch.setattr(local_scan.sys, "stderr", stream)
        seen_callback = {}

        def fake_scan(**kwargs):
            seen_callback["value"] = kwargs.get("progress_callback")
            if kwargs.get("progress_callback"):
                kwargs["progress_callback"](
                    {"event": "tool_started", "message": "Running bandit..."}
                )
            return _result(tmp_path, status="passed", findings=[])

        monkeypatch.setattr(local_scan, "run_local_scan", fake_scan)

        code = local_scan.run_scan_command(
            _args(tmp_path, verbose=True)
        )

        captured = capsys.readouterr()
        assert code == 0
        assert "onyx scan" in captured.out
        assert "ONYX: scanning local source..." in stream.data
        assert "ONYX: Running bandit..." in stream.data

    def test_non_tty_verbose_does_not_emit_progress(
        self, tmp_path, monkeypatch, capsys
    ):
        stream = self._FakeStderr(tty=False)
        monkeypatch.setattr(local_scan.sys, "stderr", stream)
        captured_callback = {}

        def fake_scan(**kwargs):
            captured_callback["value"] = kwargs.get("progress_callback")
            return _result(tmp_path, status="passed", findings=[])

        monkeypatch.setattr(local_scan, "run_local_scan", fake_scan)

        assert local_scan.run_scan_command(
            _args(tmp_path, verbose=True)
        ) == 0
        assert captured_callback["value"] is None
        assert stream.data == ""

    def test_quiet_suppresses_progress_and_initial_status(
        self, tmp_path, monkeypatch, capsys
    ):
        stream = self._FakeStderr(tty=True)
        monkeypatch.setattr(local_scan.sys, "stderr", stream)
        captured_callback = {}

        def fake_scan(**kwargs):
            captured_callback["value"] = kwargs.get("progress_callback")
            return _result(tmp_path, status="passed", findings=[])

        monkeypatch.setattr(local_scan, "run_local_scan", fake_scan)

        assert local_scan.run_scan_command(
            _args(tmp_path, verbose=True, quiet=True)
        ) == 0
        assert captured_callback["value"] is None
        assert stream.data == ""
        assert "onyx scan" in capsys.readouterr().out

    def test_progress_callback_is_forwarded_to_gate_scanner(
        self, tmp_path, monkeypatch
    ):
        captured = {}

        async def fake_run_gate_scan(root, **kwargs):
            captured.update(kwargs)
            return GateScanOutcome(scanners_used=["bandit"])

        monkeypatch.setattr(local_scan, "run_gate_scan", fake_run_gate_scan)
        monkeypatch.setattr(local_scan, "configure_environment", lambda: None)
        callback = lambda event: None

        local_scan.run_local_scan(
            tmp_path,
            auto_install=False,
            progress_callback=callback,
        )

        assert captured["progress_callback"] is callback
