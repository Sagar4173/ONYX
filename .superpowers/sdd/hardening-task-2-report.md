# Task 2 report — Atomic pending-map writes + discard conflict

Status: complete.

Commit: `c25f17c` on `master` (range `d4d0393..c25f17c`), message
`fix(hardening): atomic pending-map writes and discard conflict`. Not pushed.

Files changed (6):
- `backend/services/ai/fix_runner.py`
- `backend/routes/auto_fix.py`
- `backend/tests/test_fix_runner.py`
- `backend/tests/test_auto_fix_routes.py`
- `frontend/src/hooks/useFixRun.js`
- `frontend/src/hooks/useFixRun.test.jsx`

## RED/GREEN evidence

Workdir `E:\Projects\ONYX\backend`, command `.\\.venv\\Scripts\\python.exe -m pytest ... -q`.

1. CAS helper (RED): added the four `_cas_pending_map` tests; run `-k cas_pending_map`
   failed at collection with `ImportError: cannot import name '_cas_pending_map'`.
   GREEN after adding imports/constants/`FixConflictError`/`_claim_is_stale`/
   `_refresh_report`/`_cas_pending_map`: `4 passed`.
2. Writers (RED): run
   `-k "stores_pending or retries_cas or cas_exhaustion or discard_pending"` against the
   old `save()` writers produced 7 failures, including
   `Expected save to not have been awaited. Awaited 1 times.`,
   `assert 0 == 2` (CAS never called), `DID NOT RAISE AutoFixError` and
   `DID NOT RAISE FixConflictError`. GREEN after rewriting `_store_pending` /
   `discard_pending`: `10 passed`; whole file `40 passed`.
3. Route conflict (RED): new DELETE test with a fresh `_approving` marker ended in an
   unhandled `FixConflictError` (test error, no 409). GREEN after mapping the error in
   `routes/auto_fix.py`: all 6 discard route tests passed.
4. Frontend classification (RED): the new 409
   `"Approval already in progress for this fix — try again shortly"` assertion failed
   with `expected 'server' to be 'race'`. GREEN after the regex change:
   `16 passed` in `useFixRun.test.jsx`.

## CAS filter/update proof

Asserted directly in the helper unit tests (fake motor collection, `update_one` AsyncMock):

- expected map: `filter_doc["metadata.pending_fixes"] == expected` and
  `_id == scan_report.id`; update `{"$set": {"metadata.pending_fixes": updated}}`.
- expected `None`: `filter_doc["metadata.pending_fixes"] == {"$exists": False}`.
- updated `{}`: `{"$unset": {"metadata.pending_fixes": ""}}`.
- `matched_count=0` → `False`; `matched_count=1` → `True`.

Writers never call `save()` in these paths: every updated writer test asserts
`scan_report.save.assert_not_awaited()`. `_store_pending` proposes with CAS `expected is None`
on a fresh map; `discard_pending` CASes the full previously-read map to the map minus the key.

## Retry / exhaustion proof

- `_store_pending` retry: CAS `side_effect=[False, True]` → proposal stored, `await_count == 2`.
- `_store_pending` exhaustion: CAS always `False` → `AutoFixError` matching
  `"Could not persist"`, exactly `_MAX_CAS_ATTEMPTS` (3) attempts, metadata unchanged.
- `discard_pending` exhaustion: CAS always `False` → returns `False` after 3 attempts,
  metadata unchanged.
- Stale claim (`_approving_at = time.time() - 901`) discards and returns `True`.
- Fresh claim (`_approving_at = time.time()`) raises `FixConflictError` before any CAS or
  write; metadata untouched; route returns 409 with `"already in progress"`.
- Foreign-scan DELETE stays 404, pending untouched, CAS not awaited.

## Verification counts

- Targeted: `pytest tests/test_fix_runner.py tests/test_auto_fix_routes.py -q` → **59 passed**.
- Full backend: `pytest -q` → **776 passed** (baseline 766 + 10 new tests).
- Frontend: `cmd /c "npx vitest run src/hooks/useFixRun.test.jsx"` → **16 passed**
  (added assertion inside the existing classify test, so no new file/test count).
- `npx prettier --write src/hooks/useFixRun.js src/hooks/useFixRun.test.jsx` → both unchanged.
- `git diff --check` clean. Task 1 files untouched.

## Concerns

- Full frontend suite (406 baseline) was not run in this task; Task 6 owns the full
  frontend/lint/build gates. The touched frontend file's suite is green.
- The 409 path only becomes reachable once Task 3 writes `_approving` markers in
  `approve_fix`; Task 2 implements and tests the read/conflict side as specified.
- Cross-process locking is still out of scope (single-uvicorn deployment assumption);
  CAS guarantees one winner per map state within that model.
