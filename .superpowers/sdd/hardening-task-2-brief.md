# Task 2 brief — Atomic pending-map writes + discard conflict (backend)

Read first: spec §2 (`docs/superpowers/specs/2026-10-20-post-qa-hardening-design.md`) and the plan's
Global Constraints. This brief is authoritative; use exact values verbatim. Task 1 (`d4d0393`)
is complete — do not touch its files.

## Why the map-level CAS

`finding_id` is a raw scanner `rule_id`; semgrep ids contain dots, so
`metadata.pending_fixes.<finding_id>` is an unsafe Mongo path. All writes target the whole
`metadata.pending_fixes` map with compare-and-swap on the previously read map. A literal
`metadata.pending_fixes` path is safe.

## `backend/services/ai/fix_runner.py`

Add imports: `time`, `from bson import ObjectId`.

Add module constants:

```python
_MAX_CAS_ATTEMPTS = 3
APPROVAL_CLAIM_TTL_SECONDS = 900
```

Add:

```python
class FixConflictError(Exception):
    """A conflicting operation is already in progress (maps to HTTP 409)."""
```

Add these helpers (names/semantics are contractual):

```python
def _claim_is_stale(entry: Any, now: Optional[float] = None) -> bool:
    """True when the entry carries no fresh approval claim."""
```
- non-dict or no `_approving` → True; unparseable `_approving_at` → True;
  fresh when `now - float(_approving_at) <= APPROVAL_CLAIM_TTL_SECONDS`.

```python
async def _refresh_report(scan_report: ScanReport) -> ScanReport:
```
- return `scan_report` unless `getattr(scan_report, "id", None)` is a `bson.ObjectId`;
  then `await ScanReport.get(id)` in try/except, returning the original on error/None.

```python
async def _cas_pending_map(scan_report: ScanReport, expected: Optional[dict], updated: dict) -> bool:
```
- `ScanReport.get_motor_collection().update_one(...)`; filter `_id` plus:
  - `expected is None` → `{"metadata.pending_fixes": {"$exists": False}}`
  - else → `{"metadata.pending_fixes": expected}` (embedded-doc equality)
- `updated` truthy → `{"$set": {"metadata.pending_fixes": updated}}`;
  empty → `{"$unset": {"metadata.pending_fixes": ""}}`
- return `matched_count == 1` (`getattr(result, "matched_count", 0)`).

### Rewrite `_store_pending`

CAS loop up to `_MAX_CAS_ATTEMPTS`: read map from `scan_report` on attempt 0, else
`await _refresh_report(scan_report)`; `current = metadata.get("pending_fixes")` (dict copy or
None); `updated = {**(current or {}), finding_id: payload}`; on CAS success mirror into
`scan_report.metadata` (`{**metadata, "pending_fixes": updated}`) and return. On exhaustion raise
`AutoFixError("Could not persist the proposal — try again")`. **No `save()`.**

### Rewrite `discard_pending` (same CAS loop)

- Absent key → return `False` (no write).
- Fresh claim on the entry (`not _claim_is_stale(entry)`) →
  raise `FixConflictError("Approval already in progress for this fix — try again shortly")`
  before any write.
- Else CAS `pending` → map minus the key. On success mirror: if the remaining map is empty,
  remove the `pending_fixes` key from `scan_report.metadata`; else set the remaining map.
  Return `True`.
- CAS exhausted → return `False`.

Keep `get_fix_state`, `_record_fix_outcome`, `approve_fix`, `propose_fix` otherwise unchanged
in this task (Task 3 rewrites the latter two paths).

## `backend/routes/auto_fix.py`

Import `FixConflictError`; in `discard_auto_fix`, wrap `await discard_pending(...)`:

```python
try:
    await discard_pending(report, finding_id)
except FixConflictError as e:
    raise HTTPException(status_code=409, detail=str(e))
```

## `frontend/src/hooks/useFixRun.js`

`classifyFixError` race regex becomes `/no pending fix|already (approved|in progress)/i`
(so 409 "Approval already in progress …" classifies as `race`).

## Tests (TDD; watch each fail for the stated reason first)

### `backend/tests/test_fix_runner.py`

- Because `propose_fix` now calls `_cas_pending_map`, patch it for every test that proposes.
  Preferred: a module-level autouse fixture that patches
  `services.ai.fix_runner._cas_pending_map` with `AsyncMock(return_value=True)`; tests that
  need different behavior override via `monkeypatch`/context manager.
- New `_cas_pending_map` tests (patch `services.ai.fix_runner.ScanReport.get_motor_collection`
  to return a fake with `update_one = AsyncMock(return_value=SimpleNamespace(matched_count=1))`):
  1. expected dict → filter has `"metadata.pending_fixes": expected`; update `$set`.
  2. expected None → `{"$exists": False}` filter.
  3. updated `{}` → `$unset` of `metadata.pending_fixes`.
  4. `matched_count=0` → `False`.
- `_store_pending` via propose:
  - pending stored, `scan_report.save.assert_not_awaited()`, CAS awaited with `expected None`.
  - CAS `side_effect=[False, True]` → still stored, CAS awaited twice.
  - CAS always `False` → `AutoFixError` matching "Could not persist".
- `discard_pending`:
  - existing remove test: mirror updated, `save.assert_not_awaited()`, CAS awaited once.
  - absent → `False`, CAS not called.
  - dropping the last entry removes the `pending_fixes` key (existing test; CAS gets `{}`).
  - fresh claim (`_approving: True`, `_approving_at: time.time()`) → `FixConflictError`,
    CAS not called, metadata unchanged.
  - stale claim (`_approving_at: time.time() - 901`) → discards, returns `True`.
  - CAS always `False` → returns `False` after retries.

### `backend/tests/test_auto_fix_routes.py`

- Patch `services.ai.fix_runner._cas_pending_map` (AsyncMock) in `test_discard_removes_pending`
  and in the new 409 test; adjust the old `save` assertions to CAS assertions.
- New: pending entry with fresh `_approving` marker → `DELETE` → 409; detail contains
  "already in progress"; CAS not awaited.
- Foreign-scan test keeps 404 and pending untouched; assert CAS not awaited.

### `frontend/src/hooks/useFixRun.test.jsx`

- Add to the classify test: 409 `"Approval already in progress for this fix — try again shortly"`
  → `kind === "race"`.

## Verification

- `.\\.venv\\Scripts\\python.exe -m pytest tests/test_fix_runner.py tests/test_auto_fix_routes.py -q`
- `.\\.venv\\Scripts\\python.exe -m pytest -q`
- `cmd /c "npx vitest run src/hooks/useFixRun.test.jsx"` (workdir `frontend`)
- Frontend file: run `cmd /c "npx prettier --write src/hooks/useFixRun.js src/hooks/useFixRun.test.jsx"`.
- Expected full counts: backend 766 + new tests; frontend 406 + 0/1 new assertion (same test).

## Commit

One commit: `fix(hardening): atomic pending-map writes and discard conflict`.

## Report

Write `.superpowers/sdd/hardening-task-2-report.md` (RED/GREEN evidence, CAS filter/update
proof, retry/exhaustion proof, counts, commit) and return only: status, commit range, one-line
test summary, concerns.
