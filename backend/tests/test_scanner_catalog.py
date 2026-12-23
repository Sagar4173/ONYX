"""Tests for the shared canonical scanner catalog and health detection."""
from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.scanning import scanner_catalog

EXPECTED_SCANNERS = (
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
)


def test_canonical_scanners_match_cli_full_profile():
    from onyx_cli.scan import FULL_SCANNERS

    assert scanner_catalog.CANONICAL_SCANNERS == tuple(FULL_SCANNERS)
    assert scanner_catalog.CANONICAL_SCANNERS == EXPECTED_SCANNERS
    assert len(scanner_catalog.CANONICAL_SCANNERS) == 14


@pytest.mark.asyncio
async def test_builtin_scanners_available_without_external_tools(monkeypatch):
    monkeypatch.setattr(
        scanner_catalog, "_locate_executable", lambda name, settings_obj: None
    )

    results = await scanner_catalog.collect_scanner_health(
        settings_obj=SimpleNamespace(), check_versions=False
    )

    assert list(results) == list(EXPECTED_SCANNERS)
    for name in ("ai-app", "dependency-governance"):
        item = results[name]
        assert item["status"] == "available"
        assert item["state"] == "active"
        assert item["enabled"] is True
        assert item["installed"] is True
        assert item["builtin"] is True
        assert item["reason"] is None


@pytest.mark.asyncio
async def test_disabled_scanner_reports_disabled_even_when_installed(monkeypatch):
    monkeypatch.setattr(
        scanner_catalog,
        "_locate_executable",
        lambda name, settings_obj: "/usr/local/bin/trivy"
        if name == "trivy"
        else None,
    )

    results = await scanner_catalog.collect_scanner_health(
        settings_obj=SimpleNamespace(enable_trivy=False), check_versions=False
    )

    item = results["trivy"]
    assert item["status"] == "disabled"
    assert item["state"] == "disabled"
    assert item["enabled"] is False
    assert item["installed"] is True
    assert item["builtin"] is False
    assert item["reason"] == "disabled by configuration"
    assert "error" not in item


@pytest.mark.asyncio
async def test_enabled_missing_binary_reports_not_installed(monkeypatch):
    monkeypatch.setattr(
        scanner_catalog, "_locate_executable", lambda name, settings_obj: None
    )

    results = await scanner_catalog.collect_scanner_health(
        settings_obj=SimpleNamespace(enable_trivy=True), check_versions=False
    )

    item = results["trivy"]
    assert item["status"] == "not_installed"
    assert item["state"] == "missing"
    assert item["enabled"] is True
    assert item["installed"] is False
    assert item["builtin"] is False
    assert "PATH" in item["reason"]
    assert item["error"] == "Scanner not found in PATH"


@pytest.mark.asyncio
async def test_detect_secrets_uses_python_module_detection(monkeypatch):
    monkeypatch.setattr(
        scanner_catalog.importlib.util,
        "find_spec",
        lambda name: object() if name == "detect_secrets" else None,
    )
    monkeypatch.setattr(
        scanner_catalog, "_locate_executable", lambda name, settings_obj: None
    )

    results = await scanner_catalog.collect_scanner_health(
        settings_obj=SimpleNamespace(), check_versions=False
    )

    item = results["detect-secrets"]
    assert item["status"] == "available"
    assert item["state"] == "active"
    assert item["enabled"] is True
    assert item["installed"] is True
    assert item["builtin"] is False
    assert item["reason"] is None


@pytest.mark.asyncio
async def test_detect_secrets_missing_module_reports_not_installed(monkeypatch):
    monkeypatch.setattr(
        scanner_catalog.importlib.util, "find_spec", lambda name: None
    )
    monkeypatch.setattr(
        scanner_catalog, "_locate_executable", lambda name, settings_obj: None
    )

    results = await scanner_catalog.collect_scanner_health(
        settings_obj=SimpleNamespace(), check_versions=False
    )

    item = results["detect-secrets"]
    assert item["status"] == "not_installed"
    assert item["state"] == "missing"
    assert item["enabled"] is True
    assert item["installed"] is False
    assert item["reason"] == "Python module not installed"


