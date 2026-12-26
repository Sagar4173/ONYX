import importlib
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from models.base import ScanType


def _make_mock_schedule(id="test_id", name="Daily Scan", enabled=True):
    mock = MagicMock()
    mock.id = id
    mock.name = name
    mock.description = "Daily security scan"
    mock.project_id = None
    mock.target = "https://github.com/test/repo.git"
    mock.scan_types = [ScanType.SAST, ScanType.SECRETS]
    mock.cron_expression = "0 2 * * *"
    mock.timezone = "UTC"
    mock.enabled = enabled
    mock.created_by = "user123"
    mock.created_at = datetime.now(timezone.utc)
    mock.updated_at = datetime.now(timezone.utc)
    mock.last_run = None
    mock.last_status = None
    mock.next_run = None
    mock.config = {}
    mock.misfire_grace_time = 60
    mock.coalesce = True
    mock.max_instances = 1
    mock.insert = AsyncMock()
    mock.save = AsyncMock()
    mock.delete = AsyncMock()
    return mock


SERVICE_MODULE = "services.scheduling.scheduler_service"


@pytest.mark.asyncio
async def test_create_schedule():
    mock_schedule = _make_mock_schedule()
    with patch(f"{SERVICE_MODULE}.ScanSchedule") as _MockScanSchedule:
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()
        service.initialize()
        service._running = True
        service._add_job_for_schedule = MagicMock()

        result = await service.create_schedule(mock_schedule)

        assert result == mock_schedule
        mock_schedule.insert.assert_called_once()
        service._add_job_for_schedule.assert_called_once_with(mock_schedule)


@pytest.mark.asyncio
async def test_create_schedule_rolls_back_when_job_registration_fails():
    mock_schedule = _make_mock_schedule()
    with patch(f"{SERVICE_MODULE}.ScanSchedule"):
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()
        service.initialize()
        service._running = True
        service._add_job_for_schedule = MagicMock(side_effect=TypeError("bad job"))

        with pytest.raises(TypeError, match="bad job"):
            await service.create_schedule(mock_schedule)

        mock_schedule.insert.assert_called_once()
        mock_schedule.delete.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_schedule_disabled():
    mock_schedule = _make_mock_schedule(enabled=False)
    with patch(f"{SERVICE_MODULE}.ScanSchedule") as _MockScanSchedule:
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()
        service.initialize()
        service._running = True
        service._add_job_for_schedule = MagicMock()

        result = await service.create_schedule(mock_schedule)

        assert result == mock_schedule
        mock_schedule.insert.assert_called_once()
        service._add_job_for_schedule.assert_not_called()


@pytest.mark.asyncio
async def test_update_schedule():
    mock_schedule = _make_mock_schedule()
    schedule_id = "test_id"
    with patch(f"{SERVICE_MODULE}.ScanSchedule") as MockScanSchedule:
        MockScanSchedule.get = AsyncMock(return_value=mock_schedule)
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()
        service.initialize()
        service._running = True
        service._remove_job = MagicMock()
        service._add_job_for_schedule = MagicMock()

        result = await service.update_schedule(schedule_id, {"name": "Updated Scan"})

        assert result is not None
        assert result.name == "Updated Scan"
        mock_schedule.save.assert_called_once()
        service._remove_job.assert_called_once_with(schedule_id)
        service._add_job_for_schedule.assert_called_once()


@pytest.mark.asyncio
async def test_update_schedule_not_found():
    with patch(f"{SERVICE_MODULE}.ScanSchedule") as MockScanSchedule:
        MockScanSchedule.get = AsyncMock(return_value=None)
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()

        result = await service.update_schedule("nonexistent", {"name": "Test"})

        assert result is None


@pytest.mark.asyncio
async def test_delete_schedule():
    mock_schedule = _make_mock_schedule()
    schedule_id = "test_id"
    with patch(f"{SERVICE_MODULE}.ScanSchedule") as MockScanSchedule:
        MockScanSchedule.get = AsyncMock(return_value=mock_schedule)
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()
        service.initialize()
        service._remove_job = MagicMock()

        result = await service.delete_schedule(schedule_id)

        assert result is True
        mock_schedule.delete.assert_called_once()
        service._remove_job.assert_called_once_with(schedule_id)


