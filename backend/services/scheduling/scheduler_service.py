import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from apscheduler.jobstores.mongodb import MongoDBJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from pymongo import MongoClient

from config import settings
from models.schedule import ScanSchedule
from services.infrastructure.shared_state import get_redis, shared_key
from utils.redis_lock import acquire_lease, release_lease
from utils.scan_selection import ensure_executable_scan_types

logger = logging.getLogger(__name__)


def _validate_cron(expression: str) -> None:
    """Raise ValueError if the cron expression cannot be parsed by APScheduler."""
    try:
        CronTrigger.from_crontab(expression)
    except Exception as e:
        raise ValueError(f"Invalid cron expression: {e}")


def _text_or_none(value: Any) -> Optional[str]:
    """Return a non-empty string, or None for any other value."""
    return value if isinstance(value, str) and value else None


def _repository_name(repository_url: str) -> str:
    """Derive a display name from a repository URL."""
    name = str(repository_url).rstrip("/")
    if name.endswith(".git"):
        name = name[:-4]
    return name.rsplit("/", 1)[-1] or "scheduled-scan"


async def run_scheduled_scan(schedule_id: str) -> None:
    """APScheduler entry point for a persisted scheduled scan.

    MongoDBJobStore serializes jobs with pickle. A bound method on
    ScanSchedulerService cannot be serialized because the service owns the
    scheduler. Pass only the schedule id and resolve the live service and
    schedule when the job actually runs.
    """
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


