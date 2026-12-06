# Task 4 Report — Frontend `useSSEStream` hook

**Status:** DONE
**Commit:** `13bab6f` — `feat: useSSEStream hook`

## What I implemented

Created the `useSSEStream` hook exactly as specified in the brief:

- `frontend/src/hooks/useSSEStream.js` — state machine wrapper over Task 3's `streamChat`:
  - `send({scanId, message, history, onEvent})` sets `connecting`, wraps `onEvent` to flip `streaming` on first frame, maps `history` → `conversationHistory`, and resolves:
    - `{status:"done", error:null}` on success (state `done`)
    - `{status:"aborted", error:null}` on `AbortError` (state `done` — abort distinguishable from failure)
    - `{status:"rate_limited", error}` on `AIStreamError` with `kind:"rate_limited"` (state `rate_limited`, `retryAfter` preserved on the error)
    - `{status:"error", error}` on anything else (state `error`; partial output is not touched by the hook — callers keep already-emitted deltas)
  - `abort()` aborts the in-flight `AbortController` (no-op when idle via `controllerRef.current?.abort()`).
  - Controller ref cleared in `finally`.
- `frontend/src/hooks/useSSEStream.test.jsx` — 4 tests from the brief (formatting-only prettier autofix applied; no logic changed).

## Interface verification vs Task 3

Read `frontend/src/services/aiClient.js` before implementing: `streamChat({scanId, message, conversationHistory, onEvent, signal})` signature and `AIStreamError{status, kind, retryAfter}` match the brief's assumptions. Rejections are always `AIStreamError` or untouched `AbortError` — the hook's `err.name === "AbortError"` check is therefore sound. No deviation found.

## TDD Evidence

**RED** — `npm test -- src/hooks/useSSEStream.test.jsx` (workdir `E:\Projects\ONYX\frontend`):

```
 FAIL  src/hooks/useSSEStream.test.jsx [ src/hooks/useSSEStream.test.jsx ]
Error: Failed to resolve import "./useSSEStream" from "src/hooks/useSSEStream.test.jsx". Does the file exist?
 Test Files  1 failed (1)
      Tests  no tests
```

Expected failure: implementation file did not exist yet.

**GREEN** — after creating `useSSEStream.js`:

```
 Test Files  1 passed (1)
      Tests  4 passed (4)
```

Re-run after lint `--fix` (formatting only): `4 passed (4)` again — pristine output.

## Lint result

`npx eslint src/hooks/useSSEStream.js src/hooks/useSSEStream.test.jsx` → **clean** (0 errors, 0 warnings; output `LINT_CLEAN`).

The brief's verbatim test snippet failed prettier on 12 lines; fixed with `npx eslint --fix` (whitespace/line-wrapping only), then re-ran lint + tests to confirm.

## Files changed

- `frontend/src/hooks/useSSEStream.js` (new)
- `frontend/src/hooks/useSSEStream.test.jsx` (new)

Staged only these two files; nothing under `.superpowers/` committed. No push.

## Self-review findings

- Hook export shape `{status, error, send, abort}` matches Task 7's contract exactly; `status` values restricted to the six specified.
- Abort path verified by test: outcome `{status:"aborted", error:null}`, state lands `done` (distinguishable from `error`).
- Rate-limit path carries server-provided `retryAfter` through untouched — no client-side rate math.
- `useCallback` deps are `[]` for both `send`/`abort` (only refs used) — no stale-closure risk.
- Note (per spec, not changed): if a second `send()` were started while a first was still in flight, the first's `finally` would null `controllerRef` set by the second. The brief mandates this exact code and the UI contract (single in-flight stream + abort) doesn't overlap sends, so left verbatim.

## Issues or concerns

None blocking.

## Fix round 1

Addressing two reviewer findings (brief-mandated defect, deviation pre-approved).

### What changed

`frontend/src/hooks/useSSEStream.js`:

