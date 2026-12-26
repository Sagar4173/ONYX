from datetime import datetime
from typing import List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bson import ObjectId

from models.report import GitMetadata, ScanReport, ScanStatus, WebhookEvent
from routes.webhook.processor import WebhookProcessor

REPORT_ID = ObjectId("6a6f6177f12a0f77b5f73d9a")


def _git_metadata():
    return GitMetadata(
        repository_url="https://github.com/test/repo.git",
        branch="main",
        commit_hash="abc123",
        event_type="push",
    )


def _webhook_event():
    return WebhookEvent.model_construct(
        event_id="evt-test-1",
        event_type="push",
        repository_url="https://github.com/test/repo.git",
        status="received",
    )


def _project_mock():
    project_cls = MagicMock()
    project_cls.find_one = AsyncMock(return_value=None)
    return project_cls


def _scan_report_factory(created: List[ScanReport], naive_started_at: bool = False):
    def factory(**kwargs):
        report = ScanReport.model_construct(
            project_name=kwargs["project_name"],
            scan_id=kwargs["scan_id"],
            git_metadata=kwargs["git_metadata"],
            status=ScanStatus.PENDING,
        )
        report.id = REPORT_ID
        report.started_at = (
            datetime(2026, 8, 2, 10, 0, 0)
            if naive_started_at
            else None
        )
        created.append(report)
        return report

    return factory


class TestProviderDetection:
    """Webhook provider detection must work with ASGI-lowercased header names.

    FastAPI delivers header names lowercased (x-github-event), so the parser
    must not depend on original casing or real GitHub pushes are rejected.
    """

    async def test_github_push_parses_with_lowercase_headers(self):
        processor = WebhookProcessor()
        payload = {
            "ref": "refs/heads/main",
            "repository": {"clone_url": "https://github.com/test/repo.git"},
            "head_commit": {"id": "abc123", "message": "push test"},
        }
        headers = {"x-github-event": "push", "user-agent": "GitHub-Hookshot/abc"}

        captured = {}

        def event_factory(**kwargs):
            event = WebhookEvent.model_construct(**kwargs)
            object.__setattr__(event, "insert", AsyncMock())
            captured["event"] = event
            return event

        with (
            patch("routes.webhook.processor.WebhookEvent", new=event_factory),
            patch(
                "routes.webhook.processor.asyncio.create_task",
                lambda coro: coro.close(),
            ),
        ):
            event_id = await processor.process_webhook_event(payload, headers)

        assert event_id
        event = captured["event"]
        assert event.repository_url == "https://github.com/test/repo.git"
        assert event.branch == "main"
        assert event.commit_hash == "abc123"
        assert event.event_type == "push"
        event.insert.assert_awaited()

    async def test_generic_payload_still_parses_with_mixed_case_headers(self):
        processor = WebhookProcessor()
        payload = {
            "repository_url": "https://github.com/test/repo.git",
            "branch": "main",
            "commit_hash": "def456",
        }
        headers = {"User-Agent": "curl/8.0", "X-Custom-Header": "x"}

        captured = {}

        def event_factory(**kwargs):
            event = WebhookEvent.model_construct(**kwargs)
            object.__setattr__(event, "insert", AsyncMock())
            captured["event"] = event
            return event

        with (
            patch("routes.webhook.processor.WebhookEvent", new=event_factory),
            patch(
                "routes.webhook.processor.asyncio.create_task",
                lambda coro: coro.close(),
            ),
        ):
            event_id = await processor.process_webhook_event(payload, headers)

        assert event_id
        assert captured["event"].repository_url == "https://github.com/test/repo.git"


