# Task 4 report — Read-side path disambiguation

## Status

Complete. All required backend and frontend changes implemented with strict TDD (tests written
and observed failing before implementation). Committed, not pushed.

## Commit

- Range: `9e447fe..401c483`
- Commit: `401c483 feat(hardening): path-aware fix state reads`
- Files (9):
  - `backend/services/ai/fix_runner.py`
  - `backend/routes/auto_fix.py`
  - `backend/tests/test_fix_runner.py`
  - `backend/tests/test_auto_fix_routes.py`
  - `frontend/src/services/aiClient.js`
  - `frontend/src/services/aiClient.test.js`
  - `frontend/src/hooks/useFixRun.js`
  - `frontend/src/hooks/useFixRun.test.jsx`
  - `frontend/src/pages/FindingDetail.jsx`

No writers, `_path_matches`, or `_entry_matches_finding` were changed. No unrelated files were
staged or committed.

## Implementation

### Backend service (`backend/services/ai/fix_runner.py`)

`get_fix_state(scan_report, finding_id, file_path=None)` now:

- Scans `metadata.findings` for outcome entries by `id`/`rule_id` with `fix_status` in
  `("pr_created", "verified")`.
- With no `file_path`: first ident+outcome match wins (legacy behavior unchanged).
- With `file_path`: accepts an entry if it has no path or `_path_matches(entry_path, file_path)`;
  mismatching entries are skipped and the scan continues. No acceptable outcome entry falls
  through to pending.
- Pending: a truthy pending `file_path` that fails `_path_matches` returns
  `{"status": "none", "finding_id": finding_id}`; pathless entries and no-`file_path` reads keep
  the existing `awaiting_approval` payload. Returned `file_path` is the matched entry's value
  (may be `None`).

### Backend route (`backend/routes/auto_fix.py`)

`get_auto_fix_state` gained optional `file_path` after `finding_id` and before `user`, exposed by
FastAPI as `?file_path=...`, and forwards `file_path=file_path` to `get_fix_state`. Response model
unchanged.

### Frontend

- `autoFixGetState({ scanId, findingId, filePath })` only supplies
  `{ params: { file_path: filePath } }` when `filePath` is truthy; the no-path call remains a
  single-argument `api.get(url)` call.
- `useFixRun({ scanId, findingId, filePath })`: query key is
  `["fix-run", scanId, findingId, filePath ?? null]`; query fn forwards `filePath`; the local
  `update(updater)` now writes to the hook's closure `queryKey`. All mutation callbacks updated;
  history, toasts, and `isPending` scoping preserved.
- `FindingDetail` passes `filePath: finding?.file_path`.

## Tests added

- `test_fix_runner.py`:
  - `test_get_fix_state_path_disambiguates_duplicate_outcomes`
  - `test_get_fix_state_accepts_pathless_outcome_when_path_given`
  - `test_get_fix_state_pending_path_mismatch_reads_none`
- `test_auto_fix_routes.py`:
  - `test_get_state_path_filters_pending` (mismatch → `none`, match → `awaiting_approval`)
- `aiClient.test.js`: `passes file_path as a query param when provided`
- `useFixRun.test.jsx`: `keys the state read by filePath` (initial read includes all three
  fields; remount same args served from cache; rerender with a new path triggers exactly one new
  read)

TDD evidence: the new tests first failed with `TypeError: get_fix_state() got an unexpected
keyword argument 'file_path'` (3 backend service tests), `awaiting_approval != none` (route test),
and missing second `api.get` argument / missing `filePath` in `autoFixGetState` calls (frontend);
then passed after implementation.

## Verification

- `backend`: `.\\.venv\\Scripts\\python.exe -m pytest tests/test_fix_runner.py tests/test_auto_fix_routes.py -q`
  → **71 passed**.
- `backend`: `.\\.venv\\Scripts\\python.exe -m pytest -q`
  → **788 passed** (prior 784 baseline + 4 new backend tests).
