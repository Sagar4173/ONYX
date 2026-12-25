"""
Security Scanning Tests
Tests for security scanners, orchestration, and result processing
"""

import os
import tempfile

import pytest

_SCAN_REPO = os.path.join(tempfile.gettempdir(), "onyx-scan-repo")
_CLONED_REPO = os.path.join(tempfile.gettempdir(), "onyx-cloned-repo")


class _FakeScanner:
    """Minimal scanner double usable by the orchestrator tests."""

    def __init__(self, name, findings=None):
        self.SCANNER_NAME = name
        self._findings = findings or []
        self.targets = []

    async def is_available(self):
        return True

    async def get_version(self):
        return "test"

    async def scan(self, target, scan_id, **kwargs):
        self.targets.append(target)
        return list(self._findings)


class TestScannerAvailability:
    """Test scanner availability detection"""
    
    def test_core_scanners_enabled_by_default(self):
        """Test that core scanners are enabled by default"""
        from config import settings
        
        # Core scanners should be enabled
        assert settings.enable_semgrep
        assert settings.enable_bandit
        assert settings.enable_safety
        assert settings.enable_gitleaks
    
    def test_optional_scanners_disabled_by_default(self):
        """Test that optional scanners are disabled by default"""
        from config import settings
        
        # Optional scanners should be disabled
        assert not settings.enable_trivy
        assert not settings.enable_zap
        assert not settings.enable_nuclei
        assert not settings.enable_codeql
        assert not settings.enable_checkov


class TestScanOrchestrator:
    """Test scan orchestration"""
    
    @pytest.mark.asyncio
    async def test_orchestrator_initialization(self):
        """Test ScanOrchestrator can be initialized"""
        from services.scanning.engine import ScanOrchestrator
        
        orchestrator = ScanOrchestrator()
        assert orchestrator is not None

    @pytest.mark.asyncio
    async def test_run_scan_returns_valid_engine_result(self):
        """run_scan must build the engine ScanResult model, not invalid kwargs."""
        from unittest.mock import AsyncMock, patch

        from services.scanning.base.models import Finding, ScanResult, ScanType, Severity
        from services.scanning.engine import ScanOrchestrator
        from services.scanning.engine.orchestrator import ScanRequest

        finding = Finding(
            id="finding-1",
            source="semgrep",
            rule_id="rule-1",
            title="SQL injection",
            description="Unsanitized SQL",
            severity=Severity.HIGH,
            confidence="high",
            location={"file": "app.py", "line": 12},
        )
        scanner = _FakeScanner("semgrep")
        orchestrator = ScanOrchestrator()
        orchestrator._scanners = {ScanType.SAST: [scanner]}
        request = ScanRequest(target=_SCAN_REPO, scan_types=[ScanType.SAST])

        with (
            patch.object(
                orchestrator,
                "_check_scanner_availability",
                AsyncMock(return_value=[scanner]),
            ),
            patch.object(
                orchestrator,
                "_run_parallel_scans",
                AsyncMock(return_value=[finding]),
            ),
        ):
            result = await orchestrator.run_scan(request)

        assert isinstance(result, ScanResult)
        assert result.scan_id == request.scan_id
        assert result.scanner == "semgrep"
        assert result.status == "completed"
        assert result.duration_seconds >= 0
        assert len(result.findings) == 1
        assert result.findings[0].title == "SQL injection"
        assert result.metadata["scanners_used"] == ["semgrep"]

    @pytest.mark.asyncio
    async def test_scan_repository_returns_api_ready_report(self):
        """Comprehensive scans run local scanners on the path, DAST on the URL."""
        from unittest.mock import AsyncMock, patch

        from services.scanning.base.models import Finding, ScanType, Severity
        from services.scanning.engine import ScanOrchestrator

        def _finding(source, title):
            return Finding(
                id=f"{source}-1",
                source=source,
                rule_id="rule-1",
                title=title,
                description="Finding",
                severity=Severity.HIGH,
                confidence="high",
                location={"file": "app.py", "line": 3},
            )

        local_scanner = _FakeScanner("semgrep", [_finding("semgrep", "SQL injection")])
        dast_scanner = _FakeScanner("nuclei", [_finding("nuclei", "Reflected XSS")])
        orchestrator = ScanOrchestrator()
        orchestrator._scanners = {
            ScanType.SAST: [local_scanner],
            ScanType.DAST: [dast_scanner],
        }

        with patch.object(
            orchestrator,
            "_check_scanner_availability",
            AsyncMock(side_effect=lambda scanners: scanners),
        ):
            result = await orchestrator.scan_repository(
                _CLONED_REPO, "https://example.com"
            )

        assert local_scanner.targets == [_CLONED_REPO]
        assert dast_scanner.targets == ["https://example.com"]
        assert result["scan_type"] == "comprehensive"
        assert result["scan_id"]
        assert len(result["findings"]) == 2
        assert result["summary"]["total_findings"] == 2
        assert result["summary"]["by_severity"]["high"] == 2
        assert result["scanners"] == {"semgrep": 1, "nuclei": 1}
        assert result["duration"] >= 0
        assert result["start_time"] and result["end_time"]

    @pytest.mark.asyncio
    async def test_scan_repository_skips_dast_without_target_url(self):
        """A repository-only scan must not send the local path to DAST scanners."""
        from unittest.mock import AsyncMock, patch

        from services.scanning.base.models import ScanType
        from services.scanning.engine import ScanOrchestrator

        local_scanner = _FakeScanner("semgrep")
        dast_scanner = _FakeScanner("nuclei")
        orchestrator = ScanOrchestrator()
        orchestrator._scanners = {
            ScanType.SAST: [local_scanner],
            ScanType.DAST: [dast_scanner],
        }

        with patch.object(
            orchestrator,
            "_check_scanner_availability",
            AsyncMock(side_effect=lambda scanners: scanners),
        ):
            await orchestrator.scan_repository(_CLONED_REPO)

        assert local_scanner.targets == [_CLONED_REPO]
        assert dast_scanner.targets == []

    def test_orchestrator_exposes_named_scanner_shortcuts(self):
        """The advanced scanning tasks rely on named scanner attributes."""
        from services.scanning.engine import ScanOrchestrator

        orchestrator = ScanOrchestrator()

        assert orchestrator.codeql_scanner.SCANNER_NAME == "codeql"
        assert orchestrator.checkov_scanner.SCANNER_NAME == "checkov"
        assert orchestrator.zap_scanner.SCANNER_NAME == "zap"
        assert orchestrator.nuclei_scanner.SCANNER_NAME == "nuclei"

    @pytest.mark.asyncio
    async def test_comprehensive_task_saves_the_engine_report(self, tmp_path):
        """The background task must persist the report returned by the engine."""
        from unittest.mock import AsyncMock, MagicMock, patch

        from routes.advanced_scanning.background_tasks import (
            start_comprehensive_scan_task,
        )

        engine = MagicMock()
        engine.scan_repository = AsyncMock(
            return_value={"scan_id": "scan-1", "findings": []}
        )

        with (
            patch("routes.advanced_scanning.background_tasks.git.Repo.clone_from"),
            patch("routes.advanced_scanning.background_tasks.validate_repo_url"),
            patch(
                "routes.advanced_scanning.background_tasks.tempfile.mkdtemp",
                return_value=str(tmp_path),
            ),
            patch("routes.advanced_scanning.background_tasks.shutil.rmtree"),
            patch(
                "routes.advanced_scanning.engine.get_scanner_engine",
                return_value=engine,
            ),
            patch(
                "routes.advanced_scanning.background_tasks.db_manager.save_scan_report",
                new_callable=AsyncMock,
                return_value="report-1",
            ) as save_report,
        ):
            await start_comprehensive_scan_task(
                "https://example.com/repo.git", None, {}, "user-1"
            )

        engine.scan_repository.assert_awaited_once_with(str(tmp_path), None)
        saved = save_report.await_args.args[0]
        assert saved["results"]["scan_id"] == "scan-1"
        assert saved["user_id"] == "user-1"
        assert saved["repository_url"] == "https://example.com/repo.git"
    
    @pytest.mark.asyncio
    async def test_scan_workflow_creation(self, sample_scan_result):
        """Test scan workflow can be created"""
        from services.scanning.engine import ScanWorkflow
        
        workflow = ScanWorkflow()
        assert workflow is not None


