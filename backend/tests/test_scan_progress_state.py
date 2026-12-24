"""Regression tests for monotonic scan progress and bounded scan state."""
import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.scanning.progress import (
    MAX_TRACKED_SCANNERS,
    ScanProgressTracker,
    build_scan_state,
    clamp_progress,
)


class TestClampProgress:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (-10, 0),
            (0, 0),
            (42.6, 43),
            ("55", 55),
            (100, 100),
            (250, 100),
            ("not-a-number", 0),
            (None, 0),
        ],
    )
    def test_clamps_to_percentage_range(self, raw, expected):
        assert clamp_progress(raw) == expected


class TestScanProgressTracker:
    def test_out_of_order_events_never_move_progress_backward(self):
        tracker = ScanProgressTracker(progress=0)
        events = [
            {
                "event": "scanner_plan",
                "progress": 20,
                "message": "Prepared 2 of 3 scanner(s)",
                "current_scanner": "Preparing scanners",
                "level": "INFO",
                "scanners": [
                    {"name": "bandit", "state": "pending", "message": "Queued"},
                    {"name": "semgrep", "state": "pending", "message": "Queued"},
                    {
                        "name": "trivy",
                        "state": "skipped",
                        "message": "not installed or not available on PATH",
                    },
                ],
            },
            {
                "event": "tool_completed",
                "tool": "semgrep",
                "progress": 45,
                "message": "semgrep completed: 1 finding(s)",
                "current_scanner": "semgrep completed",
                "findings": 1,
            },
            {
                "event": "tool_started",
                "tool": "semgrep",
                "progress": 20,
                "message": "Running semgrep...",
                "current_scanner": "Running semgrep",
            },
            {
                "event": "tool_failed",
                "tool": "bandit",
                "progress": 70,
                "message": "bandit failed: crash",
                "current_scanner": "bandit failed",
                "error": "crash",
                "level": "WARN",
            },
            {
                "event": "tool_completed",
                "tool": "bandit",
                "progress": 45,
                "message": "late duplicate completion",
                "findings": 99,
            },
        ]

        updates = [tracker.apply_event(event) for event in events]

        progress_values = [update.progress for update in updates]
        assert progress_values == sorted(progress_values)
        assert progress_values == [20, 45, 45, 70, 70]

        state = tracker.snapshot()
        assert state["phase"] == "scanning"
        assert state["counts"] == {
            "total": 3,
            "pending": 0,
            "running": 0,
            "completed": 1,
            "failed": 1,
            "skipped": 1,
        }
        scanners = {entry["name"]: entry for entry in state["scanners"]}
        assert scanners["semgrep"]["state"] == "completed"
        assert scanners["semgrep"]["findings"] == 1
        assert scanners["bandit"]["state"] == "failed"
        assert scanners["bandit"]["error"] == "crash"
        assert scanners["trivy"]["state"] == "skipped"

    def test_finish_failed_preserves_last_progress_and_resolves_scanners(self):
        tracker = ScanProgressTracker(progress=10, phase="cloning")
        tracker.apply_event(
            {
                "event": "tool_started",
                "tool": "bandit",
                "progress": 45,
                "message": "Running bandit...",
            }
        )
        tracker.apply_event(
            {
                "event": "scanner_plan",
                "progress": 20,
                "scanners": [
                    {"name": "bandit", "state": "running"},
                    {"name": "semgrep", "state": "pending"},
                ],
            }
        )

        update = tracker.finish("failed", message="Scanner crashed")

        assert update.terminal is True
        assert update.phase == "failed"
        assert update.progress == 45
        state = update.scan_state
        assert state["phase"] == "failed"
        assert state["progress"] == 45
        assert state["current_scanner"] is None
        scanners = {entry["name"]: entry for entry in state["scanners"]}
        assert scanners["bandit"]["state"] == "failed"
        assert scanners["semgrep"]["state"] == "skipped"

        later = tracker.apply_event(
            {"event": "tool_completed", "tool": "semgrep", "progress": 99}
        )
        assert later.progress == 45
        assert later.phase == "failed"
        assert later.changed is False

    @pytest.mark.parametrize("phase", ["completed", "partial"])
    def test_success_terminal_phase_forces_100(self, phase):
        tracker = ScanProgressTracker(progress=78, phase="finalizing")
        tracker.apply_event(
            {
                "event": "tool_started",
                "tool": "bandit",
                "progress": 60,
                "message": "Running bandit...",
            }
        )

        update = tracker.finish(phase, message="Done")

        assert update.progress == 100
        assert update.phase == phase
        assert update.terminal is True
        scanners = {entry["name"]: entry for entry in update.scan_state["scanners"]}
        assert scanners["bandit"]["state"] == "skipped"

    def test_finish_rejects_unknown_phase(self):
        tracker = ScanProgressTracker()

        with pytest.raises(ValueError):
            tracker.finish("mystery")

    def test_reconcile_result_fills_missing_scanner_outcomes(self):
        tracker = ScanProgressTracker(progress=50, phase="processing")

        tracker.reconcile_result(
            {
                "selected_scanners": ["bandit", "semgrep", "trivy"],
                "tools_used": ["semgrep"],
                "failed_tools": ["bandit"],
            }
        )
        state = tracker.snapshot()
        scanners = {entry["name"]: entry for entry in state["scanners"]}

        assert scanners["semgrep"]["state"] == "completed"
        assert scanners["bandit"]["state"] == "failed"
        assert scanners["trivy"]["state"] == "pending"

    def test_scanner_tracking_is_bounded(self):
        tracker = ScanProgressTracker()
        tracker.apply_event(
            {
                "event": "scanner_plan",
                "progress": 20,
                "scanners": [
                    {"name": f"scanner-{index}", "state": "pending"}
                    for index in range(MAX_TRACKED_SCANNERS + 25)
                ],
            }
        )

        state = tracker.snapshot()
        assert len(state["scanners"]) == MAX_TRACKED_SCANNERS
        assert state["counts"]["total"] == MAX_TRACKED_SCANNERS

    def test_messages_are_bounded(self):
        tracker = ScanProgressTracker()
        update = tracker.apply_event(
            {
                "event": "info",
                "progress": 30,
                "message": "x" * 2000,
                "current_scanner": "y" * 500,
            }
        )

        assert len(update.message) <= 500
        assert len(update.current_scanner) <= 120


