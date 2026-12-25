"""Regression tests for partial scan failures and enhanced workflow mapping."""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from onyx_cli.scanning.base.config import ScanConfig
from onyx_cli.scanning.base.models import Finding, ScanType, Severity
from services.scanning.workflow.enhanced import EnhancedScanningWorkflow


class _DummyScanner:
    def __init__(self, name, findings=None, error=None):
        self.SCANNER_NAME = name
        self._findings = findings or []
        self._error = error

    async def is_available(self):
        return True

    async def get_version(self):
        return "test"

    async def scan(self, target, scan_id, **kwargs):
        if self._error:
            raise self._error
        return list(self._findings)


def _finding(source="semgrep", **overrides):
    values = {
        "id": "f-1",
        "source": source,
        "rule_id": "rule-1",
        "title": "SQL injection",
        "description": "Unsanitized query",
        "severity": Severity.HIGH,
        "confidence": "HIGH",
        "location": {"file": "app.py", "line": 12, "column": 3},
        "recommendation": "Parameterize the query",
        "references": ["https://example.com/rule"],
        "owasp": ["A03:2021"],
    }
    values.update(overrides)
    return Finding(**values)


def _workflow_with_engine(report):
    workflow = EnhancedScanningWorkflow.__new__(EnhancedScanningWorkflow)
    engine = MagicMock()
    engine.scan_repository = AsyncMock(return_value=report)
    engine._scanner_type_for = MagicMock()
    workflow.scanner_engine = engine
    workflow.notification_service = MagicMock()
    workflow.notification_service.send_scan_notification = AsyncMock()
    return workflow


def _scan_report():
    from models.report import ScanReport

    report = ScanReport.model_construct(
        project_name="demo",
        scan_id="scan-partial-1",
        status="pending",
        scan_results=[],
        total_findings=0,
        metadata={},
    )
    object.__setattr__(report, "save", AsyncMock())
    return report


def test_scan_status_enum_exposes_partial():
    from models.report import ScanStatus

    assert ScanStatus.PARTIAL.value == "partial"


async def test_run_scan_marks_partial_when_some_scanners_fail():
    from services.scanning.engine.orchestrator import ScanOrchestrator, ScanRequest

    good = _DummyScanner("good", findings=[_finding(source="good")])
    bad = _DummyScanner("bad", error=RuntimeError("boom"))
    orchestrator = ScanOrchestrator()
    orchestrator._scanners = {ScanType.SAST: [good, bad]}

    result = await orchestrator.run_scan(
        ScanRequest(target="/repo", scan_types=[ScanType.SAST])
    )

    assert result.status == "partial"
    assert "Some scanners failed" in result.error_message
    assert result.metadata["scanners_used"] == ["good"]
    assert any("bad" in error for error in result.metadata["scanner_errors"])
    assert result.metadata["scanner_outcomes"]["good"]["status"] == "completed"
    assert result.metadata["scanner_outcomes"]["good"]["findings_count"] == 1
    assert result.metadata["scanner_outcomes"]["bad"]["status"] == "failed"
    assert "boom" in result.metadata["scanner_outcomes"]["bad"]["error"]


async def test_run_scan_marks_failed_when_all_scanners_fail():
    from services.scanning.engine.orchestrator import ScanOrchestrator, ScanRequest

    bad = _DummyScanner("bad", error=RuntimeError("boom"))
    orchestrator = ScanOrchestrator()
    orchestrator._scanners = {ScanType.SAST: [bad]}

    result = await orchestrator.run_scan(
        ScanRequest(target="/repo", scan_types=[ScanType.SAST])
    )

    assert result.status == "failed"
    assert "All requested scanners failed" in result.error_message
    assert result.metadata["scanners_used"] == []


async def test_run_scan_marks_completed_without_errors():
    from services.scanning.engine.orchestrator import ScanOrchestrator, ScanRequest

    good = _DummyScanner("good", findings=[_finding(source="good")])
    orchestrator = ScanOrchestrator()
    orchestrator._scanners = {ScanType.SAST: [good]}

    result = await orchestrator.run_scan(
        ScanRequest(target="/repo", scan_types=[ScanType.SAST])
    )

    assert result.status == "completed"
    assert result.error_message is None
    assert result.metadata["scanner_outcomes"]["good"]["status"] == "completed"


