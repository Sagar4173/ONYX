# Fix-PR Task 2 Report: `discard_pending` service (persistent reject)

## Status: DONE

## Files changed + placement

1. `backend/services/ai/fix_runner.py` (+17 lines)
   - Added `async def discard_pending(scan_report: ScanReport, finding_id: str) -> bool` directly after `get_fix_state` (now lines 167-183), before `_open_pr`, exactly as specified in the brief.
   - Pops `metadata[PENDING_FIXES][finding_id]`; drops the `pending_fixes` key entirely when the map empties; saves only when an entry was removed (mirrors `_store_pending` mutation style: `scan_report.metadata = updated` then `await scan_report.save()`); returns whether an entry existed. Uses existing `PENDING_FIXES = "pending_fixes"` constant.
2. `backend/tests/test_fix_runner.py` (+29 lines, -1 line)
   - Import line changed to the brief's multi-line form adding `discard_pending` alongside `FixRunResult`, `approve_fix`, `get_fix_state`, `propose_fix`.
   - Appended the 3 brief tests verbatim (`test_discard_pending_removes_entry_and_saves`, `test_discard_pending_absent_is_noop`, `test_discard_pending_drops_empty_map`) after Task 1's get_fix_state tests and before the module-level `from services.ai.fix_runner import verification_markdown, verify_fix` line.

## RED evidence (exact failure text)

Command (workdir `backend`): `.\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py -k discard_pending -v`

```
collecting ... collected 0 items / 1 error

=================================== ERRORS ====================================
__________________ ERROR collecting tests/test_fix_runner.py __________________
ImportError while importing test module 'E:\Projects\ONYX\backend\tests\test_fix_runner.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
.venv\Lib\site-packages\_pytest\python.py:508: in importtestmodule
    mod = import_path(
...
tests\test_fix_runner.py:20: in <module>
    from services.ai.fix_runner import (
E   ImportError: cannot import name 'discard_pending' from 'services.ai.fix_runner' (E:\Projects\ONYX\backend\services\ai\fix_runner.py)
=========================== short test summary info ===========================
ERROR tests/test_fix_runner.py
!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
============================== 1 error in 3.18s ===============================
```

## GREEN evidence (exact pass summary line)

Command (workdir `backend`): `.\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py -v`

```
============================= 24 passed in 6.61s ==============================
```

All 3 new `discard_pending` tests passed; the 21 pre-existing tests in the file still pass (21 -> 24, as expected in the brief).

## Commit

- Hash: `2c49c2ccbe034e04f52ee3e8a98a2c5ca4bf63b2` (short `2c49c2c`)
- Message: `feat(fix-pr): persistent discard for pending proposals`
- Files: exactly `backend/services/ai/fix_runner.py`, `backend/tests/test_fix_runner.py` (2 files, +45/-1). No other files staged or committed; report/plan files left untracked.

## Deviations / concerns

- None. Test code and implementation were transcribed verbatim from the brief; no names/signatures/return shapes changed.
- Notes (non-blocking): LSP baseline noise (pydantic missing-args in test fixtures, `FixRunResult(**common)` inference in `fix_runner.py`) is pre-existing and unrelated. Git reported LF->CRLF warnings on the two files (repo-wide Windows behavior, pre-existing).
