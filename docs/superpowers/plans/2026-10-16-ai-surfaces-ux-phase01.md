# AI Surfaces UX — Plan 1 (Phase 0 Foundations + Phase 1 Chat) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the UX Track's shared AI foundations and the streaming cited-answer chat — the first shippable increment of `docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md`.

**Architecture:** One new backend route (`GET /api/ai/features`) + one additive field on chat citations; frontend gains `aiClient.js` (fetch-based SSE), three hooks (`useSSEStream`, `useConversation`, `useAIFeatures`), two shared state primitives (`AIStateBlock`, `QuotaNotice`), and a rewritten `AIChatPanel` that streams from `/api/ai/chat/stream` and renders live `[[n]]` citation chips opening a CWE side-panel.

**Tech Stack:** Frontend: Vite 5, React 18 (JS only), Tailwind 3, react-query v5, framer-motion, heroicons, vitest 4 + Testing Library 16, Storybook 10. Backend: FastAPI, pytest.

**Spec:** `docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md` (amended 2026-10-16 for the citation `text` field, commit `3513ff2`).

## Global Constraints

- Frontend commands run from `E:\Projects\ONYX\frontend`: `npm run lint` (delta gate, user-approved 2026-10-16: baseline recorded 2026-10-16 = 2955 errors + 10 warnings of pre-existing prettier drift; gates assert delta ≤ 0 vs that baseline AND touched files lint clean — strict 0-errors deferred to a `prettier --write` baseline-reset chore), `npm test -- <path>`, `npm run build`. No bash/rg; PowerShell 5.1; use the Grep tool for content search (recursive `Get-ChildItem` greps time out).
- Backend commands run from `E:\Projects\ONYX\backend`: `& ".venv\Scripts\python.exe" -m pytest tests/<file> -q` (full suite: `tests/ -q`, currently 708 passed). Never `python`, always `.venv` path.
- No `git push`. Commit each task with its exact message below; stage only the task's files (paths prefixed `backend/` when running git from repo root). SDD working files under `.superpowers/` stay uncommitted.
- JS only (no TypeScript). Path aliases (vitest + vite): `@` → `src`, `@services` → `src/services`, `@components` → `src/components`.
- Canonical primitives only in new components: `frontend/src/components/ui/StyleComponents.jsx` (`Button` variants primary/secondary/danger/ghost/outline, sizes sm/md/lg; `Input`; `Card` family; `Badge` variants incl. `info`; `Alert` variants info/success/warning/danger; `Spinner` sizes sm/md/lg/xl; `Skeleton`; `EmptyState`; `Modal` props `{isOpen, onClose, title, children, footer, size}` with focus trap + focus restore). No new raw structural Tailwind containers in new components.
- All new motion respects the global `prefers-reduced-motion` kill-switch (`index.css:596-602`) — use CSS `animate-pulse`/existing classes (media query already neutralizes them) rather than new framer animations in primitives.
- Chat contract (exact): `POST {base}/ai/chat/stream`, body `{scan_id, message, conversation_history: [{role: "user"|"assistant", content}]}` history `.slice(-20)`; SSE frames `data: {json}\n\n` with types `{"type":"delta","text"}` (raw text incl. `[[n]]` markers), `{"type":"error","detail"}` (terminal), `{"type":"done","reply","citations","model_used"}` (reply has `[n]` substituted; unknown markers dropped server-side). Citation dict: `{n, chunk_id, header, source, source_id, cwe_id, text}` (`text` ≤ 1500 chars from Task 1). HTTP errors before stream: 401/403/404/429/422; 429 carries `Retry-After` seconds.
- Features contract (exact keys from Task 2): `investigate_agent_enabled`, `ml_isolation_forest_enabled`, `ml_min_training_scans`, `ml_training_window_days`, `auto_fix_requires_approval`, `ai_rate_limit_rpd`.
- Quality bar (spec): every surface ships loading/empty/error/quota/degraded states; `aria-live` announcements for completed answers only; shortcut/input safety; focus-visible rings `focus-visible:ring-cyan-500` on new focusables; Storybook story + vitest test per new primitive.
- Rate limits are server-side (30/min on chat routes); UI does not reimplement limits — it reacts to 429 `Retry-After`.

## File Structure

**Backend (Tasks 1-2):**
- Create: `backend/routes/ai_features.py` (features endpoint) · `backend/tests/test_ai_features.py`
- Modify: `backend/services/ai/chat_grounding.py` (citation `text` field) · `backend/tests/test_chat_grounding.py` · `backend/app.py` (mount router)

**Frontend (Tasks 3-8):**
- Create: `src/services/aiClient.js` + `aiClient.test.js` · `src/hooks/useSSEStream.js` + `useSSEStream.test.jsx` · `src/hooks/useConversation.js` + `useConversation.test.jsx` · `src/hooks/useAIFeatures.js` + `useAIFeatures.test.jsx` · `src/components/common/AIStateBlock.jsx` + test + story · `src/components/common/QuotaNotice.jsx` + test + story · `src/components/reports/MessageContent.jsx` (+test in Task 8) · `src/components/reports/CitationChip.jsx` + test + story · `src/components/reports/CitationPanel.jsx` + test
- Modify: `src/services/api.js` (export `API_BASE_URL`) · `src/components/reports/AIChatPanel.jsx` (full rewrite Tasks 7-8)

---

### Task 1: Backend — citation `text` field

**Files:**
- Modify: `backend/services/ai/chat_grounding.py:42-66` (`extract_citations`)
- Test: `backend/tests/test_chat_grounding.py` (append)

**Interfaces:**
- Consumes: existing `extract_citations(answer, chunks) -> (reply, citations)`; chunks carry `"text"`.
- Produces: each citation dict gains `"text": str` — whitespace-normalized single spaces, capped at **1500 chars**. Existing keys (`n, chunk_id, header, source, source_id, cwe_id`) unchanged. Frontend Task 8 renders `citation.text` in `CitationPanel`.

- [ ] **Step 1: Write the failing test** — append to `backend/tests/test_chat_grounding.py`:

```python
def test_extract_citations_includes_capped_normalized_text():
    long_text = "word " * 600  # 3000 chars
    answer, citations = extract_citations("Fixed [[1]] now.", [_chunk(1, text=long_text)])
    assert [c["n"] for c in citations] == [1]
    text = citations[0]["text"]
    assert len(text) <= 1500
    assert "  " not in text
    assert text.startswith("word word")


def test_extract_citations_text_empty_when_chunk_has_none():
    chunk = _chunk(1)
    chunk.pop("text")
    _, citations = extract_citations("See [[1]].", [chunk])
    assert citations[0]["text"] == ""
```

- [ ] **Step 2: Run tests to verify they fail**

Run (workdir `E:\Projects\ONYX\backend`): `& ".venv\Scripts\python.exe" -m pytest tests/test_chat_grounding.py -q`
Expected: FAIL — `KeyError: 'text'` (new assertions reference `citations[0]["text"]`, which does not exist yet).

- [ ] **Step 3: Implement** — in `extract_citations`, inside the `if 0 <= idx < len(chunks):` branch, add `"text"` to the dict (after `cwe_id`):

```python
                citations.append({
                    "n": n,
                    "chunk_id": chunk.get("chunk_id"),
                    "header": chunk.get("header"),
                    "source": chunk.get("source"),
                    "source_id": chunk.get("source_id"),
                    "cwe_id": chunk.get("cwe_id"),
                    "text": " ".join(str(chunk.get("text") or "").split())[:1500],
                })
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `& ".venv\Scripts\python.exe" -m pytest tests/test_chat_grounding.py -q`
Expected: PASS (all, including the 6 pre-existing tests — they assert per-key, not dict equality).

- [ ] **Step 5: Run the chat route tests for regressions**

Run: `& ".venv\Scripts\python.exe" -m pytest tests/test_chat_grounding.py tests/test_chat_gateway.py tests/test_chat_stream.py -q`
Expected: PASS (citation dict growth is additive).

- [ ] **Step 6: Commit**

```powershell
git add backend/services/ai/chat_grounding.py backend/tests/test_chat_grounding.py
git commit -m "feat: citation text field for UX side-panel"
```

---

### Task 2: Backend — `GET /api/ai/features`

**Files:**
- Create: `backend/routes/ai_features.py`
- Modify: `backend/app.py` (import + `include_router` next to the other AI routers)
- Test: `backend/tests/test_ai_features.py`

**Interfaces:**
- Consumes: `config.settings` flags; `routes.dependencies.get_current_user`.
- Produces: `GET /api/ai/features` → 200 JSON `{"investigate_agent_enabled": bool, "ml_isolation_forest_enabled": bool, "ml_min_training_scans": int, "ml_training_window_days": int, "auto_fix_requires_approval": bool, "ai_rate_limit_rpd": int}` (authed, any role). Frontend Task 3 `getAIFeatures()` consumes this verbatim.

- [ ] **Step 1: Write the failing test** — create `backend/tests/test_ai_features.py`:

```python
"""AI feature-flag discovery endpoint (UX Track Phase 0)."""
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app import app
from config import settings
from models.user import User, UserRole
from routes.dependencies import get_current_user


def _setup_client(role=UserRole.DEVELOPER):
    app.dependency_overrides.clear()
    user = MagicMock(spec=User)
    user.id = "user-test-123"
    user.user_id = "user-test-123"
    user.email = "test@example.com"
    user.role = role

    async def _override():
        return user

    app.dependency_overrides[get_current_user] = _override
    return TestClient(app)