class TestBuildScanState:
    def test_legacy_report_reconstructs_scanner_states(self):
        state = build_scan_state(
            None,
            progress=45,
            status="failed",
            message="All requested scanners failed",
            tools_used=["semgrep"],
            failed_tools=["bandit"],
            selected_scanners=["bandit", "semgrep", "trivy"],
        )

        assert state["phase"] == "failed"
        assert state["progress"] == 45
        assert state["message"] == "All requested scanners failed"
        scanners = {entry["name"]: entry for entry in state["scanners"]}
        assert scanners["semgrep"]["state"] == "completed"
        assert scanners["bandit"]["state"] == "failed"
        assert scanners["trivy"]["state"] == "skipped"
        assert state["counts"] == {
            "total": 3,
            "pending": 0,
            "running": 0,
            "completed": 1,
            "failed": 1,
            "skipped": 1,
        }

    def test_saved_state_is_preferred_and_progress_is_monotonic(self):
        saved = {
            "phase": "processing",
            "progress": 85,
            "message": "Finalizing results",
            "scanners": [
                {
                    "name": "semgrep",
                    "state": "completed",
                    "findings": 2,
                    "message": "Completed",
                }
            ],
        }

        state = build_scan_state(saved, progress=10, status="running")

        assert state["phase"] == "processing"
        assert state["progress"] == 85
        assert state["scanners"][0]["findings"] == 2

    @pytest.mark.parametrize("status", ["completed", "partial"])
    def test_success_status_forces_complete_progress(self, status):
        state = build_scan_state(None, progress=0, status=status)
        assert state["progress"] == 100
        assert state["phase"] == status

    def test_pending_report_starts_initializing(self):
        state = build_scan_state(None, progress=0, status="pending")
        assert state["phase"] == "initializing"
        assert state["progress"] == 0

    def test_cancelled_state_marks_unfinished_scanners_skipped(self):
        state = build_scan_state(
            {
                "phase": "scanning",
                "progress": 55,
                "scanners": [
                    {"name": "alpha", "state": "completed"},
                    {"name": "beta", "state": "running"},
                    {"name": "gamma", "state": "pending"},
                ],
            },
            progress=55,
            status="cancelled",
        )

        assert state["phase"] == "cancelled"
        assert state["progress"] == 55
        scanners = {entry["name"]: entry for entry in state["scanners"]}
        assert scanners["alpha"]["state"] == "completed"
        assert scanners["beta"]["state"] == "skipped"
        assert scanners["gamma"]["state"] == "skipped"
        assert state["counts"]["skipped"] == 2

    def test_terminal_error_message_overrides_stale_saved_message(self):
        state = build_scan_state(
            {
                "phase": "scanning",
                "progress": 45,
                "message": "Running semgrep...",
                "scanners": [{"name": "semgrep", "state": "running"}],
            },
            progress=45,
            status="failed",
            message="Semgrep crashed",
        )

        assert state["phase"] == "failed"
        assert state["message"] == "Semgrep crashed"
        assert state["scanners"][0]["state"] == "failed"


