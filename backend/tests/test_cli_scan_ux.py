"""Contracts for the terminal-first ONYX scan and doctor experience."""
from __future__ import annotations

import json
from types import SimpleNamespace

from onyx_cli import doctor
from onyx_cli.scan import LocalScanResult
from onyx_cli.scan_report import format_scan_result


def _result(**overrides):
    values = {
        "status": "passed",
        "root": "/work/repo",
        "findings": [],
        "scanners_used": ["bandit", "detect-secrets"],
        "scanners_skipped": ["gitleaks", "semgrep"],
        "scanner_errors": [],
        "changed_files": None,
        "fail_on": ["critical", "high"],
        "duration_seconds": 0.42,
    }
    values.update(overrides)
    return LocalScanResult(**values)


def test_pass_report_is_plain_ascii_and_discloses_skipped_scanners():
    output = format_scan_result(_result(), width=100)

    assert "onyx scan" in output
    assert "PASS" in output
    assert "No blocking findings" in output
    assert "No findings in the scanned scope." in output
    assert "gitleaks" in output and "semgrep" in output
    assert "Skipped" in output
    assert "onyx doctor" in output
    assert "\x1b[" not in output
    assert "secure" not in output.lower()
    output.encode("ascii")


def test_fail_report_shows_blocking_count_and_safe_findings():
    output = format_scan_result(
        _result(
            status="failed",
            findings=[
                {
                    "rule_id": "R1",
                    "title": "Bad\x1b[31m title\ninjected",
                    "severity": "critical",
                    "file": "src/app.py",
                    "line": 12,
                },
                {
                    "rule_id": "R2",
                    "title": "Weak cipher",
                    "severity": "medium",
                    "file": "src/crypto.py",
                    "line": 4,
                },
            ],
        ),
        width=100,
    )

    assert "FAIL" in output
    assert "1 blocking finding" in output
    assert "1 other finding" in output
    assert "CRITICAL" in output and "src/app.py:12" in output
    assert "MEDIUM" in output and "src/crypto.py:4" in output
    assert "\x1b[31m" not in output
    assert "Bad title injected" in output


def test_error_report_does_not_imply_a_clean_result():
    output = format_scan_result(
        _result(
            status="error",
            scanners_used=["bandit"],
            scanner_errors=["semgrep: timeout"],
        ),
        width=100,
    )

    assert "ERROR" in output
    assert "incomplete" in output.lower()
    assert "Scanner errors (1)" in output
    assert "semgrep: timeout" in output
    assert "No findings in the scanned scope." not in output
    assert "onyx doctor" in output


def test_report_wraps_long_findings_and_honors_color_flag():
    result = _result(
        status="failed",
        findings=[
            {
                "rule_id": "RULE-WITH-A-VERY-LONG-NAME",
                "title": "A very long finding title that should wrap cleanly without truncation",
                "severity": "high",
                "file": "deep/nested/path/to/a/source/file.py",
                "line": 101,
            }
        ],
    )
    plain = format_scan_result(result, width=48)
    colored = format_scan_result(result, color=True, width=48)

    assert max(len(line) for line in plain.splitlines()) <= 48
    assert "wrap cleanly" in " ".join(plain.split())
    assert "\x1b[" not in plain
    assert "\x1b[" in colored


def test_json_contract_is_versioned_and_has_scope_and_summary(monkeypatch, capsys):
    result = _result(
        status="failed",
        findings=[
            {"rule_id": "R1", "severity": "critical", "file": "a.py", "line": 2},
            {"rule_id": "R2", "severity": "medium", "file": "b.py", "line": 3},
        ],
        changed_files=2,
        base="origin/main",
    )
    monkeypatch.setattr("onyx_cli.scan.run_local_scan", lambda **kwargs: result)
    args = SimpleNamespace(
        path="/work/repo",
        base="origin/main",
        staged=False,
        fail_on="critical,high",
        allow_scan_errors=False,
        json_output=True,
    )

    from onyx_cli.scan import run_scan_command

    code = run_scan_command(args)
    payload = json.loads(capsys.readouterr().out)

    assert code == 1
    assert payload["schema_version"] == 1
    assert payload["scope"] == {"mode": "changed", "base": "origin/main", "staged": False, "changed_files": 2}
    assert payload["summary"]["total"] == 2
    assert payload["summary"]["blocking"] == 1
    assert payload["summary"]["by_severity"]["critical"] == 1
    assert payload["scanners_skipped"] == ["gitleaks", "semgrep"]
    assert payload["scanners_used"] == ["bandit", "detect-secrets"]


def test_scan_input_error_keeps_stdout_as_one_json_report(tmp_path, capsys):
    from onyx_cli import main

    code = main(["scan", "--json", "--path", str(tmp_path / "missing")])
    captured = capsys.readouterr()
    report = json.loads(captured.out)

    assert code == report["exit_code"] == 2
    assert report["status"] == "error"
    assert not report["coverage"]["complete"]
    assert "Path does not exist" in captured.err


def _checks(**availability):
    tool = availability.get("tool", {})
    packages = availability.get("packages", {})
    git_version = availability.get("git", "git version 2.47.0")
    python = availability.get("python", (3, 14, 0))
    return doctor.collect_doctor_checks(
        resolve_tool=lambda name: tool.get(name),
        package_version=lambda name: packages.get(name),
        git_version=lambda: git_version,
        python_version=python,
        install_method=availability.get("install_method", "pipx"),
    )


def test_doctor_reports_ready_with_partial_optional_coverage():
    checks = _checks(
        tool={
            "bandit": "/venv/bin/bandit",
            "detect-secrets": None,
            "semgrep": None,
            "gitleaks": None,
        },
        packages={"bandit": "1.9.4", "detect-secrets": "1.5.0"},
    )
    report = doctor.format_doctor_report(checks, ready=True, width=100)

    assert "onyx doctor" in report
    assert "PASS" in report and "Python" in report
    assert "Bandit" in report and "detect-secrets" in report
    assert "WARN" in report and "Semgrep" in report and "GitLeaks" in report
    assert "Ready" in report
    assert "gate coverage is incomplete" in report
    assert "optional coverage is incomplete" not in report
    assert "pipx inject onyx-security-cli semgrep" in report
    assert "https://github.com/gitleaks/gitleaks" in report
    report.encode("ascii")


def test_doctor_fails_when_required_scanner_dependency_is_missing():
    checks = _checks(
        tool={"bandit": None, "semgrep": "/venv/bin/semgrep", "gitleaks": "/bin/gitleaks"},
        packages={"detect-secrets": "1.5.0"},
    )
    ready = doctor.doctor_ready(checks)
    report = doctor.format_doctor_report(checks, ready=ready, width=100)

    assert ready is False
    assert "FAIL" in report and "Bandit" in report
    assert "Not ready" in report


def test_doctor_json_contract(monkeypatch, capsys):
    checks = _checks(
        tool={"bandit": "/venv/bin/bandit", "semgrep": None, "gitleaks": None},
        packages={"bandit": "1.9.4", "detect-secrets": "1.5.0"},
    )
    monkeypatch.setattr(doctor, "collect_doctor_checks", lambda: checks)
    args = SimpleNamespace(json_output=True)

    code = doctor.run_doctor_command(args)
    payload = json.loads(capsys.readouterr().out)

    assert code == 0
    assert payload["schema_version"] == 1
    assert payload["ready"] is True
    assert any(check["name"] == "Bandit" for check in payload["checks"])