def test_features_returns_contract():
    client = _setup_client()
    try:
        resp = client.get("/api/ai/features")
        assert resp.status_code == 200
        data = resp.json()
        assert set(data) == {
            "investigate_agent_enabled",
            "ml_isolation_forest_enabled",
            "ml_min_training_scans",
            "ml_training_window_days",
            "auto_fix_requires_approval",
            "ai_rate_limit_rpd",
        }
        assert data["investigate_agent_enabled"] == settings.investigate_agent_enabled
        assert data["ml_isolation_forest_enabled"] == settings.ml_isolation_forest_enabled
        assert data["ml_min_training_scans"] == settings.ml_min_training_scans
        assert data["ml_training_window_days"] == settings.ml_training_window_days
        assert data["auto_fix_requires_approval"] == settings.auto_fix_requires_approval
        assert data["ai_rate_limit_rpd"] == settings.ai_rate_limit_rpd
    finally:
        app.dependency_overrides.clear()


def test_features_requires_auth():
    app.dependency_overrides.clear()
    try:
        resp = TestClient(app).get("/api/ai/features")
        assert resp.status_code == 401
    finally:
        app.dependency_overrides.clear()
```

- [ ] **Step 2: Run test to verify it fails**

Run (workdir `E:\Projects\ONYX\backend`): `& ".venv\Scripts\python.exe" -m pytest tests/test_ai_features.py -q`
Expected: FAIL — 404 (`Not Found`) on `/api/ai/features`.

- [ ] **Step 3: Implement the route** — create `backend/routes/ai_features.py`:

```python
"""AI feature-flag/config discovery for the frontend (UX Track, spec Phase 0)."""
from fastapi import APIRouter, Depends

from config import settings
from models.user import User
from routes.dependencies import get_current_user

router = APIRouter(prefix="/ai", tags=["AI Features"])


@router.get("/features")
async def ai_features(user: User = Depends(get_current_user)) -> dict:
    return {
        "investigate_agent_enabled": settings.investigate_agent_enabled,
        "ml_isolation_forest_enabled": settings.ml_isolation_forest_enabled,
        "ml_min_training_scans": settings.ml_min_training_scans,
        "ml_training_window_days": settings.ml_training_window_days,
        "auto_fix_requires_approval": settings.auto_fix_requires_approval,
        "ai_rate_limit_rpd": settings.ai_rate_limit_rpd,
    }
```

In `backend/app.py`, next to the existing AI router wiring (after the `ai_investigate_router` include):

```python
from routes.ai_features import router as ai_features_router
```
```python
app.include_router(ai_features_router, prefix="/api")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `& ".venv\Scripts\python.exe" -m pytest tests/test_ai_features.py -q`
Expected: PASS (2 tests).

- [ ] **Step 5: Import smoke + wiring regression**

Run: `& ".venv\Scripts\python.exe" -c "import app"` then `& ".venv\Scripts\python.exe" -m pytest tests/test_investigate_route.py tests/test_ai_chat.py -q`
Expected: smoke exits 0 (webhook-secret warning only); route tests PASS (no route-order interference).

- [ ] **Step 6: Commit**

```powershell
git add backend/routes/ai_features.py backend/tests/test_ai_features.py backend/app.py
git commit -m "feat: AI features discovery endpoint"
```

---

### Task 3: Frontend — `aiClient.js` (SSE streaming + features client)

**Files:**
- Modify: `frontend/src/services/api.js:9` (export `API_BASE_URL`)
- Create: `frontend/src/services/aiClient.js`, `frontend/src/services/aiClient.test.js`

**Interfaces:**
- Consumes: `API_BASE_URL` (exported), `localStorage.access_token`.
- Produces (exact, used by Tasks 4-5):
  - `class AIStreamError extends Error` with fields `{status: number, kind: "rate_limited"|"auth"|"not_found"|"blocked"|"server"|"network"|"stream", retryAfter: number|null}`, `name === "AIStreamError"`.
  - `streamChat({scanId, message, conversationHistory = [], onEvent, signal}) -> Promise<void>` — POSTs `/ai/chat/stream`; calls `onEvent(event)` for each parsed `delta`/`done` frame in order; throws `AIStreamError` on HTTP failure, SSE `error` frame, or stream end without `done`; rethrows `AbortError` untouched.
  - `getAIFeatures() -> Promise<object>` — GETs `/ai/features`, resolves parsed JSON, throws `Error` on `!ok`.

- [ ] **Step 1: Export the base URL** — in `frontend/src/services/api.js:9`, change `const API_BASE_URL =` to `export const API_BASE_URL =`.

- [ ] **Step 2: Write the failing tests** — create `frontend/src/services/aiClient.test.js`:

```js
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { streamChat, getAIFeatures, AIStreamError } from "./aiClient";

const encoder = new TextEncoder();

function fakeResponse({ status = 200, headers = {}, frames = [], splitAt = null }) {
  const chunks = frames.map((f) => encoder.encode(`data: ${JSON.stringify(f)}\n\n`));
  if (splitAt !== null && chunks.length > 0) {
    const whole = chunks[0];
    chunks.splice(0, 1, whole.slice(0, splitAt), whole.slice(splitAt));
  }
  let i = 0;
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => headers[name] ?? null },
    json: async () => ({ detail: headers.detail || "" }),
    body: {
      getReader: () => ({
        read: async () => (i < chunks.length ? { done: false, value: chunks[i++] } : { done: true, value: undefined }),
        releaseLock: () => {},
      }),
    },
  };
}

describe("streamChat", () => {
  beforeEach(() => { vi.restoreAllMocks(); });
  afterEach(() => { vi.unstubAllGlobals(); });

  it("emits delta events then done, in order", async () => {
    const response = fakeResponse({
      frames: [
        { type: "delta", text: "Hel" },
        { type: "delta", text: "lo" },
        { type: "done", reply: "Hello", citations: [], model_used: "m" },
      ],
    });
    const fetchMock = vi.fn().mockResolvedValue(response);
    vi.stubGlobal("fetch", fetchMock);
    const events = [];
    await streamChat({ scanId: "s1", message: "hi", onEvent: (e) => events.push(e) });
    expect(events.map((e) => e.type)).toEqual(["delta", "delta", "done"]);
    expect(events[2].model_used).toBe("m");
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toContain("/ai/chat/stream");
    expect(JSON.parse(init.body)).toEqual({ scan_id: "s1", message: "hi", conversation_history: [] });
  });

  it("parses a frame split across two reads", async () => {
    const response = fakeResponse({
      frames: [{ type: "delta", text: "split-frame" }, { type: "done", reply: "split-frame", citations: [], model_used: "m" }],
      splitAt: 12,
    });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
    const events = [];
    await streamChat({ scanId: "s", message: "x", onEvent: (e) => events.push(e) });
    expect(events).toHaveLength(3); // 2 deltas (chunk 1 split) + done
    expect(events.filter((e) => e.type === "delta").map((e) => e.text).join("")).toBe("split-framesplit-frame");
  });

  it("throws AIStreamError rate_limited with retryAfter from Retry-After", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(fakeResponse({ status: 429, headers: { "Retry-After": "42" } })));
    const err = await streamChat({ scanId: "s", message: "x", onEvent: () => {} }).catch((e) => e);
    expect(err).toBeInstanceOf(AIStreamError);
    expect(err.kind).toBe("rate_limited");
    expect(err.retryAfter).toBe(42);
  });

  it("throws AIStreamError not_found carrying detail", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(fakeResponse({ status: 404, headers: { detail: "Scan not found" } })));
    const err = await streamChat({ scanId: "s", message: "x", onEvent: () => {} }).catch((e) => e);
    expect(err.kind).toBe("not_found");
    expect(err.message).toBe("Scan not found");
  });

  it("throws AIStreamError server on SSE error frame after emitting deltas", async () => {
    const response = fakeResponse({ frames: [{ type: "delta", text: "partial" }, { type: "error", detail: "AI provider error mid-stream." }] });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
    const events = [];
    const err = await streamChat({ scanId: "s", message: "x", onEvent: (e) => events.push(e) }).catch((e) => e);
    expect(events).toEqual([{ type: "delta", text: "partial" }]);
    expect(err).toBeInstanceOf(AIStreamError);
    expect(err.kind).toBe("server");
    expect(err.message).toBe("AI provider error mid-stream.");
  });

  it("throws AIStreamError stream when connection ends without done", async () => {
    const response = fakeResponse({ frames: [{ type: "delta", text: "lost" }] });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
    const err = await streamChat({ scanId: "s", message: "x", onEvent: () => {} }).catch((e) => e);
    expect(err.kind).toBe("stream");
  });

  it("passes AbortError through untouched", async () => {
    const abortError = new Error("aborted");
    abortError.name = "AbortError";
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(abortError));
    const err = await streamChat({ scanId: "s", message: "x", onEvent: () => {} }).catch((e) => e);
    expect(err.name).toBe("AbortError");
  });

  it("slices conversation history to 20", async () => {
    const response = fakeResponse({ frames: [{ type: "done", reply: "r", citations: [], model_used: "m" }] });
    const fetchMock = vi.fn().mockResolvedValue(response);
    vi.stubGlobal("fetch", fetchMock);
    const history = Array.from({ length: 30 }, (_, i) => ({ role: "user", content: `m${i}` }));
    await streamChat({ scanId: "s", message: "x", conversationHistory: history, onEvent: () => {} });
    const body = JSON.parse(fetchMock.mock.calls[0][1].body);
    expect(body.conversation_history).toHaveLength(20);
    expect(body.conversation_history[0].content).toBe("m10");
  });
});

describe("getAIFeatures", () => {
  it("returns parsed JSON on ok", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => ({ investigate_agent_enabled: true }) }));
    await expect(getAIFeatures()).resolves.toEqual({ investigate_agent_enabled: true });
  });

  it("throws on !ok", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 500 }));
    await expect(getAIFeatures()).rejects.toThrow("500");
  });
});
```

- [ ] **Step 3: Run tests to verify they fail**

Run (workdir `E:\Projects\ONYX\frontend`): `npm test -- src/services/aiClient.test.js`
Expected: FAIL — `Failed to resolve import "./aiClient"` (file does not exist).

