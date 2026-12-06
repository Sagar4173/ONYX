# UX Track — Task 3 Report: Frontend `aiClient.js` (SSE streaming + features client)

**Status:** DONE_WITH_CONCERNS
**Commit:** `59f4398` — `feat: aiClient SSE streaming + features client`

## What was implemented

1. **`frontend/src/services/api.js:9`** — changed `const API_BASE_URL =` to `export const API_BASE_URL =` (only line changed in the file).
2. **`frontend/src/services/aiClient.js`** (new) — verbatim from the brief, with two mechanical deviations required by repo lint rules (see Self-review):
   - `AIStreamError extends Error` with `{status, kind, retryAfter}` and `name === "AIStreamError"`; kinds: `rate_limited`/`auth`/`not_found`/`blocked`/`server`/`network`/`stream`.
   - `streamChat({scanId, message, conversationHistory = [], onEvent, signal})` — fetch POST to `${API_BASE_URL}/ai/chat/stream` with Bearer token from `localStorage.access_token`, body `{scan_id, message, conversation_history: history.slice(-20)}`; manual SSE parsing (buffer + split on `\n\n`, `data:` lines, JSON parse) since EventSource cannot send Authorization headers (codebase precedent: fetch + manual headers); emits `delta`/`done` via `onEvent`; throws `AIStreamError` on HTTP failure (429 with `Retry-After` → `retryAfter`, 401 auth, 404 not_found, 400/403 blocked, else server), SSE `error` frame (server), stream end without `done` (stream); rethrows `AbortError` untouched; `reader.releaseLock()` in `finally`.
   - `getAIFeatures()` — GET `${API_BASE_URL}/ai/features` with auth header; resolves parsed JSON; throws `Error` containing status on `!ok`.
3. **`frontend/src/services/aiClient.test.js`** (new) — 10 tests from the brief (streamChat: order, split-frame, 429/retryAfter, 404 detail, mid-stream error frame, missing-done, AbortError pass-through, history slice(-20); getAIFeatures: ok + !ok). One mock fix (user-approved): the split-frame test's `frames` array gained a second `{type:"delta", text:"split-frame"}` frame (see Deviations).

## TDD Evidence

### RED (before implementation)

Command (workdir `frontend`): `npm test -- src/services/aiClient.test.js`

```
 FAIL  src/services/aiClient.test.js [ src/services/aiClient.test.js ]
 Test Files  1 failed (1)
      Tests  no tests
Error: Failed to resolve import "./aiClient" from "src/services/aiClient.test.js". Does the file exist?
  Plugin: vite:import-analysis
```

Expected failure: `aiClient.js` did not exist yet. Verified.

### GREEN (after implementation)

Command: `npm test -- src/services/aiClient.test.js`

```
 Test Files  1 passed (1)
      Tests  10 passed (10)
   Duration  2.14s
```

10/10 pass (re-run after lint-driven formatting changes; same result).

## Lint

- **My touched files:** `npx eslint src/services/aiClient.js src/services/aiClient.test.js` → **0 problems (exit 0)**. `src/services/api.js` contains 5 *pre-existing* prettier errors (lines 366–370, the `aiChat` axios call) that predate this task; untouched per scope discipline.
- **Full `npm run lint`:** 2965 problems — **2955 errors, 10 warnings**, *identical to the pre-change baseline measured before I touched anything*. My changes added zero lint problems. The brief's "Expected: ≤ 200 warnings, no errors" does not hold for this checkout (see Concerns).

## Files changed / commit

| File | Change |
|---|---|
| `frontend/src/services/api.js` | +1/−1 (export `API_BASE_URL`) |
| `frontend/src/services/aiClient.js` | new, 121 lines |
| `frontend/src/services/aiClient.test.js` | new, 174 lines |

Commit: **`59f4398`** `feat: aiClient SSE streaming + features client` — exactly the 3 task files staged; nothing under `.superpowers/` committed; no push.

## Deviations from brief (verbatim code), with justification

