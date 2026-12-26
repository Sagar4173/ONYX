"""Contracts for the full local scanner profile and scanner selection."""
from __future__ import annotations
from tests.secret_fixtures import synthetic

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from onyx_cli import cli as cli_onyx
from onyx_cli import doctor
from onyx_cli import scan as local_scan
from onyx_cli.gate_scanner import GateScanOutcome, run_gate_scan
from onyx_cli.scan_report import format_scan_result
from onyx_cli.scanning.base.models import Finding, Severity
from onyx_cli.scanning.base.scope import is_target_allowed

ALL_SCANNERS = {
    "ai-app",
    "bandit",
    "checkov",
    "codeql",
    "dependency-governance",
    "detect-secrets",
    "gitleaks",
    "lynis",
    "nuclei",
    "safety",
    "semgrep",
    "sops",
    "trivy",
    "zap",
}


def _fake_run_gate_scan(captured):
    async def _run(root, **kwargs):
        captured["root"] = root
        captured.update(kwargs)
        return GateScanOutcome(scanners_used=[], findings=[])

    return _run


def _scanner_names(captured):
    return set(captured.get("scanners", {}).keys())


def test_finding_payload_scrubs_credentials_from_title_and_description(tmp_path):
    finding = Finding(
        id="f-1",
        source="semgrep",
        rule_id="rule",
        title="Leaked token ghp_abcdefghijklmnopqrstuvwxyz",
        description="Authorization: Bearer abcdef123456",
        severity=Severity.HIGH,
        confidence="HIGH",
        location={"file": "app.py", "line": 1},
    )
    payload = local_scan._finding_payload(finding, tmp_path)
    serialized = json.dumps(payload)
    assert synthetic("ghp_", "abcdefgh", "ijklmnop", "qrstuvwx", "yz") not in serialized
    assert synthetic("abc", "def123", "456") not in serialized


def test_full_profile_runs_local_scanners_and_skips_dast_and_lynis_with_reasons(
    tmp_path, monkeypatch
):
    captured = {}
    monkeypatch.setattr(
        local_scan, "run_gate_scan", _fake_run_gate_scan(captured)
    )

    result = local_scan.run_local_scan(tmp_path, profile="full")

    names = _scanner_names(captured)
    assert "zap" not in names and "nuclei" not in names and "lynis" not in names
    assert names == ALL_SCANNERS - {"zap", "nuclei", "lynis"}
    assert "zap" in result.scanners_skipped
    assert "nuclei" in result.scanners_skipped
    assert "lynis" in result.scanners_skipped
    assert "--target-url" in result.skip_reasons["zap"]
    assert "--target-url" in result.skip_reasons["nuclei"]
    assert "--host-audit" in result.skip_reasons["lynis"]
    assert result.profile == "full"
    assert captured.get("scanner_targets") in (None, {})


def test_full_profile_with_target_url_and_host_audit_enables_dast_and_lynis(
    tmp_path, monkeypatch
):
    captured = {}
    monkeypatch.setattr(
        local_scan, "run_gate_scan", _fake_run_gate_scan(captured)
    )
    target_url = "https://example.com/app"

    result = local_scan.run_local_scan(
        tmp_path,
        profile="full",
        target_url=target_url,
        host_audit=True,
        authorize_target=True,
    )

    assert _scanner_names(captured) == ALL_SCANNERS
    assert captured["scanner_targets"]["zap"] == target_url
    assert captured["scanner_targets"]["nuclei"] == target_url
    scanners = captured["scanners"]
    assert is_target_allowed(
        target_url, scanners["zap"].config.dast_target_allowlist
    )
    assert is_target_allowed(
        target_url, scanners["nuclei"].config.dast_target_allowlist
    )
    assert scanners["lynis"].config.lynis_host_audit is True
    assert "zap" not in result.skip_reasons
    assert "lynis" not in result.skip_reasons


def test_custom_scanner_selection_runs_only_requested_scanners(
    tmp_path, monkeypatch
):
    captured = {}
    monkeypatch.setattr(
        local_scan, "run_gate_scan", _fake_run_gate_scan(captured)
    )

    local_scan.run_local_scan(tmp_path, scanners=["bandit", "trivy"])

    assert _scanner_names(captured) == {"bandit", "trivy"}
    assert captured["scanner_targets"] in (None, {})


