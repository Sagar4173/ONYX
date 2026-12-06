# UX1 Task 7 Report — Frontend: streaming chat integration (AIChatPanel rewrite)

**Status:** DONE_WITH_CONCERNS
**Commit:** `735ff28` — `feat: streaming chat integration with stop + AI states` (3 files only)

## What I implemented

1. `frontend/src/components/reports/MessageContent.jsx` (new, brief v1 verbatim) — `whitespace-pre-wrap` `<p>` + pulsing caret while `streaming`.
2. `frontend/src/components/reports/AIChatPanel.jsx` (rewritten) — consumes `useConversation` + `useSSEStream`; flow: `send() → pushUser → beginAssistant → deltas → finishAssistant` on done / `settleAssistant` + `AIStateBlock error` (partial kept + "Partial response" note) on mid-stream failure / `failAssistant` when zero deltas / `QuotaNotice(retryAfter)` on 429. Stop button (`Button variant="danger"` + `XMarkIcon`, `aria-label="Stop response"`) replaces Send while active and calls `abort` (idempotent). Loading `AIStateBlock`, header Responding/Connecting status, auto-scroll, sr-only `aria-live="polite"` completion announcement, empty-state + suggested-question chips, model label footer, Enter-to-send, last-20 `conversation_history` passed from the store (aiClient re-slices).
3. `frontend/src/components/reports/AIChatPanel.test.jsx` (new, brief verbatim modulo formatting — see concerns).

## TDD Evidence

**RED** (Step 2 — `npm test -- src/components/reports/AIChatPanel.test.jsx`):
```
Test Files  1 failed (1)
     Tests  4 failed (4)
```
Expected (per brief): old panel has no streaming/stop/AI states — output confirmed it made a real API call and rendered `Error: Network Error` in a raw bubble. All 4 assertions failed (missing "The crit", missing partial text, no `role="alert"`, no QuotaNotice).

**GREEN** (Step 5 — after `MessageContent` + panel rewrite, same command):
```
Test Files  1 passed (1)
     Tests  4 passed (4)
```
Why expected: streamed deltas append via `appendDelta`, `finishAssistant` stores reply+model, failure paths settle/fail per contract, 429 feeds `QuotaNotice`. Re-ran after prettier formatting: still 4 passed. Output pristine (only pre-existing Vite CJS/oxc warnings; no React `act` warnings).

## Full-suite + lint + build

- **Full suite (final state):** `npm test` → **25 files / 206 tests passed** (0 failures).
- **Touched-file lint:** `npx eslint AIChatPanel.jsx MessageContent.jsx AIChatPanel.test.jsx` → **clean (0 problems)**.
- **Repo-wide `npm run lint`:** exits 1 with **2951 pre-existing errors** in files this task never touched (verified: `git diff HEAD -- ReportDetails.jsx` empty; errors are baseline prettier violations, e.g. `src/services/api.js`, `ReportDetails.jsx:407`). My 3 files contribute 0 → **lint delta vs baseline = 0**.
- **Build:** `npm run build` → exit 0 (pre-existing >500 kB chunk advisory only).

## Files changed

- `frontend/src/components/reports/AIChatPanel.jsx` (rewritten, +216/−126)
- `frontend/src/components/reports/AIChatPanel.test.jsx` (new, 110 lines)
- `frontend/src/components/reports/MessageContent.jsx` (new, 11 lines)

Staged exactly these 3; nothing under `.superpowers/`; no push.

## Interface verification (brief vs merged interfaces)

All assumed APIs matched the merged sources on inspection — `streamChat`/`AIStreamError`, `useSSEStream.send({scanId,message,history,onEvent})` return shapes, `useConversation` ops (incl. `failAssistant` having no streaming guard — guarded only at call site via `getMessage(id)?.text` before calling), `AIStateBlock`/`QuotaNotice` props (brief uses `QuotaNotice` directly, which the brief sanctions). **No hooks were rewritten.**

## Self-review findings

- Walked each of the 4 test paths against the final DOM; confirmed exact-once text matching (RTL `getNodeText` = direct text nodes), single `role="alert"` per state, Stop↔Send swap on `active`, announcement region excludes error/partial-empty messages.
- Edge cases: double-Stop no-op; unmount mid-stream → hook aborts, `aborted` branch avoids setState-after-unmount; `settleAssistant` on empty text stores no `content`; retry path rebuilds history from the pre-removal list (no stale closure).
- No new dependencies, no new framer-motion (existing pattern retained from old panel), reduced-motion via existing global CSS kill-switch, canonical `Button/Input/Spinner/AIStateBlock/QuotaNotice` primitives; raw markup kept only where the brief specifies (layout shells, suggestion chips retained behavior).

## Issues / concerns (why DONE_WITH_CONCERNS)

The brief's Step-4 implementation does **not** pass the brief's own Step-1 tests. Three forced deviations (tests treated as requirements; content otherwise verbatim):

1. **aria-live duplicate text:** brief's `{lastCompleted?.content}` live region makes `getByText("The critical finding")` / `getByText("partial answer")` throw "multiple elements" (message bubble matches too). Fixed: region renders `Answer: ${content}` (with a guard for undefined `content` on aborted-before-first-delta), so the answer is announced once and remains uniquely queryable.
2. **Zero-delta failure had no `role="alert"`:** brief rendered error messages as a bare `<p>` while test 3 requires `AIStateBlock error (no retry)`. Fixed: `isError` messages render as `AIStateBlock variant="error"` (title neutral, `description={msg.content}`, no `onRetry` — matching the test title), keeping the detail visible exactly once in scrollback.
3. **Brief's `retryLast` was a no-op for the partial case** (last message is a settled assistant → early return) and built resend history from a stale `messages` closure after `removeMessage`. Fixed: strip all trailing assistant messages + the user message, pass the trimmed list into `sendMessage → runStream` as history base.

Minor deltas also applied: dropped brief's unused `ArrowPathIcon` import (and `StopIcon` per its own note); removed unused `waitFor` from the test import (lint-clean); ran prettier on the 3 files (repo enforces prettier via eslint errors) — whitespace/line-wrapping only, assertions unchanged.

Other observations: on a 429 with zero deltas both the per-message error block ("Rate limit exceeded.") and the `QuotaNotice` render — follows the brief's flow (`failAssistant` + QuotaNotice) but is mildly redundant (test only requires the QuotaNotice). The `Input` primitive's `w-full` wrapper in the flex row can slightly shrink the Send/Stop buttons vs the old `flex-1` raw input (visual-only, untested; kept per brief). Repo-wide `npm run lint` remains red at baseline (pre-existing prettier debt outside this task's scope).