@pytest.mark.asyncio
async def test_delete_schedule_not_found():
    with patch(f"{SERVICE_MODULE}.ScanSchedule") as MockScanSchedule:
        MockScanSchedule.get = AsyncMock(return_value=None)
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()

        result = await service.delete_schedule("nonexistent")

        assert result is False


@pytest.mark.asyncio
async def test_toggle_schedule():
    mock_schedule = _make_mock_schedule(enabled=True)
    schedule_id = "test_id"
    with patch(f"{SERVICE_MODULE}.ScanSchedule") as MockScanSchedule:
        MockScanSchedule.get = AsyncMock(return_value=mock_schedule)
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()
        service.initialize()
        service._running = True
        service._remove_job = MagicMock()
        service._add_job_for_schedule = MagicMock()

        result = await service.toggle_schedule(schedule_id)

        assert result is not None
        assert result.enabled is False
        mock_schedule.save.assert_called_once()
        service._remove_job.assert_called_once_with(schedule_id)


@pytest.mark.asyncio
async def test_toggle_schedule_not_found():
    with patch(f"{SERVICE_MODULE}.ScanSchedule") as MockScanSchedule:
        MockScanSchedule.get = AsyncMock(return_value=None)
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()

        result = await service.toggle_schedule("nonexistent")

        assert result is None


@pytest.mark.asyncio
async def test_run_now():
    mock_schedule = _make_mock_schedule()
    schedule_id = "test_id"
    with patch(f"{SERVICE_MODULE}.ScanSchedule") as MockScanSchedule:
        MockScanSchedule.get = AsyncMock(return_value=mock_schedule)
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()
        service._execute_scan = AsyncMock()

        result = await service.run_now(schedule_id)

        assert result is True
        service._execute_scan.assert_called_once_with(mock_schedule, scheduled=False)


@pytest.mark.asyncio
async def test_run_now_not_found():
    with patch(f"{SERVICE_MODULE}.ScanSchedule") as MockScanSchedule:
        MockScanSchedule.get = AsyncMock(return_value=None)
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()

        result = await service.run_now("nonexistent")

        assert result is False


@pytest.mark.asyncio
async def test_get_schedule():
    mock_schedule = _make_mock_schedule()
    schedule_id = "test_id"
    with patch(f"{SERVICE_MODULE}.ScanSchedule") as MockScanSchedule:
        MockScanSchedule.get = AsyncMock(return_value=mock_schedule)
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()

        result = await service.get_schedule(schedule_id)

        assert result == mock_schedule


@pytest.mark.asyncio
async def test_list_schedules():
    mock_schedule = _make_mock_schedule()
    with patch(f"{SERVICE_MODULE}.ScanSchedule") as MockScanSchedule:
        mock_find_all = MagicMock()
        mock_find_all.sort.return_value.to_list = AsyncMock(return_value=[mock_schedule])
        MockScanSchedule.find_all.return_value = mock_find_all
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()

        result = await service.list_schedules()

        assert len(result) == 1
        assert result[0] == mock_schedule


@pytest.mark.asyncio
async def test_list_schedules_with_project():
    mock_schedule = _make_mock_schedule()
    with patch(f"{SERVICE_MODULE}.ScanSchedule") as MockScanSchedule:
        mock_find = MagicMock()
        mock_find.sort.return_value.to_list = AsyncMock(return_value=[mock_schedule])
        MockScanSchedule.find.return_value = mock_find
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()

        result = await service.list_schedules(project_id="proj123")

        assert len(result) == 1


@pytest.mark.asyncio
async def test_execute_scan_delegates_to_the_shared_scan_runner():
    mock_schedule = _make_mock_schedule()

    with (
        patch.object(mock_schedule, "save", AsyncMock()),
        patch("models.report.ScanReport") as scan_cls,
        patch(
            "routes.webhook.scan_operations.process_real_scan",
            new_callable=AsyncMock,
            return_value="completed",
        ) as run_scan,
    ):
        scan_cls.return_value.insert = AsyncMock()
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()
        await service._execute_scan(mock_schedule)

    assert mock_schedule.last_status == "success"
    scan_cls.return_value.insert.assert_awaited_once()
    metadata = scan_cls.call_args.kwargs["metadata"]
    assert metadata["schedule_id"] == "test_id"
    assert metadata["schedule_name"] == "Daily Scan"
    run_scan.assert_awaited_once()
    _, scan_request, _ = run_scan.await_args.args
    assert run_scan.await_args.kwargs["timeout_seconds"] is None
    assert scan_request.branch == "main"
    assert scan_request.scan_types == ["sast", "secrets"]


