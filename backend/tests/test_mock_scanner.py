"""Tests for deterministic E2E scanner selection."""
from tests.secret_fixtures import synthetic

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from config import settings
from models.report import GitMetadata, ScanStatus
from routes.webhook.schemas import ScanRequest
from services.scanning.scanners import (
    MockSecurityScanner,
    RealSecurityScanner,
    get_security_scanner,
)


class TestScanRequestValidation:
    def test_default_includes_dependency_scanning(self):
        request = ScanRequest(
            repository_url="https://github.com/onyx-e2e/demo-app.git"
        )

        assert request.scan_types == ["sast", "secrets", "dependency"]

    def test_unsupported_only_categories_are_rejected(self):
        with pytest.raises(ValueError, match="Unsupported repository scan types"):
            ScanRequest(
                repository_url="https://github.com/onyx-e2e/demo-app.git",
                scan_types=["container"],
            )

    def test_mixed_categories_keep_supported_and_unsupported_for_metadata(self):
        request = ScanRequest(
            repository_url="https://github.com/onyx-e2e/demo-app.git",
            scan_types=["sast", "container"],
        )

        assert request.scan_types == ["sast", "container"]


class TestScanStageProgress:
    def test_reports_only_selected_stages(self):
        from routes.webhook.scan_operations import _scan_stage_progress

        progress = _scan_stage_progress(["secrets"])

        assert [label for _, _, label in progress] == ["Secrets Detection"]
        assert progress[0][0] == 20

    def test_reports_stages_in_execution_order(self):
        from routes.webhook.scan_operations import _scan_stage_progress

        progress = _scan_stage_progress(["dependency", "sast"])

        assert [label for _, _, label in progress] == [
            "SAST Analysis",
            "Dependency Analysis",
        ]
        assert [percent for percent, _, _ in progress] == [20, 35]


class TestMockScanner:
    async def test_results_are_deterministic(self):
        scanner = MockSecurityScanner()

        first = await scanner.scan_repository(
            "https://github.com/onyx-e2e/demo-app.git", "main"
        )
        second = await scanner.scan_repository(
            "https://github.com/onyx-e2e/demo-app.git", "main"
        )

        assert first == second
        assert first["total_findings"] == 3
        assert first["findings_by_severity"] == {
            "critical": 1,
            "high": 1,
            "medium": 0,
            "low": 1,
            "info": 0,
        }
        assert first["repository_metadata"]["commit_hash"] == "mock-e2e-commit"

    async def test_findings_expose_fields_used_by_scan_processing(self):
        result = await MockSecurityScanner().scan_repository(
            "https://github.com/onyx-e2e/demo-app.git"
        )

        required_keys = {
            "scanner",
            "rule_id",
            "title",
            "description",
            "severity",
            "file_path",
            "line_number",
        }
        for finding in result["detailed_findings"]:
            assert required_keys <= finding.keys()

    async def test_selected_categories_filter_mock_findings(self):
        result = await MockSecurityScanner().scan_repository(
            "https://github.com/onyx-e2e/demo-app.git",
            "main",
            scan_types=["secrets"],
        )

        assert result["total_findings"] == 1
        assert [f["scanner"] for f in result["detailed_findings"]] == [
            "detect-secrets"
        ]
        assert result["findings_by_severity"]["high"] == 1
        assert result["scan_metadata"]["scan_types"] == ["secrets"]

    async def test_unsupported_categories_are_rejected(self):
        with pytest.raises(ValueError, match="not supported by the repository"):
            await MockSecurityScanner().scan_repository(
                "https://github.com/onyx-e2e/demo-app.git",
                "main",
                scan_types=["container"],
            )

    async def test_ignores_access_token_without_changing_or_echoing_results(self):
        scanner = MockSecurityScanner()
        token = synthetic('ghp_m', 'ock_s', 'ecret')
        baseline = await scanner.scan_repository(
            "https://github.com/onyx-e2e/demo-app.git", "main"
        )

        result = await scanner.scan_repository(
            "https://github.com/onyx-e2e/demo-app.git",
            "main",
            access_token=token,
        )

        assert result == baseline
        assert token not in repr(result)


class TestScannerFactory:
    def test_returns_real_scanner_by_default(self):
        with patch.object(settings, "use_mock_scanners", False):
            assert isinstance(get_security_scanner(), RealSecurityScanner)

    def test_returns_mock_scanner_when_enabled(self):
        with (
            patch.object(settings, "use_mock_scanners", True),
            patch.object(settings, "environment", "test"),
        ):
            assert isinstance(get_security_scanner(), MockSecurityScanner)

    def test_refuses_mock_scanner_in_production(self):
        with (
            patch.object(settings, "use_mock_scanners", True),
            patch.object(settings, "environment", "production"),
        ):
            with pytest.raises(RuntimeError, match="must not be enabled"):
                get_security_scanner()


