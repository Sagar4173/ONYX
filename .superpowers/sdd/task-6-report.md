# Task 6 Report: `useTriageShortcuts` + `ShortcutOverlay` + `KeyboardHintStrip`

**Status:** DONE
**Commit:** `cd92cd6 feat: triage keyboard shortcuts overlay and hint strip`

## What was implemented

All four files created exactly per the brief (no deviations):

1. **`frontend/src/hooks/useTriageShortcuts.js`** — single `document` keydown listener:
   - ignores events with `metaKey`/`ctrlKey`/`altKey` (shift allowed for `?`);
   - ignores targets that are `input`/`textarea`/`select` or `isContentEditable` (input-suppression safety requirement);
   - maps `a/f/d/u` → `onLabel("accepted"/"false_positive"/"dismissed"/"untriaged")`, `j`→`onMove(1)`, `k`→`onMove(-1)`, `?`→`onToggleHelp()`; case-insensitive for single-char keys;
   - `preventDefault()` on every matching key;
   - effect returns `undefined` when `enabled` is falsy and removes the listener on cleanup (deps: `[enabled, onLabel, onMove, onToggleHelp]` — re-registers when handlers are recreated per render, as the brief allows).

2. **`frontend/src/components/triage/ShortcutOverlay.jsx`** — exports:
   - `ShortcutOverlay({ isOpen, onClose })` — wraps the canonical `Modal` (`size="sm"`, `title="Triage shortcuts"`) from `../ui/StyleComponents` with a `<dl>` of 7 `<kbd>` rows (J/K, A, F, D, U, ?, Esc) using the spec'd copy verbatim;
   - `KeyboardHintStrip()` — the footer line `J/K move · A accept · F false positive · D dismiss · U untriage · ? shortcuts` verbatim.

Modal contract verified before implementation: `Modal` at `StyleComponents.jsx:408` accepts `{ isOpen, onClose, title, children, footer, size }`, renders `role="dialog"`, handles Escape → `onClose` internally (line 422), and `isOpen={false}` renders nothing (AnimatePresence). No brief/code conflict.

## TDD evidence

### RED

Command:
```
cmd /c npm test -- src/hooks/useTriageShortcuts.test.jsx src/components/triage/ShortcutOverlay.test.jsx
```
Failing excerpt:
```
 FAIL  src/hooks/useTriageShortcuts.test.jsx
Error: Failed to resolve import "./useTriageShortcuts" from "src/hooks/useTriageShortcuts.test.jsx". Does the file exist?
 FAIL  src/components/triage/ShortcutOverlay.test.jsx
Error: Failed to resolve import "./ShortcutOverlay" from "src/components/triage/ShortcutOverlay.test.jsx". Does the file exist?
 Test Files  2 failed (2)
```

### GREEN

Command (after implementing both modules verbatim from brief):
```
cmd /c npm test -- src/hooks/useTriageShortcuts.test.jsx src/components/triage/ShortcutOverlay.test.jsx
```
Passing excerpt:
```
 Test Files  2 passed (2)
      Tests  7 passed (7)
```
(4 hook tests + 3 overlay/hint tests, matching the brief's expected count.)

## Full-suite result

Command: `cmd /c npm test`
```
 Test Files  33 passed (33)
      Tests  240 passed (240)
```
233 baseline + 7 new = 240, all green, no regressions.

## Lint

`cmd /c npx eslint <the 4 new files>` → clean (0 errors, 0 warnings). No new lint errors introduced; no formatting fixes needed — the brief's code was already prettier-clean.

## Files changed

- `frontend/src/hooks/useTriageShortcuts.js` (new)
- `frontend/src/hooks/useTriageShortcuts.test.jsx` (new)
- `frontend/src/components/triage/ShortcutOverlay.jsx` (new)
- `frontend/src/components/triage/ShortcutOverlay.test.jsx` (new)

Nothing under `.superpowers/` was staged or committed. Commit staged exactly the 4 files with message `feat: triage keyboard shortcuts overlay and hint strip` (verbatim from brief).

## Self-review findings

- **Input suppression is tested, not just implemented:** the "suppresses keys while typing and with modifiers" test appends a real `<input>` to `document.body`, fires keyDown on it, and asserts neither `onLabel` nor `onMove` fired; also covers `ctrlKey` and `metaKey`. (`altKey` is implemented but not separately asserted — matches the brief's test exactly.)
- **No listener leaks:** effect cleanup removes the `document` listener on unmount and whenever deps change; effect body short-circuits (`return undefined`) when `enabled` is false, so no listener is registered at all while disabled. The "does nothing when disabled" test would fail if a stale listener survived.
- **Exact copy strings:** overlay title, all 7 row descriptions, and the hint-strip line are character-for-character the brief's spec'd UX copy (verified by the tests' `getByText`/regex assertions).
- **Story:** brief did not include a story file (consumed only inside TriageDashboard/ReportDetails in Tasks 10/11), so none was added — per the brief, quality-bar story requirement is deferred to the consuming surfaces.
- **Toast pattern:** not used in this task (brief contains none); deferred to label-application tasks.
- **Deviations from verbatim brief code:** none.
- **Pristine output:** focused + full test runs clean; eslint clean on new files.

## Concerns

None. One note for Task 10/11 consumers: the hook re-registers its listener whenever the `onLabel`/`onMove`/`onToggleHelp` identities change (per brief design — "handlers may be recreated per render"). Consumers should wrap callbacks in `useCallback` only if profiling shows churn; functionally it is a cheap remove/add.
