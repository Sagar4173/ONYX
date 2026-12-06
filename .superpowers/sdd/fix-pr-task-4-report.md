# Fix-PR Task 4 Report: DELETE discard endpoint

## Status

DONE

## Files changed

- `backend/routes/auto_fix.py`
  - Import line 9 changed to: `from services.ai.fix_runner import approve_fix, discard_pending, get_fix_state, propose_fix`
  - Appended after `get_auto_fix_state`:
    - `class DiscardResponse(BaseModel): status: str = "discarded"`
    - `@router.delete("/{scan_id}/auto-fix/{finding_id}", response_model=DiscardResponse)` -> `discard_auto_fix(scan_id, finding_id, user=Depends(get_current_user))` which calls `await _report_or_404(scan_id, user)`, then `await discard_pending(report, finding_id)`, then returns `DiscardResponse()`.
- `backend/tests/test_auto_fix_routes.py`
  - Appended 4 tests inside `TestAutoFixRoute` after Task 3's tests, exactly as in the brief: `test_discard_removes_pending`, `test_discard_is_idempotent`, `test_discard_scan_not_found`, `test_discard_unauthenticated`. They reuse the `self.state_url` class attribute added in Task 3.

Both edits are verbatim from the brief; no other files touched.

## RED evidence

Command (workdir `E:\Projects\ONYX\backend`):

```
.\.venv\Scripts\python.exe -m pytest tests/test_auto_fix_routes.py -k discard -v
```

Output (exact):

```
collected 17 items / 13 deselected / 4 selected

tests/test_auto_fix_routes.py::TestAutoFixRoute::test_discard_removes_pending FAILED [ 25%]
tests/test_auto_fix_routes.py::TestAutoFixRoute::test_discard_is_idempotent FAILED [ 50%]
tests/test_auto_fix_routes.py::TestAutoFixRoute::test_discard_scan_not_found FAILED [ 75%]
tests/test_auto_fix_routes.py::TestAutoFixRoute::test_discard_unauthenticated FAILED [100%]

================================== FAILURES ===================================
________________ TestAutoFixRoute.test_discard_removes_pending ________________
tests\test_auto_fix_routes.py:265: in test_discard_removes_pending
    assert resp.status_code == 200
E   assert 405 == 200
E    +  where 405 = <Response [405 Method Not Allowed]>.status_code
_________________ TestAutoFixRoute.test_discard_is_idempotent _________________
tests\test_auto_fix_routes.py:281: in test_discard_is_idempotent
    assert first.status_code == 200 and second.status_code == 200
E   assert (405 == 200)
E    +  where 405 = <Response [405 Method Not Allowed]>.status_code
________________ TestAutoFixRoute.test_discard_scan_not_found _________________
tests\test_auto_fix_routes.py:290: in test_discard_scan_not_found
    assert response.status_code == 404
E   assert 405 == 404
E    +  where 405 = <Response [405 Method Not Allowed]>.status_code
________________ TestAutoFixRoute.test_discard_unauthenticated _______________
tests\test_auto_fix_routes.py:296: in test_discard_unauthenticated
    assert response.status_code == 401
E   assert 405 == 401
E    +  where 405 = <Response [405 Method Not Allowed]>.status_code
=========================== short test summary info ============================
FAILED tests/test_auto_fix_routes.py::TestAutoFixRoute::test_discard_removes_pending - assert 405 == 200
FAILED tests/test_auto_fix_routes.py::TestAutoFixRoute::test_discard_is_idempotent - assert (405 == 200)
FAILED tests/test_auto_fix_routes.py::TestAutoFixRoute::test_discard_scan_not_found - assert 405 == 404
FAILED tests/test_auto_fix_routes.py::TestAutoFixRoute::test_discard_unauthenticated - assert 405 == 401
====================== 4 failed, 13 deselected in 4.08s =======================
```

**Coincidental-pass disclosure:** The brief warned that the two 404/401 tests might coincidentally pass pre-implementation because a missing route returns 404. That did **not** happen here: Task 3's GET route already occupies `/{scan_id}/auto-fix/{finding_id}`, so an unimplemented DELETE on the same path returns **405 Method Not Allowed**, not 404. Therefore all 4 new tests failed for the correct reason (DELETE method not registered) with **zero coincidental passes**.

## GREEN evidence

Command (workdir `E:\Projects\ONYX\backend`):

```
.\.venv\Scripts\python.exe -m pytest tests/test_auto_fix_routes.py -v
```

Summary line (exact):

```
============================= 17 passed in 3.51s ==============================
```

All 17 tests passed (13 pre-existing + 4 new), matching the brief's expectation of "13 -> 17 in this file".

## Commit

- Hash: `78dcc5a`
- Message: `feat(fix-pr): DELETE endpoint to discard pending proposals`
- Files committed: `backend/routes/auto_fix.py`, `backend/tests/test_auto_fix_routes.py` (2 files changed, 55 insertions, 1 deletion)

## Deviations / concerns

- None functional. Import ordering in the import line follows the brief verbatim (alphabetical: `approve_fix, discard_pending, get_fix_state, propose_fix`).
- LSP diagnostics (`Import "fastapi" could not be resolved`, `Argument of type "object" cannot be assigned to ... scan_report: ScanReport`) are the pre-existing noise noted in the global constraints and match the pattern already present for `propose_fix`/`approve_fix`/`get_fix_state`; no new class of diagnostic was introduced.
- Idempotency at the route level relies on `discard_pending` (Task 2) being a no-op when no pending entry exists; verified by `test_discard_is_idempotent` (two DELETEs -> both 200, `save.assert_not_awaited()`).
- No whole-suite run was performed; the brief only required this file's suite. Backend baseline check remains for a later task.
