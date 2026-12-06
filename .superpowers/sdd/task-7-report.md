# Task 7 Report — `useRowSelection` + `useBulkLabel` (undo toast)

**Status:** DONE_WITH_CONCERNS (deviations disclosed below; all tests green, lint delta 0)
**Commit:** `136c637` — `feat: row selection and bulk labeling with undo`

## What was implemented

- `frontend/src/hooks/useRowSelection.js` — checkbox toggle + shift-range selection with an anchor ref. `toggle(id, { shift, orderedIds })` extends from the last anchor across `orderedIds` (handles backward ranges via lo/hi normalization), falls back to single-toggle when shift/anchor/ids are missing or the target equals the anchor. Returns `{ selectedIds, count, isSelected, toggle, clear }`.
- `frontend/src/hooks/useBulkLabel.jsx` — sequential bulk labeling with 5-second undo toast:
  - Records prior labels from caches before applying: report `findings` + `scan_results[].findings`, then triage `["triage", scanId]` `ranked_findings` as fallback (report wins); cache miss → prior `null`.
  - Applies sequentially via `labelsAPI.setFindingLabel(scanId, findingId, label)`, then invalidates `["report", reportId]` and `["triage", scanId]`.
  - Outcomes: 0 ok → `toast.error("Couldn't label N finding(s)")`, no undo; partial → `toast.error("K/N labels saved")` + undo toast; full → undo toast only.
  - Undo toast: custom `toast((t) => ...)` with "Labeled N finding(s) as `<past>`" + **Undo** button, `{ duration: 5000 }`; button calls `toast.dismiss(t.id)` then sequential restore of priors; after restore: `toast.success("Change undone")` or `toast.error("<restored>/<total> restored")`; both apply and restore re-invalidate.

## TDD evidence

### RED (failing tests first)

Command: `cmd /c npm test -- src/hooks/useRowSelection.test.jsx src/hooks/useBulkLabel.test.jsx`

```
 FAIL  src/hooks/useRowSelection.test.jsx [ src/hooks/useRowSelection.test.jsx ]
Error: Failed to resolve import "./useRowSelection" from "src/hooks/useRowSelection.test.jsx". Does the file exist?
 FAIL  src/hooks/useBulkLabel.test.jsx — Failed to resolve import "./useBulkLabel"...
 Test Files  2 failed (2)
      Tests  no tests
```

Both modules unresolved as expected.

### GREEN (after implementation)

Command: `cmd /c npm test -- src/hooks/`

```
 Test Files  7 passed (7)
      Tests  26 passed (26)
```

New 7 tests (3 useRowSelection + 4 useBulkLabel) plus pre-existing hooks tests all pass.

## Full-suite result

Command: `cmd /c npm test`

```
 Test Files  35 passed (35)
      Tests  247 passed (247)
```

240 baseline + 7 new = 247, all green.

## Lint

- Focused: `npx eslint` on the 4 new files → clean (0 problems).
- Full: `npm run lint` → **2951 errors, 10 warnings** — exactly the baseline (delta 0).

## Files changed

