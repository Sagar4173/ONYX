from tests.secret_fixtures import synthetic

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
    assert names == ["zap", "lynis"]
    assert missing == []


def test_dast_target_validation_blocks_internal_targets_and_accepts_public_urls(monkeypatch):
    from config import settings
    from utils.dast_targets import normalize_dast_target_url

    monkeypatch.setattr(settings, "dast_target_allowlist", "")
    assert (
        normalize_dast_target_url("https://staging.example.com/app")
        == "https://staging.example.com/app"
    )
    for bad in (
        "http://localhost:8080",
        "http://127.0.0.1",
        "http://10.0.0.5",
        "http://169.254.169.254/latest",
        "http://metadata.google.internal",
        "file:///etc/passwd",
        synthetic("https://", "user:", "secret", "@example.com"),
    ):
        with pytest.raises(ValueError):
            normalize_dast_target_url(bad)

    monkeypatch.setattr(settings, "dast_target_allowlist", "internal.example.com")
    assert (
        normalize_dast_target_url("https://internal.example.com/app")
        == "https://internal.example.com/app"
    )
    with pytest.raises(ValueError):
        normalize_dast_target_url("https://public.example.com/app")


def test_canonical_scanner_catalog_and_project_selection_stay_aligned():
    from services.scanning.scanner_catalog import CANONICAL_SCANNERS
    from utils.scan_selection import CANONICAL_SCANNER_CATEGORIES

    assert set(CANONICAL_SCANNER_CATEGORIES) == set(CANONICAL_SCANNERS)
    assert len(CANONICAL_SCANNERS) == 14
    assert set(PROJECT_SCANNER_NAMES) == set(CANONICAL_SCANNERS)


def test_project_scan_configuration_enforces_dast_and_lynis_prerequisites(monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "dast_target_allowlist", "")
    with pytest.raises(ValueError, match="target URL"):
        _validated_scan_configuration(
            ScanConfiguration(enabled_scanners=["nuclei"], dast_authorized=True)
        )
    with pytest.raises(ValueError, match="public"):
        _validated_scan_configuration(
            ScanConfiguration(
                enabled_scanners=["zap"],
                dast_target_url="http://127.0.0.1",
                dast_authorized=True,
            )
        )
    with pytest.raises(ValueError, match="authorization is required"):
        _validated_scan_configuration(
            ScanConfiguration(
                enabled_scanners=["nuclei", "zap"],
                dast_target_url="https://staging.example.com",
            )
        )
    dast = _validated_scan_configuration(
        ScanConfiguration(
            enabled_scanners=["nuclei", "zap"],
            dast_target_url="https://staging.example.com",
            dast_authorized=True,
        )
    )
    assert dast.enabled_scanners == ["nuclei", "zap"]
    assert dast.dast_target_url == "https://staging.example.com"
    assert dast.scan_mode.value == "full_assessment"

    with pytest.raises(ValueError, match="at least one DAST scanner"):
        _validated_scan_configuration(
            ScanConfiguration(
                enabled_scanners=["bandit"],
                dast_target_url="https://staging.example.com",
                dast_authorized=True,
            )
        )
    with pytest.raises(ValueError, match="host audit"):
        _validated_scan_configuration(
            ScanConfiguration(
                enabled_scanners=["nuclei", "lynis"],
                dast_target_url="https://staging.example.com",
                dast_authorized=True,
            )
        )
    lynis = _validated_scan_configuration(
        ScanConfiguration(
            enabled_scanners=["nuclei", "lynis"],
            dast_target_url="https://staging.example.com",
            dast_authorized=True,
            host_audit_enabled=True,
        )
    )
    assert lynis.enabled_scanners == ["nuclei", "lynis"]
    assert lynis.host_audit_enabled is True