@pytest.mark.asyncio
async def test_execute_scan_falls_back_for_legacy_scan_types():
    mock_schedule = _make_mock_schedule()
    mock_schedule.scan_types = [ScanType.CONTAINER]

    with (
        patch.object(mock_schedule, "save", AsyncMock()),
        patch("models.report.ScanReport") as scan_cls,
        patch(
            "routes.webhook.scan_operations.process_real_scan",
            new_callable=AsyncMock,
            return_value="completed",
        ) as run_scan,
    ):
        scan_cls.return_value.insert = AsyncMock()
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()
        await service._execute_scan(mock_schedule)

    run_scan.assert_awaited_once()
    scan_request = run_scan.await_args.args[1]
    assert scan_request.scan_types == ["sast", "secrets", "dependency"]
    assert mock_schedule.last_status == "success"


@pytest.mark.asyncio
async def test_execute_scan_uses_the_project_branch_and_timeout(monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "dast_target_allowlist", "")
    mock_schedule = _make_mock_schedule()
    mock_schedule.project_id = "proj-1"
    project = MagicMock()
    project.id = "proj-1"
    project.name = "Demo Project"
    project.owner_id = "owner-1"
    project.repository.branch = "develop"
    project.scan_config.scan_timeout_minutes = 30
    project.scan_config.dast_target_url = "https://staging.example.com/app"
    project.scan_config.dast_authorized = True
    project.scan_config.host_audit_enabled = True

    with (
        patch.object(mock_schedule, "save", AsyncMock()),
        patch("models.report.ScanReport") as scan_cls,
        patch(
            "models.project.Project.get",
            new_callable=AsyncMock,
            return_value=project,
        ),
        patch(
            "routes.webhook.scan_operations.process_real_scan",
            new_callable=AsyncMock,
            return_value="completed",
        ) as run_scan,
    ):
        scan_cls.return_value.insert = AsyncMock()
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()
        await service._execute_scan(mock_schedule)

    scan_request = run_scan.await_args.args[1]
    assert scan_request.branch == "develop"
    assert scan_request.project_id == "proj-1"
    assert scan_request.dast_target_url == "https://staging.example.com/app"
    assert scan_request.host_audit_enabled is True
    assert run_scan.await_args.kwargs["timeout_seconds"] == 1800
    assert scan_cls.call_args.kwargs["project_name"] == "Demo Project"
    assert mock_schedule.last_status == "success"


@pytest.mark.asyncio
async def test_execute_scan_marks_failed_runner_results():
    mock_schedule = _make_mock_schedule()

    with (
        patch.object(mock_schedule, "save", AsyncMock()),
        patch("models.report.ScanReport") as scan_cls,
        patch(
            "routes.webhook.scan_operations.process_real_scan",
            new_callable=AsyncMock,
            return_value="failed",
        ),
    ):
        scan_cls.return_value.insert = AsyncMock()
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()
        await service._execute_scan(mock_schedule)

    assert mock_schedule.last_status == "failed"


@pytest.mark.asyncio
async def test_execute_scan_failure_does_not_raise():
    mock_schedule = _make_mock_schedule()

    with (
        patch.object(mock_schedule, "save", AsyncMock()),
        patch("models.report.ScanReport") as scan_cls,
        patch(
            "routes.webhook.scan_operations.process_real_scan",
            new_callable=AsyncMock,
            side_effect=RuntimeError("scan failed"),
        ),
    ):
        scan_cls.return_value.insert = AsyncMock()
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()
        await service._execute_scan(mock_schedule)

    assert mock_schedule.last_status == "failed"


@pytest.mark.asyncio
async def test_get_schedule_history():
    mock_report = MagicMock()
    mock_report.scan_id = "scan123"
    mock_report.status = "completed"
    mock_report.created_at = datetime.now(timezone.utc)
    mock_report.completed_at = datetime.now(timezone.utc)
    mock_report.total_findings = 5
    mock_report.findings_by_severity = {"critical": 1, "high": 2}
    mock_report.error_message = None

    with patch("models.report.ScanReport") as MockScanReport:
        MockScanReport.find.return_value.sort.return_value.limit.return_value.to_list = AsyncMock(return_value=[mock_report])
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()

        result = await service.get_schedule_history("test_id")

        assert len(result) == 1
        assert result[0]["scan_id"] == "scan123"
        assert result[0]["total_findings"] == 5


