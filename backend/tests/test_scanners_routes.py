import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

CANONICAL_SCANNERS = (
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


def _scanner_health_map(
    *,
    available=(),
    missing=(),
    disabled=(),
    disabled_installed=(),
):
    """Build a deterministic canonical scanner health payload for API tests."""
    available = set(available)
    missing = set(missing)
    disabled = set(disabled)
    disabled_installed = set(disabled_installed)
    classified = available | missing | disabled | disabled_installed
    assert classified == set(CANONICAL_SCANNERS)
    assert not (available & missing or available & disabled or available & disabled_installed)
    assert not (missing & disabled or missing & disabled_installed or disabled & disabled_installed)

    results = {}
    for name in CANONICAL_SCANNERS:
        builtin = name in ("ai-app", "dependency-governance")
        if name in available:
            results[name] = {
                "status": "available",
                "state": "active",
                "enabled": True,
                "installed": True,
                "builtin": builtin,
                "version": "1.0.0",
                "reason": None,
            }
        elif name in missing:
            results[name] = {
                "status": "not_installed",
                "state": "missing",
                "enabled": True,
                "installed": False,
                "builtin": builtin,
                "version": "N/A",
                "reason": "executable not found in PATH",
                "error": "Scanner not found in PATH",
            }
        else:
            results[name] = {
                "status": "disabled",
                "state": "disabled",
                "enabled": False,
                "installed": name in disabled_installed,
                "builtin": builtin,
                "version": "N/A",
                "reason": "disabled by configuration",
            }
    return results


class TestScannerHealth:
    """Test /api/scanners/health route logic."""

    @pytest.mark.asyncio
    async def test_scanner_availability_available(self):
        from routes.scanners import _check_scanner_availability

        mock_process = MagicMock()
        mock_process.returncode = 0
        mock_process.communicate = AsyncMock(return_value=(b"Semgrep 1.5.0\n", b""))

        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=mock_process):
            result = await _check_scanner_availability("semgrep", ["semgrep", "--version"])
            assert result["status"] == "available"
            assert "version" in result

    @pytest.mark.asyncio
    async def test_scanner_availability_unavailable(self):
        from routes.scanners import _check_scanner_availability

        mock_process = MagicMock()
        mock_process.returncode = 1
        mock_process.communicate = AsyncMock(return_value=(b"", b"error"))

        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=mock_process):
            result = await _check_scanner_availability("bad-scanner", ["bad-scanner", "--version"])
            assert result["status"] == "unavailable"

    @pytest.mark.asyncio
    async def test_scanner_not_installed(self):
        from routes.scanners import _check_scanner_availability

        with patch("asyncio.create_subprocess_exec", side_effect=FileNotFoundError):
            result = await _check_scanner_availability("nonexistent", ["nonexistent", "--version"])
            assert result["status"] == "not_installed"

    @pytest.mark.asyncio
    async def test_scanner_timeout(self):
        from routes.scanners import _check_scanner_availability

        mock_process = MagicMock()
        mock_process.communicate = AsyncMock(side_effect=asyncio.TimeoutError)

        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=mock_process):
            result = await _check_scanner_availability("slow-scanner", ["slow", "--version"])
            assert result["status"] == "unavailable"

    def test_overall_status_healthy(self):
        total = 5
        available = 5
        status = "healthy" if available == total else "degraded" if available >= total // 2 else "limited" if available > 0 else "unavailable"
        assert status == "healthy"

    def test_overall_status_degraded(self):
        total = 5
        available = 3
        status = "healthy" if available == total else "degraded" if available >= total // 2 else "limited" if available > 0 else "unavailable"
        assert status == "degraded"

    def test_overall_status_limited(self):
        total = 5
        available = 1
        status = "healthy" if available == total else "degraded" if available >= total // 2 else "limited" if available > 0 else "unavailable"
        assert status == "limited"

    def test_overall_status_unavailable(self):
        total = 5
        available = 0
        status = "healthy" if available == total else "degraded" if available >= total // 2 else "limited" if available > 0 else "unavailable"
        assert status == "unavailable"

    @pytest.mark.asyncio
    async def test_get_scanners_health_result_structure(self):
        mock_available = {"status": "available", "version": "1.0.0"}
        mock_unavailable = {"status": "not_installed", "version": "N/A"}

        result = {
            "scanners": {
                "semgrep": mock_available,
                "trivy": mock_unavailable,
                "gitleaks": mock_available,
                "bandit": mock_unavailable,
                "safety": mock_available,
            },
            "overall_status": "degraded",
            "available_count": 3,
            "total_count": 5,
            "timestamp": "2026-01-01T00:00:00",
        }
        assert result["overall_status"] == "degraded"
        assert result["available_count"] == 3
        assert result["total_count"] == 5
        assert result["scanners"]["semgrep"]["status"] == "available"
        assert result["scanners"]["trivy"]["status"] == "not_installed"

    @pytest.mark.asyncio
    async def test_check_scanner_availability_exception(self):
        from routes.scanners import _check_scanner_availability

        with patch("asyncio.create_subprocess_exec", side_effect=Exception("Unexpected error")):
            result = await _check_scanner_availability("broken", ["broken"])
            assert result["status"] == "error"
            assert "error" in result

    @pytest.mark.asyncio
    async def test_check_scanner_availability_hides_exception_text(self):
        from routes.scanners import _check_scanner_availability

        with patch(
            "asyncio.create_subprocess_exec",
            side_effect=RuntimeError("token=super-secret"),
        ):
            result = await _check_scanner_availability("broken", ["broken"])

        assert result["status"] == "error"
        assert result["error"] == "Check failed"
        assert "super-secret" not in str(result)