def test_scan_configuration_modes_enforce_repository_and_target_rules(monkeypatch):
    from config import settings
    from models.project import ProjectCreateRequest

    monkeypatch.setattr(settings, "dast_target_allowlist", "")
    repository = _validated_scan_configuration(
        ScanConfiguration(enabled_scanners=["bandit"])
    )
    assert repository.scan_mode.value == "repository"
    assert repository.enabled_scanners == ["bandit"]
    assert repository.dast_target_url is None

    with pytest.raises(ValueError, match="at least one DAST scanner"):
        _validated_scan_configuration(
            ScanConfiguration(
                enabled_scanners=["bandit"],
                dast_target_url="https://staging.example.com",
            )
        )
    repository_with_stale_target = _validated_scan_configuration(
        ScanConfiguration(
            scan_mode="repository",
            enabled_scanners=["bandit"],
            dast_target_url="https://staging.example.com",
        )
    )
    assert repository_with_stale_target.dast_target_url is None
    assert repository_with_stale_target.dast_authorized is False
    with pytest.raises(ValueError, match="DAST scanners require"):
        _validated_scan_configuration(
            ScanConfiguration(
                scan_mode="repository",
                enabled_scanners=["bandit", "nuclei"],
            )
        )

    live = _validated_scan_configuration(
        ScanConfiguration(
            scan_mode="live",
            enabled_scanners=["nuclei", "zap"],
            dast_target_url="https://staging.example.com",
            dast_authorized=True,
        ),
        repository_present=False,
    )
    assert live.scan_mode.value == "live"
    assert live.enabled_scanners == ["nuclei", "zap"]

    with pytest.raises(ValueError, match="does not use a repository"):
        _validated_scan_configuration(
            ScanConfiguration(
                scan_mode="live",
                enabled_scanners=["nuclei"],
                dast_target_url="https://staging.example.com",
                dast_authorized=True,
            ),
            repository_present=True,
        )
    with pytest.raises(ValueError, match="only DAST scanners"):
        _validated_scan_configuration(
            ScanConfiguration(
                scan_mode="live",
                enabled_scanners=["bandit", "nuclei"],
                dast_target_url="https://staging.example.com",
                dast_authorized=True,
            ),
            repository_present=False,
        )

    created = ProjectCreateRequest(
        name="Live site",
        scan_config={
            "scan_mode": "live",
            "dast_target_url": "https://staging.example.com",
            "dast_authorized": True,
        },
    )
    assert created.repository is None
    assert created.scan_config.enabled_scanners == ["nuclei", "zap"]
    with pytest.raises(ValueError, match="does not use repository credentials"):
        ProjectCreateRequest(
            name="Bad live site",
            access_token=synthetic('not-a', 'llowe', 'd'),
            scan_config={
                "scan_mode": "live",
                "dast_target_url": "https://staging.example.com",
                "dast_authorized": True,
            },
        )
    with pytest.raises(ValueError, match="Repository URL is required"):
        ProjectCreateRequest(
            name="Missing repo",
            scan_config={
                "scan_mode": "full_assessment",
                "dast_target_url": "https://staging.example.com",
                "dast_authorized": True,
            },
        )


def test_project_update_partial_scan_config_preserves_explicit_fields():
    from models.project import ProjectUpdateRequest

    timeout_only = ProjectUpdateRequest(
        scan_config={"scan_timeout_minutes": 45}
    )
    assert timeout_only.scan_config.model_fields_set == {
        "scan_timeout_minutes"
    }

    # Prerequisites are checked against the merged project configuration in
    # ProjectService so a partial scanner update can reuse a stored target.
    scanner_only = ProjectUpdateRequest(
        scan_config={"enabled_scanners": ["nuclei"]}
    )
    assert scanner_only.scan_config.model_fields_set == {"enabled_scanners"}
    assert scanner_only.scan_config.enabled_scanners == ["nuclei"]

    with pytest.raises(ValueError, match="Unsupported scanner categories"):
        ProjectUpdateRequest(scan_config={"enabled_scanners": ["dast"]})


