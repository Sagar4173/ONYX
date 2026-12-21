"""Tests for the gate SARIF 2.1.0 builder, route, and CLI output."""
import hashlib
from unittest.mock import AsyncMock, MagicMock

import pytest

from database import require_beanie
from models.base import SeverityLevel
from models.gate import (
    GateDecision,
    GateFinding,
    GateRun,
    GateStatus,
)
from routes.dependencies import get_current_user
from services.gate import service as gate_service
from services.gate.sarif import build_sarif_document

SHA_A = "a" * 40
SHA_B = "b" * 40


def _finding(
    severity=SeverityLevel.CRITICAL,
    file="src/app.py",
    line=3,
    rule_id="R1",
    title="Test finding",
    description="Description",
):
    return GateFinding(
        rule_id=rule_id,
        title=title,
        description=description,
        severity=severity,
        source="semgrep",
        file=file,
        line=line,
    )


def _run(**overrides):
    values = {
        "gate_id": "gate-1",
        "project_id": "project-1",
        "repository_url": "https://github.com/acme/app",
        "base_sha": SHA_A,
        "head_sha": SHA_B,
        "policy_hash": "policy-hash",
        "idempotency_key": "key",
        "created_by": "user-1",
        "status": GateStatus.PASSED,
        "decision": GateDecision.PASS,
    }
    values.update(overrides)
    return GateRun.model_construct(**values)


def _run_document(run):
    return run.model_dump(mode="python")


class TestSarifDocument:
    def test_shape_rules_results_and_fingerprints(self):
        run = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            new_findings=[
                _finding(
                    severity=SeverityLevel.CRITICAL,
                    file="src/app.py",
                    line=3,
                    rule_id="R1",
                    title="SQL injection",
                ),
                _finding(
                    severity=SeverityLevel.MEDIUM,
                    file="src\\other.py",
                    line=0,
                    rule_id="R1",
                    title="SQL injection",
                ),
                _finding(
                    severity=SeverityLevel.HIGH,
                    file="src/third.py",
                    line=9,
                    rule_id="R2",
                    title="Command injection",
                ),
            ],
        )

        document = build_sarif_document(run)
        run_document = document["runs"][0]
        rules = run_document["tool"]["driver"]["rules"]

        assert document["$schema"].endswith("sarif-2.1.0.json")
        assert document["version"] == "2.1.0"
        assert run_document["tool"]["driver"]["name"] == "ONYX"
        assert run_document["automationDetails"]["id"] == "gate-1"
        assert [rule["id"] for rule in rules] == ["R1", "R2"]
        assert rules[0]["name"] == "R1"
        assert rules[0]["shortDescription"]["text"] == "SQL injection"
        assert rules[0]["fullDescription"]["text"] == "Description"
        assert rules[0]["properties"]["tags"] == ["security"]
        assert len(run_document["results"]) == 3
        assert run_document["results"][0]["ruleId"] == "R1"
        assert run_document["results"][0]["level"] == "error"
        assert run_document["results"][1]["level"] == "warning"
        assert run_document["results"][2]["level"] == "error"
        assert (
            run_document["results"][1]["locations"][0]["physicalLocation"][
                "artifactLocation"
            ]["uri"]
            == "src/other.py"
        )
        assert (
            run_document["results"][1]["locations"][0]["physicalLocation"][
                "region"
            ]["startLine"]
            == 1
        )
        expected = hashlib.sha256(b"R1\0src/other.py").hexdigest()
        assert (
            run_document["results"][1]["partialFingerprints"][
                "onyxFinding/v1"
            ]
            == expected
        )

    def test_empty_findings_produce_valid_empty_results(self):
        document = build_sarif_document(_run())

        run_document = document["runs"][0]
        assert run_document["results"] == []
        assert run_document["tool"]["driver"]["rules"] == []
        assert run_document["invocations"][0]["executionSuccessful"] is True

    def test_scanner_errors_become_warning_notifications(self):
        run = _run(
            status=GateStatus.ERROR,
            decision=GateDecision.ERROR,
            scanner_errors=["scanner crashed"],
        )

        invocation = build_sarif_document(run)["runs"][0]["invocations"][0]

        assert invocation["executionSuccessful"] is False
        assert invocation["toolExecutionNotifications"] == [
            {
                "level": "warning",
                "message": {"text": "scanner crashed"},
            }
        ]

    def test_result_message_is_truncated(self):
        run = _run(
            new_findings=[
                _finding(rule_id="R1", title="x" * 2_000),
            ],
        )

        result = build_sarif_document(run)["runs"][0]["results"][0]

        assert len(result["message"]["text"]) == 1_000

    def test_unsafe_paths_are_omitted(self):
        run = _run(
            new_findings=[
                _finding(file="../escape.py"),
                _finding(file="/etc/passwd"),
                _finding(file="src/ok.py"),
            ],
        )

        results = build_sarif_document(run)["runs"][0]["results"]

        assert len(results) == 1
        assert (
            results[0]["locations"][0]["physicalLocation"]["artifactLocation"][
                "uri"
            ]
            == "src/ok.py"
        )


@pytest.fixture
def client(test_app):
    user = MagicMock()
    user.id = "user-1"

    async def _override():
        return user

    test_app.app.dependency_overrides[get_current_user] = _override
    test_app.app.dependency_overrides[require_beanie] = lambda: None
    yield test_app
    test_app.app.dependency_overrides.clear()