- `send()` now starts with `controllerRef.current?.abort()` — a second `send()` cancels any still-live previous stream before installing its own controller.
- `finally` only clears the ref when it still belongs to this call: `if (controllerRef.current === controller) controllerRef.current = null` — a superseded stream can no longer null the newer stream's controller (so `abort()` on the live stream keeps working).
- Terminal `setStatus`/`setError` calls are guarded so a stale (superseded) stream cannot overwrite the newer stream's state (details below).
- Added unmount cleanup: `useEffect(() => () => { controllerRef.current?.abort(); }, [])` — navigating away mid-stream aborts the request.

`frontend/src/hooks/useSSEStream.test.jsx`: two new tests appended (existing 4 untouched and still green; no setup conflicts).

### Terminal-state guard approach (chosen: controller-identity check)

Smallest correct approach — no call-generation counter. Each call compares its own `controller` against `controllerRef.current`:

- Success path: `if (controllerRef.current === controller) setStatus("done")`.
- Catch path: `const isCurrent = controllerRef.current === controller;` evaluated once at catch entry, then every terminal `setStatus`/`setError` is gated on `isCurrent`.

Why it's sufficient: `controllerRef.current` only ever holds the *latest* controller, and it changes synchronously (supersede at `send()` top, clear in `finally`) — never between `await` resumption and the guarded statements. So a stale stream's terminal update is skipped exactly when a newer stream owns the ref, and also when the ref is already `null` (stream settled long after its own `finally` would have run — impossible, but the null case is covered anyway). The individual call's **return value** (`{status, error}` outcome contract) is deliberately *not* guarded — only shared React state is; a superseded call still reports its own honest outcome to its own caller (asserted in the new test).

### RED/GREEN evidence

**RED** — `npm test -- src/hooks/useSSEStream.test.jsx` (workdir `E:\Projects\ONYX\frontend`) with the two new tests added to the unmodified hook:

```
 ❯ src/hooks/useSSEStream.test.jsx (6 tests | 2 failed)
 FAIL ... overlapping send aborts the first stream and a stale settle cannot overwrite the second's state
 AssertionError: expected false to be true   (useSSEStream.test.jsx:134 — first.signal.aborted)
 FAIL ... aborts the in-flight request when the hook unmounts
 AssertionError: expected false to be true   (useSSEStream.test.jsx:173 — capturedSignal.aborted)
 Test Files  1 failed (1)
      Tests  2 failed | 4 passed (6)
```

Both new tests failed against the buggy hook; the 4 pre-existing tests stayed green.

**GREEN** — after the hook fix:

```
 Test Files  1 passed (1)
      Tests  6 passed (6)
```

Re-run after lint `--fix` (formatting only — 2 prettier line-wrap errors in the new test): `6 passed (6)` again — pristine output (only the repo's usual vite CJS/esbuild deprecation warnings).

### Lint result

`npx eslint src/hooks/useSSEStream.js src/hooks/useSSEStream.test.jsx` → **0 problems** (output `LINT_CLEAN`). Two prettier/prettier line-wrap errors in the new test were auto-fixed with `npx eslint --fix` (whitespace only), then lint + tests re-run.

### Test design notes

- **Overlap test:** mock `streamChat` returns a pending promise for stream A (capturing its signal/reject) and a second pending promise for stream B. Sequence: start A → start B (asserts A's signal now aborted) → resolve B (asserts B lands `done` with `{status:"done", error:null}`) → then let A settle late as `AIStreamError(kind:"server")` (test-driven, to fix ordering deterministically: "resolve B; then let A settle"). Asserts A's own outcome is still `{status:"error", ...}` but hook state remains `status:"done"`, `error:null`.
- **Unmount test:** pending stream rejects with `AbortError` on signal abort; `unmount()` from `renderHook` must abort the captured signal.
- Existing 4 tests unchanged — no setup conflicts.

### Commit

`9c9cc46` — `fix: guard useSSEStream against overlapping sends + abort on unmount` (only the two hook files staged; nothing under `.superpowers/` committed; no push).