@pytest.mark.asyncio
async def test_version_check_parses_version(monkeypatch):
    monkeypatch.setattr(
        scanner_catalog,
        "_locate_executable",
        lambda name, settings_obj: "/opt/semgrep" if name == "semgrep" else None,
    )
    process = MagicMock()
    process.returncode = 0
    process.communicate = AsyncMock(return_value=(b"Semgrep 1.182.1\n", b""))

    with patch(
        "asyncio.create_subprocess_exec",
        new_callable=AsyncMock,
        return_value=process,
    ) as spawn:
        results = await scanner_catalog.collect_scanner_health(
            settings_obj=SimpleNamespace(enable_semgrep=True),
            check_versions=True,
        )

    item = results["semgrep"]
    assert item["status"] == "available"
    assert item["state"] == "active"
    assert item["installed"] is True
    assert item["version"] == "1.182.1"
    assert item["reason"] is None
    assert spawn.await_args.args[0] == "/opt/semgrep"


@pytest.mark.asyncio
async def test_version_check_failure_hides_secret_text(monkeypatch, caplog):
    monkeypatch.setattr(
        scanner_catalog,
        "_locate_executable",
        lambda name, settings_obj: "/opt/semgrep" if name == "semgrep" else None,
    )

    with caplog.at_level(logging.WARNING):
        with patch(
            "asyncio.create_subprocess_exec",
            side_effect=RuntimeError("token=super-secret /home/user/project"),
        ):
            results = await scanner_catalog.collect_scanner_health(
                settings_obj=SimpleNamespace(enable_semgrep=True),
                check_versions=True,
            )

    item = results["semgrep"]
    assert item["status"] == "error"
    assert item["state"] == "error"
    assert item["installed"] is True
    assert item["error"] == "Check failed"
    assert item["reason"] == "health check failed"
    assert "super-secret" not in str(item)
    assert "super-secret" not in caplog.text


@pytest.mark.asyncio
async def test_version_check_timeout_reports_unavailable(monkeypatch):
    monkeypatch.setattr(
        scanner_catalog,
        "_locate_executable",
        lambda name, settings_obj: "/opt/semgrep" if name == "semgrep" else None,
    )
    process = MagicMock()
    process.returncode = None
    process.communicate = AsyncMock(side_effect=asyncio.TimeoutError)
    process.kill = MagicMock()
    process.wait = AsyncMock()

    with patch(
        "asyncio.create_subprocess_exec",
        new_callable=AsyncMock,
        return_value=process,
    ):
        results = await scanner_catalog.collect_scanner_health(
            settings_obj=SimpleNamespace(enable_semgrep=True),
            check_versions=True,
        )

    item = results["semgrep"]
    assert item["status"] == "unavailable"
    assert item["state"] == "unavailable"
    assert item["error"] == "Timeout"
    assert item["reason"] == "version check timed out"


def test_summarize_scanner_health_excludes_disabled_scanners():
    available = list(EXPECTED_SCANNERS[:9])
    disabled = list(EXPECTED_SCANNERS[9:])
    results = {
        name: {
            "status": "available" if name in available else "disabled",
            "state": "active" if name in available else "disabled",
            "enabled": name in available,
            "installed": True,
            "builtin": name in ("ai-app", "dependency-governance"),
            "version": "1.0.0",
            "reason": None if name in available else "disabled by configuration",
        }
        for name in EXPECTED_SCANNERS
    }

    summary = scanner_catalog.summarize_scanner_health(results)

    assert summary == {
        "total_count": 14,
        "enabled_count": 9,
        "disabled_count": 5,
        "available_count": 9,
        "overall_status": "healthy",
    }


def test_summarize_scanner_health_degrades_when_enabled_scanner_is_missing():
    disabled = {"checkov", "codeql", "lynis", "nuclei", "zap"}
    results = {
        name: {
            "status": "available",
            "state": "active",
            "enabled": True,
            "installed": True,
            "builtin": name in ("ai-app", "dependency-governance"),
            "version": "1.0.0",
            "reason": None,
        }
        for name in EXPECTED_SCANNERS
    }
    for name in disabled:
        results[name] = {
            "status": "disabled",
            "state": "disabled",
            "enabled": False,
            "installed": False,
            "builtin": False,
            "version": "N/A",
            "reason": "disabled by configuration",
        }
    results["semgrep"] = {
        "status": "not_installed",
        "state": "missing",
        "enabled": True,
        "installed": False,
        "builtin": False,
        "version": "N/A",
        "reason": "executable not found in PATH",
        "error": "Scanner not found in PATH",
    }

    summary = scanner_catalog.summarize_scanner_health(results)

    assert summary["enabled_count"] == 9
    assert summary["available_count"] == 8
    assert summary["disabled_count"] == 5
    assert summary["overall_status"] == "degraded"
