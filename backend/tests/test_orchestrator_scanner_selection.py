"""Tests for orchestrator scanner enable/disable selection and skip reasons."""
from __future__ import annotations

import pytest

from services.scanning.base.config import ScanConfig
from services.scanning.base.models import ScanType
from services.scanning.engine.orchestrator import ScanOrchestrator, ScanRequest


class _DummyScanner:
    def __init__(self, name: str):
        self.SCANNER_NAME = name

    async def is_available(self) -> bool:
        return True

    async def get_version(self) -> str:
        return "1.0"

    async def scan(self, target, scan_id, **kwargs):
        return []


def _names(scanners):
    return [scanner.SCANNER_NAME for scanner in scanners]


def test_enabled_scanners_limits_selection():
    orchestrator = ScanOrchestrator(
        ScanConfig(enabled_scanners=["bandit"])
    )

    assert _names(orchestrator._get_scanners_for_types([ScanType.SAST])) == [
        "bandit"
    ]
    assert orchestrator._get_scanners_for_types([ScanType.SECRETS]) == []


def test_disabled_scanners_excludes_and_normalizes_names():
    orchestrator = ScanOrchestrator(
        ScanConfig(disabled_scanners=["semgrep", "detect_secrets", "owasp_zap"])
    )

    sast = _names(orchestrator._get_scanners_for_types([ScanType.SAST]))
    secrets = _names(orchestrator._get_scanners_for_types([ScanType.SECRETS]))
    dast = _names(orchestrator._get_scanners_for_types([ScanType.DAST]))

    assert "semgrep" not in sast
    assert "bandit" in sast
    assert "detect-secrets" not in secrets
    assert "gitleaks" in secrets
    assert "zap" not in dast


def test_disabled_scanners_take_precedence_over_enabled_scanners():
    orchestrator = ScanOrchestrator(
        ScanConfig(
            enabled_scanners=["bandit", "semgrep"],
            disabled_scanners=["bandit"],
        )
    )

    assert _names(orchestrator._get_scanners_for_types([ScanType.SAST])) == [
        "semgrep"
    ]


async def test_run_scan_records_config_skips_with_reasons():
    orchestrator = ScanOrchestrator(
        ScanConfig(disabled_scanners=["beta"])
    )
    alpha = _DummyScanner("alpha")
    beta = _DummyScanner("beta")
    gamma = _DummyScanner("gamma")
    orchestrator._scanners = {ScanType.SAST: [alpha, beta, gamma]}

    result = await orchestrator.run_scan(
        ScanRequest(target="/repo", scan_types=[ScanType.SAST])
    )

    assert result.status == "completed"
    assert result.metadata["scanners_used"] == ["alpha", "gamma"]
    assert result.metadata["scanners_skipped"] == ["beta"]
    assert (
        result.metadata["skip_reasons"]["beta"]
        == "disabled by scanner configuration"
    )


async def test_run_scan_reports_unavailable_scanners_with_reason():
    class UnavailableScanner(_DummyScanner):
        async def is_available(self) -> bool:
            return False

    orchestrator = ScanOrchestrator()
    available = _DummyScanner("alpha")
    missing = UnavailableScanner("missing")
    orchestrator._scanners = {ScanType.SAST: [available, missing]}

    result = await orchestrator.run_scan(
        ScanRequest(target="/repo", scan_types=[ScanType.SAST])
    )

    assert result.metadata["scanners_used"] == ["alpha"]
    assert result.metadata["scanners_skipped"] == ["missing"]
    assert "not available" in result.metadata["skip_reasons"]["missing"]


async def test_scan_repository_records_config_skip_reasons():
    orchestrator = ScanOrchestrator(ScanConfig(enabled_scanners=["alpha"]))
    alpha = _DummyScanner("alpha")
    beta = _DummyScanner("beta")
    orchestrator._scanners = {ScanType.SAST: [alpha, beta]}

    report = await orchestrator.scan_repository("/repo")

    assert report["scanners_used"] == ["alpha"]
    assert "beta" in report["scanners_skipped"]
    assert (
        report["skip_reasons"]["beta"]
        == "not enabled by scanner configuration"
    )


async def test_scan_repository_dast_skips_preserve_config_precedence():
    orchestrator = ScanOrchestrator(
        ScanConfig(
            enabled_scanners=["zap", "nuclei"],
            disabled_scanners=["zap"],
        )
    )
    zap = _DummyScanner("zap")
    nuclei = _DummyScanner("nuclei")
    orchestrator._scanners = {ScanType.DAST: [zap, nuclei]}

    report = await orchestrator.scan_repository("/repo")

    assert report["skip_reasons"]["zap"] == "disabled by scanner configuration"
    assert report["skip_reasons"]["nuclei"] == "no target URL provided"
    assert set(report["scanners_skipped"]) == {"zap", "nuclei"}


async def test_scan_repository_dast_skips_not_enabled_without_target_url():
    orchestrator = ScanOrchestrator(ScanConfig(enabled_scanners=["bandit"]))
    zap = _DummyScanner("zap")
    nuclei = _DummyScanner("nuclei")
    orchestrator._scanners = {ScanType.DAST: [zap, nuclei]}

    report = await orchestrator.scan_repository("/repo")

    assert (
        report["skip_reasons"]["zap"]
        == "not enabled by scanner configuration"
    )
    assert (
        report["skip_reasons"]["nuclei"]
        == "not enabled by scanner configuration"
    )


def test_scanner_aliases_normalize_like_the_cli():
    orchestrator = ScanOrchestrator(
        ScanConfig(disabled_scanners=["ai", "git_leaks"])
    )

    assert "ai-app" not in _names(
        orchestrator._get_scanners_for_types([ScanType.SAST])
    )
    assert "gitleaks" not in _names(
        orchestrator._get_scanners_for_types([ScanType.SECRETS])
    )


def test_scanner_type_mapping_covers_all_canonical_scanners():
    from services.scanning.base.models import ScannerType

    expected = {
        "ai-app": ScannerType.AI_APP,
        "bandit": ScannerType.BANDIT,
        "checkov": ScannerType.CHECKOV,
        "codeql": ScannerType.CODEQL,
        "dependency-governance": ScannerType.DEPENDENCY_GOVERNANCE,
        "detect-secrets": ScannerType.DETECT_SECRETS,
        "gitleaks": ScannerType.GITLEAKS,
        "lynis": ScannerType.LYNIS,
        "nuclei": ScannerType.NUCLEI,
        "safety": ScannerType.SAFETY,
        "semgrep": ScannerType.SEMGREP,
        "sops": ScannerType.SOPS,
        "trivy": ScannerType.TRIVY,
        "zap": ScannerType.OWASP_ZAP,
    }
    orchestrator = ScanOrchestrator()
    for name, expected_type in expected.items():
        assert orchestrator._scanner_type_for([name]) == expected_type