def test_scan_request_enforces_dast_and_host_audit_prerequisites(monkeypatch):
    from config import settings
    from routes.webhook.schemas import ScanRequest

    monkeypatch.setattr(settings, "dast_target_allowlist", "")
    repo = "https://github.com/acme/demo.git"
    with pytest.raises(ValueError, match="target URL"):
        ScanRequest(
            repository_url=repo,
            scan_types=["nuclei"],
            dast_authorized=True,
        )
    with pytest.raises(ValueError, match="public"):
        ScanRequest(
            repository_url=repo,
            scan_types=["bandit"],
            dast_target_url="http://127.0.0.1",
        )
    with pytest.raises(ValueError, match="authorization is required"):
        ScanRequest(
            repository_url=repo,
            scan_types=["nuclei", "zap"],
            dast_target_url="https://staging.example.com/app",
        )
    request = ScanRequest(
        repository_url=repo,
        scan_types=["nuclei", "zap"],
        dast_target_url="https://staging.example.com/app",
        dast_authorized=True,
    )
    assert request.dast_target_url == "https://staging.example.com/app"
    assert request.scan_mode.value == "full_assessment"

    with pytest.raises(ValueError, match="host audit"):
        ScanRequest(
            repository_url=repo,
            scan_types=["nuclei", "lynis"],
            dast_target_url="https://staging.example.com/app",
            dast_authorized=True,
        )
    host_audit = ScanRequest(
        repository_url=repo,
        scan_types=["nuclei", "lynis"],
        dast_target_url="https://staging.example.com/app",
        dast_authorized=True,
        host_audit_enabled=True,
    )
    assert host_audit.host_audit_enabled is True

    repository_only = ScanRequest(
        repository_url=repo,
        scan_types=["bandit"],
    )
    assert repository_only.scan_mode.value == "repository"
    assert repository_only.dast_target_url is None
    with pytest.raises(ValueError, match="does not accept a repository URL"):
        ScanRequest(
            scan_mode="live",
            repository_url=repo,
            scan_types=["nuclei", "zap"],
            dast_target_url="https://staging.example.com/app",
            dast_authorized=True,
        )
    live = ScanRequest(
        scan_mode="live",
        dast_target_url="https://staging.example.com/app",
        dast_authorized=True,
    )
    assert live.repository_url is None
    assert live.scan_types == ["nuclei", "zap"]
    with pytest.raises(ValueError, match="authorization is required"):
        ScanRequest(
            scan_mode="live",
            dast_target_url="https://staging.example.com/app",
        )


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
async def test_mock_scanner_enforces_dast_and_host_audit_prerequisites(monkeypatch):
    from config import settings
    from services.scanning.scanners.mock_scanner import MockSecurityScanner

    monkeypatch.setattr(settings, "dast_target_allowlist", "")
    scanner = MockSecurityScanner()
    repo = "https://github.com/acme/demo.git"
    with pytest.raises(ValueError, match="target URL"):
        await scanner.scan_repository(repo, "main", scan_types=["nuclei"])
    with pytest.raises(ValueError, match="host audit"):
        await scanner.scan_repository(repo, "main", scan_types=["lynis"])

    result = await scanner.scan_repository(
        repo,
        "main",
        scan_types=["nuclei"],
        dast_target_url="https://staging.example.com/app",
        dast_authorized=True,
    )
    assert result["scan_metadata"]["tools_used"] == ["nuclei"]
    assert result["scan_metadata"]["scan_types"] == ["dast"]

    live = await scanner.scan_live(
        "https://staging.example.com/app",
        dast_authorized=True,
    )
    assert live["repository_metadata"] == {}
    assert live["scan_metadata"]["scan_mode"] == "live"
    with pytest.raises(ValueError, match="authorization is required"):
        await scanner.scan_live("https://staging.example.com/app")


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


