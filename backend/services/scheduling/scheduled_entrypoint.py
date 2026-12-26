"""APScheduler entrypoint for persisted scheduled scans.

This lives outside ``scheduler_service`` so the scheduler implementation does
not import ``service_registry`` (directly or through this callback), which
would create a module import cycle. APScheduler resolves the job function by
textual reference and pickles that reference for MongoDBJobStore.
"""

import logging

from models.schedule import ScanSchedule

logger = logging.getLogger(__name__)


async def run_scheduled_scan(schedule_id: str) -> None:
    """Run one persisted scheduled scan using the live worker service."""
    from services.service_registry import ServiceRegistry

    service = ServiceRegistry.get_scan_scheduler()
    if service is None:
        logger.error(
            "Scheduled scan %s skipped: scheduler service is unavailable",
            schedule_id,
        )
        return

    schedule = await ScanSchedule.get(schedule_id)
    if schedule is None:
        logger.warning(
            "Scheduled scan %s skipped: the schedule no longer exists",
            schedule_id,
        )
        return

    if not schedule.enabled:
        # A peer may still hold a job for a schedule that was disabled after
        # this worker last reconciled. Re-check at execution time.
        logger.info(
            "Scheduled scan %s skipped: the schedule is disabled",
            schedule_id,
        )
        return

    await service._execute_scan(schedule, scheduled=True)
