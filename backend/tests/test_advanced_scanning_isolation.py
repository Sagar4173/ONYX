"""Regression tests for request-scoped advanced scanning hardening."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import BackgroundTasks, HTTPException

from routes.advanced_scanning import engine as engine_module
from routes.advanced_scanning import scans
from routes.advanced_scanning.schemas import (
    ComprehensiveScanRequest,
    DASTScanRequest,
    IaCScanRequest,
    SASTScanRequest,
)
from services.scanning.base import ScanConfig
from services.scanning.engine import ScanOrchestrator


@pytest.fixture
def base_engine(monkeypatch):
    engine = ScanOrchestrator(
        ScanConfig(
            max_concurrent_scans=3,
            scan_timeout=1800,
            dast_target_allowlist=["https://base.example.com"],
            dast_rate_limit=2.0,
            sast_languages=["python"],
            iac_frameworks=["terraform"],
            lynis_host_audit=True,
        )
    )
    monkeypatch.setattr(engine_module, "scanner_orchestrator", engine)
    return engine


def _user():
    return MagicMock(id="user-1", username="tester")


def test_override_validation_rejects_protected_and_unknown_keys():
    with pytest.raises(ValueError, match="Unsupported scanner config"):
        engine_module.validate_scanner_config_overrides(
            {"dast_target_allowlist": ["https://evil.example.com"]}
        )
    with pytest.raises(ValueError, match="Unsupported scanner config"):
        engine_module.validate_scanner_config_overrides(
            {"lynis_host_audit": True}
        )
    with pytest.raises(ValueError, match="Unsupported scanner config"):
        engine_module.validate_scanner_config_overrides(
            {"enabled_scanners": ["nuclei"]}
        )
    with pytest.raises(ValueError, match="Unsupported scanner config"):
        engine_module.validate_scanner_config_overrides({"not_a_key": 1})


@pytest.mark.parametrize(
    "payload",
    [
        {"sast_languages": "python"},
        {"sast_languages": [""]},
        {"sast_languages": ["python", 7]},
        {"sast_languages": ["bad\nentry"]},
        {"sast_languages": ["x" * 201]},
        {"sast_languages": ["python"] * 101},
        {"max_concurrent_scans": True},
        {"max_concurrent_scans": 0},
        {"max_concurrent_scans": 11},
        {"scan_timeout": 29},
        {"scan_timeout": 7201},
        {"dast_max_depth": 0},
        {"dast_max_depth": 11},
        {"semgrep_timeout": 0},
        {"semgrep_timeout": 3601},
        {"dast_rate_limit": True},
        {"dast_rate_limit": 0},
        {"dast_rate_limit": 51},
    ],
)
def test_override_validation_rejects_bad_values(payload):
    with pytest.raises(ValueError):
        engine_module.validate_scanner_config_overrides(payload)


def test_override_validation_accepts_and_normalizes_safe_keys():
    cleaned = engine_module.validate_scanner_config_overrides(
        {
            "sast_languages": [" python ", "javascript"],
            "sast_exclude_patterns": ["vendor/**"],
            "iac_frameworks": ["terraform"],
            "max_concurrent_scans": 4,
            "scan_timeout": 600,
            "dast_max_depth": 3,
            "semgrep_timeout": 120,
            "dast_rate_limit": 3,
        }
    )
    assert cleaned["sast_languages"] == ["python", "javascript"]
    assert cleaned["dast_rate_limit"] == 3.0
    assert cleaned["max_concurrent_scans"] == 4


def test_update_scanner_config_only_changes_allowed_keys():
    config = ScanConfig(dast_target_allowlist=["https://base.example.com"])
    engine_module.update_scanner_config(
        config, {"sast_languages": ["python"], "scan_timeout": 900}
    )
    assert config.sast_languages == ["python"]
    assert config.scan_timeout == 900
    assert config.dast_target_allowlist == ["https://base.example.com"]


def test_create_scanner_engine_isolated_and_target_scoped(base_engine):
    original_config = base_engine.config
    first = engine_module.create_scanner_engine(
        target_url="https://app.example.com/",
        config_overrides={
            "sast_languages": ["python"],
            "scan_timeout": 700,
            "dast_rate_limit": 4.5,
        },
    )
    second = engine_module.create_scanner_engine(
        target_url="https://other.example.com/",
        config_overrides=None,
    )

    assert first is not base_engine
    assert second is not base_engine
    assert first is not second
    assert first.config is not original_config
    assert first.config is not second.config
    assert first.config.dast_target_allowlist == ["https://app.example.com/"]
    assert second.config.dast_target_allowlist == [
        "https://other.example.com/"
    ]
    assert first.config.sast_languages == ["python"]
    assert first.config.scan_timeout == 700
    assert first.config.dast_rate_limit == 4.5
    assert first.config.lynis_host_audit is False
    assert second.config.lynis_host_audit is False
    assert first.config.enabled_scanners == []
    assert first.config.disabled_scanners == []

    # Mutating one task's engine must not leak into the singleton or peers.
    first.config.sast_languages.append("ruby")
    assert second.config.sast_languages == ["python"]
    assert original_config.sast_languages == ["python"]
    assert original_config.dast_target_allowlist == [
        "https://base.example.com"
    ]
    assert original_config.lynis_host_audit is True
    assert original_config.scan_timeout == 1800
    assert base_engine.config.scan_timeout == 1800


def test_create_scanner_engine_without_target_gets_empty_allowlist(base_engine):
    engine = engine_module.create_scanner_engine(target_url=None)
    assert engine.config.dast_target_allowlist == []
    assert engine.config.lynis_host_audit is False


@pytest.mark.asyncio
async def test_comprehensive_route_rejects_missing_authorization_and_bad_config():
    background = BackgroundTasks()
    with pytest.raises(HTTPException) as auth_error:
        await scans.comprehensive_scan(
            ComprehensiveScanRequest(
                repository_url="https://github.com/acme/app",
                target_url="https://app.example.com",
                dast_authorized=False,
            ),
            background,
            current_user=_user(),
        )
    assert auth_error.value.status_code == 403

    with pytest.raises(HTTPException) as config_error:
        await scans.comprehensive_scan(
            ComprehensiveScanRequest(
                repository_url="https://github.com/acme/app",
                config={"dast_target_allowlist": ["https://evil.example.com"]},
            ),
            background,
            current_user=_user(),
        )
    assert config_error.value.status_code == 422
    assert background.tasks == []


@pytest.mark.asyncio
async def test_comprehensive_route_queues_async_task_function():
    background = BackgroundTasks()
    fake_task = AsyncMock()
    with patch.object(
        scans, "start_comprehensive_scan_task", new=fake_task
    ) as mocked_task:
        response = await scans.comprehensive_scan(
            ComprehensiveScanRequest(
                repository_url="https://github.com/acme/app",
                target_url="https://app.example.com",
                dast_authorized=True,
                config={"scan_timeout": 900, "sast_languages": ["python"]},
            ),
            background,
            current_user=_user(),
        )
        assert response.success is True
        assert len(background.tasks) == 1
        task = background.tasks[0]
        assert task.func is mocked_task
        assert task.args == (
            "https://github.com/acme/app",
            "https://app.example.com/",
            {"scan_timeout": 900, "sast_languages": ["python"]},
            "user-1",
        )
        await background()
        fake_task.assert_awaited_once_with(
            "https://github.com/acme/app",
            "https://app.example.com/",
            {"scan_timeout": 900, "sast_languages": ["python"]},
            "user-1",
        )


@pytest.mark.asyncio
async def test_dast_route_enforces_authorization_and_queues_async_task():
    background = BackgroundTasks()
    with pytest.raises(HTTPException) as error:
        await scans.dast_scan(
            DASTScanRequest(target_url="https://app.example.com"),
            background,
            current_user=_user(),
        )
    assert error.value.status_code == 403
    assert background.tasks == []

    background = BackgroundTasks()
    fake_task = AsyncMock()
    with patch.object(scans, "start_dast_scan_task", new=fake_task):
        response = await scans.dast_scan(
            DASTScanRequest(
                target_url="https://app.example.com",
                dast_authorized=True,
            ),
            background,
            current_user=_user(),
        )
        assert response.success is True
        assert len(background.tasks) == 1
        await background()
        fake_task.assert_awaited_once_with(
            "https://app.example.com/", "user-1"
        )


@pytest.mark.asyncio
async def test_sast_and_iac_routes_validate_override_lists():
    background = BackgroundTasks()
    with pytest.raises(HTTPException) as sast_error:
        await scans.sast_scan(
            SASTScanRequest(
                repository_url="https://github.com/acme/app",
                languages=["python", ""],
            ),
            background,
            current_user=_user(),
        )
    assert sast_error.value.status_code == 422
    assert background.tasks == []

    with pytest.raises(HTTPException) as iac_error:
        await scans.iac_scan(
            IaCScanRequest(
                repository_url="https://github.com/acme/app",
                frameworks=["terraform\nmalicious"],
            ),
            background,
            current_user=_user(),
        )
    assert iac_error.value.status_code == 422
    assert background.tasks == []

    fake_sast = AsyncMock()
    fake_iac = AsyncMock()
    with (
        patch.object(scans, "start_sast_scan_task", new=fake_sast),
        patch.object(scans, "start_iac_scan_task", new=fake_iac),
    ):
        await scans.sast_scan(
            SASTScanRequest(
                repository_url="https://github.com/acme/app",
                languages=["python"],
            ),
            background,
            current_user=_user(),
        )
        await scans.iac_scan(
            IaCScanRequest(
                repository_url="https://github.com/acme/app",
                frameworks=["terraform"],
            ),
            background,
            current_user=_user(),
        )
        assert len(background.tasks) == 2
        await background()
        fake_sast.assert_awaited_once_with(
            "https://github.com/acme/app", ["python"], "user-1"
        )
        fake_iac.assert_awaited_once_with(
            "https://github.com/acme/app", ["terraform"], "user-1"
        )