class TestSarifRoute:
    def test_returns_complete_document(self, client, monkeypatch):
        run = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            new_findings=[_finding()],
        )
        get_run = AsyncMock(return_value=run)
        monkeypatch.setattr(
            "routes.ci_gate.gate_service.get_run_for_user", get_run
        )

        response = client.get("/api/ci/gate/gate-1/sarif")

        assert response.status_code == 200
        assert response.headers["content-type"].startswith(
            "application/sarif+json"
        )
        assert (
            response.headers["content-disposition"]
            == 'attachment; filename="onyx-gate-1.sarif"'
        )
        document = response.json()
        assert document["version"] == "2.1.0"
        assert document["runs"][0]["automationDetails"]["id"] == "gate-1"
        get_run.assert_awaited_once_with("gate-1", "user-1")

    @pytest.mark.parametrize("status", [GateStatus.QUEUED, GateStatus.RUNNING])
    def test_rejects_non_terminal_runs(self, client, monkeypatch, status):
        monkeypatch.setattr(
            "routes.ci_gate.gate_service.get_run_for_user",
            AsyncMock(return_value=_run(status=status)),
        )

        response = client.get("/api/ci/gate/gate-1/sarif")

        assert response.status_code == 409

    def test_hidden_run_returns_404(self, client, monkeypatch):
        monkeypatch.setattr(
            "routes.ci_gate.gate_service.get_run_for_user",
            AsyncMock(side_effect=gate_service.GateNotFound("gate-1")),
        )

        response = client.get("/api/ci/gate/gate-1/sarif")

        assert response.status_code == 404

    def test_disabled_gate_returns_503(self, client, monkeypatch):
        monkeypatch.setattr("routes.ci_gate.settings.gate_enabled", False)

        response = client.get("/api/ci/gate/gate-1/sarif")

        assert response.status_code == 503


class TestSarifWriter:
    def test_cli_sarif_flag_writes_the_document(self, tmp_path, monkeypatch):
        from onyx_cli import cli as cli_onyx

        target = tmp_path / "result.sarif"
        body = {
            "gate_id": "gate-1",
            "status": "failed",
            "decision": "fail",
            "reason": "blocking finding",
            "summary": {},
            "new_findings": [],
            "policy": {"fail_on_new": ["critical", "high"]},
            "scanner_errors": [],
            "scanners_used": [],
            "repository_url": "https://github.com/acme/app",
            "base_sha": SHA_A,
            "head_sha": SHA_B,
            "profile_version": "gate-v1",
            "created_at": "2026-12-10T10:00:00Z",
            "completed_at": "2026-12-10T10:00:42Z",
            "error_message": None,
            "reused": False,
        }
        monkeypatch.setattr(cli_onyx, "run_gate", lambda *args, **kwargs: body)
        monkeypatch.setattr(
            cli_onyx,
            "_request_bytes",
            lambda *args, **kwargs: b'{"version":"2.1.0"}',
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
                SHA_A,
                "--head-sha",
                SHA_B,
                "--sarif",
                str(target),
            ]
        )

        assert code == 1
        assert target.read_bytes() == b'{"version":"2.1.0"}'
        assert list(tmp_path.glob(".onyx-sarif-*")) == []

    def test_download_failure_keeps_gate_exit_code_and_old_file(
        self, tmp_path, monkeypatch, capsys
    ):
        from onyx_cli import cli as cli_onyx

        target = tmp_path / "result.sarif"
        target.write_bytes(b"old")
        body = {
            "gate_id": "gate-1",
            "status": "passed",
            "decision": "pass",
            "reason": "",
            "summary": {},
            "new_findings": [],
            "policy": {"fail_on_new": ["critical", "high"]},
            "scanner_errors": [],
            "scanners_used": [],
            "repository_url": "https://github.com/acme/app",
            "base_sha": SHA_A,
            "head_sha": SHA_B,
            "profile_version": "gate-v1",
            "created_at": "2026-12-10T10:00:00Z",
            "completed_at": "2026-12-10T10:00:42Z",
            "error_message": None,
            "reused": False,
        }
        monkeypatch.setattr(cli_onyx, "run_gate", lambda *args, **kwargs: body)
        monkeypatch.setattr(
            cli_onyx,
            "_request_bytes",
            MagicMock(side_effect=cli_onyx.CliError("download failed")),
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
                SHA_A,
                "--head-sha",
                SHA_B,
                "--sarif",
                str(target),
            ]
        )

        assert code == 0
        assert target.read_bytes() == b"old"
        assert "SARIF" in capsys.readouterr().err

    def test_atomic_write_failure_does_not_leave_a_partial_file(
        self, tmp_path, monkeypatch
    ):
        from onyx_cli import cli as cli_onyx

        target = tmp_path / "result.sarif"

        def fail_replace(*args, **kwargs):
            raise OSError("disk full")

        monkeypatch.setattr(cli_onyx.os, "replace", fail_replace)

        with pytest.raises(OSError):
            cli_onyx.write_sarif(str(target), b"payload")

        assert not target.exists()
        assert list(tmp_path.glob(".onyx-sarif-*")) == []

    def test_sarif_download_uses_the_gate_endpoint(self, monkeypatch):
        from onyx_cli import cli as cli_onyx

        calls = []

        def fake_request(url, token, timeout=30):
            calls.append((url, token))
            return b"{}"

        monkeypatch.setattr(cli_onyx, "_request_bytes", fake_request)

        assert (
            cli_onyx.download_sarif(
                "https://onyx.example/", "token", "gate-1"
            )
            == b"{}"
        )
        assert calls == [
            (
                "https://onyx.example/api/ci/gate/gate-1/sarif",
                "token",
            )
        ]