class TestScanTimeout:
    async def test_slow_scan_raises_a_clear_timeout(self):
        from routes.webhook import scan_operations

        scanner = MagicMock()

        async def slow_scan(**_kwargs):
            await asyncio.sleep(5)

        scanner.scan_repository = slow_scan

        with pytest.raises(RuntimeError, match="timed out"):
            await scan_operations._scan_with_timeout(
                scanner,
                "https://github.com/onyx-e2e/demo-app.git",
                "main",
                timeout_seconds=0.01,
            )

    async def test_scan_without_a_timeout_is_awaited_directly(self):
        from routes.webhook import scan_operations

        scanner = MagicMock()
        scanner.scan_repository = AsyncMock(return_value={"total_findings": 0})

        result = await scan_operations._scan_with_timeout(
            scanner,
            "https://github.com/onyx-e2e/demo-app.git",
            "main",
            timeout_seconds=None,
        )

        assert result == {"total_findings": 0}

    async def test_scan_types_are_forwarded_to_the_scanner(self):
        from routes.webhook import scan_operations

        scanner = MagicMock()
        scanner.scan_repository = AsyncMock(return_value={"total_findings": 0})

        await scan_operations._scan_with_timeout(
            scanner,
            "https://github.com/onyx-e2e/demo-app.git",
            "main",
            timeout_seconds=None,
            scan_types=["secrets"],
        )

        scanner.scan_repository.assert_awaited_once_with(
            repository_url="https://github.com/onyx-e2e/demo-app.git",
            branch="main",
            scan_types=["secrets"],
        )


class _ReportQuery:
    """Minimal stand-in for Beanie's awaitable find_one() wrapper."""

    def __init__(self, report):
        self.report = report

    def __await__(self):
        async def _resolve():
            return self.report

        return _resolve().__await__()

    async def update(self, *_args, **_kwargs):
        return None


