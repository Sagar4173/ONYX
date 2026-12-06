# Task 11 Report — Findings tab keyboard triage + focus cursor

**Status: DONE**

## What was implemented

`frontend/src/components/reports/ReportDetails.jsx`:

- Imports: added `useEffect` (react), `useLabelFinding`, `useTriageShortcuts`, `ShortcutOverlay`/`KeyboardHintStrip` (Link and toast were already imported — not duplicated).
- Added `focusIndex` + `helpOpen` state and `useLabelFinding({ reportId, scanId: report?.scan_id })`.
- Added `moveFocus` (J → index 0 from unfocused, K → last from unfocused, clamped via `Math.min/Math.max`, empty list → `null`), wired `useTriageShortcuts` with `enabled: activeTab === "findings" && !!report`, the guard `toast.error("No finding focused — press J first")` (exact string), and `?` overlay toggle.
- Added scroll effect: `document.querySelectorAll("[data-finding-card]")[focusIndex]?.scrollIntoView?.({ block: "nearest" })`, guarded by `focusIndex !== null && activeTab === "findings"`.
- Card mapping: added `focused={focusIndex === i}` and `onSelect={() => setFocusIndex(i)}` to the existing `FindingCard` element (wrappers/keys untouched — mouse `onMouseDown` selection path from Task 9 now feeds the cursor).
- End of findings branch: renders `<KeyboardHintStrip />` and `<ShortcutOverlay isOpen={helpOpen} onClose={...} />` (nowhere else).

**Hooks-order handling (deviation from literal brief line numbers, sanctioned by the brief itself):** the brief places state at ~line 62 and the `useTriageShortcuts`/effect block after `filteredFindings` (~line 133). In the real file, `useQuery` for the report sits at lines 69-74 and `filteredFindings` sat *after* the early returns (invalid-id / loading / error). Hooks after early returns would break the rules of hooks (and add eslint errors), so per the brief's own ordering rule ("hooks stay unconditional and before any early return") I moved `getFilteredFindings` + `filteredFindings` (now `report ? getFilteredFindings() : []`) up, placed the entire feature block after the two `useQuery` declarations and before `handleGenerateViewPDF`/early returns. Render-path behavior is identical; `getFilteredFindings` remains in scope for the `ComplianceMapping` prop.

## TDD evidence

### RED

`cmd /c npm test -- src/components/reports/ReportDetails.findings-keyboard.test.jsx`

Result: **3 failed / 0 passed** (import graph loaded cleanly after mock-path fixes; failures were feature-behavior only):

```
FAIL ... > deep-links titles and shows the hint strip
TestingLibraryElementError: Unable to find an element with the text: /J\/K move · A accept · .../
FAIL ... > refuses to label with no focus, then labels after J
AssertionError: expected "vi.fn()" to be called with arguments: [ Array(1) ]
Number of calls: 0
FAIL ... > opens the shortcut overlay on ?
TestingLibraryElementError: Unable to find an accessible element with the role "dialog"
```

(The guard-toast test was the true-red, as the brief predicted.)

### GREEN

Same command after implementing: **3 passed** (`Test Files 1 passed (1) / Tests 3 passed (3)`).

Step-4 regression run: `cmd /c npm test -- src/components/reports/` → **6 files / 23 tests passed** (all ReportDetails/FindingCard/TriageDashboard/AIChatPanel/CitationPanel/MessageContent suites).

## Full-suite result

`cmd /c npm test` → **39 files / 263 tests passed** (baseline 260/38 + 3 new; zero regressions).

`cmd /c npm run lint` → **2945 errors, 10 warnings — exactly the baseline (delta 0/0)**. `ReportDetails.jsx` alone: 10 prettier errors before and after (all pre-existing; none on my lines; verified via per-file eslint). New test file: 0 errors, 0 warnings.

## Files changed