- [ ] **Step 4: Implement** — create `frontend/src/services/aiClient.js`:

```js
/**
 * AI client (UX Track Phase 0).
 * Non-streaming AI calls stay on the axios instance in ./api (auth refresh, toasts).
 * SSE chat uses fetch directly — EventSource cannot send an Authorization header.
 */
import { API_BASE_URL } from "./api";

export class AIStreamError extends Error {
  constructor(message, { status = 0, kind = "stream", retryAfter = null } = {}) {
    super(message);
    this.name = "AIStreamError";
    this.status = status;
    this.kind = kind;
    this.retryAfter = retryAfter;
  }
}

const authHeaders = () => {
  const token = localStorage.getItem("access_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
};

export async function streamChat({ scanId, message, conversationHistory = [], onEvent, signal }) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}/ai/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({
        scan_id: scanId,
        message,
        conversation_history: conversationHistory.slice(-20),
      }),
      signal,
    });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new AIStreamError("Network error. Please check your connection.", { kind: "network" });
  }

  if (!response.ok) {
    let detail = "";
    try {
      detail = ((await response.json()) || {}).detail || "";
    } catch {
      detail = "";
    }
    if (response.status === 429) {
      const header = response.headers.get("Retry-After");
      throw new AIStreamError("Rate limit exceeded.", {
        status: 429,
        kind: "rate_limited",
        retryAfter: header ? parseInt(header, 10) || null : null,
      });
    }
    if (response.status === 401) {
      throw new AIStreamError("Session expired. Please log in again.", { status: 401, kind: "auth" });
    }
    if (response.status === 404) {
      throw new AIStreamError(detail || "Scan not found or access denied.", { status: 404, kind: "not_found" });
    }
    if (response.status === 400 || response.status === 403) {
      throw new AIStreamError(detail || "Message blocked by safety screening.", { status: response.status, kind: "blocked" });
    }
    throw new AIStreamError(detail || `AI chat service error (${response.status}).`, {
      status: response.status,
      kind: "server",
    });
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let sawDone = false;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const frames = buffer.split("\n\n");
      buffer = frames.pop();
      for (const frame of frames) {
        const dataLine = frame.split("\n").find((line) => line.startsWith("data:"));
        if (!dataLine) continue;
        let event;
        try {
          event = JSON.parse(dataLine.slice(5).trim());
        } catch {
          continue;
        }
        if (event.type === "error") {
          throw new AIStreamError(event.detail || "AI provider error mid-stream.", { kind: "server" });
        }
        if (event.type === "done") sawDone = true;
        onEvent(event);
      }
    }
  } finally {
    reader.releaseLock?.();
  }
  if (!sawDone) {
    throw new AIStreamError("Connection lost mid-stream.", { kind: "stream" });
  }
}

export async function getAIFeatures() {
  const response = await fetch(`${API_BASE_URL}/ai/features`, { headers: authHeaders() });
  if (!response.ok) throw new Error(`AI features request failed (${response.status})`);
  return response.json();
}
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `npm test -- src/services/aiClient.test.js`
Expected: PASS (10 tests).

- [ ] **Step 6: Lint the touched files + commit**

Run: `npm run lint` — Expected: delta ≤ 0 vs baseline (2955 errors/10 warnings), no new problems in touched files.

```powershell
git add frontend/src/services/api.js frontend/src/services/aiClient.js frontend/src/services/aiClient.test.js
git commit -m "feat: aiClient SSE streaming + features client"
```

---

### Task 4: Frontend — `useSSEStream` hook

**Files:**
- Create: `frontend/src/hooks/useSSEStream.js`, `frontend/src/hooks/useSSEStream.test.jsx`

**Interfaces:**
- Consumes: `streamChat`, `AIStreamError` from `services/aiClient`.
- Produces (exact, used by Task 7): `useSSEStream() -> {status, error, send, abort}` where
  - `status`: `"idle" | "connecting" | "streaming" | "done" | "error" | "rate_limited"`
  - `send({scanId, message, history, onEvent}) -> Promise<{status: "done"|"aborted"|"error"|"rate_limited", error: AIStreamError|null}>` — `status` state machine advances (connecting → streaming on first frame → done/error/rate_limited); on `AbortError` resolves `{status:"aborted"}` and sets state `done`.
  - `abort()` — aborts the in-flight stream (no-op if idle).

- [ ] **Step 1: Write the failing test** — create `frontend/src/hooks/useSSEStream.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderHook, act } from "@testing-library/react";

vi.mock("@services/aiClient", async (importOriginal) => {
  const actual = await importOriginal();
  return { ...actual, streamChat: vi.fn() };
});

const { streamChat, AIStreamError } = await import("@services/aiClient");
import { useSSEStream } from "./useSSEStream";

