# Task 7 Report: Hydrated render coverage (section + finding page)

## Status

DONE

## Commit

- `e60489f` — `test(fix-pr): hydrated render coverage for review section and finding page`

## Files changed

- `frontend/src/components/reports/FixReviewSection.test.jsx`
  - Mock factory now includes `autoFixGetState` and `autoFixDiscard`.
  - Import now includes `autoFixGetState` and `autoFixDiscard`.
  - `beforeEach` sets `autoFixGetState.mockResolvedValue({ status: "none", finding_id: "f-1" })`.
  - Old `"rejects client-side after confirmation"` test renamed to `"discards server-side after confirmation"` and now asserts `autoFixDiscard` was called with `{ scanId: "s1", findingId: "f-1" }` (kept the `autoFixApprove` not-called assertion and the same user flow / observable outcome).
  - Added hydrated pending proposal test (diff + Approve/Reject, no `autoFixPropose` call).
  - Added hydrated opened PR test (`PR #open` link, generic verified badge copy, no verification notice, no `autoFixPropose` call).
- `frontend/src/pages/FindingDetail.test.jsx`
  - Mock factory now includes `autoFixGetState` and `autoFixDiscard`.
  - Import now includes `autoFixGetState`.
  - `beforeEach` sets `autoFixGetState.mockResolvedValue({ status: "none", finding_id: "f-1" })`.
  - Added reload integration test: `autoFixGetState` returns `awaiting_approval` → review section renders with no propose call.

No production components were changed (per brief constraint).

## Pre-fix failing evidence

Command (workdir `frontend`):

```powershell
cmd /c "npx vitest run src/components/reports/FixReviewSection.test.jsx"
```

Exact failure:

```
 ❯ src/components/reports/FixReviewSection.test.jsx (11 tests | 1 failed) 3649ms
     × rejects client-side after confirmation 1220ms

⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯ Failed Tests 1 ⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯⎯

 FAIL  src/components/reports/FixReviewSection.test.jsx > fix-PR flow > rejects client-side after confirmation
AssertionError: expected <h3 …(1)></h3> to be null
...
 ❯ src/components/reports/FixReviewSection.test.jsx:224:69
    222|     await user.click(screen.getByRole("button", { name: "Reject propos…
    223|
    224|     await waitFor(() => expect(screen.queryByText("Fix-PR review")).to…
       |                                                                     ^
    225|     expect(autoFixApprove).not.toHaveBeenCalled();
    226|   });

 Test Files  1 failed (1)
      Tests  1 failed | 10 passed (11)
```

Root cause matched the brief: the aiClient mock factory lacked `autoFixDiscard`, so `discard.mutate()` threw inside `useFixRun` and the review section never disappeared.

## Post-fix GREEN evidence

Combined command (workdir `frontend`):

```powershell
cmd /c "npx vitest run src/components/reports/FixReviewSection.test.jsx src/pages/FindingDetail.test.jsx"
```

```
 Test Files  2 passed (2)
      Tests  22 passed (22)
   Start at  00:24:51
   Duration  6.45s (transform 458ms, setup 589ms, import 3.52s, tests 4.03s, environment 2.88s)
```

Per-file runs (post-commit, exact summaries):

`FixReviewSection.test.jsx`:

```
 Test Files  1 passed (1)
      Tests  13 passed (13)
   Duration  5.96s (transform 207ms, setup 243ms, import 1.46s, tests 2.76s, environment 1.25s)
```

`FindingDetail.test.jsx`:

```
 Test Files  1 passed (1)
      Tests  9 passed (9)
   Duration  4.78s (transform 287ms, setup 255ms, import 1.74s, tests 1.26s, environment 1.28s)
```

(13 = 11 original incl. renamed test + 2 new; 9 = 8 original + 1 new; 22 combined.)

Prettier: both files reported `(unchanged)` (already formatted).

Lint: `cmd /c "npm run lint"` → `✖ 10 problems (0 errors, 10 warnings)` — unchanged from baseline.

## Deviations / concerns

1. Controller amendment applied: the old reject test was renamed to `"discards server-side after confirmation"` and asserts `autoFixDiscard` was called with `{ scanId: "s1", findingId: "f-1" }`. This required adding `autoFixDiscard` to the test import list in addition to the brief's printed import line (the brief's Step 1 import omitted it; the assertion cannot exist without it).
2. The old test also keeps its prior `expect(autoFixApprove).not.toHaveBeenCalled()` assertion; no behavior change to the flow or assertions was otherwise made.
3. No production code was modified; all new hydrated tests passed immediately, confirming Task 6 null-safety guards as expected.
4. No blockers or unresolved concerns.

## Verification commands run

- `cmd /c "npx vitest run src/components/reports/FixReviewSection.test.jsx"` (pre-fix: 1 failed / 10 passed; post-fix: 13 passed)
- `cmd /c "npx vitest run src/components/reports/FixReviewSection.test.jsx src/pages/FindingDetail.test.jsx"` (2 files / 22 tests passed)
- `cmd /c "npx prettier --write src/components/reports/FixReviewSection.test.jsx src/pages/FindingDetail.test.jsx"` (unchanged)
- `cmd /c "npm run lint"` (0 errors / 10 warnings)
