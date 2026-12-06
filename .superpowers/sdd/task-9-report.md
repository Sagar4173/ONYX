# Task 9 Report — FindingCard deep links + compact labels + focus wiring

**Status:** DONE
**Commit:** `9406c09` — feat: FindingCard deep links and compact labels

## What was implemented

Per `task-9-brief.md`:

1. **`frontend/src/components/reports/FindingCard.jsx`**
   - Added imports: `Link` (react-router-dom), `SecretFindingChips`, `LabelControls`, `useLabelFinding`.
   - Signature now `({ finding, index, reportId, scanId, focused = false, onSelect })`; `useLabelFinding({ reportId, scanId })` called unconditionally (verified safe with undefined ids — it returns a react-query mutation whose `mutationFn` only runs on `mutate`, so no guard/reorder needed).
   - Root `motion.div`: added `data-finding-card`, `onMouseDown={() => onSelect?.()}`, and `` ${focused ? " ring-1 ring-cyan-500/50" : ""} `` appended to `className`.
   - Deleted the two inline secret-chip blocks and replaced with `<SecretFindingChips finding={finding} />` (heuristics for chip rendering now live ONLY in SecretFindingChips).
   - Title `h4` wraps a `Link` to `/report/${reportId}/finding/${finding.id}` (color `text-white` moved onto the Link per brief; `h4` keeps layout classes).
   - Compact `LabelControls` row inserted after the title `h4`, wrapped in `<div className="mb-3" onMouseDown={(e) => e.stopPropagation()}>` so label clicks don't trigger card selection.
2. **`frontend/src/components/reports/ReportDetails.jsx`** (~line 383): passes `reportId={reportId} scanId={report.scan_id}` (`reportId` from `useParams`, in scope).
3. **`frontend/src/components/reports/FindingCard.test.jsx`** (new): verbatim from brief — 4 tests (deep link href, compact labeling calls `labelsAPI.setFindingLabel("s1","f-1","accepted")`, shared secret chips render, focused ring + `onMouseDown` selection).

## TDD evidence

**RED** — `cmd /c npm test -- src/components/reports/FindingCard.test.jsx`:
```
❯ src/components/reports/FindingCard.test.jsx (4 tests | 3 failed) 232ms
     × deep-links the title to the finding route
     × labels compactly via the inline controls
     × marks the focused card and reports selection
TestingLibraryElementError: Unable to find an accessible element with the role "link" and name "SQL Injection"
TestingLibraryElementError: Unable to find an accessible element with the role "button" and name "Label as Accept"
Error: expect(received).toHaveClass() — Received has value: null  ([data-finding-card] missing)
Tests  3 failed | 1 passed (4)
```
(The chips test passed at RED because the old inline chips happened to render "Placeholder Credential" — it continues to pass at GREEN via the shared component.)

**GREEN** — `cmd /c npm test -- src/components/reports/FindingCard.test.jsx`:
```
 Test Files  1 passed (1)
      Tests  4 passed (4)
```
`userEvent.click` on the heading triggered the root `onMouseDown` reliably under jsdom — the brief's `fireEvent.mouseDown` fallback was NOT needed. Also ran `cmd /c npm test -- src/components/reports/`: 4 files / 16 tests passed.

## Full suite

`cmd /c npm test`: **37 files, 256 tests — all passed** (baseline 252/36 → +1 file, +4 tests, no regressions).

Lint: `cmd /c npm run lint` → **2949 errors, 10 warnings** (baseline 2951/10; gate delta ≤ 0 — passes; total errors actually −2). Direct eslint on the three changed files: FindingCard.jsx and FindingCard.test.jsx clean; ReportDetails.jsx reports 10 pre-existing prettier/prettier errors (lines 53, 69, 76, 201, 308, 394, 412, 433, 444, 458) — all outside my hunk, all already in the baseline. Prettier `--check` on my hunk matches prettier's canonical formatting exactly.

## Files changed

- `frontend/src/components/reports/FindingCard.jsx` (modified)
- `frontend/src/components/reports/ReportDetails.jsx` (modified)
- `frontend/src/components/reports/FindingCard.test.jsx` (created)

Nothing under `.superpowers/` was staged or committed (`git show --stat HEAD` = exactly the 3 files).

## Self-review

- Chips **swapped, not duplicated**: the two inline chip blocks are gone; `SecretFindingChips` is the only chip renderer. Removed the now-unused `isPlaceholder` const and `InformationCircleIcon`/`ExclamationTriangleIcon` imports to keep `no-unused-vars` warnings at the 10-warning baseline. (`isSecretFinding`/`isLikelyReal`/`isExampleFile` locals remain — still used for border/remediation styling, not chips.)
- Compact label row stops `onMouseDown` propagation → `onSelect` does not fire when clicking label buttons (card root listens on `onMouseDown`).
- Link `href` = `/report/${reportId}/finding/${finding.id}` — asserted in test against `/report/r1/finding/f-1`.
- Focus ring only when `focused`; `data-finding-card` + `onMouseDown` on root; props wired from `ReportDetails` caller.
- Pristine diff: `git diff` shows only the intended hunks (no line-ending churn; LF warnings are pre-existing git autocrlf notices).

### Deviations from verbatim brief (2, both required/note-sanctioned)

1. **ReportDetails one-liner formatted multi-line.** The brief's verbatim `<FindingCard finding={finding} index={i} reportId={reportId} scanId={report.scan_id} />` at 26-space indent is 113 chars > printWidth 100 → would add a new prettier/prettier error and break the lint gate. Expanded to one attribute per line (exactly what prettier itself produces for that region — verified against `npx prettier` output).
2. **Removed unused imports/const** (`isPlaceholder`, two heroicons) — the brief didn't call this out, but `no-unused-vars` is a warn-level rule and the 10-warning baseline would otherwise be exceeded.

No other deviations. The test file is verbatim from the brief (fireEvent fallback not needed).

## Concerns

None blocking. Notes for Task 11:
- Selection is wired via `onMouseDown` on the card root (per brief); keyboard/click-based selection in Task 11 should account for that.
- `userEvent.click` on the title Link navigates within MemoryRouter in the test (harmless — no Routes rendered in the test harness).
