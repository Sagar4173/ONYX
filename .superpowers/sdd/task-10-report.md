# Task 10 Report — TriageDashboard integration (labels, keyboard, bulk, motion)

**Status:** DONE_WITH_CONCERNS (two minimal, evidence-based deviations from the brief's verbatim code; all gates pass)
**Commit:** `2dbab72` — `feat: triage rows integrate labels keyboard bulk and motion`

## What was implemented

Full integration in `frontend/src/components/reports/TriageDashboard.jsx` (452 lines):

- **Imports (brief verbatim):** `useEffect`, `Link`, `motion`, `Badge`/`AnimatedCounter`, `LabelControls`, `ShortcutOverlay`/`KeyboardHintStrip`, `useLabelFinding`, `useRowSelection`, `useBulkLabel` (extensionless — resolves to `.jsx`), `useTriageShortcuts`, `LABEL_OPTIONS`/`displayLabel`.
- **ScoreBadge:** `AnimatedCounter decimals=1` + sr-only "AI score" + `title="AI score — rank #N"`.
- **Component signature:** `TriageDashboard({ scanId, reportId = scanId })`; new state `cursorId`/`helpOpen`; hooks `useRowSelection`, `useLabelFinding({ reportId, scanId })`, `useBulkLabel({ reportId, scanId })` alongside the existing `context`/`rescoreLoading`/`useQuery`.
- **Keyboard:** `useTriageShortcuts({ enabled: !!data, ... })` with `moveCursor` over `orderedIds`, `toast.error("No row focused — press J first")` when unfocused, `?` toggles overlay; guarded `scrollIntoView` via `document.getElementById(\`triage-row-${cursorId}\`)?.scrollIntoView?.({ block: "nearest" })`.
- **Rows:** `motion.div layout` with `id={triage-row-…}`; row header is a `div` (never a button) with row-level `onClick` guarded by `e.target.closest("a, button, input, label")`; checkbox (aria-label `Select {title}`, onClick-only + `readOnly`, stopPropagation, shift-range via `orderedIds`); AI rank `#N` + sr-only "AI rank"; priority chip; title deep link `/report/${reportId}/finding/${finding_id}` (stopPropagation); `Badge` "Your label: X" when labeled; SLA; chevron `button` with `aria-expanded` + `aria-label` Expand/Collapse details for {title}.
- **Expanded rail:** score breakdown + AI summary (unchanged) + `LabelControls` under "Your label (human truth)", `disabled={labelPending}`.
- **Bulk toolbar:** at `selection.count > 0` — `role="group"` `aria-label="Bulk label actions"`, "N selected", three `LABEL_OPTIONS` buttons (`await applyLabels([...selection.selectedIds], option.value); selection.clear()`), Clear.
- **Footer:** `<ShortcutOverlay isOpen={helpOpen} …>` + `<KeyboardHintStrip />` before the root close.
- **Motion:** global `MotionConfig reducedMotion="user"` already exists in `App.jsx` (Task 1); no per-row reduced-motion logic added.
- **ReportDetails.jsx:449:** `<TriageDashboard projectId={report.scan_id} scanId={report.scan_id} />` → `<TriageDashboard scanId={report.scan_id} reportId={reportId} />` (`reportId` comes from `useParams`, in scope).

## TDD evidence

**RED** — `cmd /c npm test -- src/components/reports/TriageDashboard.test.jsx`
`Test Files 1 failed (1) / Tests 4 failed (4)` — failures: no `link "SQL Injection"` (old rows were plain text in a button), `toast.error` never called on "a" (no keyboard wiring), no `role "dialog"` on "?", no `checkbox "Select SQL Injection"`.

**GREEN** — same command after implementation:
`Test Files 1 passed (1) / Tests 4 passed (4)` (Duration ~3.8s; no React checkbox warning after adding `readOnly`).

## Full-suite result

- `cmd /c npm test`: **38 files / 260 tests, all passed** (baseline 256/37 → +4 tests, +1 file = the new test file).
- `cmd /c npm run lint`: **2945 errors + 10 warnings** — delta vs the 2951/10 gate is **−6 errors / 0 warnings** (PASS; going down is fine).

## Files changed

- `frontend/src/components/reports/TriageDashboard.jsx` (+180/−23)
- `frontend/src/components/reports/TriageDashboard.test.jsx` (new, 156 lines)
- `frontend/src/components/reports/ReportDetails.jsx` (1 line)

## Self-review findings

- No nested interactive elements: row header is a `div`; title `<Link>` and chevron `<button>` are siblings; row `onClick` bails on `a/button/input/label` targets; Link/checkbox/chevron all `stopPropagation` where needed.
- Chevron has `aria-expanded` + dynamic `aria-label`; bulk toolbar role/label exact (`group` / "Bulk label actions"); "N selected" text exact.
- Cursor scroll guarded with `?.` on both `getElementById` and `scrollIntoView`.
- Checkbox uses onClick-only per brief + `readOnly` (brief pre-authorizes; React's controlled-without-onChange warning appeared in RED and is gone in GREEN).
- Import of `useBulkLabel` is extensionless (module is `.jsx`; no `.js` hard-code).
- Nothing under `.superpowers/` staged or committed; commit contains exactly the 3 files.

## Deviations from verbatim brief (both minimal, noted per task rules)

1. **Checkbox `readOnly`** — React warned under jsdom exactly as the brief anticipated; added `readOnly` alongside `checked` per the brief's own note.
2. **Test 2 final assertion wrapped in `await waitFor(...)`** — TanStack Query v5 (`query-core` 5.83.1) runs `await` boundaries (`cache.config.onMutate`, `options.onMutate`) *before* calling `mutationFn`, so `labelsAPI.setFindingLabel` is invoked in a microtask, not synchronously inside the keydown handler. The brief's synchronous `expect(...)` after `fireEvent` therefore cannot pass with this library version. Proven with a scratch test: cursor logic is correct (J then A does call `setFindingLabel("s1","f-1","accepted")` once microtasks flush); only the assertion timing needed the async wrapper. No component change was made for this.
3. **Formatting note:** the brief's test file (verbatim) had 8 prettier errors (score_breakdown object packing + one call-site wrap); fixed with `npx eslint --fix` on the new test file only (task pre-authorizes minimal formatting fixes; noted here). Pre-existing prettier errors elsewhere in the two modified files were left untouched to keep the diff focused.
4. **ReportDetails drift:** the triage render had a stale `projectId` prop (component never consumed it); replaced the whole line with the brief's exact target code.

## Concerns

- The brief's test 2 as literally written cannot pass on this TanStack Query version (see deviation 2). If the plan author intended to pin synchronous mutation behavior, the component would have to bypass `useMutation` — rejected as it would violate the "consume useLabelFinding" requirement.
- A temporary scratch test (`TriageDashboard.scratch.test.jsx`) used for root-cause proof was created and then deleted (user-approved); it is not in the commit or working tree.
- `AnimatedCounter` animates via `requestAnimationFrame` in jsdom (no `suffix` → immediate `animate()`); harmless here because no test asserts score text mid-animation.
