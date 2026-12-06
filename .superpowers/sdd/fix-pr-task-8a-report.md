# Task 8a Report — Match fix outcomes against real metadata shape

## Status

COMPLETE — fix implemented, tests green, committed.

## RED evidence (before fix)

Command: `.\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py -q`
Result: `4 failed, 24 passed` (28 collected).

Failures and reasons:

1. `test_get_fix_state_outcome_pr_created_raw_shape` — `tests/test_fix_runner.py:350`
   `assert {'status': 'none', ...} == {'status': 'pr_created', ...}`
   `get_fix_state` matched only `entry.get("id")`, so the raw `rule_id` entry was skipped and it fell through to `none`.
2. `test_open_pr_records_verification_and_status` — `tests/test_fix_runner.py:485`
   `KeyError: 'fix_status'` — `_record_fix_outcome` matched only `entry.get("id")`, so `changed` stayed `False` and the raw-shape entry was never updated.
3. `test_record_outcome_disambiguates_duplicate_rule_id_by_path` — `tests/test_fix_runner.py:504`
   `KeyError: 'fix_status'` — no entry matched by `rule_id`.
4. `test_record_outcome_updates_all_matching_duplicates` — `tests/test_fix_runner.py:519`
   `KeyError: 'fix_status'` — no entry matched by `rule_id`.

`test_get_fix_state_raw_entry_without_status_returns_none` passed pre-fix as expected (guard test: raw entry without `fix_status` must still return `none`).

## Changes

- `backend/services/ai/fix_runner.py:72-87` — added `_entry_matches_finding` (id-or-rule_id identity, path disambiguation via existing `_path_matches`; `_path_matches` untouched).
- `backend/services/ai/fix_runner.py:138` — `_record_fix_outcome` now uses `_entry_matches_finding`.
- `backend/services/ai/fix_runner.py:160` — `get_fix_state` outcome loop matches `entry.get("id") or entry.get("rule_id") == finding_id` (no-break behavior preserved; pending branch untouched).
- `backend/tests/test_fix_runner.py:22` — import `_record_fix_outcome`.
- `backend/tests/test_fix_runner.py:338-368` — new `test_get_fix_state_outcome_pr_created_raw_shape`, `test_get_fix_state_raw_entry_without_status_returns_none`.
- `backend/tests/test_fix_runner.py:457-467` — updated `test_open_pr_records_verification_and_status` fixture to raw scanner shape and removed the incorrect "mirrors raw dict" comment.
- `backend/tests/test_fix_runner.py:487-521` — new `test_record_outcome_disambiguates_duplicate_rule_id_by_path`, `test_record_outcome_updates_all_matching_duplicates`.

## Commands and results

| Command (workdir `E:\Projects\ONYX\backend`) | Result |
| --- | --- |
| `.\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py -q` (baseline) | 24 passed |
| `.\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py -q` (RED) | 4 failed, 24 passed |
| `.\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py -q` (GREEN) | 28 passed |
| `.\.venv\Scripts\python.exe -m pytest tests/test_auto_fix_routes.py -q` | 17 passed |

Full backend suite intentionally not run (controller will run it, per brief).

## Commit

`df83e02` — `fix(fix-pr): match fix outcomes by rule_id with path disambiguation` (2 files changed, 98 insertions(+), 4 deletions(-))

## Surprises

- `test_get_fix_state_raw_entry_without_status_returns_none` is green before the fix; it is a regression guard, not a RED test.
- LSP reports pre-existing type-checker noise unrelated to this change: `FixRunResult(..., **common)` in `fix_runner.py:258/271` and pydantic missing-argument diagnostics for the test fixtures. No behavior impact.