1. **Split-frame test mock: added a second delta frame.** The brief was internally inconsistent: with mock `frames = [1 delta, done]` + `splitAt: 12`, a correct SSE parser (including the brief's own implementation — verified by simulation) yields **2** events (delta, done) with joined text `"split-frame"`, but the test expected **3** events / `"split-framesplit-frame"`, and its comment said "2 deltas (chunk 1 split) + done". Asked the user; approved on the basis that the mock is test-only data. Fix: mock now has `[delta, delta, done]` so the brief's expectations and comment hold verbatim. Split-across-reads buffering coverage is preserved (first frame still split at byte 12 across two reads).
2. **`while (true)` → `for (;;)`.** ESLint `no-constant-condition` (error) rejects `while (true)`; `for (;;)` is the idiomatic equivalent. No repo precedent existed for either.
3. **Prettier reflow of both new files.** The brief's code violates the repo's `.prettierrc` (`printWidth: 100`); ran `npx prettier --write` on the two new files only. Formatting-only; semantics unchanged (diff reviewed).

## Self-review findings

- Contract matches Tasks 4–5 expectations exactly: exports, error fields/kinds, body shape, `.slice(-20)`, SSE frame protocol, AbortError pass-through, features fetch — all covered by the 10 tests.
- api.js diff is exactly one line; no unrelated churn.
- Error-message strings and `Retry-After` parsing (`parseInt || null`) match the brief; 404 detail carried from mocked JSON.
- Reader lock released in `finally`; unparseable frames skipped (JSON.parse guarded); `done` flagged before `onEvent` so the done event is emitted and still counts for stream-end validation.
- Commit verified: 3 files, exact message, working tree clean for `frontend/src/services/`, nothing from `.superpowers/` staged.

## Concerns

1. **Pre-existing broken lint baseline (not caused by this task, not fixed here — out of scope):** `npm run lint` in `frontend` fails with **2955 errors (2952 prettier-fixable formatting drift across many components) + 10 warnings** at HEAD *before* any of my changes, and identically after. The binding constraint "0 errors" is unattainable without a repo-wide `prettier --write` (huge unrelated diff). Resolution agreed with user: verify my files clean individually, report baseline. **Recommend the plan owner schedule a dedicated "prettier --fix + lint baseline reset" chore** so future tasks can enforce 0 errors.
2. **Brief defect for plan-author follow-up:** `ux1-task-3-brief.md`'s split-frame test mock contradicts its own expectations/implementation (fixed here per user approval; consider amending the brief so re-execution is deterministic).
3. Unrelated: LSP reports pre-existing backend Python diagnostics (missing numpy/sklearn/fastapi in the LSP env) — not touched, not part of this task.

## Fix round 1

**Reviewer finding (approved deviation):** `streamChat`'s read loop was `try/finally` with no `catch` — a mid-stream `reader.read()` rejection (e.g. connection drop → `TypeError`) escaped `streamChat` untyped, violating the module contract that rejections are `AIStreamError` or `AbortError`.

### What changed

- **`frontend/src/services/aiClient.js`** — added a `catch` between the existing read-loop `try` and `finally` (both preserved; `reader.releaseLock?.()` still runs on every path):
  - `err.name === "AbortError"` → rethrown untouched;
  - `err instanceof AIStreamError` → rethrown untouched (required: the SSE `error` frame is thrown *inside* the try with `kind: "server"`; without this passthrough it would be re-typed as network, changing the brief's error-frame handling);
  - otherwise → `new AIStreamError("Network error. Please check your connection.", { status: 0, kind: "network" })` — same message and constructor shape as the fetch-stage network mapping (which also leaves `status` at the default `0` = unknown HTTP status; made explicit here).
- **`frontend/src/services/aiClient.test.js`** — `fakeResponse` helper gained optional `failAfter` (successful reads before the failure) and `failError` (the rejection) params, used by two new tests:
  1. `types mid-stream reader.read() failure as AIStreamError network` — one delta frame then `read()` rejects with `TypeError`; asserts the delta was emitted (`[{type:"delta", text:"partial"}]`) and the rejection is `AIStreamError` with `kind === "network"`, `status === 0`.
  2. `passes mid-read AbortError through untouched` — same setup with an `AbortError`; asserts the delta was emitted and the *same* AbortError instance propagates.

### TDD evidence

**RED** (tests added, fix not yet applied): `npm test -- src/services/aiClient.test.js` → `1 failed | 11 passed (12)` — failure: `expected TypeError: network stream closed to be an instance of AIStreamError`. The AbortError mid-read test passed pre-fix (unchanged pass-through), locking in existing behavior.

**GREEN** (after fix): `npm test -- src/services/aiClient.test.js` from `E:\Projects\ONYX\frontend`:

```
 Test Files  1 passed (1)
      Tests  12 passed (12)
   Duration  2.19s
```

12/12 pass, pristine output (re-run after prettier `--fix` formatting; same result).

### Lint

`npx eslint src/services/aiClient.js src/services/aiClient.test.js` → **0 problems (exit 0)**. Two prettier formatting errors introduced by the fix were auto-fixed with `npx eslint --fix`, then re-verified clean.

### Commit

**`0a244c3f879a0df40b61c3f1b620975a1814f181`** — `fix: type mid-stream read failures as AIStreamError network` — exactly the 2 files staged (`frontend/src/services/aiClient.js`, `frontend/src/services/aiClient.test.js`); no push.