- Create: `frontend/src/hooks/useRowSelection.js`
- Create: `frontend/src/hooks/useRowSelection.test.jsx`
- Create: `frontend/src/hooks/useBulkLabel.jsx` (renamed from brief's `.js` — see deviations)
- Create: `frontend/src/hooks/useBulkLabel.test.jsx`
- Nothing under `.superpowers/` staged or committed.

## Deviations from verbatim brief code

1. **`useBulkLabel.js` → `useBulkLabel.jsx`** (user-approved via question before implementing). Verified with a throwaway probe: this repo's Vite/vitest pipeline rejects JSX in `.js` ("If you are using JSX, make sure to name the file with the .jsx or .tsx extension"). Code is 100% the brief's; only the extension changed. Extensionless import in the test (`./useBulkLabel`) and future Task 10 imports resolve `.jsx` automatically. Commit command paths updated accordingly.
2. **`invalidate` wrapped in `useCallback` with `[queryClient, reportId, scanId]` deps, and added to `applyLabels` deps** (`useBulkLabel.jsx:29-32,99`). The brief's plain-arrow `invalidate` triggered `react-hooks/exhaustive-deps` (+1 warning vs baseline). This is the idiomatic, no-suppression fix; behavior identical (deps are stable in practice).
3. **`hasRange` condition collapsed to fit prettier printWidth 100** (`useRowSelection.js:12-13`). The brief's multi-line split added a prettier error; the allowed "minimal formatting fix". Semantics unchanged.
4. **Test 3 restructured per the brief's own Note** (not a deviation — instructed): undo toast reference captured immediately after apply, `vi.clearAllMocks()` mid-test removed, mocks reconfigured via `mockRejectedValueOnce`/`mockResolvedValueOnce`.

## Self-review findings

- All three bulk outcomes tested: 0 ok (test 4: `"Couldn't label 2 findings"`, `toast` fn not called), partial (test 2: `"1/2 labels saved"` + undo offered), full (test 1: undo toast only).
- Undo sequential restore verified (restore calls in order with prior labels incl. `null` for unlabeled) + partial-failure string `"1/2 restored"` (test 3).
- Shift-range backward extension covered (anchor f4 → shift-click f1 selects all 4, test 2).
- No toast leaks: undo click dismisses via `toast.dismiss(t.id)`; auto-timeout at 5000 ms; total-failure path shows no custom toast.
- Pristine working tree for the task: only the 4 new hook files; probe files used for the JSX-in-`.js` verification were moved out of the repo to temp before commit.
- `useLabelFinding` (Task 3) NOT used — brief's `useBulkLabel` calls `labelsAPI.setFindingLabel` directly (as its tests mock the API and assert direct call order).

## Concerns

1. Task 10 (TriageDashboard) must import `useBulkLabel` from `./useBulkLabel` (extensionless — resolves fine) or explicitly use `.jsx`. Do not hard-code `.js`.
2. Undo counts `total` (all attempted) rather than `ok` for the restored/total string — matches spec/test ("1/2 restored" when 1 of 2 apply calls had failed and 1 of 2 restores failed); consumers should be aware the denominator is the full batch.
3. Baseline lint noise (2951 pre-existing prettier errors) unchanged; not addressed (out of scope).

## Fix: sequentiality test

**Status:** DONE
**Commit:** `618223b9d822e90cd2c37096845f9afb3acb9c23` — `test: prove bulk label applies sequentially`

### What was added and why it discriminates

Review finding: the original tests (lines 60-63, 73-77) assert `labelsAPI.setFindingLabel.mock.calls` ORDER only, which is identical under a `Promise.all` rewrite (map invokes mocks in argument order), so they never proved the spec-required sequential application at `useBulkLabel.jsx:42-49` (apply) and `:54-61` (restore).

Two tests were appended to `frontend/src/hooks/useBulkLabel.test.jsx` (existing tests untouched), using deferred promises (same `deferred()` convention as `AIChatPanel.test.jsx`) plus a `drainMicrotasks()` helper (`setTimeout(0)` inside `act`, which drains the full microtask queue before firing):

1. **`starts the next apply call only after the previous one settles`** — both `setFindingLabel` calls backed by unresolved deferreds. After invoking `applyLabels(["f1","f2"], ...)` synchronously (body runs to its first `await`, which has already *called* the API), asserts **call count is exactly 1** and nth-call #1 is `(s1, f1, dismissed)`. Then resolves deferred #1, drains, asserts count 2 with nth-call #2 `(s1, f2, dismissed)`; resolves #2 and asserts final count stays 2 + undo toast shown.
2. **`starts the next restore call only after the previous one settles`** — apply completes with plain resolved mocks, then deferreds are queued for the undo path. Clicking Undo asserts count jumps 2→3 (only first restore started, nth-call #3 = `(s1, f1, null)`); resolve #1, drain, asserts count 4 (nth-call #4 = `(s1, f2, "accepted")`); resolve #2, asserts `toast.success("Change undone")`.

Under a `Promise.all(prior.map(...))` rewrite the map callback invokes every mock **synchronously** before the first await, so both calls are recorded immediately — the count assertions (1 and 3) fail before any promise settles. Under the sequential `for...of` + per-iteration `await`, call #2 cannot exist until deferred #1 resolves. Ordering assertions alone could never distinguish these.

### RED evidence (impl temporarily rewritten to `Promise.all`)

Sanity check only — `useBulkLabel.jsx` apply+restore loops were temporarily edited to `Promise.all(...map(async ...))`, focused run executed, then reverted via `git checkout --` (verified: `git status -- frontend/src/hooks/` showed only the test file modified; no artifacts left).

Command: `cmd /c npm test -- src/hooks/useBulkLabel.test.jsx`

```
 ❯ src/hooks/useBulkLabel.test.jsx (6 tests | 2 failed)

 FAIL  ... > starts the next apply call only after the previous one settles
 AssertionError: expected "vi.fn()" to be called 1 times, but got 2 times
  ❯ src/hooks/useBulkLabel.test.jsx:153:39   (toHaveBeenCalledTimes(1))

 FAIL  ... > starts the next restore call only after the previous one settles
 AssertionError: expected "vi.fn()" to be called 3 times, but got 4 times
  ❯ src/hooks/useBulkLabel.test.jsx:191:39   (toHaveBeenCalledTimes(3))

 Test Files  1 failed (1)
      Tests  2 failed | 4 passed (6)
```

Both new tests fail exactly at the count gates (2≠1, 4≠3); the 4 legacy tests still pass under `Promise.all`, confirming the finding that they don't discriminate.

### GREEN evidence (current sequential impl)

Command: `cmd /c npm test -- src/hooks/useBulkLabel.test.jsx` (run before the simulation and again after revert)

```
 Test Files  1 passed (1)
      Tests  6 passed (6)
```

### Full-suite result

Command: `cmd /c npm test`

```
 Test Files  35 passed (35)
      Tests  249 passed (249)
```

247 + 2 new = 249, all green.

### Lint

- Focused: `npx eslint src/hooks/useBulkLabel.test.jsx --report-unused-disable-directives` → clean (0 problems); `npx prettier --check` on the file → "All matched files use Prettier code style!".
- Full: `npm run lint` → **2951 errors, 10 warnings** — exactly the baseline (delta 0).

### Files changed

- Modify: `frontend/src/hooks/useBulkLabel.test.jsx` (+81 lines: `deferred`/`drainMicrotasks` helpers + 2 tests). Nothing under `.superpowers/` staged or committed; `useBulkLabel.jsx` untouched in the commit (simulation edit reverted). No adaptation to existing tests was needed.