def test_scanner_selection_normalizes_aliases_and_narrows_profiles(
    tmp_path, monkeypatch
):
    captured = {}
    monkeypatch.setattr(
        local_scan, "run_gate_scan", _fake_run_gate_scan(captured)
    )

    local_scan.run_local_scan(
        tmp_path,
        profile="full",
        scanners=["detect_secrets", "dependency_governance", "ai_app"],
    )

    assert _scanner_names(captured) == {
        "detect-secrets",
        "dependency-governance",
        "ai-app",
    }


def test_unknown_scanner_raises_input_error(tmp_path):
    with pytest.raises(local_scan.LocalScanError, match="Unknown scanner"):
        local_scan.run_local_scan(tmp_path, scanners=["not-a-scanner"])


def test_dast_selection_requires_explicit_target_url(tmp_path):
    with pytest.raises(local_scan.LocalScanError, match="--target-url"):
        local_scan.run_local_scan(tmp_path, scanners=["zap"])


def test_dast_target_url_rejects_credentials_and_non_http_schemes(tmp_path):
    with pytest.raises(local_scan.LocalScanError, match="--target-url"):
        local_scan.run_local_scan(
            tmp_path,
            scanners=["nuclei"],
            target_url=synthetic("http://", "user:", "secret", "@example.com"),
        )
    with pytest.raises(local_scan.LocalScanError, match="--target-url"):
        local_scan.run_local_scan(
            tmp_path,
            scanners=["nuclei"],
            target_url="file:///etc/passwd",
        )


def test_lynis_selection_requires_explicit_host_audit_opt_in(tmp_path):
    with pytest.raises(local_scan.LocalScanError, match="--host-audit"):
        local_scan.run_local_scan(tmp_path, scanners=["lynis"])


def test_dict_scanner_selection_enforces_dast_and_lynis_prerequisites(
    tmp_path, monkeypatch
):
    fake_scanner = object()
    with pytest.raises(local_scan.LocalScanError, match="--target-url"):
        local_scan.run_local_scan(tmp_path, scanners={"zap": fake_scanner})
    with pytest.raises(local_scan.LocalScanError, match="--host-audit"):
        local_scan.run_local_scan(tmp_path, scanners={"lynis": fake_scanner})

    captured = {}
    monkeypatch.setattr(
        local_scan, "run_gate_scan", _fake_run_gate_scan(captured)
    )
    target_url = "https://example.com/app"
    local_scan.run_local_scan(
        tmp_path,
        scanners={"zap": fake_scanner, "lynis": fake_scanner},
        target_url=target_url,
        host_audit=True,
        authorize_target=True,
    )
    assert _scanner_names(captured) == {"zap", "lynis"}
    assert captured["scanner_targets"]["zap"] == target_url


def test_dict_scanner_selection_normalizes_aliases_dedupes_and_rejects_unknown(
    tmp_path, monkeypatch
):
    captured = {}
    monkeypatch.setattr(
        local_scan, "run_gate_scan", _fake_run_gate_scan(captured)
    )
    secrets_scanner = object()
    ai_scanner = object()
    first_gitleaks = object()

    local_scan.run_local_scan(
        tmp_path,
        scanners={
            "detect_secrets": secrets_scanner,
            "ai": ai_scanner,
            "gitleaks": first_gitleaks,
            "git-leaks": object(),
        },
    )

    assert _scanner_names(captured) == {
        "detect-secrets",
        "ai-app",
        "gitleaks",
    }
    assert captured["scanners"]["detect-secrets"] is secrets_scanner
    assert captured["scanners"]["ai-app"] is ai_scanner
    assert captured["scanners"]["gitleaks"] is first_gitleaks

    with pytest.raises(local_scan.LocalScanError, match="Unknown scanner"):
        local_scan.run_local_scan(
            tmp_path, scanners={"not-a-scanner": object()}
        )


def test_dict_scanner_selection_routes_dast_alias_target(tmp_path, monkeypatch):
    captured = {}
    monkeypatch.setattr(
        local_scan, "run_gate_scan", _fake_run_gate_scan(captured)
    )
    target_url = "https://example.com/app"

    local_scan.run_local_scan(
        tmp_path,
        scanners={"owasp-zap": object()},
        target_url=target_url,
        authorize_target=True,
    )

    assert list(captured["scanners"]) == ["zap"]
    assert captured["scanner_targets"] == {"zap": target_url}


