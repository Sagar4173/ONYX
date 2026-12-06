# AI Surfaces UX — Phase 4 (Fix-PR Review Flow) Implementation Plan

> **Goal:** Mount the Fix-PR review flow on the Finding Detail: action-rail trigger card → full-width review section driven by `FixRunResponse.status` (`dry_run` → diff + Apply (server-blocked in dry-run) · `awaiting_approval` → diff + Approve (type-to-confirm) / Reject · `pr_created` → PR link card + verification outcome · `verified` → animated sweep badge), a themed `react-diff-viewer-continued` diff with split↔unified toggle and render cap, run state cached per finding in react-query, transition toasts, and all error states (race / gate / quota / network) rendered inline.
>
> **Architecture:** Frontend-only phase. Backend already ships `POST /api/reports/{scan_id}/auto-fix?finding_id=…` and `POST /api/reports/{scan_id}/auto-fix/{finding_id}/approve` (`backend/routes/auto_fix.py`), orchestration in `backend/services/ai/fix_runner.py` (propose → gates → pending store → approve → PR → auto re-scan), gates in `fix_agent.py`/`fix_gates.py`. No backend changes. Chain: `aiClient.autoFixPropose/autoFixApprove` → `useFixRun` (cache-backed state) → `FixDiffViewer` + `FixStatusRail` + `VerifiedBadge` → `FixTriggerCard` (rail) + `FixReviewSection` (full-width) → mounted in `FindingDetail`.
>
> **Tech Stack:** React 18 + Vite (JS/JSX only), TanStack Query v5, framer-motion, Tailwind, vitest + Testing Library, Storybook 8. **One new dependency: `react-diff-viewer-continued`** (spec-approved, §6).
>
> **Spec:** `docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md` §6 "Phase 4 — Fix-PR Review Flow" + §8 "Cross-Cutting".
>
> **Depends on (all shipped):** Phase 0 primitives (`AIStateBlock`, `QuotaNotice`, `Skeleton`), Phase 1 `useAIFeatures`, Phase 3 rail patterns (`InvestigatePanel` state machine + per-finding `key` remount lesson from `08fb695`).

---

## Repo state (2026-10-18, HEAD `7c236d8`)

| Fact | Value |
| --- | --- |
| Frontend suite | 303 passed / 44 files (`cmd /c "npm test"`) |
| Backend suite | 719 passed (not re-run after Phase 3 frontend-only fixes) |
| ESLint baseline | 2907 errors / 10 warnings (repo-wide; delta must be ≤ 0) |
| Build / Storybook build | `npm run build` exit 0 / `npm run build-storybook` exit 0 |
| Dev servers | uvicorn `:8000` (no `--reload`), Vite `:5173`, Storybook `:6006` |
| QA login | `qa.live@example.com` / `<redacted>` (can expire mid-session — re-login via `/login`) |
| QA report | `qa-live-check-001`; findings `qa-f-001` (SQL injection), `qa-f-002` (XSS), `qa-f-003`; route `/report/:reportId/finding/:findingId` |
| Live backend env | `AUTO_FIX_REQUIRES_APPROVAL=true`, `AUTO_FIX_DRY_RUN=false`, **no `AUTO_FIX_TOKEN`** (commented) → real propose dies at clone; expected |

---

## Plan-time amendments to spec §6 (need user approval)

The spec was written before the auto-fix backend contract was inspected. These deltas are forced by the actual implementation; everything else follows the spec.

1. **No "Run verification re-scan" button** — there is no re-scan endpoint, and adding one is out of scope. Verification runs automatically inside approve (`fix_runner._open_pr` → `verify_fix`, `fix_runner.py:152-160`); the approve response carries `verification`, and the UI renders the outcome (PR card + verified badge, or a "not verified / could not run" notice).
2. **`dry_run` "Apply fix" is rendered disabled with an explanation** — `approve_fix` hard-blocks when `AUTO_FIX_DRY_RUN` is on (`fix_runner.py:219-220`). "Re-propose path preserved" = the Propose button stays available.
3. **"Reject" is a client-side dismissal** — no backend reject endpoint; the pending entry is overwritten by the next propose. Reject shows a `ConfirmDialog` + toast and clears local run state.
4. **Race notice keys off `400` + detail `"No pending fix for finding …"`** (the backend never returns 409 — `ml.py` is the only 409 user). `409` is still mapped to the same notice defensively.
5. **There is no dedicated fix-agent enable flag** — gating inputs are `auto_fix_requires_approval` (false → explain-mode disabled+tooltip per spec) and runtime failures (quota/gate/agent errors surfaced at propose time). `AUTO_FIX_DRY_RUN` is not exposed by `GET /api/ai/features`; the UI discovers dry-run from the propose response and explains it there.
6. **`gate_failures` is rendered if present but is empty in practice** — gate failures raise → `400` with `detail` (`fix_gates.py` → `FixAgentError` → `AutoFixError`); the UI therefore shows gate text via the inline `400` alert, and still renders `Alert` blocks above the diff when `gate_failures` is non-empty.

---

## Contracts

### Backend `POST /api/reports/{scan_id}/auto-fix?finding_id={id}` (propose) and `POST …/{finding_id}/approve`

Success `200` — `FixRunResponse` (`backend/routes/auto_fix.py:18-27`):

```json
{
  "status": "dry_run | awaiting_approval | pr_created | verified",
  "finding_id": "f-1",
  "file_path": "src/app.py",
  "diff": "--- a/src/app.py\n+++ b/src/app.py\n@@ -1,4 +1,4 @@\n…",
  "gate_failures": [],
  "pr_url": "https://github.com/org/repo/pull/12",
  "pr_number": 12,
  "branch": "onyx-fix/…",
  "verification": { "verified": true, "remaining": [], "total_findings": 3 },
  "model_used": "groq/openai/gpt-oss-120b"
}
```

`verification` shape (from `verify_fix`, `fix_runner.py:72-93`): `{ verified: true|false|null, remaining: string[], total_findings: number, error?: string }`. `pr_*`/`branch`/`verification` are only set on the open-PR paths. Status transitions: propose → `dry_run` | `awaiting_approval` (default) | `pr_created`/`verified` (approval off); approve → `pr_created` | `verified`.

Errors (all `{ "detail": "..." }`):

| Status | When | UI branch |
| --- | --- | --- |
| 400 | gate/agent failure · quota exhausted · no file path · `"No pending fix for finding X"` (race/expired) · `"Finding path changed…re-run auto-fix"` / `"Base branch advanced…re-run auto-fix"` (stale) · dry-run apply block | `kind:"rejected"` → inline alert + "Propose again"; `kind:"race"` for `No pending fix`; stale copy says re-run |
| 404 | report not found | error block, no retry |
| 502 | unhandled crash | error block + retry |
| 403/401 | auth/quota middleware paths | generic error block |

No rate limiter on the route; quota exhaustion surfaces as `400 "Daily AI quota exhausted"`.

### Frontend clients (new, T1)

```js
autoFixPropose({ scanId, findingId }) → Promise<FixRunResponse>   // POST …/auto-fix?finding_id=
autoFixApprove({ scanId, findingId }) → Promise<FixRunResponse>   // POST …/auto-fix/{findingId}/approve
```

Axios `api` instance (`/api` base, auth refresh, error interceptor). Note: never store raw axios errors in state — they carry the `Authorization` header in `config` (T3 `classifyFixError` extracts `{status, detail, kind}` only).

### `useFixRun` state (T3)

```js
useFixRun({ scanId, findingId }) → {
  run,                // last FixRunResponse | null
  error,              // { status, detail, kind } | null
  history,            // [{ at, action, status, ok }] capped at 10
  propose, approve,   // (vars: { scanId, findingId }) => void
  reject,             // () => void  (client-side dismissal + toast)
  isProposing, isApproving  // scoped to THIS finding (variables guard)
}
```

State lives in react-query cache under `["fix-run", scanId, findingId]` (gcTime 30 min) — rail card and review section share one instance passed down from `FindingDetail`.

---

## Global Constraints

