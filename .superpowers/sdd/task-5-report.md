# Task 5 Report: Frontend — `AnimatedCounter` decimals + reduced-motion instant swap

**Status:** DONE
**Commit:** `e8fbc05` — `feat: AnimatedCounter decimals with reduced-motion swap`

## What was implemented

Per the brief (`task-5-brief.md`), verbatim:

1. **Module-level helper** `prefersReducedMotion()` added just above `AnimatedCounter` in `frontend/src/components/ui/StyleComponents.jsx` — jsdom-safe (`typeof window` / `typeof window.matchMedia === "function"` guards), re-read on every render. Deliberately not framer's `useReducedMotion` hook, so tests control it via a `window.matchMedia` stub and existing `StatCard` tests (jsdom, no stub → `false`) are unaffected.
2. **`AnimatedCounter` rewritten** to the brief's replacement code:
   - New prop `decimals = 0` (default preserves integer behavior for `StatCard`, which calls without `decimals`).
   - `decimals > 0` → tween uses `Number(next.toFixed(decimals))` (no `Math.floor`); render uses `count.toFixed(decimals)` so final value shows e.g. `87.2`, never `87.0`.
   - `prefers-reduced-motion: reduce` matches → instant swap: effect sets `count` to the final numeric value (no tween, no zero-frame) and `renderDisplay()` returns the final value directly (`value.toFixed(decimals)` for numbers, raw `value` for strings like `"Loading"` / `"42%"`).
   - Motion-allowed path for existing callers (`suffix`/`animated`, `decimals=0`, no matchMedia stub) is byte-equivalent to the old behavior: starts at 0, `Math.floor` tween, `%` strings render `${count}%`, NaN strings render as-is, `toLocaleString()` for plain numbers.
3. **New test file** `frontend/src/components/ui/AnimatedCounter.test.jsx` — 4 tests verbatim from the brief, with deterministic `window.matchMedia` stub (`beforeEach` → `false`, restore in `afterEach`).

## TDD evidence

### RED (Step 2)

Command: `cmd /c npm test -- src/components/ui/AnimatedCounter.test.jsx`

```
 ❯ src/components/ui/AnimatedCounter.test.jsx (4 tests | 2 failed) 63ms
⎯ Failed Tests 2 ⎯
     × swaps instantly to the final decimal value under reduced motion 51ms
     × keeps percent-style values intact under reduced motion 2ms
 FAIL ... Unable to find an element with the text: 87.2. ... <span>0</span>
 FAIL ... Unable to find an element with the text: 42%.  ... <span>0%</span>
 Test Files  1 failed (1)
      Tests  2 failed | 2 passed (4)
```

Exactly the predicted failure mode: reduced-motion cases rendered `0` / `0%` (tween path starts at 0; no instant swap).

### GREEN (Step 4)

Command: `cmd /c npm test -- src/components/ui/AnimatedCounter.test.jsx`

```
 Test Files  1 passed (1)
      Tests  4 passed (4)
```

Regression command: `cmd /c npm test -- src/styles/ src/components/ui/`

```
 Test Files  18 passed (18)
      Tests  163 passed (163)
```

`StatCard`/`Badge`/`Modal` etc. unchanged — motion-allowed path equivalent; jsdom default resolves `matches: false`.

## Full-suite result

Command: `cmd /c npm test`

```
 Test Files  31 passed (31)
      Tests  233 passed (233)
```

Baseline was 229 passed / 30 files → 233 / 31 = 229 + 4 new, all green.

Lint: `cmd /c npm run lint` → `✖ 2961 problems (2951 errors, 10 warnings)` — exactly the baseline; **delta = 0**. No prettier errors introduced by the new code, so no formatting fixes were needed.

## Files changed

- `frontend/src/components/ui/StyleComponents.jsx` — only the `AnimatedCounter` block (~557-612) replaced + helper above it; nothing else in the file touched.
- `frontend/src/components/ui/AnimatedCounter.test.jsx` — new test file (created).

Commit `e8fbc05` contains exactly these two files; nothing under `.superpowers/` staged.

## Self-review findings

- **`decimals` default preserves StatCard behavior:** `decimals = 0` default → tween still `Math.floor`, render still `count.toLocaleString()` — byte-equivalent for integer callers (`StatCard` at ~674/688 passes only `value`/`duration`).
- **Reduced-motion path swaps without count-up:** effect short-circuits with `setCount(numValue)` and `renderDisplay()` returns the final value directly (no zero-frame, no rAF loop).
- **No unrelated edits:** diff of `StyleComponents.jsx` is confined to the helper + `AnimatedCounter` replacement (removed the dead `let _start = 0;` as prescribed by the brief's replacement code).
- **Behavioral nuance (intended, brief-prescribed):** under reduced motion with a non-`%` string that parses to a number (e.g. `"42"`), display would now show the parsed number rather than the raw string — but no existing consumer passes such strings, and the brief's code is authoritative.
- Test file and component code are verbatim from the brief; no deviations.

## Concerns

None.