class TestProcessScanWorkflow:
    """Webhook-triggered scans must persist a string scan_report_id.

    Regression: an ObjectId was assigned to the str-typed field, which made
    every WebhookEvent.save() re-validate and fail, breaking the workflow.
    """

    async def test_scan_report_id_stored_as_string(self):
        processor = WebhookProcessor()
        webhook_event = _webhook_event()
        created: List[ScanReport] = []

        with (
            patch("models.project.Project", new=_project_mock()),
            patch("routes.webhook.processor.ScanReport", new=_scan_report_factory(created)),
            patch.object(ScanReport, "insert", new_callable=AsyncMock, create=True),
            patch.object(ScanReport, "save", new_callable=AsyncMock, create=True),
            patch.object(WebhookEvent, "save", new_callable=AsyncMock, create=True) as event_save,
            patch(
                "routes.webhook.scan_operations.process_real_scan",
                new_callable=AsyncMock,
                return_value="completed",
            ),
        ):
            await processor._process_scan_workflow(webhook_event, _git_metadata())

        assert created, "workflow did not create a scan report"
        assert isinstance(webhook_event.scan_report_id, str)
        assert webhook_event.scan_report_id == str(created[0].scan_id)
        assert webhook_event.status == "completed"
        event_save.assert_awaited()

    async def test_scanner_failure_records_event_and_fails_scan_report(self):
        processor = WebhookProcessor()
        webhook_event = _webhook_event()
        created: List[ScanReport] = []

        with (
            patch("models.project.Project", new=_project_mock()),
            patch(
                "routes.webhook.processor.ScanReport",
                new=_scan_report_factory(created, naive_started_at=True),
            ),
            patch.object(ScanReport, "insert", new_callable=AsyncMock, create=True),
            patch.object(ScanReport, "save", new_callable=AsyncMock, create=True) as report_save,
            patch.object(WebhookEvent, "save", new_callable=AsyncMock, create=True) as event_save,
            patch(
                "routes.webhook.scan_operations.process_real_scan",
                new_callable=AsyncMock,
                side_effect=RuntimeError("clone failed"),
            ),
        ):
            await processor._process_scan_workflow(webhook_event, _git_metadata())

        assert created, "workflow did not create a scan report"
        assert webhook_event.status == "failed"
        assert "clone failed" in webhook_event.error_message
        assert isinstance(webhook_event.scan_report_id, str)
        assert created[0].status == ScanStatus.FAILED
        assert created[0].duration_seconds >= 0
        event_save.assert_awaited()
        report_save.assert_awaited()

    async def test_push_is_skipped_when_auto_scan_is_disabled(self):
        processor = WebhookProcessor()
        webhook_event = _webhook_event()
        project = MagicMock()
        project.id = "proj-1"
        project.owner_id = "user-1"
        project.scan_config.auto_scan_on_push = False

        project_cls = MagicMock()
        project_cls.find_one = AsyncMock(return_value=project)
        scan_cls = MagicMock()

        with (
            patch("models.project.Project", new=project_cls),
            patch("routes.webhook.processor.ScanReport", new=scan_cls),
            patch.object(WebhookEvent, "save", new_callable=AsyncMock) as event_save,
            patch(
                "routes.webhook.scan_operations.process_real_scan",
                new_callable=AsyncMock,
            ) as run_scan,
        ):
            await processor._process_scan_workflow(webhook_event, _git_metadata())

        assert webhook_event.status == "skipped"
        assert webhook_event.scan_report_id is None
        scan_cls.assert_not_called()
        run_scan.assert_not_awaited()
        event_save.assert_awaited()

    async def test_push_runs_with_the_project_timeout_when_enabled(self):
        processor = WebhookProcessor()
        webhook_event = _webhook_event()
        created: List[ScanReport] = []
        project = MagicMock()
        project.id = "proj-1"
        project.owner_id = "user-1"
        project.scan_config.auto_scan_on_push = True
        project.scan_config.scan_timeout_minutes = 15
        project.scan_config.enabled_scanners = ["sast", "secrets"]

        project_cls = MagicMock()
        project_cls.find_one = AsyncMock(return_value=project)

        with (
            patch("models.project.Project", new=project_cls),
            patch(
                "routes.webhook.processor.ScanReport",
                new=_scan_report_factory(created),
            ),
            patch.object(ScanReport, "insert", new_callable=AsyncMock, create=True),
            patch.object(ScanReport, "save", new_callable=AsyncMock, create=True),
            patch.object(WebhookEvent, "save", new_callable=AsyncMock),
            patch(
                "routes.webhook.scan_operations.process_real_scan",
                new_callable=AsyncMock,
                return_value="completed",
            ) as run_scan,
        ):
            await processor._process_scan_workflow(webhook_event, _git_metadata())

        assert webhook_event.status == "completed"
        assert isinstance(webhook_event.scan_report_id, str)
        run_scan.assert_awaited_once()
        scan_id, scan_request, _ = run_scan.await_args.args
        assert scan_id == str(created[0].scan_id)
        assert run_scan.await_args.kwargs["timeout_seconds"] == 900
        assert scan_request.project_id == "proj-1"
        assert scan_request.scan_types == ["sast", "secrets"]

    async def test_push_forwards_project_dast_target_and_host_audit_opt_in(
        self, monkeypatch
    ):
        from config import settings

        monkeypatch.setattr(settings, "dast_target_allowlist", "")
        processor = WebhookProcessor()
        webhook_event = _webhook_event()
        created: List[ScanReport] = []
        project = MagicMock()
        project.id = "proj-1"
        project.owner_id = "user-1"
        project.scan_config.auto_scan_on_push = True
        project.scan_config.scan_timeout_minutes = 15
        project.scan_config.enabled_scanners = ["nuclei", "lynis"]
        project.scan_config.dast_target_url = "https://staging.example.com/app"
        project.scan_config.dast_authorized = True
        project.scan_config.host_audit_enabled = True

        project_cls = MagicMock()
        project_cls.find_one = AsyncMock(return_value=project)

        with (
            patch("models.project.Project", new=project_cls),
            patch(
                "routes.webhook.processor.ScanReport",
                new=_scan_report_factory(created),
            ),
            patch.object(ScanReport, "insert", new_callable=AsyncMock, create=True),
            patch.object(ScanReport, "save", new_callable=AsyncMock, create=True),
            patch.object(WebhookEvent, "save", new_callable=AsyncMock),
            patch(
                "routes.webhook.scan_operations.process_real_scan",
                new_callable=AsyncMock,
                return_value="completed",
            ) as run_scan,
        ):
            await processor._process_scan_workflow(webhook_event, _git_metadata())

        run_scan.assert_awaited_once()
        scan_request = run_scan.await_args.args[1]
        assert scan_request.scan_types == ["nuclei", "lynis"]
        assert scan_request.dast_target_url == "https://staging.example.com/app"
        assert scan_request.host_audit_enabled is True

    async def test_push_falls_back_to_supported_scanners_for_legacy_config(self):
        processor = WebhookProcessor()
        webhook_event = _webhook_event()
        created: List[ScanReport] = []
        project = MagicMock()
        project.id = "proj-1"
        project.owner_id = "user-1"
        project.scan_config.auto_scan_on_push = True
        project.scan_config.scan_timeout_minutes = 15
        project.scan_config.enabled_scanners = ["container"]

        project_cls = MagicMock()
        project_cls.find_one = AsyncMock(return_value=project)

        with (
            patch("models.project.Project", new=project_cls),
            patch(
                "routes.webhook.processor.ScanReport",
                new=_scan_report_factory(created),
            ),
            patch.object(ScanReport, "insert", new_callable=AsyncMock, create=True),
            patch.object(ScanReport, "save", new_callable=AsyncMock, create=True),
            patch.object(WebhookEvent, "save", new_callable=AsyncMock),
            patch(
                "routes.webhook.scan_operations.process_real_scan",
                new_callable=AsyncMock,
                return_value="completed",
            ) as run_scan,
        ):
            await processor._process_scan_workflow(webhook_event, _git_metadata())

        run_scan.assert_awaited_once()
        scan_request = run_scan.await_args.args[1]
        assert scan_request.scan_types == ["sast", "secrets", "dependency"]

    async def test_pull_request_scans_even_when_push_auto_scan_is_disabled(self):
        processor = WebhookProcessor()
        webhook_event = _webhook_event()
        created: List[ScanReport] = []
        project = MagicMock()
        project.id = "proj-1"
        project.owner_id = "user-1"
        project.scan_config.auto_scan_on_push = False
        project.scan_config.scan_timeout_minutes = 15
        project.scan_config.enabled_scanners = ["sast"]

        project_cls = MagicMock()
        project_cls.find_one = AsyncMock(return_value=project)
        metadata = _git_metadata().model_copy(
            update={"event_type": "pull_request", "pr_number": 7}
        )

        with (
            patch("models.project.Project", new=project_cls),
            patch(
                "routes.webhook.processor.ScanReport",
                new=_scan_report_factory(created),
            ),
            patch.object(ScanReport, "insert", new_callable=AsyncMock, create=True),
            patch.object(ScanReport, "save", new_callable=AsyncMock, create=True),
            patch.object(WebhookEvent, "save", new_callable=AsyncMock),
            patch(
                "routes.webhook.scan_operations.process_real_scan",
                new_callable=AsyncMock,
                return_value="completed",
            ) as run_scan,
        ):
            await processor._process_scan_workflow(webhook_event, metadata)

        run_scan.assert_awaited_once()
        assert webhook_event.status == "completed"

    async def test_scan_runner_failure_marks_event_and_report_failed(self):
        processor = WebhookProcessor()
        webhook_event = _webhook_event()
        created: List[ScanReport] = []

        with (
            patch("models.project.Project", new=_project_mock()),
            patch(
                "routes.webhook.processor.ScanReport",
                new=_scan_report_factory(created),
            ),
            patch.object(ScanReport, "insert", new_callable=AsyncMock, create=True),
            patch.object(ScanReport, "save", new_callable=AsyncMock, create=True),
            patch.object(WebhookEvent, "save", new_callable=AsyncMock) as event_save,
            patch(
                "routes.webhook.scan_operations.process_real_scan",
                new_callable=AsyncMock,
                side_effect=RuntimeError("scan exploded"),
            ),
        ):
            await processor._process_scan_workflow(webhook_event, _git_metadata())

        assert webhook_event.status == "failed"
        assert "scan exploded" in webhook_event.error_message
        assert isinstance(webhook_event.scan_report_id, str)
        assert created[0].status == ScanStatus.FAILED
        event_save.assert_awaited()

    @pytest.mark.asyncio
    async def test_process_webhook_event_redacts_repository_url(self):
        processor = WebhookProcessor()
        metadata = GitMetadata(
            repository_url="https://ghp_secret@github.com/test/repo",
            branch="main",
            commit_hash="abc123",
            commit_message="Test commit",
            commit_author="Test",
            event_type="push",
        )

        with (
            patch.object(processor, "_parse_webhook_data", return_value=metadata),
            patch.object(processor, "_process_scan_workflow", new_callable=AsyncMock),
            patch("routes.webhook.processor.WebhookEvent") as mock_event_cls,
        ):
            mock_event = MagicMock()
            mock_event_cls.return_value = mock_event
            mock_event.insert = AsyncMock()

            await processor.process_webhook_event(
                {
                    "repository": {
                        "clone_url": "https://ghp_secret@github.com/test/repo",
                        "html_url": "https://github.com/test/repo",
                    }
                },
                {},
            )

        event_kwargs = mock_event_cls.call_args.kwargs
        assert event_kwargs["repository_url"] == "https://github.com/test/repo"
        assert event_kwargs["payload"]["repository"]["clone_url"] == (
            "https://github.com/test/repo"
        )