1. **JS/JSX only** — no TypeScript.
2. **One new dependency only:** `react-diff-viewer-continued` (spec §6, approved). Install with `cmd /c "npm install react-diff-viewer-continued"` in `frontend/`; commit `package.json` + `package-lock.json`. If the lib breaks vitest jsdom render or the storybook build, stop and surface — do not silently swap renderers (spec §8 risk note scopes a custom renderer as fallback decision, not a silent one).
3. **Reuse primitives:** `Card`, `CardHeader`, `CardTitle`, `CardContent`, `Badge`, `Alert`, `Button`, `Code` (`inline`), `ConfirmDialog` (`requireTypeToConfirm`/`confirmText` already exist — `StyleComponents.jsx:1194`), `Skeleton`, `AIStateBlock`; `useAIFeatures`; `toast` from `react-hot-toast`.
4. **TDD per task:** failing test → run → implement → run → lint/prettier touched files.
5. **Commands (PowerShell 5.1):** single file `cmd /c "npx vitest run src/<path>"`; suite `cmd /c "npm test"`; lint touched `cmd /c "npx eslint <files> 2>&1"` (0 problems); format `cmd /c "npx prettier --check <files>"` (write if needed); backend gates only via `backend\.venv\Scripts\python.exe -m pytest tests/ -q`.
6. **No backend changes**; no `.env` edits; do not touch other phases' code.
7. **No Playwright code added to the repo** (spec §8). Manual QA via Playwright MCP only, recorded in the Phase 4 gates doc.
8. **One commit per task**, message given per task; plan approval covers all task commits.
9. **Cost control:** the paid fix agent runs only on explicit user click; mutations never auto-retry (`retry: false`); no polling.
10. **Global `refetchInterval: 30000`** (App.jsx) — every query added here sets `refetchInterval: false` (and `refetchOnReconnect: false`) explicitly, per the Phase 3 cost bug (`1ed519f`).
11. **Per-finding isolation** — the `08fb695` lesson: no component-local state that can leak across finding navigation without a `key`; mutation pending states scoped via `variables.findingId === findingId`; section/card remount via `key={`fix:${reportId}:${findingId}`}`.
12. **Never store raw axios errors** (Authorization header leakage) — only `{ status, detail, kind }`.
13. **Motion:** framer-motion only; respect reduced motion via `useReducedMotion()` (App.jsx `MotionConfig reducedMotion="user"` won't cover manual sweep translation — the sweep must be gated in code too).
14. **A11y:** `role="alert"` inline errors, `role="status"` for async announcements, `aria-current="step"` on the rail, `focus-visible:ring-2 focus-visible:ring-cyan-500` (+ `ring-offset-gray-900` where offset applies) on all new focusables, diff region `tabIndex={0}` with `aria-label`.
15. **Storybook story per new primitive** — `FixStatusRail`, `FixDiffViewer`, `VerifiedBadge` (spec §8 names the fix status rail explicitly).
16. **Toasts on every transition** (spec §6): propose outcomes, approve outcomes, reject; errors stay inline (no error toasts — axios interceptor already surfaces some; avoid doubles).

---

## File structure

```
frontend/src/
  services/aiClient.js                            (T1 modify: + autoFixPropose/autoFixApprove)
  services/aiClient.test.js                       (T1 modify)
  utils/fixDiff.js                                (T2 new)
  utils/fixDiff.test.js                           (T2 new)
  hooks/useFixRun.js                              (T3 new)
  hooks/useFixRun.test.jsx                        (T3 new)
  package.json / package-lock.json                (T4 modify: + react-diff-viewer-continued)
  components/reports/FixDiffViewer.jsx            (T4 new)
  components/reports/FixDiffViewer.test.jsx       (T4 new)
  components/reports/FixStatusRail.jsx            (T5 new)
  components/reports/VerifiedBadge.jsx            (T5 new)
  components/reports/FixStatusRail.test.jsx       (T5 new; covers both)
  components/reports/FixTriggerCard.jsx           (T6 new)
  components/reports/FixReviewSection.jsx         (T6 new)
  components/reports/FixReviewSection.test.jsx    (T6 new)
  pages/FindingDetail.jsx                         (T6 modify: mount card + section)
  pages/FindingDetail.test.jsx                    (T6 modify)
  stories/FixStatusRail.stories.jsx               (T7 new)
  stories/FixDiffViewer.stories.jsx               (T7 new)
  stories/VerifiedBadge.stories.jsx               (T7 new)
docs/superpowers/plans/2026-10-18-ai-surfaces-ux-phase04-gates.md (T8 new)
```

---

## Task 1 — `autoFixPropose` / `autoFixApprove` clients

**Files:** `frontend/src/services/aiClient.js`, `frontend/src/services/aiClient.test.js`

### Step 1.1 — Failing tests

Append to `aiClient.test.js` (extend the existing import from `./aiClient` with `autoFixPropose, autoFixApprove`):

```js
describe("autoFixPropose", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("posts with finding_id as a query param and returns the run", async () => {
    const run = { status: "awaiting_approval", finding_id: "f-1", file_path: "src/app.py", diff: "…" };
    const postSpy = vi.spyOn(api, "post").mockResolvedValue({ data: run });

    await expect(autoFixPropose({ scanId: "s1", findingId: "f-1" })).resolves.toEqual(run);
    expect(postSpy).toHaveBeenCalledWith("/reports/s1/auto-fix", null, {
      params: { finding_id: "f-1" },
    });
  });
});

describe("autoFixApprove", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("posts to the approve endpoint and returns the run", async () => {
    const run = { status: "verified", finding_id: "f-1", pr_url: "https://x/pull/1" };
    const postSpy = vi.spyOn(api, "post").mockResolvedValue({ data: run });

    await expect(autoFixApprove({ scanId: "s1", findingId: "f-1" })).resolves.toEqual(run);
    expect(postSpy).toHaveBeenCalledWith("/reports/s1/auto-fix/f-1/approve");
  });
});
```

Run: `cmd /c "npx vitest run src/services/aiClient.test.js"` → expect `autoFixPropose is not a function` failures.

### Step 1.2 — Implement

Append to `aiClient.js`:

```js
export async function autoFixPropose({ scanId, findingId }) {
  const response = await api.post(`/reports/${scanId}/auto-fix`, null, {
    params: { finding_id: findingId },
  });
  return response.data;
}

export async function autoFixApprove({ scanId, findingId }) {
  const response = await api.post(`/reports/${scanId}/auto-fix/${findingId}/approve`);
  return response.data;
}
```

(`api` baseURL already includes `/api`; axios encodes the `finding_id` param.)

### Step 1.3 — Verify

Single file green; lint + prettier touched files.

**Commit:** `feat(ai): add autoFixPropose and autoFixApprove client calls`

---

## Task 2 — `fixDiff` unified-diff parser utility

**Files:** `frontend/src/utils/fixDiff.js` (new), `frontend/src/utils/fixDiff.test.js` (new)

The viewer needs hunk-accurate old/new texts so `ReactDiffViewer` aligns added/removed lines; `hideLineNumbers` is used because hunk fragments make viewer-generated numbers lie.

### Step 2.1 — Failing tests

```js
import { describe, it, expect } from "vitest";
import { parseUnifiedDiff, buildViewerTexts } from "./fixDiff";

const SINGLE_HUNK = [
  "--- a/src/app.py",
  "+++ b/src/app.py",
  "@@ -1,3 +1,4 @@",
  " import os",
  "-query = 'SELECT * FROM users WHERE id=' + user_id",
  "+query = 'SELECT * FROM users WHERE id=%s'",
  "+cursor.execute(query, (user_id,))",
  " return cursor.fetchall()",
].join("\n");

describe("parseUnifiedDiff", () => {
  it("splits a single hunk into aligned old/new texts with counts", () => {
    const parsed = parseUnifiedDiff(SINGLE_HUNK);
    expect(parsed.hunks).toHaveLength(1);
    expect(parsed.addedLines).toBe(2);
    expect(parsed.removedLines).toBe(1);
    expect(parsed.hunks[0].oldLines).toEqual([
      "import os",
      "query = 'SELECT * FROM users WHERE id=' + user_id",
      "return cursor.fetchall()",
    ]);
    expect(parsed.hunks[0].newLines).toEqual([
      "import os",
      "query = 'SELECT * FROM users WHERE id=%s'",
      "cursor.execute(query, (user_id,))",
      "return cursor.fetchall()",
    ]);
  });

  it("handles multiple hunks, CRLF, and the no-newline marker", () => {
    const diff = [
      "--- a/x.py",
      "+++ b/x.py",
      "@@ -1,1 +1,1 @@",
      "-a",
      "+b",
      "\\ No newline at end of file",
      "@@ -10,1 +10,2 @@",
      " ctx",
      "+new line",
      "",
    ].join("\r\n");
    const parsed = parseUnifiedDiff(diff);
    expect(parsed.hunks).toHaveLength(2);
    expect(parsed.addedLines).toBe(2);
    expect(parsed.removedLines).toBe(1);
    expect(parsed.hunks[0].newLines).toEqual(["b"]);
    expect(parsed.hunks[1].newLines).toEqual(["ctx", "new line"]);
  });

  it("returns an empty result for null / empty input", () => {
    expect(parseUnifiedDiff(null)).toEqual({ hunks: [], addedLines: 0, removedLines: 0 });
    expect(parseUnifiedDiff("")).toEqual({ hunks: [], addedLines: 0, removedLines: 0 });
  });
});

describe("buildViewerTexts", () => {
  const THREE_HUNKS = [
    "--- a/x.py",
    "+++ b/x.py",
    "@@ -1,1 +1,1 @@",
    "-a",
    "+b",
    "@@ -5,1 +5,1 @@",
    "-c",
    "+d",
    "@@ -9,1 +9,1 @@",
    "-e",
    "+f",
  ].join("\n");

  it("joins hunks with a context gap marker on both sides", () => {
    const view = buildViewerTexts(parseUnifiedDiff(SINGLE_HUNK));
    expect(view.oldText).toContain("query = 'SELECT * FROM users WHERE id=' + user_id");
    expect(view.newText).toContain("cursor.execute(query, (user_id,))");
    expect(view.truncated).toBe(false);
    expect(view.totalHunks).toBe(1);
  });

  it("caps the number of hunks and reports truncation", () => {
    const view = buildViewerTexts(parseUnifiedDiff(THREE_HUNKS), { maxHunks: 2 });
    expect(view.shownHunks).toBe(2);
    expect(view.truncated).toBe(true);
    expect(view.oldText).toContain("⋯");
    expect(view.oldText).not.toContain("\ne\n");
  });

  it("expands again when given Infinity", () => {
    const view = buildViewerTexts(parseUnifiedDiff(THREE_HUNKS), { maxHunks: Infinity });
    expect(view.shownHunks).toBe(3);
    expect(view.truncated).toBe(false);
  });
});
```

Run → expect module-not-found failure.

### Step 2.2 — Implement `fixDiff.js`

```js
const HUNK_RE = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/;
const GAP = "⋯";

export function parseUnifiedDiff(diff) {
  if (!diff || typeof diff !== "string") {
    return { hunks: [], addedLines: 0, removedLines: 0 };
  }
  const hunks = [];
  let current = null;
  let addedLines = 0;
  let removedLines = 0;
  for (const raw of diff.split("\n")) {
    const line = raw.endsWith("\r") ? raw.slice(0, -1) : raw;
    if (line.startsWith("---") || line.startsWith("+++")) continue;
    if (HUNK_RE.test(line)) {
      current = { header: line, oldLines: [], newLines: [] };
      hunks.push(current);
      continue;
    }
    if (!current) continue;
    if (line.startsWith("\\")) continue;
    if (line.startsWith("-")) {
      current.oldLines.push(line.slice(1));
      removedLines += 1;
    } else if (line.startsWith("+")) {
      current.newLines.push(line.slice(1));
      addedLines += 1;
    } else if (line.startsWith(" ")) {
      current.oldLines.push(line.slice(1));
      current.newLines.push(line.slice(1));
    }
  }
  return { hunks, addedLines, removedLines };
}

export function buildViewerTexts(parsed, { maxHunks = 12 } = {}) {
  const total = parsed.hunks.length;
  const shownCount = Math.min(total, Math.max(0, maxHunks));
  const shown = parsed.hunks.slice(0, shownCount);
  const oldText = shown.map((h) => h.oldLines.join("\n")).join(`\n${GAP}\n`);
  const newText = shown.map((h) => h.newLines.join("\n")).join(`\n${GAP}\n`);
  return { oldText, newText, totalHunks: total, shownHunks: shownCount, truncated: shownCount < total };
}
```

### Step 2.3 — Verify

Green; lint + prettier.

**Commit:** `feat(ai): add unified diff parser for the fix review flow`

---

## Task 3 — `useFixRun` hook

**Files:** `frontend/src/hooks/useFixRun.js` (new), `frontend/src/hooks/useFixRun.test.jsx` (new)

### Step 3.1 — Failing tests

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, act, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("../services/aiClient", () => ({
  autoFixPropose: vi.fn(),
  autoFixApprove: vi.fn(),
}));
vi.mock("react-hot-toast", () => ({
  default: { success: vi.fn(), error: vi.fn() },
}));

import { autoFixPropose, autoFixApprove } from "../services/aiClient";
import toast from "react-hot-toast";
import { useFixRun, classifyFixError } from "./useFixRun";

const AWAITING = {
  status: "awaiting_approval",
  finding_id: "f-1",
  file_path: "src/app.py",
  diff: "@@ -1,1 +1,1 @@\n-a\n+b",
};
const VERIFIED = { ...AWAITING, status: "verified", pr_url: "https://x/pull/1", pr_number: 1 };

const axiosError = (status, detail) => ({ response: { status, data: { detail } } });

function makeWrapper() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  return { client, wrapper };
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("classifyFixError", () => {
  it("maps network, 404, race, and generic 400s", () => {
    expect(classifyFixError(new Error("boom")).kind).toBe("network");
    expect(classifyFixError(axiosError(404, "Report not found")).kind).toBe("not_found");
    expect(classifyFixError(axiosError(400, "No pending fix for finding f-1")).kind).toBe("race");
    expect(classifyFixError(axiosError(409, "Already approved")).kind).toBe("race");
    expect(classifyFixError(axiosError(400, "Daily AI quota exhausted")).kind).toBe("rejected");
    expect(classifyFixError(axiosError(502, "Auto-fix failed")).kind).toBe("server");
  });

  it("extracts only status and detail — never the raw error", () => {
    const classified = classifyFixError(axiosError(400, "gate: secret detected"));
    expect(classified).toEqual({ status: 400, detail: "gate: secret detected", kind: "rejected" });
    expect(classified).not.toHaveProperty("config");
  });
});

describe("useFixRun", () => {
  it("stays idle with no calls on mount", () => {
    const { wrapper } = makeWrapper();
    const { result } = renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1" }), { wrapper });
    expect(result.current.run).toBeNull();
    expect(result.current.error).toBeNull();
    expect(autoFixPropose).not.toHaveBeenCalled();
  });

  it("proposes, exposes pending scoped to the finding, and toasts the transition", async () => {
    let resolvePropose;
    autoFixPropose.mockImplementation(() => new Promise((r) => { resolvePropose = r; }));
    const { wrapper } = makeWrapper();
    const { result } = renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1" }), { wrapper });

    act(() => result.current.propose({ scanId: "s1", findingId: "f-1" }));
    await waitFor(() => expect(result.current.isProposing).toBe(true));
    expect(autoFixPropose).toHaveBeenCalledWith({ scanId: "s1", findingId: "f-1" });

    await act(async () => resolvePropose(AWAITING));
    await waitFor(() => expect(result.current.run?.status).toBe("awaiting_approval"));
    expect(result.current.isProposing).toBe(false);
    expect(result.current.history.at(-1)).toMatchObject({ action: "propose", status: "awaiting_approval", ok: true });
    expect(toast.success).toHaveBeenCalledWith("Fix proposed — awaiting your approval");
  });

  it("clears the run and classifies propose errors", async () => {
    autoFixPropose.mockRejectedValue(axiosError(400, "Fix agent failed gate: non-Python file"));
    const { wrapper } = makeWrapper();
    const { result } = renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1" }), { wrapper });

    act(() => result.current.propose({ scanId: "s1", findingId: "f-1" }));
    await waitFor(() => expect(result.current.error).not.toBeNull());
    expect(result.current.run).toBeNull();
    expect(result.current.error).toMatchObject({ status: 400, kind: "rejected" });
  });

  it("approves into verified and toasts", async () => {
    autoFixPropose.mockResolvedValue(AWAITING);
    autoFixApprove.mockResolvedValue(VERIFIED);
    const { wrapper } = makeWrapper();
    const { result } = renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1" }), { wrapper });

    act(() => result.current.propose({ scanId: "s1", findingId: "f-1" }));
    await waitFor(() => expect(result.current.run).not.toBeNull());
    act(() => result.current.approve({ scanId: "s1", findingId: "f-1" }));
    await waitFor(() => expect(result.current.run?.status).toBe("verified"));
    expect(result.current.history.at(-1)).toMatchObject({ action: "approve", ok: true });
    expect(toast.success).toHaveBeenCalledWith("Fix verified by re-scan");
  });

  it("clears a stale run on an approve race", async () => {
    autoFixPropose.mockResolvedValue(AWAITING);
    autoFixApprove.mockRejectedValue(axiosError(400, "No pending fix for finding f-1"));
    const { wrapper } = makeWrapper();
    const { result } = renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1" }), { wrapper });

    act(() => result.current.propose({ scanId: "s1", findingId: "f-1" }));
    await waitFor(() => expect(result.current.run).not.toBeNull());
    act(() => result.current.approve({ scanId: "s1", findingId: "f-1" }));
    await waitFor(() => expect(result.current.error?.kind).toBe("race"));
    expect(result.current.run).toBeNull();
  });

  it("keeps the run when approve fails transiently (502)", async () => {
    autoFixPropose.mockResolvedValue(AWAITING);
    autoFixApprove.mockRejectedValue(axiosError(502, "Auto-fix failed"));
    const { wrapper } = makeWrapper();
    const { result } = renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1" }), { wrapper });

    act(() => result.current.propose({ scanId: "s1", findingId: "f-1" }));
    await waitFor(() => expect(result.current.run).not.toBeNull());
    act(() => result.current.approve({ scanId: "s1", findingId: "f-1" }));
    await waitFor(() => expect(result.current.error?.kind).toBe("server"));
    expect(result.current.run?.status).toBe("awaiting_approval");
  });

  it("rejects client-side with a toast", async () => {
    autoFixPropose.mockResolvedValue(AWAITING);
    const { wrapper } = makeWrapper();
    const { result } = renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1" }), { wrapper });

    act(() => result.current.propose({ scanId: "s1", findingId: "f-1" }));
    await waitFor(() => expect(result.current.run).not.toBeNull());
    act(() => result.current.reject());
    expect(result.current.run).toBeNull();
    expect(result.current.history.at(-1)).toMatchObject({ action: "reject", status: "dismissed" });
    expect(toast.success).toHaveBeenCalledWith("Proposal rejected — nothing was applied");
  });

  it("restores cached state on remount without re-proposing", async () => {
    autoFixPropose.mockResolvedValue(AWAITING);
    const { wrapper } = makeWrapper();
    const first = renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1" }), { wrapper });
    act(() => first.result.current.propose({ scanId: "s1", findingId: "f-1" }));
    await waitFor(() => expect(first.result.current.run).not.toBeNull());
    first.unmount();
    autoFixPropose.mockClear();

    const second = renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1" }), { wrapper });
    expect(second.result.current.run?.status).toBe("awaiting_approval");
    expect(autoFixPropose).not.toHaveBeenCalled();
  });

  it("scopes isProposing to the current finding", async () => {
    let resolvePropose;
    autoFixPropose.mockImplementation(() => new Promise((r) => { resolvePropose = r; }));
    const { wrapper } = makeWrapper();
    const { result, rerender } = renderHook(
      ({ findingId }) => useFixRun({ scanId: "s1", findingId }),
      { wrapper, initialProps: { findingId: "f-1" } }
    );

    act(() => result.current.propose({ scanId: "s1", findingId: "f-1" }));
    await waitFor(() => expect(result.current.isProposing).toBe(true));

    rerender({ findingId: "f-2" });
    expect(result.current.isProposing).toBe(false);
    expect(result.current.run).toBeNull();

    await act(async () => resolvePropose(AWAITING));
  });
});
```

Run → module-not-found failure.

### Step 3.2 — Implement `useFixRun.js`

```js
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { autoFixApprove, autoFixPropose } from "../services/aiClient";

const MAX_HISTORY = 10;
const EMPTY_STATE = { run: null, error: null, history: [] };
const CACHE_MS = 30 * 60 * 1000;

const keyFor = (scanId, findingId) => ["fix-run", scanId, findingId];

export function classifyFixError(error) {
  const status = error?.response?.status ?? 0;
  const rawDetail = error?.response?.data?.detail;
  const detail =
    typeof rawDetail === "string" && rawDetail ? rawDetail : error?.message || "Request failed.";
  const kind =
    status === 0
      ? "network"
      : status === 404
        ? "not_found"
        : (status === 400 || status === 409) && /no pending fix|already approved/i.test(detail)
          ? "race"
          : status === 400
            ? "rejected"
            : "server";
  return { status, detail, kind };
}

const PROPOSE_TOASTS = {
  dry_run: "Dry run complete — no changes persisted",
  awaiting_approval: "Fix proposed — awaiting your approval",
  pr_created: "Pull request opened",
  verified: "Fix verified by re-scan",
};

export function useFixRun({ scanId, findingId }) {
  const queryClient = useQueryClient();
  const queryKey = keyFor(scanId, findingId);

  const { data } = useQuery({
    queryKey,
    queryFn: () => EMPTY_STATE,
    enabled: false,
    staleTime: Infinity,
    gcTime: CACHE_MS,
    retry: false,
    refetchInterval: false,
    refetchOnReconnect: false,
  });

  const update = (vars, updater) => {
    queryClient.setQueryData(keyFor(vars.scanId, vars.findingId), (prev) => updater(prev ?? EMPTY_STATE));
  };

  const withHistory = (prev, action, status, ok) => ({
    ...prev,
    history: [...(prev.history ?? []), { at: Date.now(), action, status, ok }].slice(-MAX_HISTORY),
  });

  const propose = useMutation({
    mutationFn: (vars) => {
      if (!vars?.scanId || !vars?.findingId) throw new Error("Fix run requires scanId and findingId");
      return autoFixPropose({ scanId: vars.scanId, findingId: vars.findingId });
    },
    retry: false,
    onSuccess: (run, vars) => {
      update(vars, (prev) => withHistory({ ...prev, run, error: null }, "propose", run.status, true));
      toast.success(PROPOSE_TOASTS[run.status] ?? "Fix status updated");
    },
    onError: (error, vars) => {
      const classified = classifyFixError(error);
      update(vars, (prev) => withHistory({ ...prev, run: null, error: classified }, "propose", "error", false));
    },
  });

  const approve = useMutation({
    mutationFn: (vars) => {
      if (!vars?.scanId || !vars?.findingId) throw new Error("Fix run requires scanId and findingId");
      return autoFixApprove({ scanId: vars.scanId, findingId: vars.findingId });
    },
    retry: false,
    onSuccess: (run, vars) => {
      update(vars, (prev) => withHistory({ ...prev, run, error: null }, "approve", run.status, true));
      toast.success(run.status === "verified" ? "Fix verified by re-scan" : "Pull request opened");
    },
    onError: (error, vars) => {
      const classified = classifyFixError(error);
      const staleRun = classified.kind === "race" || classified.kind === "not_found";
      update(vars, (prev) =>
        withHistory({ ...prev, run: staleRun ? null : prev.run, error: classified }, "approve", "error", false)
      );
    },
  });

  const reject = () => {
    if (!scanId || !findingId) return;
    update({ scanId, findingId }, (prev) => withHistory({ ...prev, run: null, error: null }, "reject", "dismissed", true));
    toast.success("Proposal rejected — nothing was applied");
  };

  const state = data ?? EMPTY_STATE;
  return {
    run: state.run,
    error: state.error,
    history: state.history,
    propose: propose.mutate,
    approve: approve.mutate,
    reject,
    isProposing: propose.isPending && propose.variables?.findingId === findingId,
    isApproving: approve.isPending && approve.variables?.findingId === findingId,
  };
}
```

### Step 3.3 — Verify

Green; lint + prettier. Confirm no raw error objects are stored (constraint 12).

**Commit:** `feat(ai): add useFixRun cached fix-run state hook`

---

## Task 4 — `react-diff-viewer-continued` install + `FixDiffViewer`

**Files:** `frontend/package.json`, `frontend/package-lock.json` (install), `frontend/src/components/reports/FixDiffViewer.jsx` (new), `frontend/src/components/reports/FixDiffViewer.test.jsx` (new)

### Step 4.0 — Install the approved dependency

```powershell
cmd /c "npm install react-diff-viewer-continued"
```

Verify import API (`import ReactDiffViewer from "react-diff-viewer-continued"`; props `oldValue`, `newValue`, `splitView`, `useDarkTheme`, `hideLineNumbers`, `styles` with `variables.dark`). If install/vitest render fails, STOP and surface (constraint 2).

### Step 4.1 — Failing tests

Unit tests mock the lib to test wrapper logic deterministically; one unmocked smoke test guards integration. If the unmocked render fails under jsdom for lib-internal reasons (emotion/matchMedia), **delete only the smoke test and note it in the commit body** — rely on the Storybook story + manual QA for real render (do not shim globals to force it).

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("react-diff-viewer-continued", () => ({
  default: ({ oldValue, newValue, splitView }) => (
    <div data-testid="rdv" data-split={String(splitView)}>
      <pre>{oldValue}</pre>
      <pre>{newValue}</pre>
    </div>
  ),
}));

import { FixDiffViewer } from "./FixDiffViewer";

const DIFF = [
  "--- a/src/app.py",
  "+++ b/src/app.py",
  "@@ -1,1 +1,1 @@",
  "-old line",
  "+new line",
].join("\n");

const manyHunks = (n) =>
  ["--- a/x.py", "+++ b/x.py", ...Array.from({ length: n }, (_, i) => [`@@ -${i + 1},1 +${i + 1},1 @@`, `-a${i}`, `+b${i}`]).flat()].join("\n");

describe("FixDiffViewer", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders the parsed hunk in the mocked viewer region", () => {
    render(<FixDiffViewer diff={DIFF} />);
    expect(screen.getByRole("region", { name: "Proposed fix diff" })).toHaveAttribute("tabindex", "0");
    const rdv = screen.getByTestId("rdv");
    expect(rdv.textContent).toContain("old line");
    expect(rdv.textContent).toContain("new line");
    expect(screen.getByText(/\+1 −1/)).toBeInTheDocument();
  });

  it("toggles split↔unified with aria-pressed", async () => {
    const user = userEvent.setup();
    render(<FixDiffViewer diff={DIFF} />);
    const split = screen.getByRole("button", { name: "Split" });
    const unified = screen.getByRole("button", { name: "Unified" });
    expect(split).toHaveAttribute("aria-pressed", "true");

    await user.click(unified);
    expect(unified).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("rdv")).toHaveAttribute("data-split", "false");

    await user.click(split);
    expect(screen.getByTestId("rdv")).toHaveAttribute("data-split", "true");
  });

  it("caps very long diffs and expands on demand", async () => {
    const user = userEvent.setup();
    render(<FixDiffViewer diff={manyHunks(15)} maxHunks={12} />);
    const expand = screen.getByRole("button", { name: /Show full diff \(3 more hunks\)/ });
    expect(screen.getByTestId("rdv").textContent).not.toContain("b14");

    await user.click(expand);
    expect(screen.queryByRole("button", { name: /Show full diff/ })).toBeNull();
    expect(screen.getByTestId("rdv").textContent).toContain("b14");
  });

  it("renders an empty state for a diff with no hunks", () => {
    render(<FixDiffViewer diff="" />);
    expect(screen.getByText("No changes")).toBeInTheDocument();
  });
});
```

Plus a separate `FixDiffViewer.smoke.test.jsx` with the real import (small diff render, no throw). Serial run: `cmd /c "npx vitest run src/components/reports/FixDiffViewer.test.jsx src/components/reports/FixDiffViewer.smoke.test.jsx"`.

### Step 4.2 — Implement `FixDiffViewer.jsx`

```jsx
import { useEffect, useMemo, useState } from "react";
import ReactDiffViewer from "react-diff-viewer-continued";
import { Button, EmptyState } from "../ui/StyleComponents";
import { buildViewerTexts, parseUnifiedDiff } from "../../utils/fixDiff";

const DARK_STYLES = {
  variables: {
    dark: {
      diffViewerBackground: "#111827",
      diffViewerColor: "#c4b5fd",
      addedBackground: "rgba(6, 182, 212, 0.12)",
      addedColor: "#a5f3fc",
      removedBackground: "rgba(239, 68, 68, 0.14)",
      removedColor: "#fecaca",
      wordAddedBackground: "rgba(6, 182, 212, 0.3)",
      wordRemovedBackground: "rgba(239, 68, 68, 0.3)",
      addedGutterBackground: "rgba(6, 182, 212, 0.18)",
      removedGutterBackground: "rgba(239, 68, 68, 0.2)",
      gutterBackground: "#0f172a",
      gutterBackgroundDark: "#0b1220",
      gutterColor: "#64748b",
      codeFoldBackground: "#0f172a",
      codeFoldGutterBackground: "#0b1220",
      codeFoldContentColor: "#94a3b8",
      emptyLineBackground: "#0b1220",
      diffViewerTitleBackground: "#0f172a",
      diffViewerTitleColor: "#94a3b8",
      diffViewerTitleBorderColor: "#334155",
    },
  },
};

export function FixDiffViewer({ diff, maxHunks = 12 }) {
  const [split, setSplit] = useState(true);
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return undefined;
    const mql = window.matchMedia("(max-width: 767px)");
    const sync = () => setSplit(!mql.matches);
    sync();
    mql.addEventListener?.("change", sync);
    return () => mql.removeEventListener?.("change", sync);
  }, []);

  const parsed = useMemo(() => parseUnifiedDiff(diff), [diff]);
  const view = useMemo(
    () => buildViewerTexts(parsed, { maxHunks: expanded ? Infinity : maxHunks }),
    [parsed, expanded, maxHunks]
  );

  if (!parsed.hunks.length) {
    return <EmptyState title="No changes" description="The fix agent proposed no code changes." />;
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs text-gray-500">
          {parsed.hunks.length} hunk{parsed.hunks.length === 1 ? "" : "s"} · +{parsed.addedLines} −
          {parsed.removedLines}
        </p>
        <div className="flex gap-1" role="group" aria-label="Diff layout">
          <Button
            size="sm"
            variant={split ? "primary" : "outline"}
            aria-pressed={split}
            onClick={() => setSplit(true)}
          >
            Split
          </Button>
          <Button
            size="sm"
            variant={!split ? "primary" : "outline"}
            aria-pressed={!split}
            onClick={() => setSplit(false)}
          >
            Unified
          </Button>
        </div>
      </div>

      <div
        role="region"
        aria-label="Proposed fix diff"
        tabIndex={0}
        className="max-h-[32rem] overflow-auto rounded-lg border border-gray-700/60 bg-gray-900/70 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:ring-offset-2 focus-visible:ring-offset-gray-900"
      >
        <ReactDiffViewer
          oldValue={view.oldText}
          newValue={view.newText}
          splitView={split}
          useDarkTheme
          hideLineNumbers
          styles={DARK_STYLES}
        />
      </div>

      {view.truncated && (
        <Button variant="outline" size="sm" onClick={() => setExpanded(true)}>
          Show full diff ({view.totalHunks - view.shownHunks} more hunks)
        </Button>
      )}
    </div>
  );
}
```

Notes: `hideLineNumbers` is deliberate — hunk fragments make viewer line numbers wrong; the hunk count/summary line is the honest header. Default is split on desktop / unified ≤767px (`matchMedia` sync runs on mount; jsdom without `matchMedia` keeps split — the mocked unit tests assert toggle behavior, not the media default).

### Step 4.3 — Verify

Both test files green; lint + prettier; `cmd /c "npm install"` idempotency untouched.

**Commit:** `feat(ai): add FixDiffViewer with react-diff-viewer-continued`

---

## Task 5 — `FixStatusRail` + `VerifiedBadge`

**Files:** `frontend/src/components/reports/FixStatusRail.jsx`, `frontend/src/components/reports/VerifiedBadge.jsx` (both new), `frontend/src/components/reports/FixStatusRail.test.jsx` (new; tests both)

### Step 5.1 — Failing tests

```jsx
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";

vi.mock("framer-motion", async (importOriginal) => {
  const actual = await importOriginal();
  return { ...actual, useReducedMotion: vi.fn(() => false) };
});

import { useReducedMotion } from "framer-motion";
import { FixStatusRail } from "./FixStatusRail";
import { VerifiedBadge } from "./VerifiedBadge";

describe("FixStatusRail", () => {
  it("renders the four lifecycle steps with the current one marked", () => {
    render(<FixStatusRail status="awaiting_approval" />);
    expect(screen.getByText("Awaiting approval")).toHaveAttribute("aria-current", "step");
    expect(screen.getByText("Proposed")).toBeInTheDocument();
    expect(screen.getByText("PR created")).toBeInTheDocument();
    expect(screen.getByText("Verified")).toBeInTheDocument();
    expect(screen.getByTestId("fix-rail-done")).toBeInTheDocument();
  });

  it("marks all prior steps done at verified", () => {
    render(<FixStatusRail status="verified" />);
    expect(screen.getAllByTestId("fix-rail-done")).toHaveLength(3);
    expect(screen.getByText("Verified")).toHaveAttribute("aria-current", "step");
  });

  it("highlights only the first step for dry_run", () => {
    render(<FixStatusRail status="dry_run" />);
    expect(screen.getByText("Proposed")).toHaveAttribute("aria-current", "step");
    expect(screen.queryByTestId("fix-rail-done")).toBeNull();
  });
});

describe("VerifiedBadge", () => {
  it("announces the verification result", () => {
    render(<VerifiedBadge verification={{ verified: true, total_findings: 2 }} />);
    const badge = screen.getByRole("status");
    expect(badge).toHaveTextContent("Verified");
    expect(badge).toHaveTextContent("total findings dropped to 2");
  });

  it("omits the sweep when reduced motion is on", () => {
    useReducedMotion.mockReturnValue(true);
    render(<VerifiedBadge verification={{ verified: true, total_findings: 0 }} />);
    expect(screen.queryByTestId("verified-sweep")).toBeNull();
    useReducedMotion.mockReturnValue(false);
  });

  it("renders the sweep for the signature moment", () => {
    render(<VerifiedBadge verification={{ verified: true, total_findings: 0 }} />);
    expect(screen.getByTestId("verified-sweep")).toBeInTheDocument();
  });
});
```

### Step 5.2 — Implement `FixStatusRail.jsx`

```jsx
import { CheckIcon } from "@heroicons/react/24/outline";

const STEPS = [
  { key: "dry_run", label: "Proposed" },
  { key: "awaiting_approval", label: "Awaiting approval" },
  { key: "pr_created", label: "PR created" },
  { key: "verified", label: "Verified" },
];

const DOT = "flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[10px] font-semibold";

export function FixStatusRail({ status }) {
  const index = Math.max(0, STEPS.findIndex((step) => step.key === status));
  return (
    <ol className="flex flex-wrap items-center gap-x-3 gap-y-2" aria-label="Fix lifecycle">
      {STEPS.map((step, i) => {
        const state = i < index ? "done" : i === index ? "current" : "upcoming";
        return (
          <li
            key={step.key}
            className="flex items-center gap-1.5"
            aria-current={state === "current" ? "step" : undefined}
          >
            <span
              data-testid={state === "done" ? "fix-rail-done" : undefined}
              className={`${DOT} ${
                state === "done"
                  ? "bg-cyan-500/20 text-cyan-300"
                  : state === "current"
                    ? "bg-cyan-500 text-white shadow-md shadow-cyan-500/40"
                    : "bg-gray-700/60 text-gray-400"
              }`}
            >
              {state === "done" ? <CheckIcon className="h-3 w-3" /> : i + 1}
            </span>
            <span
              className={`text-xs ${
                state === "current" ? "text-cyan-300 font-medium" : state === "done" ? "text-gray-300" : "text-gray-500"
              }`}
            >
              {step.label}
            </span>
            {i < STEPS.length - 1 && <span aria-hidden="true" className="h-px w-5 bg-gray-700" />}
          </li>
        );
      })}
    </ol>
  );
}
```

### Step 5.3 — Implement `VerifiedBadge.jsx`

```jsx
import { CheckIcon } from "@heroicons/react/24/outline";
import { motion, useReducedMotion } from "framer-motion";

export function VerifiedBadge({ verification, className = "" }) {
  const reduceMotion = useReducedMotion();
  const total = verification?.total_findings;
  return (
    <div
      role="status"
      className={`relative overflow-hidden rounded-xl border border-cyan-500/40 bg-gradient-to-r from-cyan-500/10 via-transparent to-violet-500/10 p-4 ${className}`}
    >
      <motion.div
        className="flex items-center gap-3"
        initial={reduceMotion ? false : { opacity: 0, y: 6, scale: 0.98 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.35, ease: "easeOut" }}
      >
        <motion.span
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-cyan-400 to-violet-500 text-white shadow-lg shadow-cyan-500/30"
          initial={reduceMotion ? false : { scale: 0.4 }}
          animate={{ scale: 1 }}
          transition={{ type: "spring", stiffness: 260, damping: 18, delay: 0.05 }}
        >
          <CheckIcon className="h-6 w-6" />
        </motion.span>
        <div className="min-w-0">
          <p className="text-sm font-semibold text-white">
            Verified — re-scan no longer detects this finding
          </p>
          <p className="text-xs text-gray-400">
            {total != null
              ? `The fix branch was re-scanned; total findings dropped to ${total}.`
              : "The fix branch was re-scanned and the original check now passes."}
          </p>
        </div>
      </motion.div>
      {!reduceMotion && (
        <motion.span
          aria-hidden="true"
          data-testid="verified-sweep"
          className="pointer-events-none absolute inset-y-0 -left-1/3 w-1/3 bg-gradient-to-r from-transparent via-white/20 to-transparent"
          initial={{ x: "0%" }}
          animate={{ x: "400%" }}
          transition={{ duration: 1.1, ease: "easeInOut", delay: 0.2 }}
        />
      )}
    </div>
  );
}
```

The sweep travels 4× its own width from −⅓ container → exits exactly at the right edge; gated by `useReducedMotion` in code because `MotionConfig reducedMotion="user"` only disables transform *animations at the framer layer* for `initial`/`animate` — the explicit sweep is gated manually per constraint 13.

### Step 5.4 — Verify

Green; lint + prettier.

**Commit:** `feat(ai): add fix status rail and verified badge signature moment`

---

## Task 6 — `FixTriggerCard` + `FixReviewSection` + `FindingDetail` mount

**Files:** `frontend/src/components/reports/FixTriggerCard.jsx`, `frontend/src/components/reports/FixReviewSection.jsx` (both new), `frontend/src/components/reports/FixReviewSection.test.jsx` (new), `frontend/src/pages/FindingDetail.jsx` + `frontend/src/pages/FindingDetail.test.jsx` (modify)

### Step 6.1 — Failing integration tests

`FixReviewSection.test.jsx` (mocks `aiClient` incl. `getAIFeatures`, real `useFixRun` on a test QueryClient — exercises the full chain):

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("../../services/aiClient", () => ({
  autoFixPropose: vi.fn(),
  autoFixApprove: vi.fn(),
  getAIFeatures: vi.fn(),
}));
vi.mock("react-hot-toast", () => ({ default: { success: vi.fn(), error: vi.fn() } }));
vi.mock("react-diff-viewer-continued", () => ({
  default: ({ oldValue, newValue }) => (
    <div data-testid="rdv">
      <pre>{oldValue}</pre>
      <pre>{newValue}</pre>
    </div>
  ),
}));

import { autoFixPropose, autoFixApprove, getAIFeatures } from "../../services/aiClient";
import { useFixRun } from "../../hooks/useFixRun";
import { FixTriggerCard } from "./FixTriggerCard";
import { FixReviewSection } from "./FixReviewSection";

const AWAITING = {
  status: "awaiting_approval",
  finding_id: "f-1",
  file_path: "src/app.py",
  diff: "@@ -1,1 +1,1 @@\n-old line\n+new line",
  gate_failures: [],
  model_used: "groq/openai/gpt-oss-120b",
};

function Harness({ findingId = "f-1" }) {
  const fix = useFixRun({ scanId: "s1", findingId });
  return (
    <>
      <FixTriggerCard fix={fix} scanId="s1" findingId={findingId} />
      <FixReviewSection fix={fix} scanId="s1" findingId={findingId} filePath="src/app.py" />
    </>
  );
}

function renderHarness(props) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <Harness {...props} />
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  getAIFeatures.mockResolvedValue({ auto_fix_requires_approval: true });
});

