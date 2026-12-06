# Task 8 Report — Frontend: live citation chips + CWE side panel

**Status:** DONE
**Commit:** `e415608` — `feat: live citation chips + CWE side panel` (7 files, +233/−11)

## What you implemented

Signature-moment citation UX for the AI chat surface:

- **`MessageContent.jsx`** (rewritten): exports `parseSegments(text, citations)` + upgraded `MessageContent({text, citations, streaming, onCitationClick})`.
  - Streaming path (`citations` null/empty): `[[n]]` markers → `{type:"chip", n, citation:null, pending:true}` segments rendered as disabled chips, in DOM order of arrival as deltas append.
  - Final path (`citations` present): `[n]` markers hydrate against the citation list; unknown `[n]` stays plain text; chips are enabled buttons.
  - Streaming caret (`aria-hidden` + `animate-pulse`) preserved from Task 7 v1.
- **`CitationChip.jsx`** (new): `<button>` wrapping the `Badge` (variant `info`), `max-w-[12rem]` truncate, native button so chips are keyboard-reachable (Tab/Enter/Space), `aria-label` = `Citation n loading` (pending) / `Citation n: <label>` (hydrated), disabled while pending, focus-visible ring.
- **`CitationPanel.jsx`** (new): `Modal` (existing primitive, size `xl` → `max-w-4xl`) titled `Citation [n] — <header>`; badges for `source_id` (info), `cwe_id` (warning), `source` (default); `whitespace-pre-wrap` body of `citation.text` with `No source text available.` fallback; Escape/overlay/close-button close via Modal's `onClose`.
- **`AIChatPanel.jsx`** (4 edits per brief): `CitationPanel` import; `citation` state (`{n, citation} | null`); assistant `MessageContent` gets `citations={msg.citations}` + `onCitationClick={(n, cite) => setCitation({n, citation: cite})}`; panel rendered after input row, `isOpen={citation != null}`, cleared on close.
  - Focus restore: Modal saves `document.activeElement` (the invoking chip) on open and refocuses it on close (verified Modal effect at StyleComponents.jsx:412-439). Page is never left — chip is a `button`, panel is an in-page Modal.
- **`CitationChip.stories.jsx`** (new): story title `AI/CitationChip` per plan; `Hydrated` / `Pending` / `NoHeader` stories.
- **Tests:** `MessageContent.test.jsx` (3 parseSegments + 2 render) and `CitationPanel.test.jsx` (2) — brief's code verbatim apart from noted formatting fixes.

## TDD evidence

### RED (Step 2)

Command: `npm test -- src/components/reports/MessageContent.test.jsx src/components/reports/CitationPanel.test.jsx`

```
❯ src/components/reports/MessageContent.test.jsx (5 tests | 4 failed) 122ms
⎯⎯ Failed Suites 1 ⎯⎯
 FAIL src/components/reports/CitationPanel.test.jsx
Error: Failed to resolve import "./CitationPanel" ... Does the file exist?
⎯⎯ Failed Tests 4 ⎯⎯
 FAIL ...parseSegments > turns streaming [[n]] markers into pending chips — TypeError: parseSegments is not a function
 FAIL ...parseSegments > hydrates final [n] markers against citations — TypeError: parseSegments is not a function
 FAIL ...parseSegments > leaves unknown [n] as plain text — TypeError: parseSegments is not a function
 FAIL ...MessageContent > renders hydrated chips as buttons... — Unable to find an accessible element with the role "button" and name `/citation 1/i`
Test Files 2 failed (2) | Tests 4 failed | 1 passed (5)
```

Exactly the brief's expected failures (`parseSegments` not exported; `CitationPanel` unresolvable). The 1 pass is the caret test, which v1 Task 7 code already satisfied.

### GREEN (Step 7)

Command: `npm test -- src/components/reports/`

```
Test Files 3 passed (3)
Tests 11 passed (11)   # MessageContent 5 + CitationPanel 2 + AIChatPanel 4
```

## Full-suite result + lint + build

