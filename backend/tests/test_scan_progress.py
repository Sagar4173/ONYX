"""
Live scan progress tests: phase progress callback, webhook-path progress wiring,
and the in-memory scan console log.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from routes.webhook import processor
from routes.webhook.processor import add_scan_log, get_scan_log
from services.scanning.workflow.enhanced import EnhancedScanningWorkflow


def _workflow_instance():
    workflow = EnhancedScanningWorkflow.__new__(EnhancedScanningWorkflow)
    workflow.notification_service = MagicMock()
    workflow.notification_service.send_scan_notification = AsyncMock()
    return workflow


class TestScanLogStore:
    def test_add_and_get_round_trip(self):
        add_scan_log("s-1", "INFO", "hello")
        add_scan_log("s-1", "SCAN", "world")
        lines = get_scan_log("s-1")
        assert len(lines) == 2
        assert lines[0]["level"] == "INFO"
        assert lines[0]["message"] == "hello"
        assert lines[1]["level"] == "SCAN"
        assert "timestamp" in lines[0]

    def test_unknown_scan_returns_empty(self):
        assert get_scan_log("does-not-exist") == []

    def test_log_is_bounded(self):
        for i in range(processor.MAX_SCAN_LOG_LINES + 50):
            add_scan_log("s-big", "INFO", f"line-{i}")
        assert len(get_scan_log("s-big")) == processor.MAX_SCAN_LOG_LINES


class TestProgressCallback:
    @pytest.fixture(autouse=True)
    def _patch_workflow_internals(self):
        workflow = _workflow_instance()
        with (
            patch.object(workflow, "_analyze_repository_context", new=AsyncMock(return_value={})),
            patch.object(workflow, "_execute_security_scans", new=AsyncMock(return_value=[])),
            patch.object(workflow, "_generate_comprehensive_ai_analysis", new=AsyncMock(return_value=None)),
            patch.object(workflow, "_process_vulnerabilities", new=AsyncMock()),
            patch.object(workflow, "_analyze_compliance", new=AsyncMock(return_value=None)),
            patch(
                "services.scanning.secrets.secret_history_service.SecretHistoryService",
            ) as secret_cls,
        ):
            secret_cls.return_value.update_from_scan = AsyncMock()
            yield workflow

    @pytest.fixture
    def scan_report(self):
        from models.report import ScanReport

        report = ScanReport.model_construct(
            project_name="blogverse",
            scan_id="scan-progress-1",
            status="pending",
            scan_results=[],
            total_findings=0,
            metadata={},
        )
        object.__setattr__(report, "save", AsyncMock())
        return report

    async def test_callback_reports_each_phase_ascending(self, scan_report, tmp_path):
        calls = []

        async def callback(pct, message):
            calls.append((pct, message))

        workflow = _workflow_instance()
        with (
            patch.object(workflow, "_analyze_repository_context", new=AsyncMock(return_value={})),
            patch.object(workflow, "_execute_security_scans", new=AsyncMock(return_value=[])),
            patch.object(workflow, "_generate_comprehensive_ai_analysis", new=AsyncMock(return_value=None)),
            patch.object(workflow, "_process_vulnerabilities", new=AsyncMock()),
            patch.object(workflow, "_analyze_compliance", new=AsyncMock(return_value=None)),
            patch(
                "services.scanning.secrets.secret_history_service.SecretHistoryService",
            ) as secret_cls,
        ):
            secret_cls.return_value.update_from_scan = AsyncMock()
            await workflow.execute_comprehensive_scan(
                scan_report=scan_report,
                repository_path=str(tmp_path / "repo"),
                progress_callback=callback,
            )

        percentages = [pct for pct, _ in calls]
        assert percentages == sorted(percentages)
        assert percentages[0] == 10
        assert percentages[-1] == 100
        assert calls[-1][1] == "Scan complete"
        assert scan_report.status == "completed"

    async def test_callback_failure_does_not_abort_scan(self, scan_report, tmp_path):
        async def broken_callback(pct, message):
            raise RuntimeError("console down")

        workflow = _workflow_instance()
        with (
            patch.object(workflow, "_analyze_repository_context", new=AsyncMock(return_value={})),
            patch.object(workflow, "_execute_security_scans", new=AsyncMock(return_value=[])),
            patch.object(workflow, "_generate_comprehensive_ai_analysis", new=AsyncMock(return_value=None)),
            patch.object(workflow, "_process_vulnerabilities", new=AsyncMock()),
            patch.object(workflow, "_analyze_compliance", new=AsyncMock(return_value=None)),
            patch(
                "services.scanning.secrets.secret_history_service.SecretHistoryService",
            ) as secret_cls,
        ):
            secret_cls.return_value.update_from_scan = AsyncMock()
            result = await workflow.execute_comprehensive_scan(
                scan_report=scan_report,
                repository_path=str(tmp_path / "repo"),
                progress_callback=broken_callback,
            )

        assert result.status == "completed"