- `frontend`: `cmd /c "npx vitest run src/hooks/useFixRun.test.jsx src/services/aiClient.test.js src/pages/FindingDetail.test.jsx"`
  → **48 passed** (3 files).
- `prettier --write` on the five touched frontend files → clean (only `useFixRun.js` reformatted).
- `npx eslint` on the five touched frontend files → no output (0 issues).

## Concerns / notes

- The brief's literal `autoFixGetState` snippet passes a second `undefined` argument when
  `filePath` is absent. That conflicts with the brief's requirement that the existing test keep
  asserting a single-argument `api.get(URL)` call (Vitest records the explicit `undefined`).
  Resolved with an equivalent conditional call form that satisfies both requirements.
- One existing `useFixRun` assertion that inspects the cache key literally was updated from
  `["fix-run", "s1", "f-1"]` to `["fix-run", "s1", "f-1", null]` to match the mandated new key
  shape; no behavioral change.
- Full frontend suite and lint/build gates remain for Task 6, per the brief.

## Review-fix follow-up

### Status

Complete. Review findings 1 (MEDIUM) and 2 (LOW) fixed, plus the requested `FindingDetail`
assertion. Committed, not pushed.

### Commit

- `ad8a1c3 fix(hardening): pin fix-run mutation cache keys and prefer path matches`
- Files (5):
  - `backend/services/ai/fix_runner.py`
  - `backend/tests/test_fix_runner.py`
  - `frontend/src/hooks/useFixRun.js`
  - `frontend/src/hooks/useFixRun.test.jsx`
  - `frontend/src/pages/FindingDetail.test.jsx`

### Changes

- `useFixRun`: propose/approve/discard now capture `{ key: keyFor(scanId, findingId, filePath) }`
  in `onMutate`; every `onSuccess`/`onError` cache write uses `context.key` instead of the
  current render's query key. History entries, stale-run handling, toasts, and `isPending`
  scoping are unchanged.
- `get_fix_state`: with `file_path`, outcome entries are scanned in two passes — ident-matching
  entries whose path satisfies `_path_matches` win; only if none exist are ident-matching
  pathless entries used. Without `file_path`, the first ident/status match remains (legacy).
  The `pr_created`/`verified` status filter and pending behavior are unchanged.
- `FindingDetail.test.jsx` now asserts `autoFixGetState` is called with
  `{ scanId: "scan-1", findingId: "f-1", filePath: "app.py" }`.
- The T4 cache-key literal assertion (`["fix-run", "s1", "f-1", null]`) was left unchanged
  because the pinned-key fix does not alter the key shape.

### Tests added

- `test_get_fix_state_prefers_path_match_over_earlier_pathless`
- `test_get_fix_state_suffix_path_match`
- `test_get_fix_state_returns_pathless_entry_when_path_given`
- `useFixRun.test.jsx`: `writes mutation results to the key pinned at mutation start` and
  `writes mutation results to the filePath-scoped cache key`

TDD evidence: `test_get_fix_state_prefers_path_match_over_earlier_pathless` failed against the
previous first-match loop (returned the earlier pathless entry) and passed after the two-pass
change. The navigation test starts a propose on f-1, rerenders the hook to f-2, then resolves:
only f-1's query key receives the run and f-2's cache stays null.

### Verification

- Backend targeted: `pytest tests/test_fix_runner.py tests/test_auto_fix_routes.py -q` →
  **74 passed**
- Backend full: `pytest -q` → **791 passed** (788 baseline + 3 new)
- Frontend targeted:
  `vitest run src/hooks/useFixRun.test.jsx src/services/aiClient.test.js src/pages/FindingDetail.test.jsx`
  → **50 passed** (3 files)
- Prettier: clean on the three touched frontend files
- ESLint: no issues on the three touched frontend files

### Concerns

- None. Full frontend suite/lint/build gates remain for Task 6.
