# Task 5 Report — Frontend: `useConversation` + `useAIFeatures` hooks (UX Track Plan 1)

**Status:** DONE_WITH_CONCERNS (two brief-code deviations, both required and described below)
**Commit:** `181682e` — `feat: conversation store + feature flags hooks`

## What was implemented

- `frontend/src/hooks/useConversation.js` — module-level `Map` store keyed by `scanId`, `useSyncExternalStore` subscription, full action surface `{messages, pushUser, beginAssistant, appendDelta, finishAssistant, settleAssistant, failAssistant, removeMessage, getMessage, clear}` exactly per brief/interface contract. Message shapes: user `{id: "u-N", role: "user", content}`; assistant `{id: number, role: "assistant", streaming, text, content?, citations, model, isError?, partial?}`. Stores survive remount/in-app navigation, clear on page reload (no persistence — spec non-goal).
- `frontend/src/hooks/useAIFeatures.js` — react-query `useQuery` with `queryKey: ["ai-features"]`, `queryFn: getAIFeatures` (Task 3), `staleTime: 5*60*1000`. Returns the v5 query result (`{data, isLoading, isError, refetch}` present on the result object).
- Tests: `useConversation.test.jsx` (4 tests: end-to-end stream + per-scan isolation, settle idempotent/partial, finish-after-settle no-clobber, fail/remove/clear) and `useAIFeatures.test.jsx` (2 tests: resolves flags via mocked `@services/aiClient.getAIFeatures`, surfaces rejection as `isError`).

## TDD Evidence

**RED** — `npm test -- src/hooks/useConversation.test.jsx src/hooks/useAIFeatures.test.jsx` (workdir `frontend`):

```
 FAIL  src/hooks/useAIFeatures.test.jsx — Failed to resolve import "./useAIFeatures" ...
 FAIL  src/hooks/useConversation.test.jsx — Failed to resolve import "./useConversation" ...
 Test Files  2 failed (2) / Tests  no tests
```

Exactly the expected failure mode (imports unresolvable, implementations not yet created).

**GREEN (intermediate)** — after implementing the brief's code verbatim, 5/6 passed; 1 failed:

```
× finishAssistant after settle does not clobber
AssertionError: expected '' to be undefined
```

This is a contradiction inside the brief itself (see Concerns): its `settleAssistant` sets `content: m.text` unconditionally, but its test asserts `content` stays `undefined` when settling a zero-delta message. I kept the brief's test verbatim (it encodes the intent — don't emit empty assistant content into history) and made the one-line implementation change: `settleAssistant` only copies `text` into `content` when `text` is non-empty.

**GREEN (final)** — same command after fix + lint formatting:

```
 Test Files  2 passed (2)
      Tests  6 passed (6)
```

Pristine pass output (the vite/esbuild deprecation warnings are pre-existing config noise, identical on all prior test runs in this repo).

## Lint result (touched files)

`npx eslint src/hooks/useConversation.js src/hooks/useConversation.test.jsx src/hooks/useAIFeatures.js src/hooks/useAIFeatures.test.jsx` → **clean (0 errors, 0 warnings)**.

Applied `eslint --fix` (prettier/prettier formatting only: brief code exceeded the repo's `printWidth: 100` and used non-prettier arrow/ternary wrapping in several places) and removed the unused `vi` import from `useConversation.test.jsx` (the brief's test never uses `vi`; repo `no-unused-vars` would not be clean with it). Tests re-run after formatting: still 6/6 green.

## Files changed

- `frontend/src/hooks/useConversation.js` (new, 87 lines)
- `frontend/src/hooks/useConversation.test.jsx` (new, 77 lines)
- `frontend/src/hooks/useAIFeatures.js` (new, 10 lines)
- `frontend/src/hooks/useAIFeatures.test.jsx` (new, 41 lines)

Staged and committed only these four; nothing under `.superpowers/` staged; no push.

## react-query version check (requested)

Installed `@tanstack/react-query` ^5.0.5. Brief's `useQuery({queryKey, queryFn, staleTime})` object-first signature is the v5 API and matches existing frontend usage (`src/hooks/useAnalyticsData.js:11-15`). **No v4/v5 mismatch — no concern on this axis.** `useAIFeatures` returns the full query result object, which includes the required `{data, isLoading, isError, refetch}` keys in v5.

## Self-review findings

- Interface contract from the task description is satisfied in full (shapes, idempotency of finish/settle, module-level per-scanId store, `["ai-features"]` key, 5-min staleTime).
- Tests use the `@services` alias (resolved by `vitest.config.js`); mock setup (top-level `await import` after `vi.mock`) verified working — getAIFeatures is mocked and neither test hits network/axios.
- Edge: `settleAssistant` on empty text now leaves `content` undefined (intentional; see below). `failAssistant` still always sets `content: detail` regardless — matches brief.
- Edge: `getMessage` reads `store.messages` directly (not via subscription); fine because callers use it imperatively inside/outside `act` after an update already notified.
- No memoization of the returned action object (per brief); acceptable for Task 7 consumption patterns.

## Issues / concerns

1. **Brief self-contradiction (resolved, deviation #1).** Brief's `settleAssistant` (`content: m.text` always) fails the brief's own test 3 (`content` must stay `undefined` after settling a zero-delta message). Kept test verbatim; implementation now spreads `content` only when `m.text` is truthy. Behavior difference vs brief code: only affects settling an assistant message that received no deltas — such messages now keep `content` undefined instead of `""`, so they contribute nothing to `conversation_history` mapping in Task 7. Recommend amending the brief to match.
2. **Lint/prettier deviations (deviation #2).** Brief code was not prettier-clean against the repo's `.prettierrc` (printWidth 100, prettier as an eslint error via `plugin:prettier/recommended`) and shipped an unused `vi` import. Formatting applied via `eslint --fix` (no semantic changes) and the unused import removed. Test assertions and behavior are unchanged from the brief.
3. Minor: user messages carry synthetic id `u-${seq}` (brief behavior, kept verbatim) while assistant ids are plain numbers — the interface says "auto-id added" for user messages, so this is contract-compliant; Task 7 should key on `id` only within a message (never compare user vs assistant id types).
