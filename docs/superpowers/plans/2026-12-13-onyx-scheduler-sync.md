# Cross-Worker Scheduler Sync

**Status:** Implemented and tested
**Baseline:** `5df35b2` plus local changes
**Scope:** Make schedule create, update, delete, and toggle converge on every
backend worker without a restart, and prevent stale jobs from running disabled
schedules.

## Problem

Each backend worker owns an APScheduler instance. Schedule rows live in
MongoDB, and production uses `MongoDBJobStore`, but a worker only discovers due
jobs through its own next wakeup. A worker that has no timer, or that fell back
to an in-memory job store because MongoDB was unavailable at startup, can miss a
schedule created by a peer. A peer can also hold a job after the schedule was
disabled or deleted.

## Design

1. Add `SCHEDULE_SYNC_INTERVAL_SECONDS` (default `60`; `0` disables).
2. After startup, each worker runs a reconciliation loop:
   - load enabled schedules from MongoDB;
   - remove managed jobs that no longer map to an enabled schedule;
   - add missing jobs and replace jobs whose trigger, name, or run options changed;
   - leave unrelated jobs and unchanged jobs untouched.
3. Identify managed jobs by function identity (`run_scheduled_scan`), so
   reconciliation never deletes future unrelated jobs.
4. Re-check `schedule.enabled` at execution time. Manual run-now remains allowed
   for disabled schedules.
5. Cancel the reconciliation task during shutdown before shutting down
   APScheduler.

The worker that serves a schedule change still applies it immediately. Peers
converge within one reconciliation interval. Redis remains required to guarantee
that a due scheduled run executes only once across workers.

## Files

- `backend/config.py` - new setting.
- `backend/services/scheduling/scheduler_service.py` - reconcile loop, job
  matching, disabled guard, shutdown handling.
- `backend/tests/test_scheduler_service.py` - convergence, idempotence, trigger
  update, disabled skip, and task lifecycle tests.
- `backend/.env.example`, `deploy/oracle/backend.env.example`,
  `deploy/oracle/compose.yaml`, `deploy/oracle/README.md`,
  `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md`, `docs/ARCHITECTURE.md`,
  `docs/USER_GUIDE.md` - operator documentation.

## Verification

- `pytest tests/test_scheduler_service.py` - 25 passed.
- `pytest tests/test_scheduler_service.py tests/test_deployment_config.py
  tests/test_schedule_routes.py tests/test_integration_api.py` - 73 passed.

## Remaining limitation

Reconciliation changes schedule registration, not scan execution. Scan execution
and queuing still need a queue for horizontal workers; shared cancellation flags
are implemented separately.