describe("fix-PR flow", () => {
  it("is hidden until activity, then proposes and renders the diff", async () => {
    const user = userEvent.setup();
    autoFixPropose.mockResolvedValue(AWAITING);
    renderHarness();

    expect(screen.queryByText("Fix-PR review")).toBeNull();
    await user.click(await screen.findByRole("button", { name: /Propose fix/ }));

    expect(autoFixPropose).toHaveBeenCalledWith({ scanId: "s1", findingId: "f-1" });
    await screen.findByText("Fix-PR review");
    expect(screen.getByTestId("rdv").textContent).toContain("new line");
    expect(screen.getByRole("button", { name: /Approve & open PR/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject" })).toBeInTheDocument();
    expect(screen.getByText(/groq\/openai\/gpt-oss-120b/)).toBeInTheDocument();
  });

  it("requires typing APPROVE before approving, then shows the verified badge", async () => {
    const user = userEvent.setup();
    autoFixPropose.mockResolvedValue(AWAITING);
    autoFixApprove.mockResolvedValue({
      ...AWAITING,
      status: "verified",
      pr_url: "https://x/pull/9",
      pr_number: 9,
      branch: "onyx-fix/app-py-1",
      verification: { verified: true, remaining: [], total_findings: 1 },
    });
    renderHarness();

    await user.click(await screen.findByRole("button", { name: /Propose fix/ }));
    await user.click(await screen.findByRole("button", { name: /Approve & open PR/ }));

    const dialog = await screen.findByRole("dialog");
    const confirm = screen.getByRole("button", { name: "Open pull request" });
    expect(confirm).toBeDisabled();
    await user.type(screen.getByRole("textbox"), "APPROVE");
    expect(confirm).toBeEnabled();
    await user.click(confirm);

    expect(autoFixApprove).toHaveBeenCalledWith({ scanId: "s1", findingId: "f-1" });
    await screen.findByRole("status", {}, { timeout: 3000 });
    expect(screen.getByText(/Verified — re-scan no longer detects/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /PR #9/ })).toHaveAttribute("href", "https://x/pull/9");
    void dialog;
  });

  it("renders a race notice with no retry when approve loses the pending claim", async () => {
    const user = userEvent.setup();
    autoFixPropose.mockResolvedValue(AWAITING);
    autoFixApprove.mockRejectedValue({ response: { status: 400, data: { detail: "No pending fix for finding f-1" } } });
    renderHarness();

    await user.click(await screen.findByRole("button", { name: /Propose fix/ }));
    await user.click(await screen.findByRole("button", { name: /Approve & open PR/ }));
    await user.click(screen.getByRole("button", { name: "Open pull request" }));

    await screen.findByText("Already handled elsewhere");
    expect(screen.queryByRole("button", { name: /Propose again/ })).toBeNull();
  });

  it("shows gate/agent 400s inline with a propose-again retry", async () => {
    const user = userEvent.setup();
    autoFixPropose.mockRejectedValue({
      response: { status: 400, data: { detail: "Fix agent produced a patch over the 50-line cap" } },
    });
    renderHarness();

    await user.click(await screen.findByRole("button", { name: /Propose fix/ }));
    await screen.findByText("Auto-fix could not run");
    expect(screen.getByText(/50-line cap/)).toBeInTheDocument();

    autoFixPropose.mockResolvedValue(AWAITING);
    await user.click(screen.getByRole("button", { name: /Propose again/ }));
    await screen.findByText("Fix-PR review");
  });

  it("explains dry-run mode and disables apply", async () => {
    const user = userEvent.setup();
    autoFixPropose.mockResolvedValue({ ...AWAITING, status: "dry_run" });
    renderHarness();

    await user.click(await screen.findByRole("button", { name: /Propose fix/ }));
    await screen.findByText(/Dry-run mode/);
    expect(screen.getByRole("button", { name: "Apply fix" })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Propose again/ })).toBeEnabled();
  });

  it("not-verified re-scan shows a warning with remaining findings", async () => {
    const user = userEvent.setup();
    autoFixPropose.mockResolvedValue(AWAITING);
    autoFixApprove.mockResolvedValue({
      ...AWAITING,
      status: "pr_created",
      pr_url: "https://x/pull/7",
      pr_number: 7,
      verification: { verified: false, remaining: ["B608 at src/app.py"], total_findings: 4 },
    });
    renderHarness();

    await user.click(await screen.findByRole("button", { name: /Propose fix/ }));
    await user.click(await screen.findByRole("button", { name: /Approve & open PR/ }));
    await user.click(screen.getByRole("button", { name: "Open pull request" }));

    await screen.findByText("Not verified by re-scan");
    expect(screen.getByText(/B608 at src\/app\.py/)).toBeInTheDocument();
  });

  it("rejects client-side after confirmation", async () => {
    const user = userEvent.setup();
    autoFixPropose.mockResolvedValue(AWAITING);
    renderHarness();

    await user.click(await screen.findByRole("button", { name: /Propose fix/ }));
    await user.click(await screen.findByRole("button", { name: "Reject" }));
    await user.click(screen.getByRole("button", { name: "Reject proposal" }));

    await waitFor(() => expect(screen.queryByText("Fix-PR review")).toBeNull());
    expect(autoFixApprove).not.toHaveBeenCalled();
  });

  it("goes explain-mode when the approval flow is disabled", async () => {
    getAIFeatures.mockResolvedValue({ auto_fix_requires_approval: false });
    renderHarness();
    const button = await screen.findByRole("button", { name: /Propose fix/ });
    await waitFor(() => expect(button).toBeDisabled());
    expect(screen.getByText(/Approval flow disabled/)).toBeInTheDocument();
  });

  it("confirms a stale-base 400 says re-propose", async () => {
    const user = userEvent.setup();
    autoFixPropose.mockResolvedValue(AWAITING);
    autoFixApprove.mockRejectedValue({
      response: { status: 400, data: { detail: "Base branch advanced since the fix was proposed — re-run auto-fix" } },
    });
    renderHarness();

    await user.click(await screen.findByRole("button", { name: /Propose fix/ }));
    await user.click(await screen.findByRole("button", { name: /Approve & open PR/ }));
    await user.click(screen.getByRole("button", { name: "Open pull request" }));

    await screen.findByText("Auto-fix could not run");
    expect(screen.getByText(/re-run auto-fix/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Propose again/ })).toBeInTheDocument();
  });
});
```

`FindingDetail.test.jsx` — extend the existing `aiClient`/`api` mock factory with `autoFixPropose`, `autoFixApprove`, `getAIFeatures` (mock hygiene: factory must export every named import the real module graph uses), then add:

1. Fix-PR card renders on the rail and section stays hidden until clicked.
2. Navigating `qa-f-001` → `qa-f-002` (canned awaiting run on f-1) → no auto-run for f-2, `Propose fix` reset (mirrors the Phase 3 `08fb695` regression test).

### Step 6.2 — Implement `FixTriggerCard.jsx`

```jsx
import { SparklesIcon } from "@heroicons/react/24/outline";
import { Badge, Button } from "../ui/StyleComponents";
import { useAIFeatures } from "../../hooks/useAIFeatures";

const STATUS_BADGES = {
  dry_run: { variant: "info", label: "Dry run" },
  awaiting_approval: { variant: "info", label: "Awaiting approval" },
  pr_created: { variant: "success", label: "PR opened" },
  verified: { variant: "success", label: "Verified" },
};

const EXPLAIN_COPY =
  "Approval flow disabled (AUTO_FIX_REQUIRES_APPROVAL=false) — auto-fix is unavailable without review.";

export function FixTriggerCard({ fix, scanId, findingId }) {
  const { data: features } = useAIFeatures();
  const approvalRequired = features?.auto_fix_requires_approval !== false;
  const badge = fix.run ? STATUS_BADGES[fix.run.status] : null;

  return (
    <div className="bg-gray-800/40 backdrop-blur-sm border border-gray-700/50 rounded-xl p-4">
      <div className="flex items-center justify-between gap-2 mb-1">
        <h2 className="text-sm font-semibold text-white">Fix-PR</h2>
        {badge && <Badge variant={badge.variant}>{badge.label}</Badge>}
        {!badge && fix.error && <Badge variant="danger">Last attempt failed</Badge>}
      </div>
      <p className="text-xs text-gray-500 mb-3">
        Generate a patch with the fix agent, review the diff, then approve the pull request.
      </p>
      <Button
        size="sm"
        className="w-full"
        isLoading={fix.isProposing}
        disabled={!approvalRequired}
        title={!approvalRequired ? EXPLAIN_COPY : undefined}
        leftIcon={<SparklesIcon className="w-4 h-4" />}
        onClick={() => fix.propose({ scanId, findingId })}
      >
        {fix.isProposing ? "Generating fix..." : fix.run ? "Propose again" : "Propose fix"}
      </Button>
      {!approvalRequired && <p className="text-xs text-gray-500 mt-2">{EXPLAIN_COPY}</p>}
    </div>
  );
}
```

(`Button` hides children under `isLoading` and shows the spinner — the ternary label is a no-op guard for a11y-first rendering.)

### Step 6.3 — Implement `FixReviewSection.jsx`

```jsx
import { useState } from "react";
import { ArrowTopRightOnSquareIcon } from "@heroicons/react/24/outline";
import { Alert, Button, Card, CardContent, CardHeader, CardTitle, Code, ConfirmDialog } from "../ui/StyleComponents";
import { AIStateBlock } from "../common/AIStateBlock";
import { useAIFeatures } from "../../hooks/useAIFeatures";
import { FixDiffViewer } from "./FixDiffViewer";
import { FixStatusRail } from "./FixStatusRail";
import { VerifiedBadge } from "./VerifiedBadge";

const ERROR_COPY = {
  race: {
    title: "Already handled elsewhere",
    description:
      "This proposal was already approved or replaced in another session. Refresh the finding to see the current state.",
  },
  not_found: {
    title: "Finding no longer available",
    description: "This finding is not part of the report any more.",
  },
  rejected: {
    title: "Auto-fix could not run",
    description: "The fix agent or a safety gate rejected this attempt.",
  },
  server: {
    title: "Auto-fix service error",
    description: "The auto-fix service failed while processing this request.",
  },
  network: {
    title: "Network error",
    description: "Could not reach the auto-fix service. Check your connection and try again.",
  },
};

function PrCard({ run }) {
  if (!run.pr_url && !run.branch) return null;
  return (
    <div className="flex flex-wrap items-center gap-3 text-sm">
      {run.pr_url && (
        <a
          href={run.pr_url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 text-cyan-400 hover:text-cyan-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 rounded"
        >
          PR #{run.pr_number ?? "open"}
          <ArrowTopRightOnSquareIcon className="w-4 h-4" />
        </a>
      )}
      {run.branch && <Code inline>{run.branch}</Code>}
    </div>
  );
}

function VerificationNotice({ verification }) {
  if (!verification || verification.verified === true) return null;
  if (verification.verified === false) {
    return (
      <Alert variant="warning" title="Not verified by re-scan">
        The re-scan still detects this finding on the fix branch.
        {Array.isArray(verification.remaining) && verification.remaining.length > 0 && (
          <span className="block mt-1 font-mono text-xs opacity-75">
            {verification.remaining.join(" · ")}
          </span>
        )}
      </Alert>
    );
  }
  return (
    <Alert variant="warning" title="Verification could not run">
      {verification.error || "The re-scan of the fix branch did not complete."}
    </Alert>
  );
}

export function FixReviewSection({ fix, scanId, findingId, filePath }) {
  const { data: features } = useAIFeatures();
  const [dialog, setDialog] = useState(null);
  const approvalRequired = features?.auto_fix_requires_approval !== false;
  const { run, error, isProposing } = fix;

  if (!isProposing && !run && !error) return null;

  const retryable = error && error.kind !== "race" && error.kind !== "not_found";
  const proposeAgain = () => fix.propose({ scanId, findingId });

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <CardTitle>Fix-PR review</CardTitle>
          {run && <FixStatusRail status={run.status} />}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {error && run && (
          <Alert variant="warning" title={ERROR_COPY[error.kind]?.title ?? "Auto-fix failed"}>
            {ERROR_COPY[error.kind]?.description} <span className="block mt-1 font-mono text-xs opacity-75">{error.detail}</span>
          </Alert>
        )}

        {!run && error && (
          <AIStateBlock
            variant="error"
            title={ERROR_COPY[error.kind]?.title ?? "Auto-fix failed"}
            description={ERROR_COPY[error.kind]?.description}
            detail={error.detail}
            onRetry={retryable ? proposeAgain : undefined}
            retryLabel="Propose again"
          />
        )}

        {isProposing && (
          <AIStateBlock
            variant="loading"
            title="Running the fix agent — the repo is cloned and the patch is validated. This can take up to a minute."
          />
        )}

        {run && !isProposing && (
          <>
            {Array.isArray(run.gate_failures) &&
              run.gate_failures.map((failure) => (
                <Alert key={failure} variant="danger" title="Safety gate failure">
                  {failure}
                </Alert>
              ))}

            {run.status === "dry_run" && (
              <Alert variant="info" title="Dry-run mode">
                AUTO_FIX_DRY_RUN is enabled server-side: this patch was generated and gated but nothing was
                persisted, and it cannot be applied from here.
              </Alert>
            )}

            <FixDiffViewer diff={run.diff} />

            {run.status === "awaiting_approval" && approvalRequired && (
              <div className="flex flex-wrap gap-3">
                <Button onClick={() => setDialog("approve")}>Approve & open PR</Button>
                <Button variant="outline" onClick={() => setDialog("reject")}>
                  Reject
                </Button>
              </div>
            )}

            {run.status === "dry_run" && (
              <div className="space-y-2">
                <Button
                  disabled
                  title="Dry-run mode is enabled (AUTO_FIX_DRY_RUN) — the server never applies the patch."
                >
                  Apply fix
                </Button>
                <p className="text-xs text-gray-500">Apply is unavailable while dry-run mode is on.</p>
              </div>
            )}

            {(run.status === "pr_created" || run.status === "verified") && (
              <div className="space-y-3">
                {run.status === "verified" && <VerifiedBadge verification={run.verification} />}
                <PrCard run={run} />
                <VerificationNotice verification={run.verification} />
              </div>
            )}

            {run.model_used && (
              <p className="text-xs text-gray-500 pt-1">🤖 Fix by {run.model_used}</p>
            )}
          </>
        )}
      </CardContent>

      <ConfirmDialog
        isOpen={dialog === "approve"}
        onClose={() => setDialog(null)}
        onConfirm={() => {
          setDialog(null);
          fix.approve({ scanId, findingId });
        }}
        title="Open a pull request?"
        message={`This creates a branch with the patch to ${filePath} and opens a PR. Type APPROVE to confirm.`}
        confirmLabel="Open pull request"
        confirmText="APPROVE"
        requireTypeToConfirm
        variant="primary"
      />
      <ConfirmDialog
        isOpen={dialog === "reject"}
        onClose={() => setDialog(null)}
        onConfirm={() => {
          setDialog(null);
          fix.reject();
        }}
        title="Reject this proposal?"
        message="Nothing is applied to your repository. You can propose a new fix at any time."
        confirmLabel="Reject proposal"
        variant="danger"
      />
    </Card>
  );
}
```

Notes: reject dialog has no type-to-confirm (non-destructive); approve copy references `filePath` (from the finding, not the diff). When `approvalRequired` is false but an awaiting run exists (flag flipped mid-session), Approve/Reject actions hide rather than fire into a disabled flow.

### Step 6.4 — Mount in `FindingDetail.jsx`

Add imports:

```jsx
import { FixTriggerCard } from "../components/reports/FixTriggerCard";
import { FixReviewSection } from "../components/reports/FixReviewSection";
import { useFixRun } from "../hooks/useFixRun";
```

After `useLabelFinding` (line 64, before early returns — hook order is load-safe because it never fetches on mount):

```jsx
const fix = useFixRun({ scanId: report?.scan_id, findingId });
```

Inside `<aside>` after `<InvestigatePanel …/>`:

```jsx
<FixTriggerCard key={`fix:${reportId}:${findingId}`} fix={fix} scanId={report.scan_id} findingId={findingId} />
```

After the closing `</div>` of the main grid (line 185, inside the page container):

```jsx
<FixReviewSection
  key={`fix:${reportId}:${findingId}`}
  fix={fix}
  scanId={report.scan_id}
  findingId={findingId}
  filePath={finding.file_path}
/>
```

`key` on both gives the `08fb695` isolation guarantee (dialog/split/expanded local state cannot leak across findings), while `fix` state itself is cache-keyed by `["fix-run", scanId, findingId]`.

### Step 6.5 — Verify

Component suite green; `cmd /c "npm test"` full suite green; lint + prettier; `cmd /c "npm run build"` exit 0.

**Commit:** `feat(ai): mount fix-PR review flow on finding detail`

---

## Task 7 — Storybook stories

**Files:** `frontend/src/stories/FixStatusRail.stories.jsx`, `frontend/src/stories/FixDiffViewer.stories.jsx`, `frontend/src/stories/VerifiedBadge.stories.jsx` (all new)

### Step 7.1 — Write stories

- `FixStatusRail.stories.jsx` — `title: "AI/FixStatusRail"`; `AwaitingApproval`, `PrCreated`, `Verified`, `DryRun` args.
- `VerifiedBadge.stories.jsx` — `title: "AI/VerifiedBadge"`; `SignatureMoment` (verified true, total 1) and `NoTotal` variant.
- `FixDiffViewer.stories.jsx` — `title: "AI/FixDiffViewer"`; `Typical` (single-hunk SQLi fix) and `Truncated` (15 hunks, maxHunks 12).

Follow the existing story file format in `src/stories/` (default export meta + named stories; no decorators needed beyond the global preview background).

### Step 7.2 — Verify

`cmd /c "npm test"` (stories must not break collection); `cmd /c "npm run build-storybook"` exit 0; lint + prettier.

**Commit:** `feat(storybook): add fix-PR flow stories`

---

## Task 8 — Gates, manual QA, gates doc

**Files:** `docs/superpowers/plans/2026-10-18-ai-surfaces-ux-phase04-gates.md` (new, committed)

### Step 8.1 — Full gates

1. `cmd /c "npm test"` → expect **321+ passed / 47+ files** (303 + new).
2. `cmd /c "npm run lint"` → total problems delta ≤ 0 vs 2907 errors / 10 warnings; every touched file 0 problems.
3. `cmd /c "npm run build"` exit 0.
4. `cmd /c "npm run build-storybook"` exit 0.
5. `backend\.venv\Scripts\python.exe -m pytest tests/ -q` → 719 passed (untouched, confirm only).

### Step 8.2 — Manual QA (Playwright MCP; no repo additions)

Simulate lifecycle via `page.route` fulfill on the two auto-fix endpoints (canned `FixRunResponse`), because the live repo has no `AUTO_FIX_TOKEN`:

1. **Real propose attempt** on `qa-live-check-001` / `qa-f-001` → expect graceful inline error (clone failure → 400/502 detail), console clean, no crash. Record exact behavior.
2. **Canned awaiting_approval** → diff renders (cyan/violet/red), split↔unified toggle, truncation expand on a 15-hunk diff, Approve dialog type-to-confirm (`APPROVE` gate), approve → canned **verified** → badge sweep visible; toast text; PR link `_blank` + `rel`.
3. **Canned pr_created + verification.verified=false** → "Not verified by re-scan" + remaining list.
4. **Race 400** on approve → "Already handled elsewhere", no retry button.
5. **Gate 400** on propose → inline alert + "Propose again".
6. **dry_run canned** → explain alert, Apply disabled, Propose again enabled.
7. **Approval-off** (`getAIFeatures` fulfill `auto_fix_requires_approval:false`) → disabled card + explain copy.
8. **Reject** → confirm → section clears + toast.
9. **Navigation isolation:** propose on f-1 (canned), navigate to f-2 → no auto-run, card reset, no stale section.
10. **Keyboard:** tab to Propose, diff region focusable, dialog focus trap + type-to-confirm keyboard path.
11. **Reduced motion:** `emulateMedia({ reducedMotion: "reduce" })` → badge renders without sweep.
12. Console: 0 unexpected errors across the run.

### Step 8.3 — Independent review

`reviewer` subagent over the diff (`git diff 7c236d8..HEAD --stat` + full diff): correctness vs spec §6 + amendments, regressions, edge cases, a11y, cost control. Resolve important findings before the gates doc is finalized; record verdict + resolution table.

### Step 8.4 — Write + commit gates doc

Mirror the Phase 3 gates doc structure: repo state, gates table, manual QA evidence, review verdict + resolutions, accepted behaviors/limitations (dry-run apply disabled; reject client-side; race detection keyed on 400 detail; no dedicated fix flag).

**Commit:** `docs(qa): record phase 4 gates and manual QA results`

---

## Self-review notes (plan authoring checklist)

- Every task has failing-test-first steps with runnable commands and a single commit; no task crosses into backend or another phase's files.
- Amendments A1–A6 are confined to §6 UI deltas; §8 cross-cutting (a11y, toasts, stories, gates, no Playwright additions) is encoded in constraints 13–16 and T5/T8.
- Cost/state isolation lessons from Phases 0–3 (`refetchInterval` override, per-finding `key`, variables-scoped pending flags, no raw error storage) are explicit constraints 9–12.
- Known open risks: react-diff-viewer-continued jsdom render (T4 smoke-test fallback documented, no silent swap); framer `useReducedMotion` under jsdom returns null → treated as motion-on in tests unless mocked (T5 mocks it).
- Deliberate simplifications (YAGNI): no history UI beyond toasts (state is cached for future UX), `hideLineNumbers` instead of per-hunk offset math, no approve-button re-entry guard beyond dialog close (server claims pending atomically and the race path has a dedicated notice).