class TestMockScanPipeline:
    async def test_mock_scan_targets_owner_and_skips_ai(self):
        from routes.webhook import scan_operations

        scanner = MagicMock()
        scanner.scan_repository = AsyncMock(
            return_value=await MockSecurityScanner().scan_repository(
                "https://github.com/onyx-e2e/demo-app.git"
            )
        )

        report = MagicMock()
        report.user_id = "user-1"
        report.update = AsyncMock()

        scan_report_cls = MagicMock()
        scan_report_cls.find_one = MagicMock(
            side_effect=lambda *_args: _ReportQuery(report)
        )

        ws = MagicMock()
        ws.notify_scan_started = AsyncMock()
        ws.notify_scan_progress = AsyncMock()
        ws.notify_scan_completed = AsyncMock()
        ws.notify_scan_failed = AsyncMock()
        ws.notify_critical_vulnerability = AsyncMock()

        project_service = MagicMock()
        project_service.update_project_from_scan = AsyncMock(return_value=None)

        notification_service = MagicMock()
        notification_service.send_scan_completed = AsyncMock()

        scan_request = ScanRequest(
            repository_url="https://github.com/onyx-e2e/demo-app.git",
            branch="main",
            project_id="project-1",
        )
        git_metadata = GitMetadata(
            repository_url="https://github.com/onyx-e2e/demo-app.git",
            branch="main",
            commit_hash="pending",
            commit_message="Manual scan initiated",
            commit_author="Manual Scan",
            event_type="manual_scan",
        )

        with (
            patch.object(settings, "use_mock_scanners", True),
            patch.object(settings, "environment", "test"),
            patch.object(
                scan_operations,
                "get_security_scanner",
                return_value=scanner,
            ),
            patch.object(scan_operations, "ScanReport", scan_report_cls),
            patch.object(scan_operations, "ws_manager", ws),
            patch.object(scan_operations, "project_service", project_service),
            patch.object(
                scan_operations,
                "enrich_detailed_findings",
                new_callable=AsyncMock,
            ) as enrich,
            patch.object(scan_operations, "schedule_post_scan_ai") as post_scan_ai,
            patch.object(scan_operations, "SecretHistoryService") as secret_history_cls,
            patch.object(
                scan_operations.ServiceRegistry,
                "get_threat_intelligence",
                return_value=None,
            ),
            patch(
                "services.compliance.compliance_analyzer.ComplianceAnalysisService"
            ) as compliance_cls,
            patch(
                "services.notifications.notification_service.NotificationService",
                return_value=notification_service,
            ),
        ):
            compliance_cls.return_value.analyze_scan_for_compliance = AsyncMock(
                return_value=None
            )
            secret_history_cls.return_value.update_from_scan = AsyncMock()
            await scan_operations.process_real_scan(
                "scan-mock-1", scan_request, git_metadata
            )

        scanner.scan_repository.assert_awaited_once()
        assert scanner.scan_repository.await_args.kwargs["scan_types"] == [
            "sast",
            "secrets",
            "dependency",
        ]
        ws.notify_scan_started.assert_awaited_once()
        started = ws.notify_scan_started.await_args
        assert started.args == ("scan-mock-1", "demo-app")
        assert started.kwargs["user_id"] == "user-1"
        assert started.kwargs["progress"] == 5
        assert started.kwargs["scan_state"]["phase"] == "initializing"
        ws.notify_scan_completed.assert_awaited_once()
        assert ws.notify_scan_completed.await_args.kwargs["user_id"] == "user-1"
        enrich.assert_not_awaited()
        post_scan_ai.assert_not_called()
        secret_history_cls.return_value.update_from_scan.assert_awaited_once_with(report)

    async def test_cancelled_scan_does_not_run_scanner(self):
        from routes.webhook import scan_operations

        scanner = MagicMock()
        scanner.scan_repository = AsyncMock()

        report = MagicMock()
        report.user_id = "user-1"
        scan_report_cls = MagicMock()
        scan_report_cls.find_one = MagicMock(
            side_effect=lambda *_args: _ReportQuery(report)
        )

        ws = MagicMock()
        ws.notify_scan_started = AsyncMock()
        ws.notify_scan_progress = AsyncMock()
        ws.notify_scan_completed = AsyncMock()
        ws.notify_scan_failed = AsyncMock()

        scan_request = ScanRequest(
            repository_url="https://github.com/onyx-e2e/demo-app.git",
            branch="main",
            project_id="project-1",
        )
        git_metadata = GitMetadata(
            repository_url="https://github.com/onyx-e2e/demo-app.git",
            branch="main",
            commit_hash="pending",
            commit_message="Manual scan initiated",
            commit_author="Manual Scan",
            event_type="manual_scan",
        )

        try:
            with (
                patch.object(settings, "use_mock_scanners", True),
                patch.object(settings, "environment", "test"),
                patch.object(scan_operations, "get_security_scanner", return_value=scanner),
                patch.object(scan_operations, "ScanReport", scan_report_cls),
                patch.object(scan_operations, "ws_manager", ws),
                patch.object(
                    scan_operations,
                    "is_scan_cancelled",
                    AsyncMock(return_value=True),
                ),
            ):
                await scan_operations.process_real_scan(
                    "scan-mock-cancelled", scan_request, git_metadata
                )
        finally:
            scan_operations.active_scans.pop("scan-mock-cancelled", None)

        scanner.scan_repository.assert_not_awaited()
        ws.notify_scan_completed.assert_not_awaited()

    async def test_stop_after_completion_write_restores_cancelled_status(self):
        from routes.webhook import scan_operations

        scanner = MagicMock()
        scanner.scan_repository = AsyncMock(
            return_value=await MockSecurityScanner().scan_repository(
                "https://github.com/onyx-e2e/demo-app.git"
            )
        )

        report = MagicMock()
        report.user_id = "user-1"
        updates = []

        class TrackingQuery(_ReportQuery):
            async def update(self, payload, *_args, **_kwargs):
                updates.append(payload)

        scan_report_cls = MagicMock()
        scan_report_cls.find_one = MagicMock(
            side_effect=lambda *_args: TrackingQuery(report)
        )

        async def cancelled(_scan_id, local=False):
            if local:
                return True
            return any(
                isinstance(update, dict)
                and update.get("$set", {}).get("status") == ScanStatus.COMPLETED
                for update in updates
            )

        ws = MagicMock()
        ws.notify_scan_started = AsyncMock()
        ws.notify_scan_progress = AsyncMock()
        ws.notify_scan_completed = AsyncMock()
        ws.notify_scan_failed = AsyncMock()
        ws.notify_critical_vulnerability = AsyncMock()

        project_service = MagicMock()
        project_service.update_project_from_scan = AsyncMock(return_value=None)

        scan_request = ScanRequest(
            repository_url="https://github.com/onyx-e2e/demo-app.git",
            branch="main",
            project_id="project-1",
        )
        git_metadata = GitMetadata(
            repository_url="https://github.com/onyx-e2e/demo-app.git",
            branch="main",
            commit_hash="pending",
            commit_message="Manual scan initiated",
            commit_author="Manual Scan",
            event_type="manual_scan",
        )

        try:
            with (
                patch.object(settings, "use_mock_scanners", True),
                patch.object(settings, "environment", "test"),
                patch.object(
                    scan_operations, "get_security_scanner", return_value=scanner
                ),
                patch.object(scan_operations, "ScanReport", scan_report_cls),
                patch.object(scan_operations, "ws_manager", ws),
                patch.object(scan_operations, "project_service", project_service),
                patch.object(
                    scan_operations,
                    "is_scan_cancelled",
                    AsyncMock(side_effect=cancelled),
                ),
                patch.object(
                    scan_operations.ServiceRegistry,
                    "get_threat_intelligence",
                    return_value=None,
                ),
                patch(
                    "services.compliance.compliance_analyzer.ComplianceAnalysisService"
                ) as compliance_cls,
            ):
                compliance_cls.return_value.analyze_scan_for_compliance = AsyncMock(
                    return_value=None
                )
                await scan_operations.process_real_scan(
                    "scan-mock-race", scan_request, git_metadata
                )
        finally:
            scan_operations.active_scans.pop("scan-mock-race", None)

        statuses = [
            entry["$set"].get("status")
            for entry in updates
            if isinstance(entry, dict) and "$set" in entry
        ]
        assert ScanStatus.COMPLETED in statuses
        assert statuses[-1] == ScanStatus.CANCELLED
        assert updates[-1]["$set"]["error_message"] == "Scan cancelled by user"
        ws.notify_scan_completed.assert_not_awaited()

    async def test_stop_before_task_start_is_not_overwritten_by_running(self):
        from routes.webhook import scan_operations

        scanner = MagicMock()
        scanner.scan_repository = AsyncMock()

        report = MagicMock()
        report.user_id = "user-1"
        updates = []

        class TrackingQuery(_ReportQuery):
            async def update(self, payload, *_args, **_kwargs):
                updates.append(payload)

        scan_report_cls = MagicMock()
        scan_report_cls.find_one = MagicMock(
            side_effect=lambda *_args: TrackingQuery(report)
        )

        ws = MagicMock()
        ws.notify_scan_started = AsyncMock()
        ws.notify_scan_progress = AsyncMock()
        ws.notify_scan_completed = AsyncMock()
        ws.notify_scan_failed = AsyncMock()

        scan_request = ScanRequest(
            repository_url="https://github.com/onyx-e2e/demo-app.git",
            branch="main",
            project_id="project-1",
        )
        git_metadata = GitMetadata(
            repository_url="https://github.com/onyx-e2e/demo-app.git",
            branch="main",
            commit_hash="pending",
            commit_message="Manual scan initiated",
            commit_author="Manual Scan",
            event_type="manual_scan",
        )

        async def cancelled(_scan_id, local=False):
            return local

        scan_operations.active_scans["scan-mock-early"] = False
        try:
            with (
                patch.object(settings, "use_mock_scanners", True),
                patch.object(settings, "environment", "test"),
                patch.object(
                    scan_operations, "get_security_scanner", return_value=scanner
                ),
                patch.object(scan_operations, "ScanReport", scan_report_cls),
                patch.object(scan_operations, "ws_manager", ws),
                patch.object(
                    scan_operations,
                    "is_scan_cancelled",
                    AsyncMock(side_effect=cancelled),
                ),
            ):
                await scan_operations.process_real_scan(
                    "scan-mock-early", scan_request, git_metadata
                )
        finally:
            scan_operations.active_scans.pop("scan-mock-early", None)

        statuses = [
            entry["$set"].get("status")
            for entry in updates
            if isinstance(entry, dict) and "$set" in entry
        ]
        assert ScanStatus.RUNNING not in statuses
        assert statuses[-1] == ScanStatus.CANCELLED
        assert updates[-1]["$set"]["error_message"] == "Scan cancelled by user"
        scanner.scan_repository.assert_not_awaited()
        ws.notify_scan_started.assert_not_awaited()


def test_finding_metadata_preserves_dependency_fields():
    from routes.webhook.scan_operations import _finding_metadata

    metadata = _finding_metadata(
        {
            "rule_id": "VULN_DEP_1",
            "package_name": "django",
            "vulnerable_spec": "<4.2.14",
            "cve_id": "CVE-2024-1",
        }
    )

    assert metadata == {
        "package_name": "django",
        "vulnerable_spec": "<4.2.14",
        "cve_id": "CVE-2024-1",
    }
    assert _finding_metadata({"rule_id": "B101"}) == {}