async def test_scan_repository_marks_partial_and_records_outcomes():
    from services.scanning.engine.orchestrator import ScanOrchestrator

    good = _DummyScanner("good", findings=[_finding(source="good")])
    bad = _DummyScanner("bad", error=RuntimeError("boom"))
    orchestrator = ScanOrchestrator()
    orchestrator._scanners = {ScanType.SAST: [good, bad]}

    report = await orchestrator.scan_repository("/repo")

    assert report["status"] == "partial"
    assert report["scanners"] == {"good": 1}
    assert report["scanners_used"] == ["good"]
    assert any("bad" in error for error in report["scanner_errors"])
    good_outcome = report["scanner_outcomes"]["good"]
    bad_outcome = report["scanner_outcomes"]["bad"]
    assert good_outcome["status"] == "completed"
    assert good_outcome["findings_count"] == 1
    assert isinstance(good_outcome["duration_seconds"], float)
    assert bad_outcome["status"] == "failed"
    assert "boom" in bad_outcome["error"]


async def test_scan_repository_marks_failed_when_all_scanners_fail():
    from services.scanning.engine.orchestrator import ScanOrchestrator

    bad = _DummyScanner("bad", error=RuntimeError("boom"))
    orchestrator = ScanOrchestrator()
    orchestrator._scanners = {ScanType.SAST: [bad]}

    report = await orchestrator.scan_repository("/repo")

    assert report["status"] == "failed"
    assert report["scanners_used"] == []
    assert report["scanners"] == {}
    assert report["scanner_outcomes"]["bad"]["status"] == "failed"


async def test_enhanced_workflow_maps_partial_report_to_scan_results():
    report = {
        "scan_id": "scan-1",
        "findings": [
            {
                "id": "f-1",
                "source": "semgrep",
                "rule_id": "rule-1",
                "title": "SQL injection",
                "description": "Unsanitized query",
                "severity": "high",
                "confidence": "HIGH",
                "location": {"file": "app.py", "line": 12, "column": 3},
                "recommendation": "Parameterize the query",
                "references": ["https://example.com/rule"],
                "owasp": ["A03:2021"],
                "raw_output": {"evidence": "query"},
            }
        ],
        "scanners": {"semgrep": 1},
        "scanners_used": ["semgrep"],
        "scanners_skipped": [],
        "skip_reasons": {},
        "scanner_errors": ["bandit: boom"],
        "scanner_outcomes": {
            "semgrep": {
                "status": "completed",
                "findings_count": 1,
                "duration_seconds": 1.25,
                "error": None,
            },
            "bandit": {
                "status": "failed",
                "findings_count": 0,
                "duration_seconds": 0.5,
                "error": "bandit: boom",
            },
        },
        "status": "partial",
        "duration": 2.0,
        "start_time": "2026-01-01T00:00:00+00:00",
        "end_time": "2026-01-01T00:00:02+00:00",
    }
    workflow = _workflow_with_engine(report)
    from models.report import ScanResult, ScanStatus, VulnerabilityFinding

    results = await workflow._execute_security_scans(
        "/repo", None, ScanConfig(), "scan-1"
    )

    assert [sr.scanner.value for sr in results] == ["semgrep", "bandit"]
    assert all(isinstance(sr, ScanResult) for sr in results)
    semgrep, bandit = results
    assert semgrep.status == ScanStatus.COMPLETED
    assert semgrep.duration_seconds == 1.25
    assert semgrep.summary == {
        "critical": 0,
        "high": 1,
        "medium": 0,
        "low": 0,
        "info": 0,
        "total": 1,
    }
    assert len(semgrep.findings) == 1
    finding = semgrep.findings[0]
    assert isinstance(finding, VulnerabilityFinding)
    assert finding.rule_id == "rule-1"
    assert finding.file_path == "app.py"
    assert finding.line_start == 12
    assert finding.column_start == 3
    assert finding.remediation == "Parameterize the query"
    assert bandit.status == ScanStatus.FAILED
    assert bandit.error_message == "boom"
    assert bandit.summary["total"] == 0
    assert bandit.findings == []


async def test_enhanced_workflow_handles_count_map_without_outcomes():
    report = {
        "findings": [
            {
                "id": "f-1",
                "source": "semgrep",
                "rule_id": "rule-1",
                "title": "SQL injection",
                "description": "Unsanitized query",
                "severity": "high",
                "confidence": "HIGH",
                "location": {"file": "app.py", "line": 12},
            }
        ],
        "scanners": {"semgrep": 1},
        "scanners_used": ["semgrep", "bandit"],
        "scanner_errors": ["bandit: boom"],
        "status": "partial",
        "duration": 2.0,
    }
    workflow = _workflow_with_engine(report)
    from models.report import ScanStatus

    results = await workflow._execute_security_scans(
        "/repo", None, ScanConfig(), "scan-1"
    )
    by_name = {sr.scanner.value: sr for sr in results}

    assert by_name["semgrep"].status == ScanStatus.COMPLETED
    assert len(by_name["semgrep"].findings) == 1
    assert by_name["bandit"].status == ScanStatus.FAILED
    assert by_name["bandit"].error_message == "boom"
    assert all(isinstance(sr.summary, dict) for sr in results)


