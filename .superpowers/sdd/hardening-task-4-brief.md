# Task 4 brief — Read-side path disambiguation (backend + frontend)

Read first: spec §3 (`docs/superpowers/specs/2026-10-20-post-qa-hardening-design.md`). HEAD is
`9e447fe`; Tasks 1–3 are complete. Exact behavior below.

## Backend — `backend/services/ai/fix_runner.py`

Change signature to:

```python
def get_fix_state(
    scan_report: ScanReport, finding_id: str, file_path: Optional[str] = None
) -> Dict[str, Any]:
```

- Outcome scan (`metadata.findings`):
  - ident match as today (`entry.get("id") or entry.get("rule_id") == finding_id`) AND
    status in `("pr_created", "verified")`.
  - When `file_path` is falsy: unchanged behavior (first ident match wins).
  - When `file_path` is provided: accept the entry if it has no `file_path` OR
    `_path_matches(entry_path, file_path)`; skip entries whose path does not match.
  - If no acceptable outcome entry: fall through to pending.
  - Returned `file_path` remains the matched entry's value (may be `None`).
- Pending: when `file_path` is provided and the pending entry has a truthy `file_path`
  that fails `_path_matches(entry_path, file_path)`, treat the pending fix as absent
  (`{"status": "none", "finding_id": finding_id}`). Entries without a path are acceptable.
  Without `file_path`: unchanged.
- Do not change `_path_matches`, `_entry_matches_finding`, or any writer.

## Backend — `backend/routes/auto_fix.py`

`get_auto_fix_state` gains `file_path: Optional[str] = None` (positional after `finding_id`,
before `user`) and calls `get_fix_state(report, finding_id, file_path=file_path)`. FastAPI
exposes it as an optional query parameter; no response model change.

## Backend tests — `backend/tests/test_fix_runner.py` and `test_auto_fix_routes.py`

Add to `test_fix_runner.py`:
- `test_get_fix_state_path_disambiguates_duplicate_outcomes`: findings with two entries,
  same `rule_id: "finding-001"`, paths `a.py`/`b.py`, both `fix_status: "pr_created"` and
  different `fix_pr_url`s → `get_fix_state(..., file_path="b.py")` returns b's URL and
  `file_path == "b.py"`; without `file_path` returns the first (a.py) — legacy unchanged.
- `test_get_fix_state_accepts_pathless_outcome_when_path_given`: outcome entry lacking
  `file_path` + `file_path="whatever.py"` → still returns its status.
- `test_get_fix_state_pending_path_mismatch_reads_none`: pending entry with
  `file_path: "app/run.py"` → `file_path="app/other.py"` returns
  `{"status": "none", "finding_id": "finding-001"}`; matching path returns
  `awaiting_approval`; no `file_path` returns `awaiting_approval` (legacy).
- Existing get-state tests must stay green unchanged.

Add to `test_auto_fix_routes.py` (inside the GET-state tests):
- query `?file_path=app/other.py` on the pending fixture → `status == "none"`;
  `?file_path=app/run.py` → `status == "awaiting_approval"`. Use the existing
  `_setup_client`/`_patch_access` helpers.

## Frontend — `frontend/src/services/aiClient.js`

```js
export async function autoFixGetState({ scanId, findingId, filePath }) {
  const response = await api.get(
    `/reports/${scanId}/auto-fix/${findingId}`,
    filePath ? { params: { file_path: filePath } } : undefined
  );
  return response.data;
}
```

## Frontend — `frontend/src/hooks/useFixRun.js`

- `const keyFor = (scanId, findingId, filePath) => ["fix-run", scanId, findingId, filePath ?? null];`
- `export function useFixRun({ scanId, findingId, filePath })`; `queryKey =
  keyFor(scanId, findingId, filePath)`; queryFn calls
  `autoFixGetState({ scanId, findingId, filePath })`.
- The local `update` helper must write to this hook's `queryKey` (closure) rather than
  rebuilding a key from mutation vars, because mutation vars carry no `filePath`. Change
  `update(vars, updater)` to `update(updater)` and update every mutation callback
  accordingly. Preserve all existing behavior (history, toasts, isPending scoping).

## Frontend — `frontend/src/pages/FindingDetail.jsx`

Line 68 becomes:
`const fix = useFixRun({ scanId: report?.scan_id, findingId, filePath: finding?.file_path });`

## Frontend tests

- `frontend/src/services/aiClient.test.js` (autoFixGetState describe):
  - existing no-filePath call still asserts a single-argument `api.get(URL)` call;
  - new: `autoFixGetState({ scanId: "s1", findingId: "f-1", filePath: "app/run.py" })`
    → `getSpy` called with URL and `{ params: { file_path: "app/run.py" } }`.
- `frontend/src/hooks/useFixRun.test.jsx`:
  - new test: `renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1", filePath: "app/run.py" }))`
    → `autoFixGetState` called with all three fields; remount with the same args served from
    cache (no refetch), and `rerender` with `filePath: "app/other.py"` triggers a second read
    with the new path (distinct query key).
  - existing cache/remount and mutation tests must stay green.
- Run prettier on touched frontend files.

## Verification

- `.\\.venv\\Scripts\\python.exe -m pytest tests/test_fix_runner.py tests/test_auto_fix_routes.py -q`
- `.\\.venv\\Scripts\\python.exe -m pytest -q` (expect 784 + new tests; report exact)
- `cmd /c "npx vitest run src/hooks/useFixRun.test.jsx src/services/aiClient.test.js src/pages/FindingDetail.test.jsx"` (workdir `frontend`)
- Full frontend suite not required here (Task 6 gate).

## Commit + report

One commit: `feat(hardening): path-aware fix state reads`.
Write `.superpowers/sdd/hardening-task-4-report.md`; return only status, commit range,
one-line test summary, concerns.