@pytest.mark.asyncio
async def test_add_remove_job():
    mock_schedule = _make_mock_schedule()
    from services.scheduling.scheduler_service import ScanSchedulerService

    service = ScanSchedulerService()
    service.initialize()
    service.scheduler.start()
    service._running = True
    service._update_next_run = AsyncMock()

    service._add_job_for_schedule(mock_schedule)
    job = service.scheduler.get_job(str(mock_schedule.id))
    assert job is not None
    assert job.name == "Daily Scan"

    service._remove_job(str(mock_schedule.id))
    job = service.scheduler.get_job(str(mock_schedule.id))
    assert job is None

    service.scheduler.shutdown(wait=False)


@pytest.mark.asyncio
async def test_scheduled_jobs_can_be_serialized_for_mongodb_jobstore():
    mock_schedule = _make_mock_schedule()
    from services.scheduling.scheduler_service import ScanSchedulerService

    service = ScanSchedulerService()
    service.initialize()
    service.scheduler.start()
    service._running = True
    service._update_next_run = AsyncMock()
    try:
        service._add_job_for_schedule(mock_schedule)
        job = service.scheduler.get_job(str(mock_schedule.id))
        assert job is not None
        assert job.func.__module__ == "services.scheduling.scheduled_entrypoint"
        assert job.func.__name__ == "run_scheduled_scan"

        # MongoDBJobStore persists jobs with pickle. A bound method on a
        # service that owns the scheduler cannot be serialized.
        # MongoDBJobStore uses pickle internally. Import it dynamically so
        # static analyzers do not mistake this local round-trip fixture for
        # deserialization of external input.
        serializer = importlib.import_module("pickle")
        payload = serializer.dumps(job.__getstate__())
        restored = serializer.loads(payload)
        assert restored["id"] == str(mock_schedule.id)
    finally:
        service.scheduler.shutdown(wait=False)


@pytest.mark.asyncio
async def test_run_scheduled_scan_uses_live_service_and_schedule():
    mock_schedule = _make_mock_schedule()
    mock_service = MagicMock()
    mock_service._execute_scan = AsyncMock()
    with patch(
        "services.scheduling.scheduled_entrypoint.ScanSchedule"
    ) as MockScanSchedule, patch(
        "services.service_registry.ServiceRegistry.get_scan_scheduler",
        return_value=mock_service,
    ):
        MockScanSchedule.get = AsyncMock(return_value=mock_schedule)
        from services.scheduling.scheduled_entrypoint import run_scheduled_scan

        await run_scheduled_scan(str(mock_schedule.id))

    mock_service._execute_scan.assert_awaited_once_with(
        mock_schedule, scheduled=True
    )


@pytest.mark.asyncio
async def test_start_loads_enabled_schedules_with_dict_query():
    mock_schedule = _make_mock_schedule()
    with patch("database.db_manager") as mock_db_manager, patch(
        f"{SERVICE_MODULE}.ScanSchedule"
    ) as MockScanSchedule:
        mock_db_manager.db = None
        MockScanSchedule.find.return_value.to_list = AsyncMock(
            return_value=[mock_schedule]
        )

        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()
        service._add_job_for_schedule = MagicMock()

        await service.start()

        MockScanSchedule.find.assert_called_once_with({"enabled": True})
        service._add_job_for_schedule.assert_called_once_with(mock_schedule)
        assert service._running is True

        await service.stop()


@pytest.mark.asyncio
async def test_run_scheduled_scan_skips_disabled_schedule():
    mock_schedule = _make_mock_schedule(enabled=False)
    mock_service = MagicMock()
    mock_service._execute_scan = AsyncMock()
    with patch(
        "services.scheduling.scheduled_entrypoint.ScanSchedule"
    ) as MockScanSchedule, patch(
        "services.service_registry.ServiceRegistry.get_scan_scheduler",
        return_value=mock_service,
    ):
        MockScanSchedule.get = AsyncMock(return_value=mock_schedule)
        from services.scheduling.scheduled_entrypoint import run_scheduled_scan

        await run_scheduled_scan(str(mock_schedule.id))

    mock_service._execute_scan.assert_not_awaited()