@pytest.mark.asyncio
async def test_real_scanner_forwards_dast_target_and_lynis_opt_in(tmp_path, monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "dast_target_allowlist", "")
    repo = tmp_path / "repo"
    repo.mkdir()
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    outcome = SimpleNamespace(
        findings=[],
        scanners_used=["nuclei", "lynis"],
        scanners_skipped=[],
        scanner_errors=[],
        skip_reasons={},
    )
    gate_mock = AsyncMock(return_value=outcome)
    target = "https://staging.example.com/app"

    with (
        patch.object(scanner, "_clone_repository", AsyncMock(return_value=str(repo))),
        patch.object(scanner, "_cleanup", AsyncMock()),
        patch.object(scanner, "_get_repo_metadata", AsyncMock(return_value={})),
        patch.object(scanner, "_count_files", return_value={}),
        patch("services.scanning.scanners.real_scanner.run_gate_scan", gate_mock),
    ):
        result = await scanner.scan_repository(
            "https://github.com/acme/demo.git",
            "main",
            scan_types=["nuclei", "lynis"],
            dast_target_url=target,
            dast_authorized=True,
            host_audit_enabled=True,
        )

    call_kwargs = gate_mock.await_args.kwargs
    assert call_kwargs["scanner_targets"] == {"nuclei": target}
    assert call_kwargs["scanners"]["nuclei"].config.dast_target_allowlist == [target]
    assert call_kwargs["scanners"]["lynis"].config.lynis_host_audit is True
    assert result["scan_metadata"]["scan_types"] == ["iac", "dast"]
    assert result["scan_metadata"]["stage_coverage"]["dast"] == 100.0
    assert result["scan_metadata"]["stage_coverage"]["iac"] == 100.0

    with pytest.raises(ValueError, match="target URL"):
        await scanner._run_canonical_scanners(
            str(repo), ["nuclei"], ["nuclei"], []
        )
    with pytest.raises(ValueError, match="authorization is required"):
        await scanner._run_canonical_scanners(
            str(repo),
            ["nuclei"],
            ["nuclei"],
            [],
            dast_target_url=target,
        )
    with pytest.raises(ValueError, match="host audit"):
        await scanner._run_canonical_scanners(
            str(repo), ["lynis"], ["lynis"], []
        )


@pytest.mark.asyncio
async def test_real_scanner_live_scan_requires_authorized_target(tmp_path, monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "dast_target_allowlist", "")
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    outcome = SimpleNamespace(
        findings=[],
        scanners_used=["nuclei"],
        scanners_skipped=[],
        scanner_errors=[],
        skip_reasons={},
    )
    gate_mock = AsyncMock(return_value=outcome)
    target = "https://staging.example.com/app"
    with patch(
        "services.scanning.scanners.real_scanner.run_gate_scan", gate_mock
    ):
        result = await scanner.scan_live(
            target, scan_types=["nuclei"], dast_authorized=True
        )
    gate_mock.assert_awaited_once()
    call_kwargs = gate_mock.await_args.kwargs
    assert list(call_kwargs["scanners"]) == ["nuclei"]
    assert call_kwargs["scanner_targets"] == {"nuclei": target}
    assert result["repository_metadata"] == {}
    assert result["scan_metadata"]["scan_mode"] == "live"
    assert result["scan_metadata"]["scan_target_url"] == target
    assert result["scan_metadata"]["scan_types"] == ["dast"]
    with pytest.raises(ValueError, match="authorization is required"):
        await scanner.scan_live(target, scan_types=["nuclei"])
    with pytest.raises(ValueError, match="only DAST scanners"):
        await scanner.scan_live(
            target, scan_types=["bandit", "nuclei"], dast_authorized=True
        )


def test_bandit_policy_is_narrow_about_pickle_and_password_false_positives():
    from onyx_cli.scanning.scanners.bandit_scanner import (
        is_bandit_policy_filtered,
    )

    assert is_bandit_policy_filtered(
        {"test_id": "B404"},
        "services/scanning/scanners/real_scanner.py",
    )
    assert is_bandit_policy_filtered(
        {"test_id": "B603"},
        "services/scanning/scanners/real_scanner.py",
    )
    assert not is_bandit_policy_filtered(
        {"test_id": "B602"},
        "services/scanning/scanners/real_scanner.py",
    )
    assert is_bandit_policy_filtered(
        {"test_id": "B403"},
        "tests/test_ml_engine.py",
    )
    assert is_bandit_policy_filtered(
        {"test_id": "B403"},
        "services/ai/ml_anomaly_detection_engine.py",
    )
    assert not is_bandit_policy_filtered(
        {"test_id": "B403"},
        "services/other.py",
    )
    reviewed = {
        "test_id": "B105",
        "issue_text": synthetic("Possible hardcoded pass", "word: 'pass'"),
    }
    assert is_bandit_policy_filtered(reviewed, "models/gate.py")
    unknown_secret = {
        "test_id": "B105",
        "issue_text": synthetic("Possible hardcoded pass", "word: 'real-secret'"),
    }
    assert not is_bandit_policy_filtered(unknown_secret, "models/gate.py")
    assert not is_bandit_policy_filtered(unknown_secret, "services/other.py")