def test_dast_target_url_rejects_control_characters(tmp_path):
    for bad_url in (
        "https://example.com/\x7f",
        "https://example.com/\x00",
        "https://example.com/\x1f",
    ):
        with pytest.raises(local_scan.LocalScanError, match="--target-url"):
            local_scan.run_local_scan(
                tmp_path, scanners=["nuclei"], target_url=bad_url
            )


def test_live_mode_runs_only_dast_without_requiring_a_repository_path(
    tmp_path, monkeypatch
):
    captured = {}
    monkeypatch.setattr(
        local_scan, "run_gate_scan", _fake_run_gate_scan(captured)
    )
    target_url = "https://app.example.com"

    result = local_scan.run_local_scan(
        tmp_path / "missing-path-is-ignored",
        mode="live",
        target_url=target_url,
        authorize_target=True,
    )

    assert _scanner_names(captured) == {"nuclei", "zap"}
    assert captured["scanner_targets"] == {
        "nuclei": target_url,
        "zap": target_url,
    }
    assert result.scan_mode == "live"
    assert result.root == target_url
    assert result.as_dict()["scan_mode"] == "live"
    assert result.scanners_skipped == []


def test_live_mode_requires_explicit_authorization_and_target(tmp_path):
    with pytest.raises(local_scan.LocalScanError, match="--target-url"):
        local_scan.run_local_scan(tmp_path, mode="live")
    with pytest.raises(local_scan.LocalScanError, match="--authorize-target"):
        local_scan.run_local_scan(
            tmp_path,
            mode="live",
            target_url="https://app.example.com",
        )
    with pytest.raises(local_scan.LocalScanError, match="only DAST scanners"):
        local_scan.run_local_scan(
            tmp_path,
            mode="live",
            target_url="https://app.example.com",
            authorize_target=True,
            scanners=["bandit"],
        )


def test_repository_mode_rejects_dast_target_and_scanners(tmp_path):
    with pytest.raises(local_scan.LocalScanError, match="static-only"):
        local_scan.run_local_scan(
            tmp_path,
            mode="repository",
            target_url="https://app.example.com",
            authorize_target=True,
        )
    with pytest.raises(local_scan.LocalScanError, match="--mode live"):
        local_scan.run_local_scan(
            tmp_path, mode="repository", scanners=["zap"]
        )
    with pytest.raises(local_scan.LocalScanError, match="--mode full_assessment"):
        local_scan.run_local_scan(tmp_path, mode="repository", host_audit=True)


def test_full_assessment_requires_dast_and_target_authorization(
    tmp_path, monkeypatch
):
    captured = {}
    monkeypatch.setattr(
        local_scan, "run_gate_scan", _fake_run_gate_scan(captured)
    )
    with pytest.raises(local_scan.LocalScanError, match="--authorize-target"):
        local_scan.run_local_scan(
            tmp_path,
            mode="full_assessment",
            target_url="https://app.example.com",
        )
    with pytest.raises(local_scan.LocalScanError, match="at least one DAST"):
        local_scan.run_local_scan(
            tmp_path,
            mode="full_assessment",
            target_url="https://app.example.com",
            authorize_target=True,
            scanners=["bandit"],
        )
    result = local_scan.run_local_scan(
        tmp_path,
        mode="full_assessment",
        target_url="https://app.example.com",
        authorize_target=True,
    )
    assert {"bandit", "nuclei", "zap"}.issubset(_scanner_names(captured))
    assert result.scan_mode == "full_assessment"


def test_scan_error_json_normalizes_default_and_invalid_profile(
    tmp_path, capsys
):
    from onyx_cli import main

    code = main(
        [
            "scan",
            "--json",
            "--path",
            str(tmp_path / "missing"),
            "--profile",
            "default",
        ]
    )
    report = json.loads(capsys.readouterr().out)
    assert code == report["exit_code"] == 2
    assert report["profile"] == "gate"

    from onyx_cli.scan import run_scan_command

    code = run_scan_command(
        SimpleNamespace(path=str(tmp_path), profile="bogus", json_output=True)
    )
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert code == report["exit_code"] == 2
    assert report["status"] == "error"
    assert report["profile"] == "gate"
    assert "Unknown profile" in captured.err


