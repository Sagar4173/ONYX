# UX1 Task 6 Report — `AIStateBlock` + `QuotaNotice` primitives

**Status:** DONE
**Commit:** `ae56fb8` — `feat: AIStateBlock + QuotaNotice primitives`

## What was implemented

Created exactly the 6 files from the brief (code verbatim, plus prettier line-wrapping):

- `frontend/src/components/common/AIStateBlock.jsx` — variants `loading` (Spinner + Skeleton shimmer, `role="status"` `aria-live="polite"`), `empty` (EmptyState), `error` (`role="alert"`, danger Alert, optional retry Button with `leftIcon` ArrowPathIcon), `degraded` (warning Alert, `role="status"`), `disabled` (info Alert, `role="status"`), `rate_limited` (delegates to QuotaNotice via `quotaRetryAfter`/`onQuotaRetry`).
- `frontend/src/components/common/QuotaNotice.jsx` — 1s interval countdown from `retryAfter` to 0, "retry in Ns" copy, `role="status"` `aria-live="polite"`, `sr-only` remaining-seconds live text, "Try again" Button only at 0, indeterminate copy + no button when `retryAfter=null`.
- `frontend/src/components/common/AIStateBlock.test.jsx` (4 tests, verbatim from brief)
- `frontend/src/components/common/QuotaNotice.test.jsx` (2 tests, verbatim from brief)
- `frontend/src/stories/AIStateBlock.stories.jsx` — title `AI/AIStateBlock`, 6 stories
- `frontend/src/stories/QuotaNotice.stories.jsx` — title `AI/QuotaNotice`, 2 stories

All structural UI composed from canonical primitives in `StyleComponents.jsx` (`Alert`, `Button`, `EmptyState`, `Skeleton`, `Spinner`); class strings used only for layout tweaks on top of primitive props (brief's code). No new motion — relies on Skeleton/EmptyState primitives whose motion is neutralized by the global `prefers-reduced-motion` kill-switch.

## Primitive API conformance (pre-coding verification)

Checked actual exports before implementing — brief's assumed APIs **match exactly**:

- `Alert({variant, title, children, icon, ...})` — `getAlertClasses` supports `info|warning|danger` (classNames.js:132-134, 251).
- `Button({variant, size, leftIcon, className, onClick})` — `getButtonClasses` supports `outline` and `sm` (classNames.js:32).
- `EmptyState({icon, title, description, ...})`, `Skeleton({variant, className})`, `Spinner({size})` — all as used by the brief.

No substitutions were needed. No concerns about API drift.

## TDD Evidence

### RED (Step 2) — `npm test -- src/components/common/` (workdir `frontend`)

```
 ❯ src/components/common/AIStateBlock.test.jsx (0 test)
 ❯ src/components/common/QuotaNotice.test.jsx (0 test)
 FAIL ...AIStateBlock.test.jsx — Error: Failed to resolve import "./AIStateBlock" ... Does the file exist?
 FAIL ...QuotaNotice.test.jsx — Error: Failed to resolve import "./QuotaNotice" ... Does the file exist?
 Test Files  2 failed (2)
```

Expected failure — both modules unresolvable, exactly as the brief predicted.

### GREEN (Step 4) — `npm test -- src/components/common/`

```
 Test Files  2 passed (2)
      Tests  6 passed (6)
```

6/6 pass on first run after implementing the brief's code. Re-ran after `eslint --fix` (formatting only): still 6/6 passed (`TEST_EXIT=0`).

## Lint + build results

- `npx eslint` on the 6 touched files: **exit 0, clean** (initial run found 6 prettier/prettier line-width errors from the brief's verbatim code; fixed with `npx eslint --fix`, re-check exit 0 — formatting-only changes: JSX attribute/prop line wrapping).
- `npm run build` (vite build): **exit 0**.
- `npm run build-storybook`: **exit 0** — "Storybook build completed successfully". Run as extra evidence because `vite build` only walks the app entry graph and does NOT touch `src/stories/`; the Storybook build genuinely proves both new stories collect and their imports resolve. (vitest config `include` is `src/**/*.test.*` only, so vitest does not cover stories either.)
- `npm run lint` (full repo): exit 1 with **2955 pre-existing errors in 59 untouched files** (admin/auth/compliance/etc., baseline debt). None of the 6 touched files appear in its output — lint delta vs baseline = 0, satisfying the global constraint. (The brief's Step 5 expectation that full `npm run lint` "succeeds" is inaccurate for the current repo baseline; touched-files-clean per Global Constraints holds.)

## Files changed / commit

| File | Change |
|---|---|
| `frontend/src/components/common/AIStateBlock.jsx` | new |
| `frontend/src/components/common/AIStateBlock.test.jsx` | new |
| `frontend/src/components/common/QuotaNotice.jsx` | new |
| `frontend/src/components/common/QuotaNotice.test.jsx` | new |
| `frontend/src/stories/AIStateBlock.stories.jsx` | new |
| `frontend/src/stories/QuotaNotice.stories.jsx` | new |

- Commit: `ae56fb8 feat: AIStateBlock + QuotaNotice primitives` (6 files, 252 insertions)
- Staged only those 6 files; nothing under `.superpowers/` staged; no push; no worktree changes.
- Repo state after commit: no stray frontend artifacts (`storybook-static` is gitignored; `git status` clean of task files).

## Self-review findings

1. **Completeness** — all 6 variants, both primitives, both test files (6 tests), both stories with `AI/` titles; exported interfaces match the brief's Task 7+ contract (`variant`, `title`, `description`, `detail`, `onRetry`, `retryLabel`, `quotaRetryAfter`, `onQuotaRetry`, `className` / `retryAfter`, `onRetry`).
2. **Code deviation from brief** — formatting only (prettier `--fix`: line wrapping in 2 test lines, Alert props, story args). Semantics identical; no prop/logic changes. Brief's em-dash copy strings written as proper UTF-8 `—`.
3. **Quality note (accepted, brief's code)** — `QuotaNotice`'s interval keeps ticking after reaching 0 (`Math.max(0, s-1)`); harmless (no state churn beyond identical 0 re-set), left verbatim per brief discipline.
4. **Quality note** — `Alert` renders children inside `<p>`; the retry/Try-again `<Button>` nests inside it. Valid HTML (button is phrasing content) and RTL queries unaffected — tests confirm.
5. **Accessibility** — `rate_limited` path gets `role="status"` from QuotaNotice's wrapper; `error` has `role="alert"`; loading/degraded/disabled polite-live regions; countdown announcements via sr-only text. Matches brief contract.
6. **Verification gaps** — Storybook interactions were not run in a browser (no visual/motion check); covered by static storybook build + unit tests instead. Not run: full pre-existing test suite (out of scope; my directory run + build are the required gates).

## Issues / concerns

- Full-repo `npm run lint` fails on **pre-existing** baseline errors (2955) unrelated to this task; touched files are individually clean. Flagged so the brief's "lint succeeds" expectation isn't misread as my regression.
- The brief's claim that `npm run build` proves story imports resolve is strictly false (vite app graph excludes `src/stories/`); I compensated with `npm run build-storybook` which passed.