class ScanSchedulerService:
    def __init__(self):
        self.scheduler: Optional[AsyncIOScheduler] = None
        self._running = False
        self._jobstore_client: Optional[MongoClient] = None
        self._sync_task: Optional[asyncio.Task] = None

    def initialize(self):
        if self.scheduler is not None:
            return
        self.scheduler = AsyncIOScheduler(timezone="UTC")
        logger.info("ScanSchedulerService initialized")

    async def start(self):
        if self._running:
            return
        if self.scheduler is None:
            self.initialize()

        from database import db_manager

        if db_manager.db is not None and db_manager.mongodb_uri:
            # APScheduler 3.x uses a synchronous PyMongo client internally.
            # Passing Motor's async database/client raises a truth-value error
            # and silently falls back to an in-memory job store.
            jobstore_client = None
            try:
                jobstore_client = MongoClient(
                    db_manager.mongodb_uri,
                    serverSelectionTimeoutMS=5000,
                )
                jobstore_client.admin.command("ping")
                jobstore = MongoDBJobStore(
                    database=settings.database_name,
                    collection="apscheduler_jobs",
                    client=jobstore_client,
                )
                self.scheduler.add_jobstore(jobstore, "default")
                self._jobstore_client = jobstore_client
                logger.info("MongoDBJobStore connected for APScheduler")
            except Exception as e:
                logger.warning(f"Could not connect MongoDBJobStore, using in-memory: {e}")
                if jobstore_client is not None:
                    jobstore_client.close()

        self.scheduler.start()
        self._running = True

        # Pass a plain query dict: Beanie expression fields are not callable
        # across all supported versions.
        enabled_schedules = await ScanSchedule.find({"enabled": True}).to_list()
        loaded = 0
        for schedule in enabled_schedules:
            try:
                self._add_job_for_schedule(schedule)
                loaded += 1
            except Exception as e:
                logger.warning(f"Failed to schedule job for {schedule.name} ({schedule.id}): {e}")
        logger.info(f"ScanSchedulerService started with {loaded} scheduled jobs")
        self._start_sync_loop()

    def _start_sync_loop(self) -> None:
        interval = settings.schedule_sync_interval_seconds
        if interval <= 0:
            return
        self._sync_task = asyncio.create_task(self._sync_loop(interval))

    async def _sync_loop(self, interval: int) -> None:
        while self._running:
            await asyncio.sleep(interval)
            if not self._running:
                return
            try:
                result = await self.reconcile_jobs()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(
                    "Scheduler reconciliation failed: %s", type(exc).__name__
                )
                continue
            if any(result.values()):
                logger.info(
                    "Scheduler reconciled jobs: %s added, %s updated, %s removed",
                    result["added"],
                    result["updated"],
                    result["removed"],
                )

    async def stop(self):
        sync_task = self._sync_task
        self._sync_task = None
        if sync_task is not None and not sync_task.done():
            sync_task.cancel()
            try:
                await sync_task
            except asyncio.CancelledError:
                # Intentional fallback for this recoverable condition.
                pass

        if self.scheduler and self._running:
            self.scheduler.shutdown(wait=False)
            self._running = False
            logger.info("ScanSchedulerService stopped")
        if self._jobstore_client is not None:
            self._jobstore_client.close()
            self._jobstore_client = None

    async def create_schedule(self, schedule: ScanSchedule) -> ScanSchedule:
        # Reject invalid cron before persisting anything (job registration
        # would otherwise fail later with a generic 500).
        _validate_cron(schedule.cron_expression)
        await schedule.insert()
        if schedule.enabled and self._running:
            try:
                self._add_job_for_schedule(schedule)
            except Exception:
                # Do not leave an enabled schedule behind when the API reports
                # that creation failed.
                try:
                    await schedule.delete()
                except Exception as cleanup_error:
                    logger.error(
                        "Failed to roll back schedule %s after job registration failed: %s",
                        schedule.id,
                        cleanup_error,
                    )
                raise
        return schedule

    async def update_schedule(self, schedule_id: str, update_data: dict) -> Optional[ScanSchedule]:
        schedule = await ScanSchedule.get(schedule_id)
        if not schedule:
            return None

        if update_data.get("cron_expression"):
            _validate_cron(update_data["cron_expression"])

        for key, value in update_data.items():
            if value is not None and hasattr(schedule, key):
                setattr(schedule, key, value)
        schedule.updated_at = datetime.now(timezone.utc)
        await schedule.save()

        self._remove_job(schedule_id)
        if schedule.enabled and self._running:
            self._add_job_for_schedule(schedule)
        return schedule

    async def delete_schedule(self, schedule_id: str) -> bool:
        schedule = await ScanSchedule.get(schedule_id)
        if not schedule:
            return False
        self._remove_job(schedule_id)
        await schedule.delete()
        return True

    async def toggle_schedule(self, schedule_id: str) -> Optional[ScanSchedule]:
        schedule = await ScanSchedule.get(schedule_id)
        if not schedule:
            return None
        schedule.enabled = not schedule.enabled
        schedule.updated_at = datetime.now(timezone.utc)
        await schedule.save()

        self._remove_job(schedule_id)
        if schedule.enabled and self._running:
            self._add_job_for_schedule(schedule)
        return schedule

    async def run_now(self, schedule_id: str) -> bool:
        schedule = await ScanSchedule.get(schedule_id)
        if not schedule:
            return False
        asyncio.create_task(self._execute_scan(schedule, scheduled=False))
        return True

    async def get_schedule(self, schedule_id: str) -> Optional[ScanSchedule]:
        return await ScanSchedule.get(schedule_id)

    async def list_schedules(self, project_id: Optional[str] = None) -> List[ScanSchedule]:
        if project_id:
            return await ScanSchedule.find(
                ScanSchedule.project_id == project_id
            ).sort(-ScanSchedule.created_at).to_list()
        return await ScanSchedule.find_all().sort(-ScanSchedule.created_at).to_list()

    async def reconcile_jobs(self) -> Dict[str, int]:
        """Converge this worker's APScheduler jobs with enabled schedules.

        Workers share schedule rows in MongoDB but keep independent APScheduler
        instances. Reconciliation makes a schedule created, changed, toggled,
        or deleted through another worker take effect here without a restart.
        """
        result = {"added": 0, "updated": 0, "removed": 0}
        if self.scheduler is None or not self._running:
            return result

        enabled_schedules = await ScanSchedule.find({"enabled": True}).to_list()
        desired = {str(schedule.id): schedule for schedule in enabled_schedules}

        for job in self.scheduler.get_jobs():
            if job.func is not run_scheduled_scan:
                continue
            if job.id not in desired:
                try:
                    self.scheduler.remove_job(job.id)
                    result["removed"] += 1
                except Exception as exc:
                    logger.warning(
                        "Failed to remove stale scheduled job %s: %s",
                        job.id,
                        type(exc).__name__,
                    )

        for schedule_id, schedule in desired.items():
            job = self.scheduler.get_job(schedule_id)
            try:
                if job is None:
                    self._add_job_for_schedule(schedule)
                    result["added"] += 1
                elif not self._job_matches_schedule(job, schedule):
                    self._add_job_for_schedule(schedule)
                    result["updated"] += 1
            except Exception as exc:
                logger.warning(
                    "Failed to apply schedule %s (%s): %s",
                    schedule.name,
                    schedule_id,
                    exc,
                )
        return result

    @staticmethod
    def _job_matches_schedule(job, schedule: ScanSchedule) -> bool:
        try:
            trigger = CronTrigger.from_crontab(
                schedule.cron_expression, timezone=schedule.timezone
            )
        except Exception:
            return False
        return (
            job.name == schedule.name
            and list(job.args or []) == [str(schedule.id)]
            and job.misfire_grace_time == schedule.misfire_grace_time
            and job.coalesce == schedule.coalesce
            and job.max_instances == schedule.max_instances
            and str(job.trigger) == str(trigger)
            # CronTrigger.__str__ omits the timezone, so compare it directly.
            and str(job.trigger.timezone) == str(trigger.timezone)
        )

    async def get_schedule_history(self, schedule_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        from models.report import ScanReport

        reports = await ScanReport.find(
            ScanReport.metadata.schedule_id == schedule_id
        ).sort(-ScanReport.created_at).limit(limit).to_list()

        return [
            {
                "scan_id": r.scan_id,
                "status": r.status.value if hasattr(r.status, "value") else str(r.status),
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                "total_findings": r.total_findings,
                "findings_by_severity": r.findings_by_severity,
                "error_message": getattr(r, "error_message", None),
            }
            for r in reports
        ]

    def _add_job_for_schedule(self, schedule: ScanSchedule):
        if self.scheduler is None:
            return
        job_id = str(schedule.id)
        trigger = CronTrigger.from_crontab(schedule.cron_expression, timezone=schedule.timezone)
        self.scheduler.add_job(
            run_scheduled_scan,
            trigger=trigger,
            args=[job_id],
            id=job_id,
            name=schedule.name,
            misfire_grace_time=schedule.misfire_grace_time,
            coalesce=schedule.coalesce,
            max_instances=schedule.max_instances,
            replace_existing=True,
        )
        next_job = self.scheduler.get_job(job_id)
        if next_job and next_job.next_run_time:
            asyncio.create_task(self._update_next_run(schedule.id, next_job.next_run_time))

    def _remove_job(self, schedule_id: str):
        if self.scheduler and self.scheduler.get_job(str(schedule_id)):
            self.scheduler.remove_job(str(schedule_id))

    async def _execute_scan(self, schedule: ScanSchedule, scheduled: bool = True):
        redis_client = await get_redis()
        lease_key = shared_key("schedule", str(schedule.id))
        lease_token = None

        if redis_client is not None:
            try:
                lease_token = await acquire_lease(
                    redis_client,
                    lease_key,
                    settings.schedule_lock_ttl_seconds,
                )
            except Exception as exc:
                logger.warning(
                    f"Could not acquire schedule lease for {schedule.name}: {type(exc).__name__}"
                )
                if scheduled:
                    logger.error(
                        f"Skipping scheduled scan {schedule.name}: "
                        "shared-state lease unavailable"
                    )
                    return
            else:
                if lease_token is None:
                    logger.info(
                        f"Skipping scan {schedule.name}: another worker owns the lease"
                    )
                    return
        elif scheduled and settings.redis_url:
            # Redis is configured but unreachable. Skipping is safer than
            # risking the same scheduled scan on multiple workers.
            logger.error(
                f"Skipping scheduled scan {schedule.name}: shared state unavailable"
            )
            return

        try:
            logger.info(f"Executing scheduled scan: {schedule.name} ({schedule.id})")
            schedule.last_status = "running"
            schedule.last_run = datetime.now(timezone.utc)
            await schedule.save()

            from models.base import ScanStatus
            from models.project import Project
            from models.report import GitMetadata, ScanReport
            from routes.webhook.schemas import ScanRequest

            project = None
            if schedule.project_id:
                try:
                    project = await Project.get(schedule.project_id)
                except Exception as exc:
                    logger.warning(
                        "Could not load project %s for scheduled scan %s: %s",
                        schedule.project_id,
                        schedule.id,
                        type(exc).__name__,
                    )

            project_repository = getattr(project, "repository", None)
            repository_url = (
                _text_or_none(getattr(project_repository, "url", None))
                or schedule.target
            )
            branch = (
                _text_or_none(getattr(project_repository, "branch", None))
                or "main"
            )
            scan_config = getattr(project, "scan_config", None)
            timeout_seconds = (
                scan_config.scan_timeout_minutes * 60
                if scan_config and scan_config.scan_timeout_minutes
                else None
            )
            dast_target = getattr(scan_config, "dast_target_url", None)
            dast_target = (
                dast_target.strip()
                if isinstance(dast_target, str) and dast_target.strip()
                else None
            )
            dast_authorized = (
                getattr(scan_config, "dast_authorized", False) is True
            )
            host_audit_enabled = (
                getattr(scan_config, "host_audit_enabled", False) is True
            )

            from utils.scan_selection import (
                DAST_SCANNER_NAMES,
                HOST_AUDIT_SCANNER_NAMES,
                REPOSITORY_SCAN_TYPES,
                ScanMode,
                infer_scan_mode,
                normalize_scan_mode,
            )

            scan_mode = None
            if project is not None:
                effective_mode = getattr(project, "effective_scan_mode", None)
                candidate_mode = (
                    effective_mode() if callable(effective_mode) else None
                )
                if isinstance(candidate_mode, (ScanMode, str)):
                    try:
                        scan_mode = normalize_scan_mode(candidate_mode)
                    except ValueError:
                        scan_mode = None
                if scan_mode is None:
                    raw_mode = getattr(scan_config, "scan_mode", None)
                    if not isinstance(raw_mode, (ScanMode, str)):
                        raw_mode = None
                    scan_mode = infer_scan_mode(
                        raw_mode,
                        repository_present=bool(repository_url),
                        enabled_scanners=getattr(
                            scan_config, "enabled_scanners", []
                        )
                        if isinstance(
                            getattr(scan_config, "enabled_scanners", None), list
                        )
                        else [],
                        dast_target_url=dast_target,
                        host_audit_enabled=host_audit_enabled,
                    )
            else:
                scan_mode = ScanMode.REPOSITORY

            if scan_mode == ScanMode.LIVE:
                repository_url = ""
                branch = ""
                project_name = (
                    _text_or_none(getattr(project, "name", None))
                    or (dast_target or getattr(schedule, "target", None) or "Live Application")
                )
            elif scan_mode == ScanMode.FULL_ASSESSMENT:
                project_name = (
                    _text_or_none(getattr(project, "name", None))
                    or _repository_name(repository_url)
                )
            else:
                project_name = (
                    _text_or_none(getattr(project, "name", None))
                    or _repository_name(repository_url)
                )

            git_metadata = GitMetadata(
                repository_url=repository_url,
                branch=branch,
                commit_hash="",
                commit_message=f"Scheduled scan: {schedule.name}",
                event_type="schedule",
            )
            scan_report = ScanReport(
                project_name=project_name,
                project_id=schedule.project_id,
                user_id=(
                    _text_or_none(getattr(project, "owner_id", None))
                    or _text_or_none(schedule.created_by)
                ),
                scan_id=str(uuid.uuid4()),
                git_metadata=git_metadata,
                status=ScanStatus.PENDING,
                metadata={
                    "schedule_id": str(schedule.id),
                    "schedule_name": schedule.name,
                },
            )
            await scan_report.insert()
            scan_id = str(scan_report.scan_id)

            scan_type_values = ensure_executable_scan_types(
                [
                    scan_type.value
                    if hasattr(scan_type, "value")
                    else str(scan_type)
                    for scan_type in (schedule.scan_types or [])
                ]
            )
            if scan_mode == ScanMode.LIVE:
                request_scan_types = list(DAST_SCANNER_NAMES)
                request_repository_url = None
            elif scan_mode == ScanMode.FULL_ASSESSMENT:
                request_scan_types = [
                    name
                    for name in scan_type_values
                    if host_audit_enabled
                    or name not in HOST_AUDIT_SCANNER_NAMES
                ]
                if not any(
                    name in DAST_SCANNER_NAMES for name in request_scan_types
                ):
                    request_scan_types.extend(DAST_SCANNER_NAMES)
                if host_audit_enabled and "lynis" not in request_scan_types:
                    request_scan_types.append("lynis")
                request_repository_url = repository_url
            else:
                request_scan_types = [
                    name
                    for name in scan_type_values
                    if name not in DAST_SCANNER_NAMES
                    and name not in HOST_AUDIT_SCANNER_NAMES
                ] or list(REPOSITORY_SCAN_TYPES)
                request_repository_url = repository_url

            scan_request = ScanRequest(
                scan_mode=scan_mode,
                repository_url=request_repository_url,
                branch=branch,
                scan_types=request_scan_types,
                project_id=schedule.project_id,
                dast_target_url=dast_target,
                dast_authorized=(
                    dast_authorized
                    if scan_mode != ScanMode.REPOSITORY
                    else False
                ),
                host_audit_enabled=(
                    host_audit_enabled
                    if scan_mode == ScanMode.FULL_ASSESSMENT
                    else False
                ),
            )

            # Scheduled scans share the manual/webhook runner so reports,
            # progress updates, notifications, and cancellation all behave
            # the same way regardless of how a scan was triggered.
            from routes.webhook.scan_operations import process_real_scan

            result = await process_real_scan(
                scan_id,
                scan_request,
                git_metadata,
                timeout_seconds=timeout_seconds,
            )

            schedule.last_status = "success" if result == "completed" else str(
                result or "completed"
            )
            schedule.last_run = datetime.now(timezone.utc)
            await schedule.save()
            logger.info(f"Scheduled scan completed: {schedule.name}")
        except Exception as e:
            logger.error(f"Scheduled scan failed: {schedule.name} - {e}")
            schedule.last_status = "failed"
            schedule.last_run = datetime.now(timezone.utc)
            await schedule.save()
        finally:
            if redis_client is not None and lease_token is not None:
                await release_lease(redis_client, lease_key, lease_token)

    async def _update_next_run(self, schedule_id, next_run_time):
        schedule = await ScanSchedule.get(schedule_id)
        if schedule:
            schedule.next_run = next_run_time
            await schedule.save()