def test_skip_reasons_are_merged_with_gate_outcome(tmp_path, monkeypatch):
    outcome = GateScanOutcome(
        findings=[],
        scanners_used=["bandit"],
        scanners_skipped=["semgrep"],
        skip_reasons={"semgrep": "not installed or not available on PATH"},
        scanner_errors=[],
    )
    monkeypatch.setattr(
        local_scan, "run_gate_scan", AsyncMock(return_value=outcome)
    )

    result = local_scan.run_local_scan(tmp_path)

    assert result.scanners_skipped == ["semgrep"]
    assert result.skip_reasons == {
        "semgrep": "not installed or not available on PATH"
    }
    assert result.as_dict()["skip_reasons"] == result.skip_reasons
    assert result.as_dict()["coverage"]["skip_reasons"] == result.skip_reasons


def test_json_result_exposes_profile_and_skip_reasons_without_breaking_contract(
    tmp_path,
):
    result = local_scan.LocalScanResult(
        status="passed",
        root=str(tmp_path),
        scanners_used=["bandit", "detect-secrets"],
        scanners_skipped=["gitleaks", "semgrep"],
        skip_reasons={"gitleaks": "not installed", "semgrep": "not installed"},
        profile="full",
        fail_on=["critical", "high"],
    )

    payload = result.as_dict()

    assert payload["schema_version"] == 1
    assert payload["profile"] == "full"
    assert payload["scanners_skipped"] == ["gitleaks", "semgrep"]
    assert payload["skip_reasons"] == {
        "gitleaks": "not installed",
        "semgrep": "not installed",
    }
    assert payload["coverage"]["skip_reasons"] == payload["skip_reasons"]
    assert payload["coverage"]["complete"] is False


def test_human_report_shows_skip_reasons_and_is_ascii(tmp_path):
    result = local_scan.LocalScanResult(
        status="passed",
        root=str(tmp_path),
        scanners_used=["bandit", "detect-secrets"],
        scanners_skipped=["gitleaks"],
        skip_reasons={"gitleaks": "not installed or not available on PATH"},
        profile="full",
        fail_on=["critical", "high"],
    )

    output = format_scan_result(result, width=120)

    assert "Skipped" in output
    assert "gitleaks" in output
    assert "not installed or not available on PATH" in output
    output.encode("ascii")


def test_parse_scanners_accepts_comma_separated_lists():
    assert local_scan.parse_scanners("Bandit, trivy,,TRIVY") == [
        "Bandit",
        "trivy",
        "TRIVY",
    ]
    assert local_scan.parse_scanners(None) is None
    with pytest.raises(local_scan.LocalScanError):
        local_scan.parse_scanners(" , ")


def test_cli_scan_accepts_full_profile_and_selection_flags(
    tmp_path, monkeypatch
):
    captured = {}

    def fake_run_local_scan(**kwargs):
        captured.update(kwargs)
        return local_scan.LocalScanResult(
            status="passed", root=str(tmp_path), fail_on=["critical", "high"]
        )

    monkeypatch.setattr(local_scan, "run_local_scan", fake_run_local_scan)

    code = cli_onyx.main(
        [
            "scan",
            "--path",
            str(tmp_path),
            "--profile",
            "full",
            "--scanners",
            "bandit,trivy",
            "--target-url",
            "https://example.com",
            "--host-audit",
            "--fail-on",
            "none",
        ]
    )

    assert code == 0
    assert captured["profile"] == "full"
    assert captured["scanners"] == ["bandit", "trivy"]
    assert captured["target_url"] == "https://example.com"
    assert captured["host_audit"] is True


def test_cli_scan_missing_target_url_returns_two_with_json_error(
    tmp_path, capsys
):
    repo = tmp_path / "repo"
    repo.mkdir()
    code = cli_onyx.main(
        [
            "scan",
            "--path",
            str(repo),
            "--scanners",
            "zap",
            "--json",
        ]
    )
    captured = capsys.readouterr()
    report = json.loads(captured.out)

    assert code == report["exit_code"] == 2
    assert "target-url" in captured.err
    assert not report["coverage"]["complete"]


