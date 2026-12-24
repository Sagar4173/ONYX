from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from models.project import ScanConfiguration, _validated_scan_configuration
from onyx_cli.scanning.base.models import Finding, ScanType, Severity
from services.scanning.scanners.real_scanner import RealSecurityScanner
from utils.scan_selection import (
    PROJECT_SCANNER_NAMES,
    resolve_canonical_scanner_selection,
    resolve_repository_scan_types,
)


def test_canonical_scanner_selection_maps_to_categories_and_preserves_names():
    requested, selected, unsupported = resolve_repository_scan_types(
        ["bandit", "gitleaks", "trivy", "checkov"]
    )
    assert requested == ["bandit", "gitleaks", "trivy", "checkov"]
    assert selected == ["sast", "secrets", "container", "iac"]
    assert unsupported == []

    names, missing = resolve_canonical_scanner_selection(
        ["bandit", "trivy", "sast"]
    )
    assert names == ["bandit", "trivy", "ai-app"]
    assert missing == []

    names, missing = resolve_canonical_scanner_selection(["zap", "lynis"])
    assert names == []
    assert missing == ["zap", "lynis"]


def test_canonical_scanner_catalog_and_project_selection_stay_aligned():
    from services.scanning.scanner_catalog import CANONICAL_SCANNERS
    from utils.scan_selection import CANONICAL_SCANNER_CATEGORIES

    assert set(CANONICAL_SCANNER_CATEGORIES) == set(CANONICAL_SCANNERS)
    assert len(CANONICAL_SCANNERS) == 14
    assert "lynis" not in PROJECT_SCANNER_NAMES
    assert "nuclei" not in PROJECT_SCANNER_NAMES
    assert "zap" not in PROJECT_SCANNER_NAMES


def test_project_scan_configuration_accepts_canonical_scanner_names():
    config = _validated_scan_configuration(
        ScanConfiguration(enabled_scanners=["bandit", "gitleaks", "trivy"])
    )
    assert config.enabled_scanners == ["bandit", "gitleaks", "trivy"]

    legacy = _validated_scan_configuration(
        ScanConfiguration(enabled_scanners=["sca", "secrets"])
    )
    assert legacy.enabled_scanners == ["secrets", "dependency"]

    with pytest.raises(ValueError):
        _validated_scan_configuration(
            ScanConfiguration(enabled_scanners=["not-a-scanner"])
        )


@pytest.mark.asyncio
async def test_real_scanner_runs_canonical_scanners_with_progress_and_coverage(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text("print('hello')\n", encoding="utf-8")
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    progress_events = []

    async def progress_callback(event):
        progress_events.append(event)

    finding = Finding(
        id="bandit-1",
        source="bandit",
        rule_id="B101",
        title="Assert used",
        description="Assert used for security check",
        severity=Severity.HIGH,
        confidence="HIGH",
        location={"file": "app.py", "line": 1, "column": 1},
        cwe="CWE-703",
        recommendation="Do not use assert for security",
        scan_type=ScanType.SAST,
    )
    outcome = SimpleNamespace(
        findings=[finding],
        scanners_used=["bandit"],
        scanners_skipped=["semgrep", "trivy"],
        scanner_errors=[],
        skip_reasons={
            "semgrep": "not installed or not available on PATH",
            "trivy": "not installed or not available on PATH",
        },
    )
    gate_mock = AsyncMock(return_value=outcome)

    with (
        patch.object(
            scanner, "_clone_repository", AsyncMock(return_value=str(repo))
        ),
        patch.object(scanner, "_cleanup", AsyncMock()),
        patch.object(scanner, "_get_repo_metadata", AsyncMock(return_value={})),
        patch.object(scanner, "_count_files", return_value={".py": 1}),
        patch(
            "services.scanning.scanners.real_scanner.run_gate_scan", gate_mock
        ),
    ):
        result = await scanner.scan_repository(
            "https://github.com/acme/demo.git",
            "main",
            scan_types=["bandit", "semgrep", "trivy"],
            progress_callback=progress_callback,
        )

    gate_mock.assert_awaited_once()
    call_kwargs = gate_mock.await_args.kwargs
    assert list(call_kwargs["scanners"].keys()) == ["bandit", "semgrep", "trivy"]
    assert call_kwargs["progress_callback"] is not None

    metadata = result["scan_metadata"]
    assert metadata["requested_scan_types"] == ["bandit", "semgrep", "trivy"]
    assert metadata["selected_scanners"] == ["bandit", "semgrep", "trivy"]
    assert metadata["scan_types"] == ["sast", "container"]
    assert metadata["tools_used"] == ["bandit"]
    assert metadata["failed_tools"] == ["semgrep", "trivy"]
    assert metadata["failed_stages"] == ["container", "sast"]
    assert metadata["stage_coverage"]["sast"] == 50.0
    assert metadata["stage_coverage"]["container"] == 0.0
    detailed = result["detailed_findings"][0]
    assert detailed["scanner"] == "bandit"
    assert detailed["severity"] == "high"
    assert detailed["file_path"] == "app.py"
    assert detailed["line_number"] == 1
    assert detailed["cwe_id"] == "CWE-703"
    assert detailed["code_context"]["lines"][0]["number"] == 1
    assert progress_events[0]["event"] == "clone_started"
    assert progress_events[-1]["event"] == "scan_finalizing"