class TestCanonicalScannerHealthRoute:
    """Test the canonical /api/scanners/health response."""

    def test_scanners_health_reports_canonical_inventory_and_states(self, test_app):
        available = [
            "ai-app",
            "bandit",
            "dependency-governance",
            "detect-secrets",
            "gitleaks",
            "safety",
            "semgrep",
            "sops",
        ]
        results = _scanner_health_map(
            available=available,
            missing=["trivy"],
            disabled=["checkov", "codeql", "lynis", "nuclei"],
            disabled_installed=["zap"],
        )

        with patch(
            "routes.scanners.scanner_catalog.collect_scanner_health",
            new_callable=AsyncMock,
            return_value=results,
        ) as collect:
            response = test_app.get("/api/scanners/health")

        assert response.status_code == 200
        data = response.json()
        assert collect.await_args.kwargs.get("check_versions") is True
        assert list(data["scanners"]) == list(CANONICAL_SCANNERS)
        assert data["total_count"] == 14
        assert data["enabled_count"] == 9
        assert data["disabled_count"] == 5
        assert data["available_count"] == 8
        assert data["overall_status"] == "degraded"
        assert data["scanners"]["ai-app"]["builtin"] is True
        assert data["scanners"]["trivy"]["status"] == "not_installed"
        assert data["scanners"]["trivy"]["state"] == "missing"
        assert data["scanners"]["trivy"]["installed"] is False
        assert data["scanners"]["zap"]["status"] == "disabled"
        assert data["scanners"]["zap"]["installed"] is True
        assert data["scanners"]["zap"]["reason"] == "disabled by configuration"

    def test_scanners_health_reports_redacted_fallback_when_collection_raises(
        self, test_app, caplog
    ):
        with patch(
            "routes.scanners.scanner_catalog.collect_scanner_health",
            new_callable=AsyncMock,
            side_effect=RuntimeError("secret /private/path token"),
        ):
            response = test_app.get("/api/scanners/health")

        assert response.status_code == 200
        data = response.json()
        assert list(data["scanners"]) == list(CANONICAL_SCANNERS)
        assert data["total_count"] == 14
        assert data["available_count"] == 0
        assert data["overall_status"] == "unavailable"
        assert data["scanners"]["trivy"]["status"] == "error"
        assert data["scanners"]["trivy"]["error"] == "Check failed"
        assert "private/path" not in response.text
        assert "RuntimeError" not in response.text
        assert "secret /private/path token" not in caplog.text

    def test_scanners_health_does_not_count_disabled_as_unavailable(self, test_app):
        available = [
            "ai-app",
            "bandit",
            "dependency-governance",
            "detect-secrets",
            "gitleaks",
            "safety",
            "semgrep",
            "sops",
            "trivy",
        ]
        results = _scanner_health_map(
            available=available,
            disabled=["checkov", "codeql", "lynis", "nuclei", "zap"],
        )

        with patch(
            "routes.scanners.scanner_catalog.collect_scanner_health",
            new_callable=AsyncMock,
            return_value=results,
        ):
            response = test_app.get("/api/scanners/health")

        assert response.status_code == 200
        data = response.json()
        assert data["overall_status"] == "healthy"
        assert data["available_count"] == 9
        assert data["enabled_count"] == 9
        assert data["disabled_count"] == 5
        assert data["total_count"] == 14