@pytest.mark.parametrize(
    ("scan_status", "expected"),
    [("partial", "partial"), ("failed", "failed")],
)
async def test_enhanced_workflow_sets_scan_report_status_from_results(
    scan_status, expected
):
    if scan_status == "partial":
        report = {
            "findings": [],
            "scanners": {},
            "scanners_used": ["semgrep"],
            "scanner_errors": ["bandit: boom"],
            "status": "partial",
        }
    else:
        report = {
            "findings": [],
            "scanners": {},
            "scanners_used": [],
            "scanner_errors": ["semgrep: unavailable"],
            "status": "failed",
        }
    workflow = _workflow_with_engine(report)
    scan_report = _scan_report()

    with (
        patch.object(
            workflow, "_analyze_repository_context", new=AsyncMock(return_value={})
        ),
        patch.object(
            workflow,
            "_generate_comprehensive_ai_analysis",
            new=AsyncMock(return_value=None),
        ),
        patch.object(workflow, "_process_vulnerabilities", new=AsyncMock()),
        patch.object(
            workflow, "_analyze_compliance", new=AsyncMock(return_value=None)
        ),
        patch(
            "services.scanning.secrets.secret_history_service.SecretHistoryService"
        ) as secret_cls,
    ):
        secret_cls.return_value.update_from_scan = AsyncMock()
        await workflow.execute_comprehensive_scan(
            scan_report=scan_report,
            repository_path="/repo",
        )

    from models.report import ScanStatus

    assert scan_report.status == expected
    if expected == "partial":
        assert scan_report.status == ScanStatus.PARTIAL
        assert scan_report.metadata["partial_scan"] is True
        assert scan_report.metadata["scanner_failures"]
    else:
        assert scan_report.status == ScanStatus.FAILED


async def test_analytics_overview_counts_partial_scans():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, patch

    from models.report import ScanStatus
    from routes import analytics as analytics_routes

    def _report(status):
        return SimpleNamespace(
            status=status,
            project_name="demo",
            total_findings=0,
            findings_by_severity={
                "critical": 0,
                "high": 0,
                "medium": 0,
                "low": 0,
                "info": 0,
            },
            scan_results=[],
        )

    class _QueryField:
        def __ge__(self, other):
            return True

        def __gt__(self, other):
            raise NotImplementedError

        def __lt__(self, other):
            raise NotImplementedError

    query = MagicMock()
    query.to_list = AsyncMock(
        return_value=[
            _report(ScanStatus.COMPLETED),
            _report(ScanStatus.PARTIAL),
            _report(ScanStatus.FAILED),
        ]
    )

    class _FakeScanReport:
        created_at = _QueryField()

        @staticmethod
        def find(*_args):
            return query

    with patch.object(analytics_routes, "ScanReport", _FakeScanReport):
        data = await analytics_routes.get_analytics_overview(30)

    summary = data["scan_summary"]
    assert summary["total_scans"] == 3
    assert summary["completed_scans"] == 1
    assert summary["partial_scans"] == 1
    assert summary["failed_scans"] == 1
    assert summary["success_rate"] == pytest.approx(100 / 3)


def test_workflow_treats_partial_scan_as_not_passed():
    from types import SimpleNamespace

    from services.scanning.engine.workflow import (
        WORKFLOW_PRESETS,
        ScanWorkflow,
        WorkflowType,
    )

    result = SimpleNamespace(
        status="partial",
        metrics=SimpleNamespace(critical=0, high=0, medium=0, low=0, info=0),
    )
    passed, reasons = ScanWorkflow()._evaluate_thresholds(
        result, WORKFLOW_PRESETS[WorkflowType.QUICK]
    )
    assert passed is False
    assert any("Partial scan" in reason for reason in reasons)


def test_terminal_scan_status_helper():
    from models.report import ScanStatus
    from routes.webhook.scan_operations import _terminal_scan_status

    assert _terminal_scan_status({}) == ScanStatus.COMPLETED
    assert _terminal_scan_status({
        "failed_stages": [],
        "failed_tools": [],
        "tools_used": ["bandit"],
    }) == ScanStatus.COMPLETED
    assert _terminal_scan_status({
        "failed_stages": ["sast"],
        "failed_tools": ["bandit"],
        "tools_used": ["ai-app"],
    }) == ScanStatus.PARTIAL
    assert _terminal_scan_status({
        "failed_stages": ["secrets"],
        "failed_tools": ["detect-secrets"],
        "tools_used": [],
    }) == ScanStatus.FAILED
    assert _terminal_scan_status({
        "failed_stages": ["sast"],
        "failed_tools": ["bandit"],
    }) == ScanStatus.PARTIAL


class _TrackingReportQuery:
    def __init__(self, report, updates):
        self.report = report
        self.updates = updates

    def __await__(self):
        async def _resolve():
            return self.report

        return _resolve().__await__()

    async def update(self, payload, *_args, **_kwargs):
        self.updates.append(payload)


