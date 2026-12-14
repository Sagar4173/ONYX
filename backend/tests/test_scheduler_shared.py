"""Scheduler shared-lease coordination tests."""
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis
import pytest
from fakeredis import FakeAsyncRedis

from config import settings
from models.base import ScanType
from services.infrastructure.shared_state import shared_key
from utils.redis_lock import acquire_lease

SERVICE_MODULE = "services.scheduling.scheduler_service"


def _make_schedule(schedule_id="schedule-1"):
    schedule = MagicMock()
    schedule.id = schedule_id
    schedule.name = "Daily Scan"
    schedule.project_id = None
    schedule.target = "https://github.com/test/repo.git"
    schedule.scan_types = [ScanType.SAST]
    schedule.cron_expression = "0 2 * * *"
    schedule.timezone = "UTC"
    schedule.created_by = "user-1"
    schedule.last_status = None
    schedule.last_run = None
    schedule.save = AsyncMock()
    return schedule


@pytest.fixture
async def fake_redis():
    server = fakeredis.FakeServer()
    client = FakeAsyncRedis(server=server, decode_responses=True)
    yield client
    await client.aclose()


class TestScheduledScanLease:
    async def test_skips_when_another_worker_holds_the_lease(
        self, fake_redis, monkeypatch
    ):
        monkeypatch.setattr(settings, "redis_url", "redis://localhost:6379/0")
        schedule = _make_schedule()
        lease_key = shared_key("schedule", str(schedule.id))
        token = await acquire_lease(fake_redis, lease_key, 60)
        assert token is not None

        with (
            patch(f"{SERVICE_MODULE}.get_redis", AsyncMock(return_value=fake_redis)),
            patch(
                "routes.webhook.scan_operations.process_real_scan"
            ) as run_scan,
        ):
            from services.scheduling.scheduler_service import ScanSchedulerService

            service = ScanSchedulerService()
            await service._execute_scan(schedule, scheduled=True)

        run_scan.assert_not_called()
        schedule.save.assert_not_awaited()
        assert schedule.last_status is None

    async def test_skips_scheduled_run_when_redis_is_unavailable(self, monkeypatch):
        monkeypatch.setattr(settings, "redis_url", "redis://localhost:6379/0")
        schedule = _make_schedule()

        with (
            patch(f"{SERVICE_MODULE}.get_redis", AsyncMock(return_value=None)),
            patch(
                "routes.webhook.scan_operations.process_real_scan"
            ) as run_scan,
        ):
            from services.scheduling.scheduler_service import ScanSchedulerService

            service = ScanSchedulerService()
            await service._execute_scan(schedule, scheduled=True)

        run_scan.assert_not_called()
        schedule.save.assert_not_awaited()

    async def test_manual_run_still_executes_when_redis_is_unavailable(
        self, monkeypatch
    ):
        monkeypatch.setattr(settings, "redis_url", "redis://localhost:6379/0")
        schedule = _make_schedule()

        with (
            patch(f"{SERVICE_MODULE}.get_redis", AsyncMock(return_value=None)),
            patch("models.report.ScanReport") as scan_report,
            patch(
                "routes.webhook.scan_operations.process_real_scan",
                new_callable=AsyncMock,
                return_value="failed",
            ),
        ):
            scan_report.return_value.insert = AsyncMock()
            from services.scheduling.scheduler_service import ScanSchedulerService

            service = ScanSchedulerService()
            await service._execute_scan(schedule, scheduled=False)

        assert schedule.last_status == "failed"
        schedule.save.assert_awaited()

    async def test_skips_scheduled_run_when_lease_acquisition_errors(
        self, monkeypatch
    ):
        monkeypatch.setattr(settings, "redis_url", "redis://localhost:6379/0")
        schedule = _make_schedule()

        with (
            patch(f"{SERVICE_MODULE}.get_redis", AsyncMock(return_value=MagicMock())),
            patch(
                f"{SERVICE_MODULE}.acquire_lease",
                AsyncMock(side_effect=ConnectionError("gone")),
            ),
            patch(
                "routes.webhook.scan_operations.process_real_scan"
            ) as run_scan,
        ):
            from services.scheduling.scheduler_service import ScanSchedulerService

            service = ScanSchedulerService()
            await service._execute_scan(schedule, scheduled=True)

        run_scan.assert_not_called()
        schedule.save.assert_not_awaited()

    async def test_manual_run_proceeds_when_lease_acquisition_errors(
        self, monkeypatch
    ):
        monkeypatch.setattr(settings, "redis_url", "redis://localhost:6379/0")
        schedule = _make_schedule()

        with (
            patch(f"{SERVICE_MODULE}.get_redis", AsyncMock(return_value=MagicMock())),
            patch(
                f"{SERVICE_MODULE}.acquire_lease",
                AsyncMock(side_effect=ConnectionError("gone")),
            ),
            patch("models.report.ScanReport") as scan_report,
            patch(
                "routes.webhook.scan_operations.process_real_scan",
                new_callable=AsyncMock,
                return_value="failed",
            ),
        ):
            scan_report.return_value.insert = AsyncMock()
            from services.scheduling.scheduler_service import ScanSchedulerService

            service = ScanSchedulerService()
            await service._execute_scan(schedule, scheduled=False)

        assert schedule.last_status == "failed"
        schedule.save.assert_awaited()

    async def test_lease_is_released_after_success(self, fake_redis, monkeypatch):
        monkeypatch.setattr(settings, "redis_url", "redis://localhost:6379/0")
        schedule = _make_schedule()
        lease_key = shared_key("schedule", str(schedule.id))

        with (
            patch(f"{SERVICE_MODULE}.get_redis", AsyncMock(return_value=fake_redis)),
            patch("models.report.ScanReport") as scan_report,
            patch(
                "routes.webhook.scan_operations.process_real_scan",
                new_callable=AsyncMock,
                return_value="completed",
            ),
        ):
            scan_report.return_value.insert = AsyncMock()
            from services.scheduling.scheduler_service import ScanSchedulerService

            service = ScanSchedulerService()
            await service._execute_scan(schedule, scheduled=True)

        assert schedule.last_status == "success"
        assert await fake_redis.get(lease_key) is None

    async def test_lease_is_released_after_failure(self, fake_redis, monkeypatch):
        monkeypatch.setattr(settings, "redis_url", "redis://localhost:6379/0")
        schedule = _make_schedule()
        lease_key = shared_key("schedule", str(schedule.id))

        with (
            patch(f"{SERVICE_MODULE}.get_redis", AsyncMock(return_value=fake_redis)),
            patch("models.report.ScanReport") as scan_report,
            patch(
                "routes.webhook.scan_operations.process_real_scan",
                new_callable=AsyncMock,
                side_effect=RuntimeError("scan failed"),
            ),
        ):
            scan_report.return_value.insert = AsyncMock()
            from services.scheduling.scheduler_service import ScanSchedulerService

            service = ScanSchedulerService()
            await service._execute_scan(schedule, scheduled=True)

        assert schedule.last_status == "failed"
        assert await fake_redis.get(lease_key) is None
