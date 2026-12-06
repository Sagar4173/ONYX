# Task 3 report — Atomic outcome write + approval claim

## Status

COMPLETE. One commit, not pushed.

## Commit

- `9e447fe` — `fix(hardening): atomic outcome write and approval claim`
- Range: `7b1a648..9e447fe` (single commit)
- Files: `backend/services/ai/fix_runner.py`, `backend/tests/test_fix_runner.py`
- No frontend, route, docs, or `.superpowers` files were committed.

## Implementation

### `_record_fix_outcome`

- Removed the whole-document `save()`.
- Computes `status` (`verified` / `pr_created`) once.
- Builds `ident = {"$or": [{"e.id": fid}, {"e.rule_id": fid}]}` and, when
  `finding.file_path` is truthy, the path clause with the
  `$exists: False` / `None` / `$in: [raw, normalized]` arms and
  `array_filter = {"$and": [ident, path]}`; otherwise `array_filter = ident`.
- Issues exactly one
  `ScanReport.get_motor_collection().update_one({"_id": ...}, {"$set": {...}}, array_filters=[...])`.
- Mirrors matching entries in memory with the existing `_entry_matches_finding`
  loop, preserving pre-existing keys, and does not branch on `matched_count`.
- Early-returns without DB access when `metadata["findings"]` is not a list.

### `approve_fix`

- Added `_release_claim(scan_report, marked, original)` using a single
  `_cas_pending_map(marked → original)`; on a CAS miss it leaves in-memory
  state untouched.
- Rewrote the claim preamble to the brief's exact retry loop:
  read pending, reject fresh `_approving` markers with
  `"Approval already in progress for this fix"`, CAS `original → marked`
  (`_approving`, `_approving_at`), refresh via `_refresh_report` between
  attempts, and raise the exact race copy
  `"No pending fix for finding {fid} — it may already have been approved"`
  on absent/exhausted state.
- Claim is persisted before any await into find/clone/PR.
- Wrapped `_find_finding` through `_open_pr` and success removal in
  `try/except BaseException`; failures release the claim (guard:
  `try/except Exception: logger.exception(...)`) and re-raise.
- Success removes the entry with one `marked → remaining` CAS and mirrors
  `PENDING_FIXES` (or pops the key when empty), then returns the result.
- Deleted the final `await scan_report.save()`. Clone cleanup `finally` kept.

## TDD evidence

RED run (tests first, before production changes):

`pytest tests/test_fix_runner.py -q` → **14 failed, 34 passed**

Failures were for the expected reasons:

- approve success: `save` still awaited;
- fresh claim / CAS exhaustion: no claim logic, fell through toward clone;
- path-changed / release tests: claim/release CAS never called;
- concurrent approve: loser got `"No pending fix"` instead of the marker copy;
- outcome tests: `update_one` never awaited (and `await_args` `None`);
- `test_approve_stale_claim_is_reclaimed` was already green because it
  preserves the pre-existing permissive stale-marker behavior.

GREEN runs after implementation:

- `pytest tests/test_fix_runner.py tests/test_auto_fix_routes.py -q` → **67 passed**
- `pytest -q` → **784 passed**

## Tests added / updated

Added 7 tests (40 → 47 in `test_fix_runner.py`; bundled full suite 777 → 784):

- `test_record_outcome_adds_path_filter`
- `test_record_outcome_without_file_path_uses_ident_only`
- `test_record_outcome_no_findings_list_skips_db`
- `test_approve_fresh_claim_raises_in_progress`
- `test_approve_stale_claim_is_reclaimed`
- `test_approve_claim_cas_exhaustion_raises_race`
- `test_approve_release_never_clobbers_newer_map`

Updated existing tests:

- all five record-outcome tests now assert the single `update_one`, exact
  `_id` filter, exact `$set` keys, `array_filters` kwarg, and no `save()`;
- approve success asserts `save` not awaited and first CAS `(original, marked)`
  with `_approving`, final CAS `(marked, {})`;
- path-changed test asserts restore CAS `(marked, original)` and marker-free
  restored payload;
- concurrent approve asserts the loser sees `"Approval already in progress"`,
  `_open_pr` observed the claimed entry (`[True]`), one winner, empty final map;
- propose/approve/open-PR tests that reach `_record_fix_outcome` patch
  `ScanReport.get_motor_collection` with the new `outcome_collection` fixture.

## Verification

- Focused: `.\\.venv\\Scripts\\python.exe -m pytest tests/test_fix_runner.py tests/test_auto_fix_routes.py -q` → **67 passed**
- Full backend: `.\\.venv\\Scripts\\python.exe -m pytest -q` → **784 passed**
- `git diff --check` clean for committed files (only pre-existing
  `.superpowers` whitespace warnings).
- No frontend commands run; no frontend changes.

## Concerns / notes

- Brief expected `776 + new tests`; HEAD `7b1a648` actually contains 777
  backend tests (the controller amendment added one), so 777 + 7 = **784**.
  Reported exact number above.
- If the success-removal CAS misses, the fresh `_approving` marker remains
  until the 900 s TTL, temporarily blocking retry/discard. This is the
  brief/spec's "never clobber a newer write" behavior, not a defect introduced
  here.
- DB outcome filtering uses exact path (plus normalized form), while the
  in-memory mirror keeps suffix semantics via `_entry_matches_finding`; this
  matches spec §2's documented narrowing.
- No independent reviewer subagent is exposed in this environment; the
  controller's Task 3 review remains the independent check.
