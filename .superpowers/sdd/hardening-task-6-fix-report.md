# Hardening Task 6 Fix Report — Closure Review Follow-up

## Status

COMPLETE. One commit, no push.

## Commit

`d01b192` — `fix(hardening): guard claims against propose and post-PR restore`

Files committed:

- `backend/services/ai/fix_runner.py`
- `backend/routes/auto_fix.py`
- `backend/tests/test_fix_runner.py`
- `backend/tests/test_auto_fix_routes.py`
- `frontend/src/hooks/useFixRun.js`
- `frontend/src/hooks/useFixRun.test.jsx`

## Changes

1. MEDIUM — propose no longer overwrites a fresh approval claim.
   - `_store_pending` raises `FixConflictError("Approval already in progress for this fix — try again shortly")` when the current pending map holds a non-stale claim for the same finding, before any CAS.
   - Stale claims (older than 900s) are replaced as before.
   - `POST /api/reports/{scan_id}/auto-fix` maps `FixConflictError` to HTTP 409 before the generic `AutoFixError` handler.

2. MEDIUM — approval claim is never restored after the PR was created.
   - `approve_fix` tracks `pr_created`, set immediately after `_open_pr` returns.
   - Success-removal CAS failures are logged with `logger.exception` and the created result is still returned.
   - The outer `BaseException` handler releases the claim only when `not pr_created`, then re-raises.

3. LOW — discard error classification (frontend).
   - `useFixRun` discard `onError` classifies the error; `race` toasts "Approval already in progress — try again shortly", all others keep "Could not discard the proposal".
   - The run is preserved on discard failure.

4. LOW — diagnostics.
   - `_refresh_report` warns with `Could not refresh scan report %s (%s)` using only the exception type name.
   - `_record_fix_outcome` warns when `matched_count == 0`, while keeping the in-memory mirror and not raising.

## TDD evidence

- Added failing service tests for fresh-claim conflict and stale-claim replacement.
- Added failing approve test for post-PR removal failure.
- Added failing route test for 409.
- Added failing frontend discard-conflict test.
- Added failing diagnostics tests for both warnings.
- RED run: 5 backend failures exactly at the new assertions; 1 frontend failure showing the generic discard toast.
- Implemented, then GREEN.

## Verification

- `.\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py tests/test_auto_fix_routes.py -q`
  - `80 passed in 10.58s`
- `.\.venv\Scripts\python.exe -m pytest -q`
  - `797 passed in 36.88s`
- `cmd /c "npx vitest run src/hooks/useFixRun.test.jsx"` (workdir `frontend`)
  - `1 file passed, 20 tests passed`
- `cmd /c "npx prettier --write src/hooks/useFixRun.js src/hooks/useFixRun.test.jsx"`
  - `useFixRun.js` unchanged; `useFixRun.test.jsx` reformatted
- `cmd /c "npx prettier --check src/hooks/useFixRun.js src/hooks/useFixRun.test.jsx"`
  - all matched files use Prettier style

## Concerns

- The route test patches `routes.auto_fix.propose_fix` (the route's imported binding) rather than `services.ai.fix_runner.propose_fix`; patching the service module name alone would not intercept the already-bound route handler.
- `pr_created` is set when `_open_pr` returns, per the specified design. An exception raised inside `_open_pr` after the remote PR exists (for example, outcome persistence) would still allow claim release, so that inner-failure window remains.