- `frontend/src/components/reports/ReportDetails.jsx` (modified)
- `frontend/src/components/reports/ReportDetails.findings-keyboard.test.jsx` (created)

Commit: `1ecf3a0 feat: findings tab keyboard triage and focus cursor` (exactly these 2 files; nothing under `.superpowers/` staged).

## Deviations from verbatim brief code (all noted per instructions)

1. **Test mock list (sanctioned by brief's implementer notes — "extend the vi.mock list by reading the import block FIRST"):** brief's mock paths `components/ai/ParticleBackground`, `components/dashboard/ComplianceMapping`, `components/scanner/{SecretDetectionSummary,ScannerResultCard,ScanComparison}` point at non-existent modules; ReportDetails actually imports `components/projects/ParticleBackground`, `components/reports/ComplianceMapping`, `components/reports/{SecretDetectionSummary,ScannerResultCard}`, `components/security/ScanComparison`. Also fixed factory export kinds: `generateViewPDF` (brief had only `generatePdfReport`), named `ReportCharts`/`ExportDropdown`/`ComplianceMapping` (brief used `{ default }`; a partially specified factory drops the named exports consumers import). Dropped the unused `SlackShareModal` mock (ReportDetails doesn't import it).
2. **Tab selector:** TABS buttons have no `role="tab"` (verified in ReportDetails.jsx nav), so `getByRole("tab", ...)` can't work — used `getByRole("button", { name: /findings/i })` (accessible name is "Findings2"; regex matches). `user.click` worked; no `fireEvent.click` fallback needed.
3. **Hint-strip assertion:** brief asserts `/Press .* to see shortcuts/i`, but Task 6's `KeyboardHintStrip` (already merged, with its own green test asserting the exact text) renders "J/K move · A accept · F false positive · D dismiss · U untriage · ? shortcuts" — the brief's regex can never match without breaking the Task 6 contract. Asserted against the real strip text instead (same text TriageDashboard's suite uses).
4. **Final label assertion wrapped in `await waitFor(...)`:** `labelFinding` → react-query `mutate` settles asynchronously; the brief's synchronous `expect` after two `fireEvent.keyDown`s fails. The already-green `TriageDashboard.test.jsx:126-130` (identical keyboard contract, Task 10) uses exactly this `await waitFor(() => expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f-1", "accepted"))` pattern — aligned with it.
5. **Dropped `isPending: labelPending` from the `useLabelFinding` destructure** (brief step (b)): `labelPending` is never used anywhere in the brief's code; `no-unused-vars` is a *warn* rule and the gate forbids a warnings delta (+1 would break delta ≤ 0 vs 10). Kept `labelFinding` only.
6. **`userEvent` import hoisted to top-level** (brief explicitly allows).
7. **Formatting:** `.prettierrc` `printWidth` is 100 (not 80); one verbatim line (`<ShortcutOverlay ...>` broken across lines) was collapsed to the single line prettier requires — same rendered output. Test file run through `prettier --write`. No pre-existing formatting was touched.

## Self-review findings

- Guard toast string exact: `"No finding focused — press J first"` ✓ (em dash, matches test).
- No key leak: shortcuts enabled only when `activeTab === "findings" && !!report`; switching tabs disables the listener (Task 6 hook removes it); scroll effect also guarded on the findings tab.
- `focusIndex` clamped; unfocused J→0 / K→last; empty list → `null`; severity-filter shrink while focused is safe (`!filteredFindings[focusIndex]` guard toasts instead of crashing).
- Overlay + hint strip rendered only inside the findings branch.
- Hooks unconditional, before every early return (no rules-of-hooks lint errors).
- Pristine: full suite green, lint delta 0/0, diff limited to the 2 task files.

## Concerns

- None blocking. The three behavior adaptations (items 2-4) are test-side only and mirror already-merged repo conventions; production code deviations from the brief are limited to the hooks-order-preserving relocation (item's "ordering rule" is the brief's own) and the unused-`labelPending` drop required by the lint gate.