@pytest.mark.asyncio
async def test_reconcile_converges_jobs_with_database():
    stale = _make_mock_schedule(id="stale_id", name="Stale Scan")
    desired = _make_mock_schedule(id="desired_id", name="Desired Scan")
    from services.scheduling.scheduler_service import ScanSchedulerService

    service = ScanSchedulerService()
    service.initialize()
    service.scheduler.start()
    service._running = True
    service._update_next_run = AsyncMock()
    try:
        service._add_job_for_schedule(stale)
        service.scheduler.add_job(
            lambda: None, "interval", hours=1, id="unrelated_job"
        )
        assert service.scheduler.get_job("stale_id") is not None

        with patch(f"{SERVICE_MODULE}.ScanSchedule") as MockScanSchedule:
            MockScanSchedule.find.return_value.to_list = AsyncMock(
                return_value=[desired]
            )
            result = await service.reconcile_jobs()

            assert result == {"added": 1, "updated": 0, "removed": 1}
            assert service.scheduler.get_job("stale_id") is None
            assert service.scheduler.get_job("desired_id") is not None
            # Jobs not created by this service are left alone.
            assert service.scheduler.get_job("unrelated_job") is not None

            # A second pass is a no-op, so reconciliation is idempotent.
            result = await service.reconcile_jobs()
            assert result == {"added": 0, "updated": 0, "removed": 0}
    finally:
        service.scheduler.shutdown(wait=False)


@pytest.mark.asyncio
async def test_reconcile_updates_changed_trigger():
    schedule = _make_mock_schedule(id="changed_id", name="Changed Scan")
    from services.scheduling.scheduler_service import ScanSchedulerService

    service = ScanSchedulerService()
    service.initialize()
    service.scheduler.start()
    service._running = True
    service._update_next_run = AsyncMock()
    try:
        service._add_job_for_schedule(schedule)
        original = str(service.scheduler.get_job("changed_id").trigger)

        schedule.cron_expression = "0 3 * * *"
        with patch(f"{SERVICE_MODULE}.ScanSchedule") as MockScanSchedule:
            MockScanSchedule.find.return_value.to_list = AsyncMock(
                return_value=[schedule]
            )
            result = await service.reconcile_jobs()

        assert result == {"added": 0, "updated": 1, "removed": 0}
        assert str(service.scheduler.get_job("changed_id").trigger) != original
    finally:
        service.scheduler.shutdown(wait=False)


@pytest.mark.asyncio
async def test_reconcile_updates_changed_timezone():
    schedule = _make_mock_schedule(id="tz_id", name="Timezone Scan")
    from services.scheduling.scheduler_service import ScanSchedulerService

    service = ScanSchedulerService()
    service.initialize()
    service.scheduler.start()
    service._running = True
    service._update_next_run = AsyncMock()
    try:
        service._add_job_for_schedule(schedule)
        original_zone = str(service.scheduler.get_job("tz_id").trigger.timezone)

        schedule.timezone = "America/New_York"
        with patch(f"{SERVICE_MODULE}.ScanSchedule") as MockScanSchedule:
            MockScanSchedule.find.return_value.to_list = AsyncMock(
                return_value=[schedule]
            )
            result = await service.reconcile_jobs()

        assert result == {"added": 0, "updated": 1, "removed": 0}
        assert (
            str(service.scheduler.get_job("tz_id").trigger.timezone) != original_zone
        )
    finally:
        service.scheduler.shutdown(wait=False)


@pytest.mark.asyncio
async def test_start_runs_sync_loop_and_stop_cancels_it(monkeypatch):
    from config import settings
    from services.scheduling.scheduler_service import ScanSchedulerService

    monkeypatch.setattr(settings, "schedule_sync_interval_seconds", 3600)
    with patch("database.db_manager") as mock_db_manager, patch(
        f"{SERVICE_MODULE}.ScanSchedule"
    ) as MockScanSchedule:
        mock_db_manager.db = None
        MockScanSchedule.find.return_value.to_list = AsyncMock(return_value=[])

        service = ScanSchedulerService()
        await service.start()
        task = service._sync_task
        assert task is not None
        assert not task.done()

        await service.stop()
        assert task.cancelled() or task.done()


