# Task 3 Report — `utils/labels.js` + `useLabelFinding` optimistic hook

**Status:** DONE_WITH_NOTES (one user-approved test deviation; implementation verbatim)
**Commit:** `ede939c` — `feat: optimistic label mutation hook` (3 files, 231 insertions; nothing under `.superpowers/` staged)

## What was implemented

- `frontend/src/utils/labels.js` — verbatim from brief: `LABEL_OPTIONS`, `UNTRIAGE_VALUE`, `displayLabel`, `normalizeLabel`.
- `frontend/src/hooks/useLabelFinding.js` — verbatim from brief: `useMutation` with async `onMutate` (cancel + snapshot + optimistic write), `onError` rollback of both caches + toast, `onSuccess` toast, `onSettled` prefix invalidation of `["report", reportId]` and `["triage", scanId]`; returns `{ labelFinding: mutation.mutate, isPending: mutation.isPending }`.
  - Optimistic report write covers **both** shapes: top-level `report.findings` and `report.scan_results[].findings` (`replaceFindingLabel`).
  - Triage write via `setQueriesData({queryKey: ["triage", scanId]})` matching every prefix-keyed cache's `ranked_findings[]` by `finding_id`; rollback restores all entries captured by `getQueriesData`.
- `frontend/src/hooks/useLabelFinding.test.jsx` — brief's 3 tests with a user-approved timing fix (see Deviations).

## TDD evidence

### RED

Command: `cmd /c npm test -- src/hooks/useLabelFinding.test.jsx` (from `E:\Projects\ONYX\frontend`)

```
FAIL  src/hooks/useLabelFinding.test.jsx [ src/hooks/useLabelFinding.test.jsx ]
Error: Failed to resolve import "./useLabelFinding" from "src/hooks/useLabelFinding.test.jsx". Does the file exist?
 Test Files  1 failed (1)
```

Expected failure: hook module did not exist yet.

After implementing, a second RED surfaced a **brief bug** (2 failed / 1 passed): tests 1 & 3 asserted optimistic cache state *synchronously* right after `labelFinding(...)` and got the pre-mutation values (`expected null to be 'accepted'`, `expected 'accepted' to be null`). Root cause (verified against installed `@tanstack/query-core@5` source, `mutation.ts:199–203`): `mutate()` → `execute()` always `await`s before invoking `options.onMutate`, and our `onMutate` itself awaits `cancelQueries` before `setQueryData` — an optimistic write in `onMutate` can never be visible synchronously after the `mutate()` call. Escalated to user (NEEDS_CONTEXT-style question); user chose the deferred-promise mock fix.

### GREEN

Command: `cmd /c npm test -- src/hooks/useLabelFinding.test.jsx`

```
 RUN  v4.1.10 E:/Projects/ONYX/frontend
 Test Files  1 passed (1)
      Tests  3 passed (3)
```

## Full-suite + lint

- Full suite: `cmd /c npm test` → **Test Files 29 passed, Tests 225 passed** (baseline 222 + 3 new; zero failures).
- Lint: `cmd /c npm run lint` → **2951 errors + 10 warnings = 2961 problems — identical to baseline (delta 0)**.
- Touched-file lint: `cmd /c npx eslint src/utils/labels.js src/hooks/useLabelFinding.js src/hooks/useLabelFinding.test.jsx` → exit 0, no output (clean).
- Prettier: `cmd /c npx prettier --check` on all three files → clean.

## Files changed

- `frontend/src/utils/labels.js` (new)
- `frontend/src/hooks/useLabelFinding.js` (new)
- `frontend/src/hooks/useLabelFinding.test.jsx` (new)

## Deviations from brief verbatim code

1. **Tests 1 & 3 timing fix (user-approved).** Replaced `labelsAPI.setFindingLabel.mockResolvedValue(...)` with a deferred promise (`mockReturnValue(new Promise(resolve => { resolveMutation = resolve; }))`), wrapped the optimistic cache assertions in `await waitFor(...)`, added `expect(hook.result.current.isPending).toBe(true)` before resolving, then `resolveMutation(...)` and the original settle assertions. This *strengthens* the tests: they now prove the optimistic write landed while the mutation was still in flight (the brief's sync assertions could never pass under react-query v5 — evidence above). Test 2 kept 100% verbatim. All toast strings, API-call assertions, and invalidation assertions unchanged.
2. **Prettier formatting of the test file** (wrapping of long `waitFor` assertion lines, expansion of the `REPORT.scan_results[0].findings` array onto multiple lines). Semantics-preserving; required so touched files add zero lint/prettier issues (Task 2 precedent).
3. **Note on toast wording:** the task-context message quoted the rollback toast with a hyphen (`-`); the brief's code uses an em dash (`—`) in both test and implementation. Per instructions the brief is authoritative — em dash used verbatim in both, so test and hook match.

Implementation files (`labels.js`, `useLabelFinding.js`) are **byte-for-byte the brief's code** (modulo nothing — no formatting changes were needed).

## Self-review findings

- Both cache writes present (`report.findings` + `scan_results[].findings` + all `["triage", scanId...]` caches). ✔
- Invalidation uses exact prefix keys `["report", reportId]` / `["triage", scanId]`. ✔
- Toast strings exact and identical between hook and tests (em dash). ✔
- Rollback restores the report snapshot and every triage-cache entry captured via `getQueriesData`. ✔
- API called as `labelsAPI.setFindingLabel(scanId, findingId, label)` (verified by `toHaveBeenCalledWith` assertions). ✔
- Commit contains exactly the 3 task files; `.superpowers/` untouched in the commit; working tree for the 3 files clean. ✔
- No unrelated files staged (verified via `git status` before/after). ✔

## Concerns

- None blocking. Downstream tasks (LabelControls, TriageDashboard, FindingDetail, FindingCard, ReportDetails) consume only the public interface `{ labelFinding, isPending }`, which is unchanged from the brief — the test-timing deviation is invisible to consumers.
- Minor: with mocks that resolve immediately (no deferred promise), a test cannot distinguish "optimistic write" from "settled state" since `onSettled` invalidation does not rewrite data when no observer is mounted; the deferred-promise pattern used here is the recommended pattern for any future tests of this hook.
