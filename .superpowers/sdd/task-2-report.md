# Task 2 Report: Frontend `labelsAPI` client

## What I implemented

- Exported the axios instance in `frontend/src/services/api.js` (line 55: `const api = axios.create({` → `export const api = axios.create({`) so tests can spy on `api.post`.
- Added `export const labelsAPI` immediately after the `triageAPI` block (after line 2054), exactly as specified in the brief: `setFindingLabel(scanId, findingId, label)` posts to `` `/reports/${scanId}/findings/${findingId}/label` `` with body `{ label }`, returns `response.data`, logs + rethrows on error.
- Created `frontend/src/services/labelsAPI.test.js` with the brief's two tests (URL/body assertion, untriaged + error propagation).

## TDD evidence

### RED

Command: `cmd /c npm test -- src/services/labelsAPI.test.js` (from `E:\Projects\ONYX\frontend`)

Output excerpt:

```
 ❯ src/services/labelsAPI.test.js (2 tests | 2 failed) 6ms
 FAIL  src/services/labelsAPI.test.js > labelsAPI > posts the label to the per-finding endpoint
Error: The vi.spyOn() function could not find an object to spy upon. The first argument must be defined.
 ❯ src/services/labelsAPI.test.js:10:24
 FAIL  src/services/labelsAPI.test.js > labelsAPI > sends untriaged to clear a label and propagates errors
Error: The vi.spyOn() function could not find an object to spy upon. The first argument must be defined.
 Test Files  1 failed (1)
      Tests  2 failed (2)
```

Expected failure: `api` was not exported, so the test's `import { labelsAPI, api }` yielded `undefined` — `vi.spyOn(undefined, "post")` threw. Matches the brief's "labelsAPI/api are not exported yet".

### GREEN

Command: `cmd /c npm test -- src/services/labelsAPI.test.js`

Output excerpt:

```
 RUN  v4.1.10 E:/Projects/ONYX/frontend
 Test Files  1 passed (1)
      Tests  2 passed (2)
   Duration  2.11s
```

No `vi.spyOn` "not declared configurable" issue occurred; the brief's primary test code worked as-is.

## Suite result

- Full suite: `cmd /c npm test` → **Test Files 28 passed (28), Tests 222 passed (222)** (baseline 220/27 + 2 new, zero failures). Ran twice: after initial implementation and after the lint-format fix.
- Lint: `cmd /c npm run lint` → **2951 errors + 10 warnings = 2961 problems** — exactly the baseline (2951 errors + 10 warnings), **delta = 0**.

## Files changed

- `frontend/src/services/api.js` (modified: export `api` at line 55; `labelsAPI` block after `triageAPI`) — committed in `c145b5d`
- `frontend/src/services/labelsAPI.test.js` (new) — committed in `c145b5d`

Commit: `c145b5d feat: labels API client` — 2 files, 53 insertions(+), 1 deletion(-). Nothing from `.superpowers/` staged.

## Self-review findings

1. **Brief vs lint gate conflict (resolved):** the brief's verbatim test code put `"boom"` on its own line (`rejects.toThrow(\n "boom"\n)`), which prettier rejects → +1 new lint error (2952 vs baseline 2951) at `labelsAPI.test.js:32`. Since the job's lint gate requires delta ≤ 0, I collapsed it to `rejects.toThrow("boom");` on one line — semantically identical, no assertion changed. This is the only deviation from the brief's verbatim code, and it is required to satisfy the higher-priority gate.
2. Verified `git diff` of `api.js` before staging: only the two intended hunks (export line + `labelsAPI` block); no pre-existing uncommitted changes in that file were swept into the commit.
3. Verified post-commit state: `git show --stat HEAD` lists exactly the two named files; `frontend/src/services/` is clean.
4. `labelsAPI` interface matches what later tasks need: `setFindingLabel(scanId, findingId, label) → Promise<{scan_id, finding_id, triage_label}>`; raw `api` instance exported for URL-building tests.
5. No `labelsAPI` existed previously; axios instance is named `api` as the brief assumed — no NEEDS_CONTEXT triggers.

## Concerns

- The one-line prettier fix deviates from "code verbatim" but was mandated by the lint gate (delta ≤ 0); noted above for reviewer awareness.
- CRLF warning on the new test file (`LF will be replaced by CRLF`) — matches the repo's normal Windows checkout behavior, not a problem.
- Pre-existing unrelated lint errors (2951) and dirty files elsewhere in the worktree (`.superpowers/`, `.env.example`, etc.) were left untouched.