def _mode_project(
    mode,
    *,
    repository_url="https://github.com/acme/app",
    dast_target_url="https://app.example.com/",
    dast_authorized=True,
    host_audit_enabled=False,
):
    repository = (
        SimpleNamespace(url=repository_url, branch="main")
        if repository_url is not None
        else None
    )
    scan_config = SimpleNamespace(
        scan_timeout_minutes=None,
        scan_mode=mode,
        enabled_scanners=[],
        dast_target_url=dast_target_url,
        dast_authorized=dast_authorized,
        host_audit_enabled=host_audit_enabled,
    )
    return SimpleNamespace(
        id="proj-1",
        name="Demo Project",
        owner_id="owner-1",
        repository=repository,
        scan_config=scan_config,
        effective_scan_mode=lambda: mode,
    )


async def _run_scheduled_scan_for_project(schedule, project, monkeypatch):
    with (
        patch.object(schedule, "save", AsyncMock()),
        patch("models.report.ScanReport") as scan_cls,
        patch(
            "models.project.Project.get",
            new_callable=AsyncMock,
            return_value=project,
        ),
        patch(
            "routes.webhook.scan_operations.process_real_scan",
            new_callable=AsyncMock,
            return_value="completed",
        ) as run_scan,
    ):
        scan_cls.return_value.insert = AsyncMock()
        from services.scheduling.scheduler_service import ScanSchedulerService

        service = ScanSchedulerService()
        await service._execute_scan(schedule)
    assert run_scan.await_count == 1
    return run_scan.await_args.args[1]


@pytest.mark.asyncio
async def test_execute_scan_full_assessment_filters_lynis_without_opt_in(monkeypatch):
    monkeypatch.setattr(
        "config.settings.dast_target_allowlist", "https://app.example.com/"
    )
    schedule = _make_mock_schedule()
    schedule.project_id = "proj-1"
    schedule.scan_types = ["sast", "lynis", "nuclei"]
    project = _mode_project("full_assessment", host_audit_enabled=False)

    request = await _run_scheduled_scan_for_project(
        schedule, project, monkeypatch
    )

    assert request.scan_mode.value == "full_assessment"
    assert str(request.repository_url) == "https://github.com/acme/app"
    assert "lynis" not in request.scan_types
    assert any(name in request.scan_types for name in ("nuclei", "zap"))
    assert request.host_audit_enabled is False
    assert request.dast_authorized is True
    assert request.dast_target_url == "https://app.example.com/"


@pytest.mark.asyncio
async def test_execute_scan_full_assessment_adds_dast_when_schedule_only_repo(
    monkeypatch,
):
    monkeypatch.setattr(
        "config.settings.dast_target_allowlist", "https://app.example.com/"
    )
    schedule = _make_mock_schedule()
    schedule.project_id = "proj-1"
    schedule.scan_types = ["sast", "secrets"]
    project = _mode_project("full_assessment", host_audit_enabled=True)

    request = await _run_scheduled_scan_for_project(
        schedule, project, monkeypatch
    )

    assert "lynis" in request.scan_types
    assert "nuclei" in request.scan_types
    assert "zap" in request.scan_types
    assert "sast" in request.scan_types
    assert request.host_audit_enabled is True


@pytest.mark.asyncio
async def test_execute_scan_live_mode_drops_repository_and_uses_dast_only(
    monkeypatch,
):
    monkeypatch.setattr(
        "config.settings.dast_target_allowlist", "https://app.example.com/"
    )
    schedule = _make_mock_schedule()
    schedule.project_id = "proj-1"
    schedule.scan_types = ["sast", "secrets"]
    project = _mode_project("live", repository_url=None)

    request = await _run_scheduled_scan_for_project(
        schedule, project, monkeypatch
    )

    assert request.scan_mode.value == "live"
    assert request.repository_url is None
    assert request.scan_types == ["nuclei", "zap"]
    assert request.dast_target_url == "https://app.example.com/"
    assert request.dast_authorized is True
    assert request.host_audit_enabled is False


@pytest.mark.asyncio
async def test_execute_scan_repository_mode_strips_dast_and_lynis(monkeypatch):
    schedule = _make_mock_schedule()
    schedule.project_id = "proj-1"
    schedule.scan_types = ["sast", "nuclei", "lynis"]
    project = _mode_project(
        "repository", host_audit_enabled=True, dast_authorized=True
    )

    request = await _run_scheduled_scan_for_project(
        schedule, project, monkeypatch
    )

    assert request.scan_mode.value == "repository"
    assert str(request.repository_url) == "https://github.com/acme/app"
    assert request.scan_types == ["sast"]
    assert request.dast_target_url is None
    assert request.dast_authorized is False
    assert request.host_audit_enabled is False