async def test_gate_scan_supports_scanner_targets_and_skip_reasons(tmp_path):
    class FakeScanner:
        def __init__(self, available=True):
            self.available = available
            self.targets = []

        async def is_available(self):
            return self.available

        async def scan(self, target, scan_id, **kwargs):
            self.targets.append(target)
            return [
                Finding(
                    id="f1",
                    source="zap",
                    rule_id="R1",
                    title="Test",
                    description="Test",
                    severity=Severity.HIGH,
                    confidence="high",
                    location={"file": "https://example.com"},
                )
            ]

    local_scanner = FakeScanner()
    dast_scanner = FakeScanner()
    unavailable = FakeScanner(available=False)

    outcome = await run_gate_scan(
        tmp_path,
        {
            "local": local_scanner,
            "dast": dast_scanner,
            "missing": unavailable,
        },
        scanner_targets={"dast": "https://example.com"},
    )

    assert local_scanner.targets == [str(tmp_path)]
    assert dast_scanner.targets == ["https://example.com"]
    assert outcome.scanners_used == ["local", "dast"]
    assert outcome.scanners_skipped == ["missing"]
    assert "not installed" in outcome.skip_reasons["missing"]


def _doctor_checks(**availability):
    tool = availability.get("tool", {})
    packages = availability.get("packages", {})
    return doctor.collect_doctor_checks(
        resolve_tool=lambda name: tool.get(name),
        package_version=lambda name: packages.get(name),
        git_version=lambda: availability.get("git", "git version 2.47.0"),
        python_version=availability.get("python", (3, 14, 0)),
        install_method=availability.get("install_method", "pipx"),
    )


def test_doctor_npm_mode_uses_npm_remedies():
    checks = _doctor_checks(
        tool={},
        packages={},
        install_method="npm",
    )
    report = doctor.format_doctor_report(checks, ready=False, width=120)

    assert "npm install -g onyx-security-cli" in report
    assert "pipx" not in report
    assert "not installed" in report
    report.encode("ascii")


def test_doctor_reports_full_profile_coverage_for_all_14_scanners():
    checks = _doctor_checks(
        tool={
            "bandit": "/venv/bin/bandit",
            "trivy": "/usr/local/bin/trivy",
            "gitleaks": "/usr/local/bin/gitleaks",
        },
        packages={"bandit": "1.9.4", "detect-secrets": "1.5.0"},
    )
    coverage = doctor.doctor_coverage(checks)
    report = doctor.format_doctor_report(checks, ready=True, width=120)

    assert coverage["gate"] == {
        "total": 4,
        "available": 3,
        "missing": ["Semgrep"],
    }
    assert coverage["full"]["total"] == 14
    assert coverage["gate"]["total"] == 4
    assert coverage["full"]["available"] >= 4
    assert "AI App Security" in coverage["full"]["available_names"]
    assert "Dependency Governance" in coverage["full"]["available_names"]
    assert "Full profile:" in report
    report.encode("ascii")