@pytest.mark.parametrize(
    ("scan_metadata", "expected_status", "expected_result", "expect_failed_notice"),
    [
        (
            {
                "scan_types": ["sast"],
                "requested_scan_types": ["sast"],
                "unsupported_scan_types": [],
                "failed_stages": ["sast"],
                "failed_tools": ["bandit"],
                "tools_used": ["ai-app"],
                "scanned_files": {},
            },
            "partial",
            "partial",
            False,
        ),
        (
            {
                "scan_types": ["sast"],
                "requested_scan_types": ["sast"],
                "unsupported_scan_types": [],
                "failed_stages": ["sast"],
                "failed_tools": ["bandit"],
                "tools_used": [],
                "scanned_files": {},
            },
            "failed",
            "failed",
            True,
        ),
    ],
)
async def test_process_real_scan_reflects_scanner_failures(
    monkeypatch, scan_metadata, expected_status, expected_result, expect_failed_notice
):
    from config import settings
    from models.report import GitMetadata, ScanReport, ScanStatus
    from routes.webhook import scan_operations
    from routes.webhook.schemas import ScanRequest

    scan_result = {
        "total_findings": 0,
        "findings_by_severity": {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "info": 0,
        },
        "detailed_findings": [],
        "repository_metadata": {},
        "scan_metadata": scan_metadata,
    }
    scanner = MagicMock()
    scanner.scan_repository = AsyncMock(return_value=scan_result)
    report = MagicMock()
    report.user_id = "user-1"
    updates = []
    scan_report_cls = MagicMock()
    scan_report_cls.find_one = MagicMock(
        side_effect=lambda *_args: _TrackingReportQuery(report, updates)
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
    secret_history = MagicMock()
    secret_history.update_from_scan = AsyncMock()

    monkeypatch.setattr(settings, "use_mock_scanners", True)
    with (
        patch.object(scan_operations, "get_security_scanner", return_value=scanner),
        patch.object(scan_operations, "ScanReport", scan_report_cls),
        patch.object(scan_operations, "ws_manager", ws),
        patch.object(scan_operations, "project_service", project_service),
        patch.object(
            scan_operations, "_resolve_scan_credential", AsyncMock(return_value=None)
        ),
        patch.object(scan_operations, "enrich_detailed_findings", AsyncMock()),
        patch.object(scan_operations, "schedule_post_scan_ai"),
        patch.object(
            scan_operations, "SecretHistoryService", return_value=secret_history
        ),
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
        result = await scan_operations.process_real_scan(
            f"scan-partial-{expected_result}",
            ScanRequest(
                repository_url="https://github.com/acme/app.git",
                branch="main",
                project_id=None,
                scan_types=["sast"],
            ),
            GitMetadata(
                repository_url="https://github.com/acme/app.git",
                branch="main",
                commit_hash="pending",
                commit_message="Manual scan initiated",
                commit_author="Manual Scan",
                event_type="manual_scan",
            ),
        )

    assert result == expected_result
    final_updates = [
        update["$set"]
        for update in updates
        if isinstance(update, dict)
        and isinstance(update.get("$set"), dict)
        and "status" in update["$set"]
    ]
    assert final_updates
    assert final_updates[-1]["status"] == (
        ScanStatus.PARTIAL if expected_status == "partial" else ScanStatus.FAILED
    )
    metadata_updates = [
        update["$set"]
        for update in updates
        if isinstance(update, dict)
        and isinstance(update.get("$set"), dict)
        and "metadata.failed_tools" in update["$set"]
    ]
    assert metadata_updates
    assert metadata_updates[-1]["metadata.failed_tools"] == ["bandit"]
    if expect_failed_notice:
        ws.notify_scan_failed.assert_awaited_once()
        ws.notify_scan_completed.assert_not_awaited()
    else:
        ws.notify_scan_completed.assert_awaited_once()
        ws.notify_scan_failed.assert_not_awaited()


async def test_enhanced_workflow_failure_result_uses_valid_scanner_and_summary():
    workflow = _workflow_with_engine({})
    workflow.scanner_engine.scan_repository = AsyncMock(
        side_effect=RuntimeError("engine exploded")
    )
    from models.report import ScanResult, ScanStatus

    results = await workflow._execute_security_scans(
        "/repo", None, ScanConfig(), "scan-1"
    )

    assert len(results) == 1
    result = results[0]
    assert isinstance(result, ScanResult)
    assert result.status == ScanStatus.FAILED
    assert "engine exploded" in result.error_message
    assert isinstance(result.summary, dict)
    assert result.summary["total"] == 0
    assert result.scanner.value in {member.value for member in result.scanner.__class__}
