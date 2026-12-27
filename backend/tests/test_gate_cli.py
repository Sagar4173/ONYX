"""Tests for the stdlib CI gate CLI."""
from tests.secret_fixtures import synthetic
import io
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from onyx_cli import cli as cli_onyx

SHA_A = "a" * 40
SHA_B = "b" * 40


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch):
    for name in (
        "GITHUB_ACTIONS",
        "GITHUB_EVENT_PATH",
        "GITHUB_REPOSITORY",
        "GITHUB_SERVER_URL",
        "GITHUB_SHA",
        "GITHUB_STEP_SUMMARY",
        "ONYX_API_URL",
        "ONYX_API_TOKEN",
    ):
        monkeypatch.delenv(name, raising=False)


EVENT = {
    "pull_request": {
        "base": {"sha": SHA_A},
        "head": {
            "sha": SHA_B,
            "repo": {"clone_url": "https://github.com/fork/app.git"},
        },
    }
}


def _args(**overrides):
    values = {
        "api_url": "https://onyx.example",
        "token": synthetic('token'),
        "repository": None,
        "head_repository": None,
        "base_sha": None,
        "head_sha": None,
        "fail_on_new": None,
        "warn_on_new": None,
        "allow_scan_errors": False,
        "force": False,
        "json_output": False,
        "timeout": 900,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _gate_body(status="failed", severity="critical"):
    decision = {"passed": "pass", "failed": "fail", "error": "error"}.get(status)
    counts = {item: 0 for item in cli_onyx.SEVERITIES}
    counts[severity] = 1
    return {
        "gate_id": "gate-1",
        "status": status,
        "decision": decision,
        "reason": "New blocking findings: 1 critical",
        "summary": {
            "new_total": 1,
            "new_by_severity": counts,
            "changed_files": 3,
            "base_findings": 7,
            "head_findings": 8,
            "ignored_findings": 6,
        },
        "new_findings": [
            {
                "rule_id": "rules.sql-injection",
                "title": "SQL injection",
                "description": "User input reaches a SQL query.",
                "severity": severity,
                "source": "semgrep",
                "file": "src/app.py",
                "line": 10,
            }
        ],
        "policy": {
            "fail_on_new": ["critical", "high"],
            "warn_on_new": ["medium", "low", "info"],
            "fail_on_scan_error": True,
        },
        "scanner_errors": [],
        "scanners_used": ["semgrep"],
        "repository_url": "https://github.com/acme/app",
        "base_sha": SHA_A,
        "head_sha": SHA_B,
        "profile_version": "gate-v1",
        "created_at": "2026-12-10T10:00:00Z",
        "completed_at": "2026-12-10T10:00:42Z",
        "error_message": None,
        "reused": False,
    }


class TestBuildPayload:
    def test_uses_github_event_values(self, monkeypatch):
        monkeypatch.setenv("GITHUB_ACTIONS", "true")
        monkeypatch.setenv("GITHUB_REPOSITORY", "acme/app")
        monkeypatch.setenv("GITHUB_SERVER_URL", "https://github.com")

        payload = cli_onyx.build_payload(_args(), event=EVENT)

        assert payload == {
            "repository_url": "https://github.com/acme/app",
            "base_sha": SHA_A,
            "head_sha": SHA_B,
            "head_repository_url": "https://github.com/fork/app.git",
            "force": False,
        }

    def test_explicit_values_override_event(self, monkeypatch):
        monkeypatch.setenv("GITHUB_ACTIONS", "true")

        payload = cli_onyx.build_payload(
            _args(
                repository="https://github.com/acme/app",
                head_repository="https://github.com/acme/app",
                base_sha=SHA_A,
                head_sha=SHA_B,
            ),
            event=EVENT,
        )

        assert payload["base_sha"] == SHA_A
        assert payload["head_sha"] == SHA_B
        assert "head_repository_url" not in payload

    def test_policy_flags(self):
        payload = cli_onyx.build_payload(
            _args(
                repository="https://github.com/acme/app",
                base_sha=SHA_A,
                head_sha=SHA_B,
                fail_on_new=" critical, HIGH ",
                warn_on_new="info",
                allow_scan_errors=True,
                force=True,
            ),
            event={},
        )

        assert payload["policy"] == {
            "fail_on_new": ["critical", "high"],
            "warn_on_new": ["info"],
            "fail_on_scan_error": False,
        }
        assert payload["force"] is True

    def test_missing_repository_raises(self):
        with pytest.raises(cli_onyx.CliError, match="Missing repository"):
            cli_onyx.build_payload(_args(), event={})

    def test_invalid_severity_raises(self):
        with pytest.raises(cli_onyx.CliError, match="Invalid severity"):
            cli_onyx.build_payload(
                _args(
                    repository="https://github.com/acme/app",
                    base_sha=SHA_A,
                    head_sha=SHA_B,
                    fail_on_new="urgent",
                ),
                event={},
            )

    def test_empty_severity_list_raises(self):
        with pytest.raises(cli_onyx.CliError, match="Invalid severity"):
            cli_onyx.build_payload(
                _args(
                    repository="https://github.com/acme/app",
                    base_sha=SHA_A,
                    head_sha=SHA_B,
                    fail_on_new=" , ",
                ),
                event={},
            )


class TestRunGate:
    def test_polls_until_terminal(self, monkeypatch):
        responses = [
            (202, {"gate_id": "gate-1", "status": "running"}),
            (200, {"gate_id": "gate-1", "status": "failed"}),
        ]
        calls = []

        def fake_request(method, url, token, payload=None, timeout=30):
            calls.append((method, url, payload))
            return responses.pop(0)

        monkeypatch.setattr(cli_onyx, "_request_json", fake_request)
        monkeypatch.setattr(cli_onyx.time, "sleep", lambda _: None)

        body = cli_onyx.run_gate("https://onyx.example/", "token", {"a": 1})

        assert body["status"] == "failed"
        assert calls == [
            ("POST", "https://onyx.example/api/ci/gate", {"a": 1}),
            ("GET", "https://onyx.example/api/ci/gate/gate-1", None),
        ]

    def test_run_gate_rejects_non_object_json_response(self, monkeypatch):
        monkeypatch.setattr(
            cli_onyx, "_request_json", lambda *args, **kwargs: (200, [])
        )

        with pytest.raises(cli_onyx.CliError, match="unexpected response"):
            cli_onyx.run_gate("https://onyx.example", "token", {})

    def test_times_out(self, monkeypatch):
        monkeypatch.setattr(
            cli_onyx,
            "_request_json",
            lambda *args, **kwargs: (
                202, {"gate_id": "gate-1", "status": "running"}
            ),
        )
        monkeypatch.setattr(cli_onyx.time, "sleep", lambda _: None)
        ticks = iter([0.0, 0.0, 1.0])
        monkeypatch.setattr(cli_onyx.time, "monotonic", lambda: next(ticks))

        with pytest.raises(cli_onyx.CliError, match="Timed out"):
            cli_onyx.run_gate("https://onyx.example", "token", {}, timeout_seconds=0.5)


class TestRequestJson:
    def test_network_timeout_becomes_a_cli_error(self, monkeypatch):
        def fake_urlopen(*args, **kwargs):
            raise TimeoutError("timed out")

        monkeypatch.setattr(cli_onyx, "_open_url", fake_urlopen)

        with pytest.raises(cli_onyx.CliError, match="timed out"):
            cli_onyx._request_json(
                "GET", "https://onyx.example/api/ci/gate/gate-1", "token"
            )


class TestOutput:
    def test_exit_codes(self):
        assert cli_onyx.exit_code_for({"status": "passed"}) == 0
        assert cli_onyx.exit_code_for({"status": "failed"}) == 1
        assert cli_onyx.exit_code_for({"status": "error"}) == 2
        assert cli_onyx.exit_code_for({"status": "running"}) == 2

    def test_annotation_escaping(self):
        assert cli_onyx._escape_data("a%b\nc") == "a%25b%0Ac"
        assert cli_onyx._escape_property("a:b,c") == "a%3Ab%2Cc"

    def test_emit_annotations_uses_error_and_warning(self, monkeypatch, capsys):
        monkeypatch.setenv("GITHUB_ACTIONS", "true")
        body = _gate_body()
        body["new_findings"].append(
            {
                "rule_id": "B101",
                "title": "Assert used",
                "description": "",
                "severity": "medium",
                "source": "bandit",
                "file": "src/other.py",
                "line": 3,
            }
        )

        cli_onyx.emit_annotations(body)

        lines = capsys.readouterr().out.splitlines()
        assert any(
            line.startswith("::error ") and "src/app.py" in line
            for line in lines
        )
        assert any(
            line.startswith("::warning ") and "src/other.py" in line
            for line in lines
        )

    def test_print_summary_strips_control_characters(self, capsys):
        body = _gate_body()
        body["new_findings"][0]["title"] = "Bad\x1b[31m title\ninjected"
        body["new_findings"][0]["file"] = "src/\x1b[2Japp.py"
        body["scanner_errors"] = ["scanner\x1b[31m error"]

        cli_onyx.print_summary(body)

        output = capsys.readouterr().out
        assert "\x1b" not in output
        assert "Bad title injected" in output
        assert "src/app.py" in output
        assert "scanner error" in output

    def test_main_sanitizes_gate_error_output(self, monkeypatch, capsys):
        monkeypatch.setattr(
            cli_onyx,
            "run_gate",
            MagicMock(
                side_effect=cli_onyx.CliError(
                    "bad\x1b[31m message\ninjected"
                )
            ),
        )

        assert cli_onyx.main(_main_args()) == 2
        err = capsys.readouterr().err
        assert "\x1b" not in err
        assert "bad message injected" in err

    def test_main_warns_when_environment_setup_fails(
        self, monkeypatch, capsys
    ):
        import onyx_cli.tool_manager as tool_manager

        monkeypatch.setattr(
            tool_manager,
            "configure_environment",
            lambda: (_ for _ in ()).throw(
                RuntimeError("bad\x1b[31m setup")
            ),
        )
        monkeypatch.setattr(
            cli_onyx,
            "run_gate",
            lambda *args, **kwargs: _gate_body(status="passed", severity="medium"),
        )

        assert cli_onyx.main(_main_args("--json")) == 0
        captured = capsys.readouterr()
        assert json.loads(captured.out)["gate_id"] == "gate-1"
        assert "warning" in captured.err.lower()
        assert "environment setup failed" in captured.err.lower()
        assert "\x1b" not in captured.err

    def test_write_step_summary_appends(self, tmp_path, monkeypatch):
        summary = tmp_path / "summary.md"
        summary.write_text("existing\n", encoding="utf-8")
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

        cli_onyx.write_step_summary(_gate_body())

        text = summary.read_text(encoding="utf-8")
        assert text.startswith("existing\n")
        assert "ONYX Security Gate" in text
        assert "src/app.py" in text


def _main_args(*extra):
    return [
        "gate",
        "--api-url",
        "https://onyx.example",
        "--token",
        "token",
        "--repository",
        "https://github.com/acme/app",
        "--base-sha",
        SHA_A,
        "--head-sha",
        SHA_B,
        *extra,
    ]


class TestOutputEncoding:
    def test_replaces_unencodable_characters(self):
        class Stream:
            def __init__(self):
                self.calls = []

            def reconfigure(self, **kwargs):
                self.calls.append(kwargs)

        stdout, stderr = Stream(), Stream()
        cli_onyx._configure_output(stdout, stderr)

        assert stdout.calls == [{"errors": "replace"}]
        assert stderr.calls == [{"errors": "replace"}]

    def test_ignores_streams_without_reconfigure(self):
        cli_onyx._configure_output(io.StringIO(), io.StringIO())


class TestMain:
    def test_returns_zero_for_passed(self, monkeypatch):
        monkeypatch.setattr(
            cli_onyx,
            "run_gate",
            lambda *args, **kwargs: _gate_body(status="passed", severity="medium"),
        )
        assert cli_onyx.main(_main_args()) == 0

    def test_returns_one_for_failed(self, monkeypatch):
        monkeypatch.setattr(
            cli_onyx,
            "run_gate",
            lambda *args, **kwargs: _gate_body(status="failed"),
        )
        assert cli_onyx.main(_main_args()) == 1

    def test_returns_two_on_cli_error(self, monkeypatch):
        monkeypatch.setattr(
            cli_onyx,
            "run_gate",
            MagicMock(side_effect=cli_onyx.CliError("boom")),
        )
        assert cli_onyx.main(_main_args()) == 2

    def test_missing_api_url_returns_two(self):
        code = cli_onyx.main(
            [
                "gate",
                "--repository",
                "https://github.com/acme/app",
                "--base-sha",
                SHA_A,
                "--head-sha",
                SHA_B,
            ]
        )
        assert code == 2

    def test_json_output(self, monkeypatch, capsys):
        monkeypatch.setattr(
            cli_onyx,
            "run_gate",
            lambda *args, **kwargs: _gate_body(status="failed"),
        )

        code = cli_onyx.main(_main_args("--json"))

        assert code == 1
        body = json.loads(capsys.readouterr().out)
        assert body["gate_id"] == "gate-1"


def test_cli_requests_reject_non_http_schemes(monkeypatch):
    def fail(*_args, **_kwargs):
        raise AssertionError("urlopen must not be called for unsafe schemes")

    monkeypatch.setattr(cli_onyx, "_open_url", fail)
    for url in ("file:///etc/passwd", "ftp://onyx.example/api"):
        with pytest.raises(cli_onyx.CliError, match="http"):
            cli_onyx._request_json("GET", url, None)
        with pytest.raises(cli_onyx.CliError, match="http"):
            cli_onyx._request_bytes(url, None)