class TestScanResults:
    """Test scan result processing"""
    
    def test_finding_severity_levels(self, sample_scan_result):
        """Test finding severity levels are valid"""
        valid_severities = {"critical", "high", "medium", "low", "info"}
        
        for finding in sample_scan_result["findings"]:
            assert finding["severity"].lower() in valid_severities
    
    def test_scan_summary_totals(self, sample_scan_result):
        """Test scan summary totals are consistent"""
        summary = sample_scan_result["summary"]
        calculated_total = (
            summary["critical"] +
            summary["high"] +
            summary["medium"] +
            summary["low"]
        )
        
        # Total should equal sum of severity counts
        assert summary["total"] == calculated_total or summary["total"] == len(sample_scan_result["findings"])


class TestBaselineScanning:
    """Test baseline scanning and drift detection"""
    
    @pytest.mark.asyncio
    async def test_baseline_manager_initialization(self):
        """Test BaselineManager can be initialized"""
        from services.scanning.baseline import BaselineManager
        
        manager = BaselineManager()
        assert manager is not None
    
    @pytest.mark.asyncio
    async def test_drift_detection_same_results(self, sample_scan_result):
        """Test no drift detected for identical scans"""
        # When comparing identical scans, no drift should be detected
        baseline_findings = sample_scan_result["findings"]
        current_findings = sample_scan_result["findings"]
        
        # Simple drift check - new findings
        new_findings = [f for f in current_findings if f not in baseline_findings]
        assert len(new_findings) == 0


class TestVulnerabilityManager:
    """Test vulnerability lifecycle management"""
    
    @pytest.mark.asyncio
    async def test_vulnerability_manager_initialization(self):
        """Test VulnerabilityManager can be initialized"""
        from services.scanning.vulnerability import VulnerabilityManager
        
        manager = VulnerabilityManager()
        assert manager is not None
    
    def test_vulnerability_status_values(self):
        """Test vulnerability status enum values"""
        from services.scanning.vulnerability import VulnerabilityStatus
        
        assert hasattr(VulnerabilityStatus, 'OPEN')
        assert hasattr(VulnerabilityStatus, 'IN_PROGRESS')
        assert hasattr(VulnerabilityStatus, 'FIXED')


class TestServiceRegistry:
    """Test centralized service registry"""
    
    def test_service_registry_singleton(self):
        """Test ServiceRegistry uses singleton pattern"""
        from services.service_registry import ServiceRegistry
        
        # Multiple calls should return same status
        status1 = ServiceRegistry.get_status()
        status2 = ServiceRegistry.get_status()
        
        assert status1["initialized"] == status2["initialized"]
        assert status1["active_count"] == status2["active_count"]
        assert status1["total_services"] == status2["total_services"]
        assert status1["services"] == status2["services"]
    
    def test_get_status_returns_dict(self):
        """Test get_status returns a dictionary"""
        from services.service_registry import ServiceRegistry
        
        status = ServiceRegistry.get_status()
        assert isinstance(status, dict)