class TestGateScannerProgressEvents:
    async def test_concurrent_scanners_emit_monotonic_progress(self, tmp_path):
        from onyx_cli.gate_scanner import run_gate_scan
        from services.scanning.base.models import Finding, Severity

        class DelayedScanner:
            def __init__(self, delay, findings=None, error=None, available=True):
                self.delay = delay
                self.findings = findings or []
                self.error = error
                self.available = available

            async def is_available(self):
                return self.available

            async def scan(self, target, scan_id, **kwargs):
                await asyncio.sleep(self.delay)
                if self.error:
                    raise RuntimeError(self.error)
                return list(self.findings)

        finding = Finding(
            id="semgrep-1",
            source="semgrep",
            rule_id="R1",
            title="Test finding",
            description="Description",
            severity=Severity.HIGH,
            confidence="HIGH",
            location={"file": "src/app.py", "line": 1},
        )
        events = []

        async def on_progress(event):
            events.append(event)
            await asyncio.sleep(0)

        outcome = await run_gate_scan(
            tmp_path,
            {
                "slow": DelayedScanner(0.03, findings=[finding, finding]),
                "fast": DelayedScanner(0.01, findings=[finding]),
                "broken": DelayedScanner(0.02, error="boom"),
                "missing": DelayedScanner(0, available=False),
            },
            progress_callback=on_progress,
        )

        assert outcome.scanners_used == ["slow", "fast"]
        assert any("broken: boom" in error for error in outcome.scanner_errors)

        assert events
        assert events[0]["event"] == "scanner_plan"
        plan = {entry["name"]: entry["state"] for entry in events[0]["scanners"]}
        assert plan == {
            "slow": "pending",
            "fast": "pending",
            "broken": "pending",
            "missing": "skipped",
        }

        progress_values = [event["progress"] for event in events]
        assert progress_values == sorted(progress_values)
        assert progress_values[0] == 20
        assert progress_values[-1] == 70

        by_tool = {}
        for event in events:
            if event.get("event") in (
                "tool_started",
                "tool_completed",
                "tool_failed",
            ):
                by_tool.setdefault(event["tool"], []).append(event)

        fast_completed = by_tool["fast"][-1]
        assert fast_completed["event"] == "tool_completed"
        assert fast_completed["findings"] == 1
        broken_events = by_tool["broken"]
        assert broken_events[-1]["event"] == "tool_failed"
        assert broken_events[-1]["error"] == "boom"
        assert "missing" not in by_tool

    async def test_unavailable_plan_is_still_emitted(self, tmp_path):
        from onyx_cli.gate_scanner import run_gate_scan

        class UnavailableScanner:
            async def is_available(self):
                return False

            async def scan(self, *args, **kwargs):
                raise AssertionError("must not run")

        events = []

        async def on_progress(event):
            events.append(event)

        outcome = await run_gate_scan(
            tmp_path,
            {"alpha": UnavailableScanner()},
            progress_callback=on_progress,
        )

        assert outcome.scanner_errors == ["No gate scanners are available"]
        assert len(events) == 1
        assert events[0]["event"] == "scanner_plan"
        assert events[0]["scanners"] == [
            {
                "name": "alpha",
                "state": "skipped",
                "message": "not installed or not available on PATH",
            }
        ]


