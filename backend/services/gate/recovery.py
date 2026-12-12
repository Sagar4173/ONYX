"""Stale gate-run reconciliation and GitHub check republishing."""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import List, Optional

from pymongo import ReturnDocument

from config import settings
from models.gate import GateDecision, GateRun, GateStatus
from services.gate import service as gate_service
from services.github_app.checks import publish_check_result
from services.github_app.service import _terminal_error_fields
from utils.datetime_utils import ensure_utc, utc_now
from utils.scrub import scrub_text

logger = logging.getLogger(__name__)

MAX_RECOVERY_RUNS = 100
REPUBLISH_GRACE_SECONDS = 300
STALE_REASON = "Gate run was interrupted before completion"
STALE_MESSAGE = "Gate run timed out or the worker stopped"
PENDING_LIMIT_REASON = "GitHub gate re-evaluation limit exceeded"
PENDING_LIMIT_MESSAGE = "Too many pull request updates arrived during evaluation"
TERMINAL_STATUS_VALUES = tuple(
    status.value for status in gate_service.TERMINAL_GATE_STATUSES
)

_background_tasks: set[asyncio.Task] = set()


def _stale_error_fields(completed_at=None) -> dict:
    return {
        "status": GateStatus.ERROR.value,
        "decision": GateDecision.ERROR.value,
        "reason": STALE_REASON,
        "error_message": STALE_MESSAGE,
        "new_findings": [],
        "scanner_errors": [],
        "scanners_used": [],
        "changed_files_count": 0,
        "base_findings_count": 0,
        "head_findings_count": 0,
        "ignored_findings_count": 0,
        "duration_seconds": None,
        "completed_at": completed_at or utc_now(),
        "execution_token": None,
        "github_pending": None,
        "github_check_published_at": None,
        "github_publish_token": None,
        "github_publish_claimed_at": None,
    }


async def _load_stale_runs(cutoff, limit: int) -> List[GateRun]:
    query = {
        "$or": [
            {
                "status": GateStatus.QUEUED.value,
                "created_at": {"$lt": cutoff},
            },
            {
                "status": GateStatus.RUNNING.value,
                "$or": [
                    {"started_at": {"$lt": cutoff}},
                    {"started_at": None, "created_at": {"$lt": cutoff}},
                ],
            },
        ]
    }
    return (
        await GateRun.find(query)
        .sort([("created_at", 1)])
        .limit(limit)
        .to_list()
    )


async def _load_terminal_github_runs(cutoff, limit: int) -> List[GateRun]:
    query = {
        "trigger": gate_service.GITHUB_TRIGGER,
        "status": {"$in": list(TERMINAL_STATUS_VALUES)},
        "completed_at": {"$lt": cutoff},
        "$or": [
            {"github_check_published_at": None},
            {"github_pending": {"$exists": True, "$ne": None}},
        ],
    }
    return (
        await GateRun.find(query)
        .sort([("completed_at", 1)])
        .limit(limit)
        .to_list()
    )


def _schedule_github_gate(gate_id: str) -> None:
    """Schedule a background evaluation without blocking recovery."""
    from services.github_app import service as github_service

    task = asyncio.create_task(github_service.start_github_gate(gate_id))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


async def _reconcile_stale_run(run: GateRun) -> Optional[GateRun]:
    document = await GateRun.get_motor_collection().find_one_and_update(
        {
            "gate_id": run.gate_id,
            "status": {
                "$in": [
                    GateStatus.QUEUED.value,
                    GateStatus.RUNNING.value,
                ]
            },
        },
        {"$set": _stale_error_fields()},
        return_document=ReturnDocument.AFTER,
    )
    if document is None:
        return None

    updated = GateRun.model_validate(document)
    if (
        updated.trigger == gate_service.GITHUB_TRIGGER
        and settings.github_app_enabled
    ):
        await publish_check_result(updated)
    return updated


async def _clear_stale_pending(run: GateRun) -> None:
    pending = run.github_pending
    if pending is None:
        return
    await gate_service.update_github_run_conditional(
        {
            "gate_id": run.gate_id,
            "status": run.status.value,
            "completed_at": run.completed_at,
            "github_pending.event_at": pending.event_at,
            "github_pending.base_sha": pending.base_sha,
        },
        {"$set": {"github_pending": None}},
    )