describe("useSSEStream", () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(() => vi.unstubAllGlobals());

  it("walks idle → connecting → streaming → done and forwards events", async () => {
    const statuses = [];
    streamChat.mockImplementation(async ({ onEvent }) => {
      statuses.push("during-send");
      onEvent({ type: "delta", text: "a" });
      onEvent({ type: "done", reply: "a", citations: [], model_used: "m" });
    });
    const { result } = renderHook(() => useSSEStream());
    expect(result.current.status).toBe("idle");

    const seen = [];
    let outcome;
    await act(async () => {
      outcome = await result.current.send({ scanId: "s", message: "x", history: [], onEvent: (e) => seen.push(e.type) });
    });

    expect(result.current.status).toBe("done");
    expect(outcome).toEqual({ status: "done", error: null });
    expect(seen).toEqual(["delta", "done"]);
  });

  it("sets rate_limited with retryAfter on 429", async () => {
    const err = new AIStreamError("Rate limit exceeded.", { status: 429, kind: "rate_limited", retryAfter: 30 });
    streamChat.mockRejectedValue(err);
    const { result } = renderHook(() => useSSEStream());
    let outcome;
    await act(async () => {
      outcome = await result.current.send({ scanId: "s", message: "x", history: [], onEvent: () => {} });
    });
    expect(outcome.status).toBe("rate_limited");
    expect(outcome.error.retryAfter).toBe(30);
    expect(result.current.status).toBe("rate_limited");
  });

  it("sets error state on other failures", async () => {
    streamChat.mockRejectedValue(new AIStreamError("boom", { kind: "server" }));
    const { result } = renderHook(() => useSSEStream());
    let outcome;
    await act(async () => {
      outcome = await result.current.send({ scanId: "s", message: "x", history: [], onEvent: () => {} });
    });
    expect(outcome.status).toBe("error");
    expect(result.current.status).toBe("error");
    expect(result.current.error.message).toBe("boom");
  });

  it("abort() resolves outcome aborted and lands on done", async () => {
    let rejectStream;
    streamChat.mockImplementation(({ signal }) => new Promise((resolve, reject) => {
      rejectStream = reject;
      signal.addEventListener("abort", () => {
        const e = new Error("aborted");
        e.name = "AbortError";
        reject(e);
      });
    }));
    const { result } = renderHook(() => useSSEStream());
    let outcome;
    await act(async () => {
      const p = result.current.send({ scanId: "s", message: "x", history: [], onEvent: () => {} });
      result.current.abort();
      outcome = await p;
    });
    expect(outcome).toEqual({ status: "aborted", error: null });
    expect(result.current.status).toBe("done");
    expect(rejectStream).toBeDefined();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run (workdir `E:\Projects\ONYX\frontend`): `npm test -- src/hooks/useSSEStream.test.jsx`
Expected: FAIL — `Failed to resolve import "./useSSEStream"`.

- [ ] **Step 3: Implement** — create `frontend/src/hooks/useSSEStream.js`:

```js
import { useCallback, useRef, useState } from "react";
import { streamChat, AIStreamError } from "../services/aiClient";

export function useSSEStream() {
  const [status, setStatus] = useState("idle");
  const [error, setError] = useState(null);
  const controllerRef = useRef(null);

  const send = useCallback(async ({ scanId, message, history, onEvent }) => {
    const controller = new AbortController();
    controllerRef.current = controller;
    setError(null);
    setStatus("connecting");
    let sawFrame = false;
    try {
      await streamChat({
        scanId,
        message,
        conversationHistory: history,
        signal: controller.signal,
        onEvent: (event) => {
          if (!sawFrame) {
            sawFrame = true;
            setStatus("streaming");
          }
          onEvent(event);
        },
      });
      setStatus("done");
      return { status: "done", error: null };
    } catch (err) {
      if (err.name === "AbortError") {
        setStatus("done");
        return { status: "aborted", error: null };
      }
      setError(err);
      if (err instanceof AIStreamError && err.kind === "rate_limited") {
        setStatus("rate_limited");
        return { status: "rate_limited", error: err };
      }
      setStatus("error");
      return { status: "error", error: err };
    } finally {
      controllerRef.current = null;
    }
  }, []);

  const abort = useCallback(() => {
    controllerRef.current?.abort();
  }, []);

  return { status, error, send, abort };
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `npm test -- src/hooks/useSSEStream.test.jsx`
Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```powershell
git add frontend/src/hooks/useSSEStream.js frontend/src/hooks/useSSEStream.test.jsx
git commit -m "feat: useSSEStream hook"
```

---

### Task 5: Frontend — `useConversation` + `useAIFeatures` hooks

**Files:**
- Create: `frontend/src/hooks/useConversation.js`, `frontend/src/hooks/useConversation.test.jsx`, `frontend/src/hooks/useAIFeatures.js`, `frontend/src/hooks/useAIFeatures.test.jsx`

**Interfaces:**
- Consumes: `getAIFeatures` from `services/aiClient`; react-query `useQuery`.
- Produces (exact, used by Task 7):
  - `useConversation(scanId) -> {messages, pushUser, beginAssistant, appendDelta, finishAssistant, settleAssistant, failAssistant, removeMessage, getMessage, clear}`.
    - Message shapes: user `{role:"user", content}` (auto-id added); assistant `{id, role:"assistant", streaming, text, content?, citations, model, isError?, partial?}`.
    - `beginAssistant() -> id` (number). `appendDelta(id, text)` appends to `text`. `finishAssistant(id, {reply, citations, model_used})` sets `{streaming:false, text:reply, content:reply, citations, model:model_used}` only when still streaming (idempotent). `settleAssistant(id)` keeps partial `text` into `content`, sets `{streaming:false, partial:true}` only when streaming (idempotent). `failAssistant(id, detail)` sets `{streaming:false, isError:true, content:detail}`. Store is module-level keyed by `scanId` (survives remount within a session, clears on reload).
  - `useAIFeatures() -> {data, isLoading, isError, refetch}` — react-query key `["ai-features"]`, `staleTime: 5*60*1000`.

- [ ] **Step 1: Write failing tests** — create `frontend/src/hooks/useConversation.test.jsx`:

```jsx
import { describe, it, expect, vi } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useConversation } from "./useConversation";

describe("useConversation", () => {
  it("streams a message end-to-end and isolates stores per scan", () => {
    const { result } = renderHook(() => useConversation("scan-A"));
    const { result: other } = renderHook(() => useConversation("scan-B"));

    act(() => result.current.pushUser("hello"));
    let id;
    act(() => { id = result.current.beginAssistant(); });
    act(() => result.current.appendDelta(id, "wor"));
    act(() => result.current.appendDelta(id, "ld"));

    expect(result.current.messages).toHaveLength(2);
    expect(result.current.messages[1]).toMatchObject({ streaming: true, text: "world" });
    expect(other.current.messages).toHaveLength(0);

    act(() => result.current.finishAssistant(id, { reply: "world", citations: [{ n: 1 }], model_used: "m" }));
    expect(result.current.messages[1]).toMatchObject({ streaming: false, content: "world", model: "m" });
    expect(result.current.messages[1].citations).toEqual([{ n: 1 }]);
  });

  it("settleAssistant keeps partial text and is idempotent", () => {
    const { result } = renderHook(() => useConversation("scan-partial"));
    let id;
    act(() => { id = result.current.beginAssistant(); });
    act(() => result.current.appendDelta(id, "half an answer"));
    act(() => result.current.settleAssistant(id));
    act(() => result.current.settleAssistant(id));
    const msg = result.current.getMessage(id);
    expect(msg).toMatchObject({ streaming: false, partial: true, content: "half an answer" });
  });

  it("finishAssistant after settle does not clobber", () => {
    const { result } = renderHook(() => useConversation("scan-race"));
    let id;
    act(() => { id = result.current.beginAssistant(); });
    act(() => result.current.settleAssistant(id));
    act(() => result.current.finishAssistant(id, { reply: "full", citations: [], model_used: "m" }));
    expect(result.current.getMessage(id).content).toBeUndefined();
  });

  it("failAssistant marks error; removeMessage drops; clear empties", () => {
    const { result } = renderHook(() => useConversation("scan-fail"));
    act(() => result.current.pushUser("q"));
    let id;
    act(() => { id = result.current.beginAssistant(); });
    act(() => result.current.failAssistant(id, "boom"));
    expect(result.current.getMessage(id)).toMatchObject({ isError: true, content: "boom", streaming: false });
    act(() => result.current.removeMessage(id));
    expect(result.current.messages).toHaveLength(1);
    act(() => result.current.clear());
    expect(result.current.messages).toHaveLength(0);
  });
});
```

Create `frontend/src/hooks/useAIFeatures.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("@services/aiClient", async (importOriginal) => {
  const actual = await importOriginal();
  return { ...actual, getAIFeatures: vi.fn() };
});

const { getAIFeatures } = await import("@services/aiClient");
import { useAIFeatures } from "./useAIFeatures";

function wrapper({ children }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

describe("useAIFeatures", () => {
  beforeEach(() => vi.clearAllMocks());

  it("resolves flags from getAIFeatures", async () => {
    getAIFeatures.mockResolvedValue({ investigate_agent_enabled: true, ml_isolation_forest_enabled: false });
    const { result } = renderHook(() => useAIFeatures(), { wrapper });
    await waitFor(() => expect(result.current.data).toEqual({ investigate_agent_enabled: true, ml_isolation_forest_enabled: false }));
    expect(result.current.isError).toBe(false);
  });

  it("surfaces fetch failure as isError", async () => {
    getAIFeatures.mockRejectedValue(new Error("features request failed (500)"));
    const { result } = renderHook(() => useAIFeatures(), { wrapper });
    await waitFor(() => expect(result.current.isError).toBe(true));
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run (workdir `E:\Projects\ONYX\frontend`): `npm test -- src/hooks/useConversation.test.jsx src/hooks/useAIFeatures.test.jsx`
Expected: FAIL — imports of `./useConversation` / `./useAIFeatures` unresolvable.

- [ ] **Step 3: Implement** — create `frontend/src/hooks/useConversation.js`:

```js
import { useCallback, useSyncExternalStore } from "react";

const stores = new Map();
let seq = 0;

function getStore(scanId) {
  if (!stores.has(scanId)) {
    stores.set(scanId, { messages: [], listeners: new Set() });
  }
  return stores.get(scanId);
}

function notify(store) {
  store.listeners.forEach((listener) => listener());
}

export function useConversation(scanId) {
  const store = getStore(scanId);

  const subscribe = useCallback((listener) => {
    store.listeners.add(listener);
    return () => store.listeners.delete(listener);
  }, [store]);
  const getSnapshot = useCallback(() => store.messages, [store]);
  const messages = useSyncExternalStore(subscribe, getSnapshot);

  const update = useCallback((fn) => {
    store.messages = fn(store.messages);
    notify(store);
  }, [store]);

  const mapMessage = useCallback((id, patch) => {
    update((list) => list.map((m) => (m.id === id ? { ...m, ...patch(m) } : m)));
  }, [update]);

  return {
    messages,
    pushUser: (content) => {
      seq += 1;
      update((list) => [...list, { id: `u-${seq}`, role: "user", content }]);
    },
    beginAssistant: () => {
      seq += 1;
      const id = seq;
      update((list) => [...list, { id, role: "assistant", streaming: true, text: "", citations: null, model: null, isError: false }]);
      return id;
    },
    appendDelta: (id, text) => mapMessage(id, (m) => ({ text: m.text + text })),
    finishAssistant: (id, { reply, citations, model_used }) =>
      mapMessage(id, (m) =>
        m.streaming ? { streaming: false, text: reply, content: reply, citations, model: model_used } : m
      ),
    settleAssistant: (id) =>
      mapMessage(id, (m) => (m.streaming ? { streaming: false, content: m.text, partial: true } : m)),
    failAssistant: (id, detail) =>
      mapMessage(id, () => ({ streaming: false, isError: true, content: detail })),
    removeMessage: (id) => update((list) => list.filter((m) => m.id !== id)),
    getMessage: (id) => store.messages.find((m) => m.id === id),
    clear: () => update(() => []),
  };
}
```

Create `frontend/src/hooks/useAIFeatures.js`:

```js
import { useQuery } from "@tanstack/react-query";
import { getAIFeatures } from "../services/aiClient";

export function useAIFeatures() {
  return useQuery({
    queryKey: ["ai-features"],
    queryFn: getAIFeatures,
    staleTime: 5 * 60 * 1000,
  });
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `npm test -- src/hooks/useConversation.test.jsx src/hooks/useAIFeatures.test.jsx`
Expected: PASS (6 tests).

- [ ] **Step 5: Commit**

```powershell
git add frontend/src/hooks/useConversation.js frontend/src/hooks/useConversation.test.jsx frontend/src/hooks/useAIFeatures.js frontend/src/hooks/useAIFeatures.test.jsx
git commit -m "feat: conversation store + feature flags hooks"
```

---

### Task 6: Frontend — `AIStateBlock` + `QuotaNotice` primitives

**Files:**
- Create: `frontend/src/components/common/AIStateBlock.jsx`, `frontend/src/components/common/AIStateBlock.test.jsx`, `frontend/src/stories/AIStateBlock.stories.jsx`
- Create: `frontend/src/components/common/QuotaNotice.jsx`, `frontend/src/components/common/QuotaNotice.test.jsx`, `frontend/src/stories/QuotaNotice.stories.jsx`

**Interfaces:**
- Consumes: `Alert, Button, Spinner, Skeleton, EmptyState` from `components/ui/StyleComponents`.
- Produces (exact, used by Task 7+):
  - `<AIStateBlock variant="loading|empty|error|degraded|rate_limited|disabled" title? description? detail? onRetry? retryLabel? quotaRetryAfter? onQuotaRetry? />` — `loading` has `role="status" aria-live="polite"`; `error` has `role="alert"` and renders retry `Button` when `onRetry` given; `degraded`/`disabled` are `Alert` variants warning/info; `rate_limited` renders a `QuotaNotice` fed by `quotaRetryAfter`/`onQuotaRetry` (interface-summary reconciliation 2026-10-16 after Task 6 review; matches Step 3 code + RateLimited story).
  - `<QuotaNotice retryAfter={number|null} onRetry? />` — counts down whole seconds from `retryAfter` to 0, then offers `onRetry` button; `retryAfter=null` → indeterminate copy. Announces via `role="status"`.

- [ ] **Step 1: Write failing tests** — create `frontend/src/components/common/AIStateBlock.test.jsx`:

```jsx
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AIStateBlock } from "./AIStateBlock";

describe("AIStateBlock", () => {
  it("loading renders polite status region with title", () => {
    render(<AIStateBlock variant="loading" title="Analyzing scan data..." />);
    const region = screen.getByRole("status");
    expect(region).toHaveAttribute("aria-live", "polite");
    expect(screen.getByText("Analyzing scan data...")).toBeInTheDocument();
  });

  it("error is an alert with working retry", async () => {
    const onRetry = vi.fn();
    render(<AIStateBlock variant="error" title="Connection lost" detail="stream ended" onRetry={onRetry} />);
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByText("stream ended")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /retry/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("degraded and disabled map to titled alerts", () => {
    const { unmount } = render(<AIStateBlock variant="degraded" description="provider fell back" />);
    expect(screen.getByRole("status")).toBeTruthy();
    unmount();
    render(<AIStateBlock variant="disabled" description="feature off" />);
    expect(screen.getByText("feature off")).toBeInTheDocument();
  });

  it("empty uses EmptyState title", () => {
    render(<AIStateBlock variant="empty" title="No results" />);
    expect(screen.getByText("No results")).toBeInTheDocument();
  });
});
```

Create `frontend/src/components/common/QuotaNotice.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, act, fireEvent } from "@testing-library/react";
import { QuotaNotice } from "./QuotaNotice";

describe("QuotaNotice", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("counts down from retryAfter then enables retry", () => {
    const onRetry = vi.fn();
    render(<QuotaNotice retryAfter={3} onRetry={onRetry} />);
    expect(screen.getByRole("status")).toHaveAttribute("aria-live", "polite");
    expect(screen.getByText(/retry in 3s/i)).toBeInTheDocument();
    act(() => vi.advanceTimersByTime(1000));
    expect(screen.getByText(/retry in 2s/i)).toBeInTheDocument();
    act(() => vi.advanceTimersByTime(2000));
    expect(screen.getByRole("button", { name: /try again/i })).not.toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: /try again/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("indeterminate when retryAfter is null", () => {
    render(<QuotaNotice retryAfter={null} />);
    expect(screen.getByText(/rate limit reached/i)).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run (workdir `E:\Projects\ONYX\frontend`): `npm test -- src/components/common/`
Expected: FAIL — both modules unresolvable.

- [ ] **Step 3: Implement** — create `frontend/src/components/common/AIStateBlock.jsx`:

```jsx
import {
  ArrowPathIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import { Alert, Button, EmptyState, Skeleton, Spinner } from "../ui/StyleComponents";
import { QuotaNotice } from "./QuotaNotice";

export const AIStateBlock = ({
  variant = "loading",
  title,
  description,
  detail,
  onRetry,
  retryLabel = "Retry",
  quotaRetryAfter = null,
  onQuotaRetry,
  className = "",
}) => {
  if (variant === "loading") {
    return (
      <div className={`flex items-start gap-3 p-4 ${className}`} role="status" aria-live="polite">
        <Spinner size="sm" />
        <div className="flex-1 space-y-2">
          <p className="text-sm text-gray-400">{title || "Working..."}</p>
          <Skeleton variant="text" />
          <Skeleton variant="text" className="w-3/4" />
        </div>
      </div>
    );
  }

  if (variant === "empty") {
    return (
      <div className={className}>
        <EmptyState
          icon={<SparklesIcon className="w-10 h-10 text-gray-500" />}
          title={title || "Nothing here yet"}
          description={description}
        />
      </div>
    );
  }

  if (variant === "error") {
    return (
      <div role="alert" className={className}>
        <Alert variant="danger" title={title || "Something went wrong"}>
          {description}
          {detail && <span className="block mt-1 font-mono text-xs opacity-75">{detail}</span>}
          {onRetry && (
            <Button
              variant="outline"
              size="sm"
              className="mt-3"
              onClick={onRetry}
              leftIcon={<ArrowPathIcon className="w-4 h-4" />}
            >
              {retryLabel}
            </Button>
          )}
        </Alert>
      </div>
    );
  }

  if (variant === "degraded") {
    return (
      <div className={className} role="status" aria-live="polite">
        <Alert variant="warning" title={title || "Running in degraded mode"} icon={<ExclamationTriangleIcon className="w-5 h-5" />}>
          {description || "A fallback is handling this request; results may be limited."}
        </Alert>
      </div>
    );
  }

  if (variant === "disabled") {
    return (
      <div className={className} role="status" aria-live="polite">
        <Alert variant="info" title={title || "Feature disabled"} icon={<InformationCircleIcon className="w-5 h-5" />}>
          {description || "This feature is turned off by an administrator."}
        </Alert>
      </div>
    );
  }

  // rate_limited
  return (
    <div className={className}>
      <QuotaNotice retryAfter={quotaRetryAfter} onRetry={onQuotaRetry} />
    </div>
  );
};
```

Create `frontend/src/components/common/QuotaNotice.jsx`:

```jsx
import { useEffect, useState } from "react";
import { ClockIcon } from "@heroicons/react/24/outline";
import { Alert, Button } from "../ui/StyleComponents";

export const QuotaNotice = ({ retryAfter = null, onRetry }) => {
  const [secondsLeft, setSecondsLeft] = useState(retryAfter ?? null);

  useEffect(() => {
    setSecondsLeft(retryAfter ?? null);
    if (retryAfter == null) return undefined;
    const timer = setInterval(() => {
      setSecondsLeft((s) => (s == null ? null : Math.max(0, s - 1)));
    }, 1000);
    return () => clearInterval(timer);
  }, [retryAfter]);

  const ready = secondsLeft === 0;

  return (
    <div role="status" aria-live="polite">
      <Alert
        variant="warning"
        title="Rate limit reached"
        icon={<ClockIcon className="w-5 h-5" />}
      >
        {secondsLeft != null ? `AI requests are limited — retry in ${secondsLeft}s.` : "AI requests are limited right now. Try again shortly."}
        {onRetry && secondsLeft === 0 && (
          <Button variant="outline" size="sm" className="mt-3" onClick={onRetry}>
            Try again
          </Button>
        )}
      </Alert>
      {!ready && secondsLeft != null && <span className="sr-only">{secondsLeft}s remaining</span>}
    </div>
  );
};
```

Create `frontend/src/stories/AIStateBlock.stories.jsx`:

```jsx
import { AIStateBlock } from "../components/common/AIStateBlock";

export default {
  title: "AI/AIStateBlock",
  component: AIStateBlock,
  argTypes: {
    variant: {
      control: "select",
      options: ["loading", "empty", "error", "degraded", "rate_limited", "disabled"],
    },
    title: { control: "text" },
    description: { control: "text" },
    detail: { control: "text" },
  },
};

export const Loading = { args: { variant: "loading", title: "Analyzing scan data..." } };
export const Empty = { args: { variant: "empty", title: "No results" } };
export const ErrorWithRetry = {
  args: { variant: "error", title: "Connection lost", detail: "stream ended mid-answer", onRetry: () => {} },
};
export const Degraded = { args: { variant: "degraded", description: "Falling back to the smaller model." } };
export const Disabled = { args: { variant: "disabled", description: "Investigate agent is disabled." } };
export const RateLimited = { args: { variant: "rate_limited", quotaRetryAfter: 30 } };
```

Create `frontend/src/stories/QuotaNotice.stories.jsx`:

```jsx
import { QuotaNotice } from "../components/common/QuotaNotice";

export default {
  title: "AI/QuotaNotice",
  component: QuotaNotice,
  argTypes: {
    retryAfter: { control: "number" },
  },
};

export const WithCountdown = { args: { retryAfter: 30, onRetry: () => {} } };
export const Indeterminate = { args: { retryAfter: null } };
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `npm test -- src/components/common/`
Expected: PASS (6 tests).

- [ ] **Step 5: Stories collect + lint**

Run: `npm run build` then `npm run lint`
Expected: both succeed (build proves story imports resolve; lint delta ≤ 0 vs baseline per Global Constraints).

- [ ] **Step 6: Commit**

```powershell
git add frontend/src/components/common/AIStateBlock.jsx frontend/src/components/common/AIStateBlock.test.jsx frontend/src/stories/AIStateBlock.stories.jsx frontend/src/components/common/QuotaNotice.jsx frontend/src/components/common/QuotaNotice.test.jsx frontend/src/stories/QuotaNotice.stories.jsx
git commit -m "feat: AIStateBlock + QuotaNotice primitives"
```

---

### Task 7: Frontend — streaming chat integration (rewrite `AIChatPanel`)

**Files:**
- Create: `frontend/src/components/reports/MessageContent.jsx` (v1 — plain text + streaming caret; Task 8 upgrades it)
- Rewrite: `frontend/src/components/reports/AIChatPanel.jsx`
- Test: `frontend/src/components/reports/AIChatPanel.test.jsx`

**Interfaces:**
- Consumes: `useConversation`, `useSSEStream` (Tasks 4-5), `AIStateBlock`, `QuotaNotice` (Task 6), primitives.
- Produces (Task 8 modifies): `MessageContent({text, streaming, citations?, onCitationClick?})` — v1 renders `text` in a `whitespace-pre-wrap` `<p>` plus a pulsing caret when `streaming`. Chat message flow: `send()` → `pushUser` → `beginAssistant` → stream deltas → `finishAssistant` on done / `settleAssistant`+`AIStateBlock error` on mid-stream failure (partial kept) / `failAssistant` when no deltas arrived / `QuotaNotice` on 429.

- [ ] **Step 1: Write the failing test** — create `frontend/src/components/reports/AIChatPanel.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";

vi.mock("@services/aiClient", async (importOriginal) => {
  const actual = await importOriginal();
  return { ...actual, streamChat: vi.fn() };
});

const { streamChat, AIStreamError } = await import("@services/aiClient");
import { AIChatPanel } from "./AIChatPanel";

function deferred() {
  let resolve, reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

describe("AIChatPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    Element.prototype.scrollIntoView = vi.fn();
    localStorage.setItem("access_token", "t");
  });
  afterEach(() => vi.restoreAllMocks());

  it("streams a reply: user bubble, caret during stream, final answer with model label", async () => {
    const d = deferred();
    streamChat.mockImplementation(async ({ onEvent }) => {
      onEvent({ type: "delta", text: "The crit" });
      await d.promise;
      onEvent({ type: "delta", text: "ical finding" });
      onEvent({ type: "done", reply: "The critical finding", citations: [], model_used: "groq/llama" });
    });

    render(<AIChatPanel scanId="scan-1" />);
    expect(screen.getByText(/ask anything about this security scan/i)).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText(/ask about vulnerabilities/i), { target: { value: "what is critical?" } });
    fireEvent.keyDown(screen.getByPlaceholderText(/ask about vulnerabilities/i), { key: "Enter" });

    expect(await screen.findByText("what is critical?")).toBeInTheDocument();
    expect(await screen.findByText("The crit")).toBeInTheDocument();
    // Stop button replaces Send while streaming
    expect(screen.getByRole("button", { name: /stop/i })).toBeInTheDocument();

    d.resolve();
    expect(await screen.findByText("The critical finding")).toBeInTheDocument();
    expect(screen.getByText("groq/llama")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /stop/i })).toBeNull();
  });

  it("keeps partial text on mid-stream error and offers retry", async () => {
    streamChat.mockImplementation(async ({ onEvent }) => {
      onEvent({ type: "delta", text: "partial answer" });
      throw new AIStreamError("Connection lost mid-stream.", { kind: "stream" });
    });
    render(<AIChatPanel scanId="scan-2" />);
    fireEvent.change(screen.getByPlaceholderText(/ask about vulnerabilities/i), { target: { value: "q" } });
    fireEvent.keyDown(screen.getByPlaceholderText(/ask about vulnerabilities/i), { key: "Enter" });

    expect(await screen.findByText("partial answer")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByText(/connection lost mid-stream/i)).toBeInTheDocument();
  });

  it("renders AIStateBlock error (no retry) when zero deltas arrived", async () => {
    streamChat.mockRejectedValue(new AIStreamError("Scan not found or access denied.", { status: 404, kind: "not_found" }));
    render(<AIChatPanel scanId="scan-3" />);
    fireEvent.change(screen.getByPlaceholderText(/ask about vulnerabilities/i), { target: { value: "q" } });
    fireEvent.keyDown(screen.getByPlaceholderText(/ask about vulnerabilities/i), { key: "Enter" });

    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByText("Scan not found or access denied.")).toBeInTheDocument();
    expect(screen.queryByText("partial answer")).toBeNull();
  });

  it("shows QuotaNotice with countdown on 429", async () => {
    streamChat.mockRejectedValue(new AIStreamError("Rate limit exceeded.", { status: 429, kind: "rate_limited", retryAfter: 42 }));
    render(<AIChatPanel scanId="scan-4" />);
    fireEvent.change(screen.getByPlaceholderText(/ask about vulnerabilities/i), { target: { value: "q" } });
    fireEvent.keyDown(screen.getByPlaceholderText(/ask about vulnerabilities/i), { key: "Enter" });

    expect(await screen.findByText(/rate limit reached/i)).toBeInTheDocument();
    expect(screen.getByText(/retry in 42s/i)).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run (workdir `E:\Projects\ONYX\frontend`): `npm test -- src/components/reports/AIChatPanel.test.jsx`
Expected: FAIL — module import/behaviour mismatch (old panel has no streaming/stop).

- [ ] **Step 3: Implement `MessageContent` (v1)** — create `frontend/src/components/reports/MessageContent.jsx`:

```jsx
export const MessageContent = ({ text, streaming = false }) => (
  <p className="text-sm whitespace-pre-wrap break-words">
    {text}
    {streaming && (
      <span
        className="inline-block w-2 h-4 ml-0.5 bg-cyan-400 align-middle animate-pulse"
        aria-hidden="true"
      />
    )}
  </p>
);
```

- [ ] **Step 4: Rewrite `AIChatPanel`** — replace the entire `frontend/src/components/reports/AIChatPanel.jsx` with:

```jsx
import { useEffect, useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  ArrowPathIcon,
  ChatBubbleLeftRightIcon,
  CodeBracketIcon,
  ExclamationTriangleIcon,
  LightBulbIcon,
  PaperAirplaneIcon,
  ShieldCheckIcon,
  SparklesIcon,
  StopIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import { Button, Input, Spinner } from "../ui/StyleComponents";
import { AIStateBlock } from "../common/AIStateBlock";
import { QuotaNotice } from "../common/QuotaNotice";
import { MessageContent } from "./MessageContent";
import { useConversation } from "../../hooks/useConversation";
import { useSSEStream } from "../../hooks/useSSEStream";

const SUGGESTED_QUESTIONS = [
  "What are the most critical vulnerabilities in this scan?",
  "How can I fix the SQL injection vulnerabilities found?",
  "What's the overall security posture of this project?",
  "Which compliance frameworks are impacted?",
  "Show me the riskiest finding and how to remediate it.",
];

const getIconForText = (text) => {
  const lower = text.toLowerCase();
  if (lower.includes("critical") || lower.includes("risk")) return <ExclamationTriangleIcon className="w-4 h-4 text-red-400" />;
  if (lower.includes("fix") || lower.includes("remediat") || lower.includes("secure")) return <ShieldCheckIcon className="w-4 h-4 text-green-400" />;
  if (lower.includes("code") || lower.includes("sql") || lower.includes("xss")) return <CodeBracketIcon className="w-4 h-4 text-cyan-400" />;
  if (lower.includes("compliance") || lower.includes("framework")) return <LightBulbIcon className="w-4 h-4 text-amber-400" />;
  return <SparklesIcon className="w-4 h-4 text-violet-400" />;
};

export const AIChatPanel = ({ scanId }) => {
  const [input, setInput] = useState("");
  const [streamError, setStreamError] = useState(null);
  const [rateLimit, setRateLimit] = useState(null); // number | null (null = inactive)
  const messagesEndRef = useRef(null);
  const { messages, pushUser, beginAssistant, appendDelta, finishAssistant, settleAssistant, failAssistant, getMessage, removeMessage } = useConversation(scanId);
  const { status, send, abort } = useSSEStream();

  const active = status === "connecting" || status === "streaming";

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, status]);

  const runStream = async (userMessage) => {
    const history = [...messages, { role: "user", content: userMessage }]
      .slice(-20)
      .map((m) => ({ role: m.role, content: m.content }));
    const id = beginAssistant();
    const outcome = await send({ scanId, message: userMessage, history, onEvent: (event) => {
      if (event.type === "delta") appendDelta(id, event.text);
      if (event.type === "done") finishAssistant(id, event);
    } });

    if (outcome.status === "done") {
      settleAssistant(id); // no-op when finishAssistant already ran
      return;
    }
    if (outcome.status === "aborted") {
      settleAssistant(id);
      return;
    }
    const detail = outcome.error?.message || "AI chat service unavailable";
    const partial = getMessage(id)?.text;
    if (outcome.status === "rate_limited") {
      setRateLimit(outcome.error?.retryAfter ?? null);
      if (partial) settleAssistant(id);
      else failAssistant(id, detail);
      return;
    }
    if (partial) {
      settleAssistant(id);
      setStreamError(detail);
    } else {
      failAssistant(id, detail);
      setStreamError(null);
    }
  };

  const sendMessage = async (text) => {
    const userMessage = text || input;
    if (!userMessage.trim() || active) return;
    setStreamError(null);
    setRateLimit(null);
    setInput("");
    pushUser(userMessage);
    await runStream(userMessage);
  };

  const retryLast = () => {
    if (active) return;
    const list = messages;
    const last = list[list.length - 1];
    const errorId = last && (last.isError || last.id === undefined && false) ? last.id : null;
    const userIdx = errorId != null ? list.length - 2 : list.length - 1;
    const lastUser = list[userIdx];
    if (!lastUser || lastUser.role !== "user") return;
    if (errorId != null) removeMessage(errorId);
    removeMessage(lastUser.id);
    setStreamError(null);
    setRateLimit(null);
    sendMessage(lastUser.content);
  };

  const lastCompleted = [...messages].reverse().find((m) => m.role === "assistant" && !m.streaming && !m.isError);

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      className="bg-gray-800/40 backdrop-blur-xl border border-gray-700/50 rounded-2xl overflow-hidden"
    >
      <div className="flex items-center justify-between px-6 py-4 border-b border-gray-700/50 bg-gradient-to-r from-gray-800/80 to-gray-800/40">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-xl bg-gradient-to-r from-violet-500 to-cyan-500 shadow-lg">
            <ChatBubbleLeftRightIcon className="w-5 h-5 text-white" />
          </div>
          <div>
            <h3 className="text-lg font-semibold text-white">AI Security Chat</h3>
            <p className="text-xs text-gray-400">Ask questions about your scan results</p>
          </div>
        </div>
        {active && (
          <span className="flex items-center gap-2 text-xs text-cyan-300">
            <Spinner size="sm" />
            {status === "streaming" ? "Responding" : "Connecting"}
          </span>
        )}
      </div>

      <div className="h-80 overflow-y-auto p-4 space-y-4">
        {messages.length === 0 && !active && (
          <div className="flex flex-col items-center justify-center h-full text-center">
            <ChatBubbleLeftRightIcon className="w-12 h-12 text-gray-600 mb-3" />
            <p className="text-gray-400 text-sm mb-4">
              Ask anything about this security scan — vulnerabilities, fixes, compliance, or risks.
            </p>
            <div className="space-y-2 w-full max-w-md">
              {SUGGESTED_QUESTIONS.map((q, i) => (
                <button
                  key={i}
                  type="button"
                  onClick={() => sendMessage(q)}
                  className="w-full text-left px-4 py-2.5 rounded-xl bg-gray-700/30 border border-gray-700/50 text-sm text-gray-300 hover:bg-gray-700/50 hover:border-gray-600/50 transition-all flex items-center gap-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:ring-offset-gray-900"
                >
                  {getIconForText(q)}
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        <AnimatePresence>
          {messages.map((msg) =>
            msg.role === "user" ? (
              <motion.div key={msg.id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="flex justify-end">
                <div className="max-w-[85%] rounded-2xl px-4 py-3 bg-gradient-to-r from-cyan-500 to-violet-600 text-white">
                  <p className="text-sm whitespace-pre-wrap break-words">{msg.content}</p>
                </div>
              </motion.div>
            ) : (
              <motion.div key={msg.id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="flex justify-start">
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 ${
                    msg.isError
                      ? "bg-red-900/30 border border-red-800/50 text-red-300"
                      : "bg-gray-700/50 border border-gray-600/50 text-gray-200"
                  }`}
                >
                  {msg.model && (
                    <div className="flex items-center gap-1 mb-1">
                      <SparklesIcon className="w-3 h-3 text-violet-400" />
                      <span className="text-[10px] text-violet-400 uppercase tracking-wider font-medium">{msg.model}</span>
                    </div>
                  )}
                  {msg.isError ? (
                    <p className="text-sm whitespace-pre-wrap break-words">{msg.content}</p>
                  ) : (
                    <MessageContent
                      text={msg.streaming ? msg.text : msg.content ?? msg.text}
                      streaming={msg.streaming}
                    />
                  )}
                  {msg.partial && !msg.streaming && !msg.isError && (
                    <p className="mt-1 text-[10px] text-amber-300/80">Partial response — connection ended early.</p>
                  )}
                </div>
              </motion.div>
            )
          )}
        </AnimatePresence>

        {status === "connecting" && (
          <div className="flex justify-start">
            <AIStateBlock variant="loading" title="Analyzing scan data..." className="w-full max-w-md" />
          </div>
        )}

        {rateLimit != null && !active && (
          <QuotaNotice retryAfter={rateLimit} onRetry={retryLast} />
        )}

        {streamError && rateLimit == null && !active && (
          <AIStateBlock variant="error" title="Response interrupted" description={streamError} onRetry={retryLast} />
        )}

        <div ref={messagesEndRef} />
        <div className="sr-only" aria-live="polite">
          {lastCompleted?.content || ""}
        </div>
      </div>

      <div className="border-t border-gray-700/50 p-4">
        <div className="flex items-center gap-2">
          <Input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                sendMessage();
              }
            }}
            placeholder="Ask about vulnerabilities, fixes, compliance..."
            disabled={active}
            aria-label="Chat message"
          />
          {active ? (
            <Button
              variant="danger"
              size="md"
              onClick={abort}
              leftIcon={<XMarkIcon className="w-5 h-5" />}
              aria-label="Stop response"
            >
              Stop
            </Button>
          ) : (
            <Button
              variant="primary"
              size="md"
              gradient
              onClick={() => sendMessage()}
              disabled={!input.trim()}
              aria-label="Send message"
              leftIcon={<PaperAirplaneIcon className="w-5 h-5" />}
            />
          )}
        </div>
      </div>
    </motion.div>
  );
};
```

Note: `StopIcon` import above is unused (heroicons v2 has no `StopIcon`) — **omit it from the import list**; use only `XMarkIcon` for Stop. The rendered Stop button = `Button variant="danger"` with `XMarkIcon` + text "Stop" (accessible name from both text and `aria-label="Stop response"`).

- [ ] **Step 5: Run tests to verify they pass**

Run: `npm test -- src/components/reports/AIChatPanel.test.jsx`
Expected: PASS (4 tests). If `findByText("groq/llama")` fails, the model label renders uppercase via CSS only — the assertion matches DOM text as stored (`groq/llama`), keep as-is.

- [ ] **Step 6: Full frontend gates + commit**

Run: `npm test` (all) then `npm run lint` then `npm run build`
Expected: all existing + new tests green; lint delta ≤ 0 vs baseline; build succeeds.

```powershell
git add frontend/src/components/reports/MessageContent.jsx frontend/src/components/reports/AIChatPanel.jsx frontend/src/components/reports/AIChatPanel.test.jsx
git commit -m "feat: streaming chat integration with stop + AI states"
```

---

### Task 8: Frontend — live citation chips + CWE side panel

**Files:**
- Modify: `frontend/src/components/reports/MessageContent.jsx` (upgrade to segments + chips)
- Create: `frontend/src/components/reports/CitationChip.jsx`, `frontend/src/components/reports/CitationPanel.jsx`
- Test: `frontend/src/components/reports/MessageContent.test.jsx`
- Create story: `frontend/src/stories/CitationChip.stories.jsx`

**Interfaces:**
- Consumes: `Badge`, `Modal` primitives; `MessageContent` from Task 7; citation dict `{n, header, source, source_id, cwe_id, text}` (Task 1).
- Produces: `parseSegments(text, citations) -> [{type:"text",value} | {type:"chip",n,citation,pending}]`; `<CitationChip n citation pending onClick>`; `<CitationPanel isOpen onClose n citation>` (Modal size `xl`, focus restore handled by Modal). Panel state lives in `AIChatPanel`.

- [ ] **Step 1: Write failing tests** — create `frontend/src/components/reports/MessageContent.test.jsx`:

```jsx
import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { MessageContent, parseSegments } from "./MessageContent";

const CITATIONS = [
  { n: 1, header: "CWE-89: SQL Injection", source: "cwe", source_id: "CWE-89", cwe_id: "89", text: "Use parameterized queries." },
  { n: 2, header: "Remediation guidance", source: "guidance", source_id: "G-2", cwe_id: null, text: "Escape output." },
];

describe("parseSegments", () => {
  it("turns streaming [[n]] markers into pending chips", () => {
    const segments = parseSegments("See [[2]] now.", null);
    expect(segments).toEqual([
      { type: "text", value: "See " },
      { type: "chip", n: 2, citation: null, pending: true },
      { type: "text", value: " now." },
    ]);
  });

  it("hydrates final [n] markers against citations", () => {
    const segments = parseSegments("See [1] and [2].", CITATIONS);
    expect(segments.filter((s) => s.type === "chip").map((s) => s.citation.header)).toEqual([
      "CWE-89: SQL Injection",
      "Remediation guidance",
    ]);
  });

  it("leaves unknown [n] as plain text", () => {
    const segments = parseSegments("See [9].", CITATIONS);
    expect(segments.every((s) => s.type === "text")).toBe(true);
    expect(segments.map((s) => s.value).join("")).toBe("See [9].");
  });
});

describe("MessageContent", () => {
  it("renders hydrated chips as buttons and streams pending chips", () => {
    render(<MessageContent text="See [[1]]." streaming citations={null} />);
    const chip = screen.getByRole("button", { name: /citation 1/i });
    expect(chip).toBeDisabled();

    const onClick = vi.fn();
    const { unmount } = render(
      <MessageContent text="See [1]." citations={CITATIONS} onCitationClick={onClick} />
    );
    unmount();
    render(<MessageContent text="See [1]." citations={CITATIONS} onCitationClick={onClick} />);
    fireEvent.click(screen.getByRole("button", { name: /CWE-89/i }));
    expect(onClick).toHaveBeenCalledWith(1, CITATIONS[0]);
  });

  it("shows caret while streaming", () => {
    const { container } = render(<MessageContent text="abc" streaming />);
    expect(container.querySelector('[aria-hidden="true"].animate-pulse')).toBeTruthy();
  });
});
```

Create `frontend/src/components/reports/CitationPanel.test.jsx`:

```jsx
import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { CitationPanel } from "./CitationPanel";

const CITATION = { n: 1, header: "CWE-89: SQL Injection", source: "cwe", source_id: "CWE-89", cwe_id: "89", text: "Use parameterized queries." };

describe("CitationPanel", () => {
  it("renders citation body and closes via onClose", () => {
    const onClose = vi.fn();
    render(<CitationPanel isOpen onClose={onClose} n={1} citation={CITATION} />);
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(screen.getByText(/CWE-89: SQL Injection/)).toBeInTheDocument();
    expect(screen.getByText("Use parameterized queries.")).toBeInTheDocument();
    expect(screen.getByText("CWE-89")).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalled();
  });

  it("handles missing citation gracefully", () => {
    render(<CitationPanel isOpen onClose={() => {}} n={3} citation={null} />);
    expect(screen.getByText("No source text available.")).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run (workdir `E:\Projects\ONYX\frontend`): `npm test -- src/components/reports/MessageContent.test.jsx src/components/reports/CitationPanel.test.jsx`
Expected: FAIL — `parseSegments` not exported; `CitationPanel` unresolvable.

- [ ] **Step 3: Implement `CitationChip`** — create `frontend/src/components/reports/CitationChip.jsx`:

```jsx
import { Badge } from "../ui/StyleComponents";

export const CitationChip = ({ n, citation, pending = false, onClick }) => {
  const label = pending ? `${n}…` : citation?.header || citation?.source_id || `[${n}]`;
  return (
    <button
      type="button"
      disabled={pending}
      onClick={onClick}
      aria-label={pending ? `Citation ${n} loading` : `Citation ${n}: ${label}`}
      className="mx-0.5 inline-block max-w-[12rem] align-baseline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:ring-offset-gray-900 rounded-full disabled:cursor-default"
    >
      <Badge variant="info" className="max-w-full truncate block">
        {label}
      </Badge>
    </button>
  );
};
```

- [ ] **Step 4: Implement `CitationPanel`** — create `frontend/src/components/reports/CitationPanel.jsx`:

```jsx
import { Badge, Modal } from "../ui/StyleComponents";

export const CitationPanel = ({ isOpen, onClose, n, citation }) => (
  <Modal
    isOpen={isOpen}
    onClose={onClose}
    size="xl"
    title={citation?.header ? `Citation [${n}] — ${citation.header}` : `Citation [${n}]`}
  >
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {citation?.source_id && <Badge variant="info">{citation.source_id}</Badge>}
        {citation?.cwe_id && <Badge variant="warning">{citation.cwe_id}</Badge>}
        {citation?.source && <Badge>{citation.source}</Badge>}
      </div>
      <p className="text-sm text-gray-300 whitespace-pre-wrap">
        {citation?.text || "No source text available."}
      </p>
    </div>
  </Modal>
);
```

- [ ] **Step 5: Upgrade `MessageContent`** — replace `frontend/src/components/reports/MessageContent.jsx` with:

```jsx
import { CitationChip } from "./CitationChip";

export function parseSegments(text, citations) {
  if (!text) return [];
  const segments = [];
  if (!citations || citations.length === 0) {
    const re = /\[\[(\d+)\]\]/g;
    let last = 0;
    let match;
    while ((match = re.exec(text)) !== null) {
      if (match.index > last) segments.push({ type: "text", value: text.slice(last, match.index) });
      segments.push({ type: "chip", n: parseInt(match[1], 10), citation: null, pending: true });
      last = match.index + match[0].length;
    }
    if (last < text.length) segments.push({ type: "text", value: text.slice(last) });
    return segments;
  }
  const byN = new Map(citations.map((c) => [c.n, c]));
  const re = /\[(\d+)\]/g;
  let last = 0;
  let match;
  while ((match = re.exec(text)) !== null) {
    const n = parseInt(match[1], 10);
    const citation = byN.get(n);
    if (!citation) continue; // unknown [n] stays inside the next text slice
    if (match.index > last) segments.push({ type: "text", value: text.slice(last, match.index) });
    segments.push({ type: "chip", n, citation, pending: false });
    last = match.index + match[0].length;
  }
  if (last < text.length) segments.push({ type: "text", value: text.slice(last) });
  return segments;
}

export const MessageContent = ({ text, citations = null, streaming = false, onCitationClick }) => {
  const segments = parseSegments(text, citations);
  return (
    <p className="text-sm whitespace-pre-wrap break-words">
      {segments.map((seg, i) =>
        seg.type === "text" ? (
          <span key={i}>{seg.value}</span>
        ) : (
          <CitationChip
            key={i}
            n={seg.n}
            citation={seg.citation}
            pending={seg.pending}
            onClick={() => onCitationClick?.(seg.n, seg.citation)}
          />
        )
      )}
      {streaming && (
        <span
          className="inline-block w-2 h-4 ml-0.5 bg-cyan-400 align-middle animate-pulse"
          aria-hidden="true"
        />
      )}
    </p>
  );
};
```

- [ ] **Step 6: Wire the panel into `AIChatPanel`** — three edits to `frontend/src/components/reports/AIChatPanel.jsx`:

1. Add imports after `MessageContent`:
```jsx
import { CitationPanel } from "./CitationPanel";
```
2. Add state after `const [rateLimit, setRateLimit] = useState(null);`:
```jsx
  const [citation, setCitation] = useState(null); // {n, citation} | null
```
3. Pass handler + citation into the assistant bubble's `MessageContent` (replace that JSX block):
```jsx
                    <MessageContent
                      text={msg.streaming ? msg.text : msg.content ?? msg.text}
                      streaming={msg.streaming}
                      citations={msg.citations}
                      onCitationClick={(n, cite) => setCitation({ n, citation: cite })}
                    />
```
4. Render the panel just before the closing `</motion.div>` of the component root (after the input row's `</div>` blocks):
```jsx
      <CitationPanel
        isOpen={citation != null}
        onClose={() => setCitation(null)}
        n={citation?.n ?? 1}
        citation={citation?.citation ?? null}
      />
```

- [ ] **Step 7: Run tests to verify they pass**

Run: `npm test -- src/components/reports/`
Expected: PASS — MessageContent (4) + CitationPanel (2) + AIChatPanel (4) + any others in the folder.

- [ ] **Step 8: Story + gates + commit**

Create `frontend/src/stories/CitationChip.stories.jsx`:

```jsx
import { CitationChip } from "../components/reports/CitationChip";

export default {
  title: "AI/CitationChip",
  component: CitationChip,
  argTypes: {
    pending: { control: "boolean" },
  },
};

const CITATION = {
  n: 1,
  header: "CWE-89: SQL Injection",
  source: "cwe",
  source_id: "CWE-89",
  cwe_id: "89",
  text: "Use parameterized queries.",
};

export const Hydrated = { args: { n: 1, citation: CITATION, onClick: () => {} } };
export const Pending = { args: { n: 2, citation: null, pending: true } };
export const NoHeader = { args: { n: 3, citation: { ...CITATION, header: null }, onClick: () => {} } };
```

Run: `npm test` (all) then `npm run lint` then `npm run build`
Expected: all green; lint delta ≤ 0 vs baseline; build succeeds.

```powershell
git add frontend/src/components/reports/MessageContent.jsx frontend/src/components/reports/CitationChip.jsx frontend/src/components/reports/CitationPanel.jsx frontend/src/components/reports/MessageContent.test.jsx frontend/src/components/reports/CitationPanel.test.jsx frontend/src/components/reports/AIChatPanel.jsx frontend/src/stories/CitationChip.stories.jsx
git commit -m "feat: live citation chips + CWE side panel"
```

---

### Task 9: Verification gates + visual QA record

**Files:**
- Create: `docs/superpowers/plans/2026-10-16-ai-surfaces-ux-phase01-gates.md` (gate results record)

**Interfaces:**
- Consumes: Tasks 1-8.
- Produces: recorded evidence for UX Track Plan 1 sign-off.

- [ ] **Step 1: Backend gates** (workdir `E:\Projects\ONYX\backend`)

Run: `& ".venv\Scripts\python.exe" -m pytest tests/ -q`
Expected: **≥ 710 passed** (708 baseline + 2 features tests; citation tests replaced in place — report actual count).

Run: `& ".venv\Scripts\python.exe" -m pytest evals/ -q -m eval`
Expected: **36 passed** (unchanged).

- [ ] **Step 2: Frontend gates** (workdir `E:\Projects\ONYX\frontend`)

Run: `npm test` — Expected: all green (report count).
Run: `npm run lint` — Expected: delta ≤ 0 vs baseline (2955 errors/10 warnings), 0 new errors.
Run: `npm run build` — Expected: success.

- [ ] **Step 3: Manual visual-QA checklist** (browser: `npm run dev` + backend running; record pass/fail in the gates file)

Checklist (spec quality bar):
1. Chat streams tokens visibly with caret; Stop mid-stream keeps partial + "Partial response" note.
2. Citation chips appear during streaming as `[n]…` and hydrate to full labels on completion.
3. Chip click opens CWE side-panel modal with source text; Esc closes; focus returns to chip.
4. 429 shows countdown notice (force with rate limiter or mocked 429); error states show retry.
5. All new motion neutralized under OS reduced-motion (toggle OS setting).
6. Keyboard: Tab reaches input/send/chips/panel close; Enter sends; screen-reader announcer reads completed answer once.
7. Storybook: `AI/AIStateBlock`, `AI/QuotaNotice`, `AI/CitationChip` stories render all variants.

- [ ] **Step 4: Write the gates record + commit**

Create `docs/superpowers/plans/2026-10-16-ai-surfaces-ux-phase01-gates.md`:

```markdown
# Plan 1 Gate Results (Phase 0 + Phase 1)

**Date:** <fill> · **HEAD:** <fill git rev-parse --short HEAD>

| Gate | Result |
|---|---|
| Backend suite | <fill> passed |
| Evals | 36 passed |
| Frontend tests | <fill> passed |
| Frontend lint | <fill> vs baseline 2955 errors/10 warnings (delta ≤ 0 expected) |
| Frontend build | <fill> |
| Visual QA (7 checks) | <fill per item> |
```

```powershell
git add docs/superpowers/plans/2026-10-16-ai-surfaces-ux-phase01-gates.md
git commit -m "docs: UX Track plan 1 gate results"
```

---

## Self-Review (completed by planner)

1. **Spec coverage (Plan 1 scope only):** Phase 0 → Tasks 2 (`/api/ai/features`), 3 (`aiClient` incl. Retry-After), 4 (`useSSEStream`), 5 (`useConversation` session store + `useAIFeatures`), 6 (`AIStateBlock` variants loading/empty/error/degraded/disabled/rate_limited + `QuotaNotice`), design-system policy enforced in Tasks 6-8 code, infra/nginx note recorded in constraints (no change needed). Phase 1 → Task 7 (SSE transport, stop, partial-keep, aria-live announcer, primitive migration of input/buttons), Task 8 (live chips `[[n]]`→pending→hydrated, CWE panel via `Modal xl` with `text` field), Task 1 (citation `text` amendment). Storybook stories: Tasks 6, 8. Visual QA + gates: Task 9. Full remaining spec scope (Phases 2-5, a11y cross-cuts beyond chat, edge cases like kill-switch focus refetch) is **Plan 2+ territory** — not in this plan by design.
2. **Placeholder scan:** no TBD/TODO; gates file template uses `<fill>` which is the *record to be completed by running the gates* (an evidence form, not an unimplemented step); `StopIcon` note explicitly instructs its removal.
3. **Type consistency:** `AIStreamError{kind,retryAfter}` matches Task 4/7 usage; features keys match Task 2/3; message shape `{id, role, streaming, text, content, citations, model, isError, partial}` consistent between Task 5 definitions and Task 7 renders; `parseSegments` output shape matches `CitationChip` props (`n, citation, pending`); `onCitationClick(n, citation)` matches Task 7 wiring.