class _ReportQuery:
    def __init__(self, report, updates):
        self.report = report
        self.updates = updates

    def __await__(self):
        async def _resolve():
            return self.report

        return _resolve().__await__()

    async def update(self, payload, *_args, **_kwargs):
        self.updates.append(payload)


class _ScriptedScanner:
    def __init__(self, events, result=None, error=None):
        self.events = events
        self.result = result
        self.error = error

    async def scan_repository(
        self,
        repository_url,
        branch="main",
        scan_types=None,
        progress_callback=None,
        **kwargs,
    ):
        for event in self.events:
            if progress_callback is not None:
                await progress_callback(event)
            await asyncio.sleep(0)
        if self.error is not None:
            raise self.error
        return self.result


def _scan_metadata(scan_types, failed_tools, tools_used):
    return {
        "scan_types": scan_types,
        "requested_scan_types": scan_types,
        "unsupported_scan_types": [],
        "selected_scanners": ["bandit", "semgrep"],
        "failed_stages": ["sast"] if failed_tools else [],
        "failed_tools": failed_tools,
        "tools_used": tools_used,
        "scanned_files": {},
    }


async def _run_process_real_scan(monkeypatch, scan_id, scanner):
    from config import settings
    from models.report import GitMetadata
    from routes.webhook import scan_operations
    from routes.webhook.schemas import ScanRequest

    report = MagicMock()
    report.user_id = "user-1"
    updates = []
    scan_report_cls = MagicMock()
    scan_report_cls.find_one = MagicMock(
        side_effect=lambda *_args: _ReportQuery(report, updates)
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

    monkeypatch.setattr(settings, "use_mock_scanners", True)
    with (
        patch.object(
            scan_operations, "get_security_scanner", return_value=scanner
        ),
        patch.object(scan_operations, "ScanReport", scan_report_cls),
        patch.object(scan_operations, "ws_manager", ws),
        patch.object(scan_operations, "project_service", project_service),
        patch.object(
            scan_operations,
            "_resolve_scan_credential",
            AsyncMock(return_value=None),
        ),
        patch.object(scan_operations, "enrich_detailed_findings", AsyncMock()),
        patch.object(scan_operations, "schedule_post_scan_ai"),
        patch.object(
            scan_operations, "SecretHistoryService", return_value=MagicMock()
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
            scan_id,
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
    scan_operations.active_scans.pop(scan_id, None)
    return result, updates, ws


class TestProcessRealScanProgress:
    async def test_out_of_order_scanner_events_stay_monotonic(self, monkeypatch):
        from models.report import ScanStatus

        events = [
            {
                "event": "scanner_plan",
                "progress": 20,
                "message": "Prepared 2 of 3 scanner(s)",
                "current_scanner": "Preparing scanners",
                "level": "INFO",
                "scanners": [
                    {"name": "bandit", "state": "pending", "message": "Queued"},
                    {"name": "semgrep", "state": "pending", "message": "Queued"},
                    {
                        "name": "trivy",
                        "state": "skipped",
                        "message": "not installed or not available on PATH",
                    },
                ],
            },
            {
                "event": "tool_completed",
                "tool": "semgrep",
                "progress": 45,
                "message": "semgrep completed: 1 finding(s)",
                "current_scanner": "semgrep completed",
                "findings": 1,
            },
            {
                "event": "tool_started",
                "tool": "bandit",
                "progress": 20,
                "message": "Running bandit...",
                "current_scanner": "Running bandit",
            },
            {
                "event": "tool_failed",
                "tool": "bandit",
                "progress": 70,
                "message": "bandit failed: crash",
                "current_scanner": "bandit failed",
                "error": "crash",
                "level": "WARN",
            },
            {
                "event": "scan_finalizing",
                "progress": 78,
                "message": "Completed 1 of 2 scanner(s): 1 finding(s)",
                "current_scanner": "Preparing results",
            },
        ]
        result_payload = {
            "total_findings": 1,
            "findings_by_severity": {
                "critical": 0,
                "high": 1,
                "medium": 0,
                "low": 0,
                "info": 0,
            },
            "detailed_findings": [],
            "repository_metadata": {},
            "scan_metadata": _scan_metadata(
                ["sast"], failed_tools=["bandit"], tools_used=["semgrep"]
            ),
        }
        scanner = _ScriptedScanner(events, result=result_payload)

        result, updates, ws = await _run_process_real_scan(
            monkeypatch, "scan-monotonic-1", scanner
        )

        assert result == "partial"
        persisted = [
            update["$set"]
            for update in updates
            if isinstance(update, dict) and isinstance(update.get("$set"), dict)
        ]
        progress_values = [
            entry["progress"] for entry in persisted if "progress" in entry
        ]
        assert progress_values == sorted(progress_values)
        assert progress_values[0] == 5
        assert progress_values[-1] == 100
        # The legacy 78 -> 70 processing regression must not reappear.
        assert 78 not in progress_values or 70 not in progress_values[
            progress_values.index(78):
        ]

        final_payload = persisted[-1]
        assert final_payload["status"] == ScanStatus.PARTIAL
        assert final_payload["progress"] == 100
        final_state = final_payload["metadata.scan_state"]
        assert final_state["phase"] == "partial"
        assert final_state["progress"] == 100
        scanners = {entry["name"]: entry for entry in final_state["scanners"]}
        assert scanners["semgrep"]["state"] == "completed"
        assert scanners["semgrep"]["findings"] == 1
        assert scanners["bandit"]["state"] == "failed"
        assert scanners["bandit"]["error"] == "crash"
        assert scanners["trivy"]["state"] == "skipped"

        ws.notify_scan_progress.assert_awaited()
        ws_progress = [
            call.args[2] for call in ws.notify_scan_progress.await_args_list
        ]
        assert ws_progress == sorted(ws_progress)
        for call in ws.notify_scan_progress.await_args_list:
            assert call.kwargs["scan_state"]["progress"] == call.args[2]

        started = ws.notify_scan_started.await_args
        assert started.kwargs["progress"] == 5
        assert started.kwargs["scan_state"]["phase"] == "initializing"

        completed = ws.notify_scan_completed.await_args
        assert completed.kwargs["status"] == "partial"
        assert completed.kwargs["scan_state"]["phase"] == "partial"
        assert completed.kwargs["scan_state"]["progress"] == 100
        ws.notify_scan_failed.assert_not_awaited()

    async def test_failure_preserves_last_progress_and_scan_state(self, monkeypatch):
        from models.report import ScanStatus

        events = [
            {
                "event": "tool_completed",
                "tool": "semgrep",
                "progress": 45,
                "message": "semgrep completed: 0 finding(s)",
                "current_scanner": "semgrep completed",
                "findings": 0,
            },
            {
                "event": "tool_started",
                "tool": "bandit",
                "progress": 20,
                "message": "Running bandit...",
                "current_scanner": "Running bandit",
            },
        ]
        scanner = _ScriptedScanner(events, error=RuntimeError("disk exploded"))

        result, updates, ws = await _run_process_real_scan(
            monkeypatch, "scan-failure-1", scanner
        )

        assert result == "failed"
        persisted = [
            update["$set"]
            for update in updates
            if isinstance(update, dict) and isinstance(update.get("$set"), dict)
        ]
        progress_values = [
            entry["progress"] for entry in persisted if "progress" in entry
        ]
        assert progress_values == sorted(progress_values)
        assert progress_values[-1] == 45

        final_payload = persisted[-1]
        assert final_payload["status"] == ScanStatus.FAILED
        assert final_payload["progress"] == 45
        assert final_payload["error_message"] == "disk exploded"
        final_state = final_payload["metadata.scan_state"]
        assert final_state["phase"] == "failed"
        assert final_state["progress"] == 45
        scanners = {entry["name"]: entry for entry in final_state["scanners"]}
        assert scanners["semgrep"]["state"] == "completed"
        assert scanners["bandit"]["state"] == "failed"

        failed = ws.notify_scan_failed.await_args
        assert failed.args[2] == "disk exploded"
        assert failed.kwargs["progress"] == 45
        assert failed.kwargs["scan_state"]["phase"] == "failed"
        ws.notify_scan_completed.assert_not_awaited()


class TestGetScanStatusScanState:
    async def test_status_returns_saved_scan_state(self):
        from routes.webhook import scan_operations

        report = MagicMock()
        report.id = "report-1"
        report.scan_id = "scan-1"
        report.project_name = "demo"
        report.user_id = "user-1"
        report.total_findings = 2
        report.findings_by_severity = {"high": 2}
        report.created_at = datetime.now(timezone.utc)
        report.started_at = datetime.now(timezone.utc)
        report.completed_at = None
        report.progress = 64
        report.current_scanner = "Running semgrep"
        report.error_message = None
        report.status = "running"
        report.metadata = {
            "scan_types": ["sast"],
            "scan_state": {
                "phase": "scanning",
                "progress": 64,
                "message": "semgrep completed: 1 finding(s)",
                "current_scanner": "Running trivy",
                "scanners": [
                    {
                        "name": "semgrep",
                        "state": "completed",
                        "findings": 1,
                        "message": "Completed",
                    },
                    {"name": "trivy", "state": "running"},
                ],
            },
            "tools_used": ["semgrep"],
            "failed_tools": [],
            "selected_scanners": ["semgrep", "trivy"],
        }
        query = _ReportQuery(report, [])
        report_cls = MagicMock()
        report_cls.find_one = MagicMock(return_value=query)
        current_user = MagicMock()
        current_user.id = "user-1"

        with (
            patch.object(scan_operations, "ScanReport", report_cls),
            patch.object(
                scan_operations,
                "is_scan_cancelled",
                AsyncMock(return_value=False),
            ),
        ):
            response = await scan_operations.get_scan_status("scan-1", current_user)

        import json

        body = json.loads(response.body)
        assert response.status_code == 200
        assert body["progress"] == 64
        assert body["current_scanner"] == "Running trivy"
        assert body["scan_state"]["phase"] == "scanning"
        assert body["scan_state"]["counts"]["completed"] == 1
        assert body["scan_state"]["counts"]["running"] == 1
        assert body["scan_state"]["scanners"][0]["findings"] == 1

    async def test_legacy_cancelled_report_is_identified_and_keeps_progress(self):
        from routes.webhook import scan_operations

        report = MagicMock()
        report.id = "report-2"
        report.scan_id = "scan-2"
        report.project_name = "demo"
        report.user_id = "user-1"
        report.total_findings = 0
        report.findings_by_severity = {}
        report.created_at = datetime.now(timezone.utc)
        report.started_at = datetime.now(timezone.utc)
        report.completed_at = datetime.now(timezone.utc)
        report.progress = 42
        report.current_scanner = None
        report.error_message = "Scan cancelled by user"
        report.status = "failed"
        report.metadata = {
            "tools_used": ["semgrep"],
            "failed_tools": [],
            "selected_scanners": ["semgrep", "bandit"],
        }
        query = _ReportQuery(report, [])
        report_cls = MagicMock()
        report_cls.find_one = MagicMock(return_value=query)
        current_user = MagicMock()
        current_user.id = "user-1"

        with (
            patch.object(scan_operations, "ScanReport", report_cls),
            patch.object(
                scan_operations,
                "is_scan_cancelled",
                AsyncMock(return_value=False),
            ),
        ):
            response = await scan_operations.get_scan_status("scan-2", current_user)

        import json

        body = json.loads(response.body)
        assert body["is_cancelled"] is True
        assert body["progress"] == 42
        assert body["scan_state"]["phase"] == "cancelled"
        assert body["scan_state"]["progress"] == 42
        scanners = {entry["name"]: entry for entry in body["scan_state"]["scanners"]}
        assert scanners["semgrep"]["state"] == "completed"
        assert scanners["bandit"]["state"] == "skipped"