- **Full suite:** `npm test` → **27 files / 213 tests passed** (baseline was 206/25 before this task — verified pre-change; +7 new, zero regressions).
- **Touched files lint:** `npx eslint` on all 7 files → **exit 0, zero errors/warnings**.
- **Full lint:** `npm run lint` → 2951 errors / 10 warnings across **56 other pre-existing files** (auth/, users/, schedules/, etc.); none of the 7 touched files appear. **Lint delta vs baseline: 0.**
- **Build:** `npm run build` → exit 0 (pre-existing >500 kB chunk warning only).

## Files changed

| File | Change |
|---|---|
| `frontend/src/components/reports/MessageContent.jsx` | rewrite: segments + chips (+ eslint-disable line, see concerns) |
| `frontend/src/components/reports/CitationChip.jsx` | new |
| `frontend/src/components/reports/CitationPanel.jsx` | new |
| `frontend/src/components/reports/AIChatPanel.jsx` | +11 lines (panel wiring) |
| `frontend/src/components/reports/MessageContent.test.jsx` | new (5 tests) |
| `frontend/src/components/reports/CitationPanel.test.jsx` | new (2 tests) |
| `frontend/src/stories/CitationChip.stories.jsx` | new (3 stories) |

Nothing under `.superpowers/` staged. Commit `e415608`, no push.

## Self-review findings

- **Signature moment verified in code:** delta append → `parseSegments` re-run → chip segments in marker order → disabled pending chip appears mid-stream; `done` → `citations` prop flips → chips hydrate with header labels; click → panel with chunk `text` + all four metadata fields; Escape → `onClose` → `setCitation(null)` + focus returns to chip (Modal). Covered by the hydrated/pending/Escape tests; DOM-order follows directly from ordered `segments.map` over marker positions.
- **Edge cases:** missing citation in panel → fallback text (tested); unknown `[n]` → plain text (tested); `citations: []` on done → falls to streaming branch, leftover `[[n]]` renders as disabled pending chips (parseSegments treats empty array like null — matches brief code); partial/aborted messages keep `citations: null` so their raw markers render as inert pending chips; `onCitationClick` optional-chained; panel state cleared per-close so reopening another chip rehydrates fresh.
- **Discipline:** TDD RED→GREEN with exact expected failures; tests, lint, build all run and evidenced; only the 7 brief-listed files committed.
- **Primitives only:** Badge/Modal reused; chip is a native button (a11y) styled with utility classes — no raw structural container divs; caret/animation reuse Task 7's existing classes.

## Issues / concerns

1. **Brief mojibake (encoding):** the brief file itself contains double-encoded UTF-8 — `${n}â€¦` (intended `…` U+2026) in CitationChip and `Citation [${n}] â€” …` (intended `—` U+2014) in CitationPanel. I wrote the correct Unicode characters rather than the mojibake; no behavior impact. Worth fixing in the brief generator.
2. **Prettier reflow (formatting-only):** three brief code blocks had single-line object literals over the repo's `printWidth: 100` (CITATIONS/CITATION fixtures, `NoHeader` story). Fixed via `npx eslint --fix`; test semantics unchanged (verified by inspection + green suite).
3. **`react-refresh/only-export-components`:** exporting `parseSegments` alongside the `MessageContent` component triggers the rule (warning → would break "touched files clean" and add lint delta). Added `// eslint-disable-next-line react-refresh/only-export-components` above `parseSegments`, matching existing repo precedent (ReportExport.jsx:12, AuthContext.jsx:12, UIComponents.jsx:27). This is the only line-level deviation from the brief's verbatim code.
4. **Pre-existing full-lint debt:** `npm run lint` fails overall on 56 untouched files (2951 errors). Not caused by this task (delta 0); flagged for whoever owns the repo-wide formatting cleanup.
5. **Process note:** I briefly ran `git stash`/`git stash pop` while attempting a baseline-lint measurement (the eslint invocation itself failed on a wrong working directory); the stash popped cleanly, and the working tree was re-verified via `git diff --stat` plus a post-pop test run before commit. No impact on the final state.