async def _apply_pending(run: GateRun) -> bool:
    """Apply or clear the pending snapshot. Return True when work was queued."""
    pending = run.github_pending
    if pending is None:
        return False

    if (
        run.github_event_at is not None
        and ensure_utc(pending.event_at) <= ensure_utc(run.github_event_at)
    ):
        await _clear_stale_pending(run)
        return False

    if run.github_reevaluation_count < gate_service.GITHUB_REEVALUATION_LIMIT:
        inputs = gate_service.build_github_evaluation_inputs(
            repository_url=run.repository_url,
            base_sha=pending.base_sha,
            head_sha=run.head_sha,
            policy=pending.policy,
            check_name=run.github_check_name or "",
            installation_id=pending.installation_id,
            pr_number=pending.pr_number,
            event_at=pending.event_at,
        )
        updated = await gate_service.update_github_run_conditional(
            {
                "gate_id": run.gate_id,
                "status": run.status.value,
                "completed_at": run.completed_at,
                "idempotency_key": run.idempotency_key,
                "github_pending.event_at": pending.event_at,
                "github_pending.base_sha": pending.base_sha,
            },
            {
                "$set": gate_service.github_reset_set_fields(
                    inputs, run.github_reevaluation_count + 1
                )
            },
        )
        if updated is None:
            return False
        _schedule_github_gate(updated.gate_id)
        return True

    updated = await gate_service.update_github_run_conditional(
        {
            "gate_id": run.gate_id,
            "status": run.status.value,
            "completed_at": run.completed_at,
            "idempotency_key": run.idempotency_key,
            "github_pending.event_at": pending.event_at,
            "github_pending.base_sha": pending.base_sha,
        },
        {
            "$set": _terminal_error_fields(
                reason=PENDING_LIMIT_REASON,
                message=PENDING_LIMIT_MESSAGE,
                completed_at=utc_now(),
            )
        },
    )
    if updated is None:
        return False
    await publish_check_result(updated)
    return True


async def _reconcile_terminal_run(run: GateRun) -> bool:
    if not settings.github_app_enabled:
        return False
    if run.github_pending is not None:
        return await _apply_pending(run)
    if run.github_check_published_at is not None:
        return False
    return bool(await publish_check_result(run))


def _log_remainder(kind: str, count: int) -> None:
    if count > MAX_RECOVERY_RUNS:
        logger.warning(
            "Gate recovery found more than %d %s runs; remaining work is "
            "deferred to the next pass",
            MAX_RECOVERY_RUNS,
            kind,
        )


async def reconcile_stale_gate_runs() -> int:
    """Reconcile interrupted runs and republish unpublished GitHub checks."""
    cutoff = utc_now() - timedelta(seconds=settings.gate_stale_run_seconds)
    reconciled = 0

    stale_runs = await _load_stale_runs(cutoff, MAX_RECOVERY_RUNS + 1)
    _log_remainder("stale", len(stale_runs))
    for run in stale_runs[:MAX_RECOVERY_RUNS]:
        try:
            updated = await _reconcile_stale_run(run)
        except Exception as exc:
            logger.warning(
                "Stale gate reconciliation failed: gate_id=%s error=%s",
                run.gate_id,
                scrub_text(str(exc), limit=300) or type(exc).__name__,
            )
            continue
        if updated is not None:
            reconciled += 1

    if not settings.github_app_enabled:
        return reconciled

    publish_cutoff = utc_now() - timedelta(seconds=REPUBLISH_GRACE_SECONDS)
    terminal_runs = await _load_terminal_github_runs(
        publish_cutoff, MAX_RECOVERY_RUNS + 1
    )
    _log_remainder("terminal GitHub", len(terminal_runs))
    for run in terminal_runs[:MAX_RECOVERY_RUNS]:
        try:
            published = await _reconcile_terminal_run(run)
        except Exception as exc:
            logger.warning(
                "Gate check republish failed: gate_id=%s error=%s",
                run.gate_id,
                scrub_text(str(exc), limit=300) or type(exc).__name__,
            )
            continue
        if published:
            reconciled += 1

    return reconciled


async def gate_recovery_loop() -> None:
    """Run one immediate pass, then repeat until cancelled."""
    interval = max(int(settings.gate_recovery_interval_seconds), 1)
    while True:
        try:
            count = await reconcile_stale_gate_runs()
            if count:
                logger.info("Gate recovery reconciled %d run(s)", count)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning(
                "Gate recovery pass failed: %s",
                scrub_text(str(exc), limit=300) or type(exc).__name__,
            )
        await asyncio.sleep(interval)