def test_doctor_detects_install_method_variants(monkeypatch, tmp_path):
    monkeypatch.delenv("ONYX_INSTALL_METHOD", raising=False)
    monkeypatch.delenv("PIPX_HOME", raising=False)

    source_dir = tmp_path / "checkout" / "backend" / "onyx_cli"
    source_dir.mkdir(parents=True)
    source_file = source_dir / "__init__.py"
    source_file.write_text("", encoding="utf-8")
    (source_dir.parent / "pyproject.toml").write_text(
        '[project]\nname = "onyx-security-cli"\n', encoding="utf-8"
    )
    assert doctor._classify_install_method(
        source_file,
        frozen=False,
        prefix=str(tmp_path / "venv"),
        base_prefix=str(tmp_path / "venv"),
        pipx_home="",
    ) == "source"

    pipx_file = (
        tmp_path
        / ".local"
        / "pipx"
        / "venvs"
        / "onyx-security-cli"
        / "lib"
        / "python3.12"
        / "site-packages"
        / "onyx_cli"
        / "__init__.py"
    )
    pipx_file.parent.mkdir(parents=True)
    pipx_file.write_text("", encoding="utf-8")
    assert doctor._classify_install_method(
        pipx_file,
        frozen=False,
        prefix=str(tmp_path / ".local" / "pipx" / "venvs" / "onyx-security-cli"),
        base_prefix="/usr",
        pipx_home="",
    ) == "pipx"
    assert doctor._classify_install_method(
        pipx_file,
        frozen=False,
        prefix="/usr",
        base_prefix="/usr",
        pipx_home=str(tmp_path / ".local" / "pipx"),
    ) == "pipx"

    venv_site = tmp_path / "venv" / "lib" / "python3.12" / "site-packages"
    pip_file = venv_site / "onyx_cli" / "__init__.py"
    pip_file.parent.mkdir(parents=True)
    pip_file.write_text("", encoding="utf-8")
    assert doctor._classify_install_method(
        pip_file,
        frozen=False,
        prefix=str(tmp_path / "venv"),
        base_prefix="/usr",
        pipx_home="",
    ) == "venv"

    system_file = tmp_path / "system" / "site-packages" / "onyx_cli" / "__init__.py"
    system_file.parent.mkdir(parents=True)
    system_file.write_text("", encoding="utf-8")
    assert doctor._classify_install_method(
        system_file,
        frozen=False,
        prefix="/usr",
        base_prefix="/usr",
        pipx_home="",
    ) == "pip"

    assert doctor._classify_install_method(
        system_file,
        frozen=True,
        prefix="",
        base_prefix="",
        pipx_home="",
    ) == "npm"

    monkeypatch.setenv("ONYX_INSTALL_METHOD", "venv")
    assert doctor.detect_install_method() == "venv"
    monkeypatch.setenv("ONYX_INSTALL_METHOD", "nonsense")
    assert doctor.detect_install_method() != "nonsense"


def test_doctor_remedies_cover_pipx_pip_venv_and_source_methods():
    assert "pipx reinstall onyx-security-cli" in doctor._reinstall_remedy("pipx")
    assert "pipx inject onyx-security-cli semgrep" in doctor._semgrep_remedy(
        "pipx"
    )
    assert "pip install -e '.[semgrep]'" in doctor._semgrep_remedy("source")
    assert "virtual environment" in doctor._reinstall_remedy("venv")
    assert "python -m pip install semgrep" in doctor._semgrep_remedy("venv")
    assert "backend checkout" in doctor._reinstall_remedy("pip")
    assert "pip install semgrep" in doctor._semgrep_remedy("pip")


def test_doctor_safety_requires_an_executable_for_full_coverage():
    checks = _doctor_checks(
        tool={"bandit": "/venv/bin/bandit"},
        packages={
            "bandit": "1.9.4",
            "detect-secrets": "1.5.0",
            "safety": "3.8.1",
        },
    )
    coverage = doctor.doctor_coverage(checks)
    safety = next(check for check in checks if check.name == "Safety")

    assert safety.status == "WARN"
    assert "executable not found" in safety.detail
    assert "Safety" in coverage["full"]["missing"]


def test_doctor_json_includes_install_method_and_coverage(
    monkeypatch, capsys
):
    checks = _doctor_checks(
        tool={"bandit": "/venv/bin/bandit"},
        packages={"bandit": "1.9.4", "detect-secrets": "1.5.0"},
    )
    monkeypatch.setattr(doctor, "collect_doctor_checks", lambda: checks)
    args = SimpleNamespace(json_output=True)

    code = doctor.run_doctor_command(args)
    payload = json.loads(capsys.readouterr().out)

    assert code == 0
    assert payload["schema_version"] == 1
    assert payload["ready"] is True
    assert payload["coverage"]["gate"]["total"] == 4
    assert payload["coverage"]["full"]["total"] == 14


def test_scanner_package_exports_every_scanner():
    from onyx_cli.scanning import scanners

    expected = {
        "AIAppScanner",
        "BanditScanner",
        "BaseScanner",
        "CheckovScanner",
        "CodeQLScanner",
        "DependencyGovernanceScanner",
        "DetectSecretsScanner",
        "GitLeaksScanner",
        "LynisScanner",
        "NucleiScanner",
        "SafetyScanner",
        "SemgrepScanner",
        "SopsScanner",
        "TrivyScanner",
        "ZAPScanner",
    }
    assert expected <= set(scanners.__all__)
    for name in expected:
        assert hasattr(scanners, name)
