# Task 4 Report — `LabelControls` triage primitive (+ story)

**Status:** DONE
**Commit:** `5d3ab08` feat: LabelControls triage primitive

## What was implemented

- `frontend/src/components/triage/LabelControls.jsx` — `LabelControls({ value = null, onChange, compact = false, disabled = false })`:
  - `role="group"` with `aria-label="Triage label"`.
  - Three toggle buttons from `LABEL_OPTIONS` with `aria-pressed`, accessible names `Label as X` (idle) / `Your label: X` (active), `title` mirroring the name; active click emits `UNTRIAGE_VALUE` ("untriaged").
  - Full mode: explicit **Untriage** button + `Badge variant="info"` "Your label: \<past\>" when `value` set; compact mode: icon-only buttons (`h-7 w-7`), no Untriage button/Badge.
  - `disabled` short-circuits `handle` and sets native `disabled` on all buttons (consumers pass `disabled={isPending}`).
  - Focus rings: `focus-visible:ring-2 focus-visible:ring-cyan-500` on both button classes; `disabled:opacity-50`.
- `frontend/src/components/triage/LabelControls.test.jsx` — 4 vitest tests per brief (verbatim).
- `frontend/src/stories/LabelControls.stories.jsx` — `Triage/LabelControls` with 5 stateful stories (FullUntriaged, FullAccepted, FullFalsePositive, Compact, Disabled).

## TDD evidence

### RED

Command: `cmd /c npm test -- src/components/triage/`

```
 FAIL  src/components/triage/LabelControls.test.jsx
Error: Failed to resolve import "./LabelControls" from "src/components/triage/LabelControls.test.jsx". Does the file exist?
 Test Files  1 failed (1)
      Tests  no tests
```

### GREEN

Command: `cmd /c npm test -- src/components/triage/` (after implementation)

```
 Test Files  1 passed (1)
      Tests  4 passed (4)
   Duration  3.15s
```

Re-run after adding story: same result — 1 file, 4 tests passed.

## Full-suite result

Command: `cmd /c npm test`

```
 Test Files  30 passed (30)
      Tests  229 passed (229)
   Duration  21.52s
```

Baseline was 225/29 → 229/30 (exactly +4 tests, +1 file), all green.

Lint: `cmd /c npm run lint` → `✖ 2961 problems (2951 errors, 10 warnings)` — identical to baseline (2951 errors, 10 warnings), delta = 0. Full output contains zero `LabelControls` mentions; `npx prettier --check` on the three new files: "All matched files use Prettier code style!".

## Files changed

| File | Action |
|---|---|
| `frontend/src/components/triage/LabelControls.jsx` | create |
| `frontend/src/components/triage/LabelControls.test.jsx` | create |
| `frontend/src/stories/LabelControls.stories.jsx` | create |

Staged/committed exactly these 3 files; nothing under `.superpowers/` staged.

## Self-review findings

- **Matches brief:** all three files written verbatim from the brief; no formatting fixes were needed (prettier check passed on first try — deviation note not applicable).
- **compact + full modes:** verified by tests 2 (full: badge text, Untriage button, aria-pressed, toggle-to-untriaged) and 3 (compact: icon-only, no Untriage button, accessible names via aria-label, active-press state).
- **disabled/isPending:** `disabled` prop guards `handle` and disables buttons natively; test 4 confirms `onChange` not called. `isPending` is consumed at the consumer level per interface contract (Tasks 8-11).
- **Focus-visible rings:** `focus-visible:ring-2 focus-visible:ring-cyan-500` present on option buttons and Untriage button.
- **Interfaces:** consumed `LABEL_OPTIONS`/`UNTRIAGE_VALUE`/`displayLabel` from `../../utils/labels` (verified Task 3 exports match: `{value, label, past}` options, `untriaged` constant) and `Badge` from `../ui/StyleComponents` (`variant="info"` confirmed in `styles/classNames.js` badgeStyles).
- **Pristine output:** `git status --porcelain -- frontend/src` empty after commit; `git show --stat 5d3ab08` shows only the 3 intended files.
- **Null → "Untriaged":** `value = null` default means no badge/Untriage shown; wire-level `null`/`"untriaged"` display handled by `displayLabel` (Task 3 unit-tested).

## Concerns

- None blocking. Note: passing explicit file paths to `npm run lint --` still lints the whole project (script config), so lint verification relies on the total matching baseline plus per-file prettier check — both confirmed clean.
- The brief's test-note about `getAllByText` collision did not apply: no duplicate text matches occurred (4/4 tests pass as written).
