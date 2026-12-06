### Task 3: Frontend â€” `aiClient.js` (SSE streaming + features client)

**Files:**
- Modify: `frontend/src/services/api.js:9` (export `API_BASE_URL`)
- Create: `frontend/src/services/aiClient.js`, `frontend/src/services/aiClient.test.js`

**Interfaces:**
- Consumes: `API_BASE_URL` (exported), `localStorage.access_token`.
- Produces (exact, used by Tasks 4-5):
  - `class AIStreamError extends Error` with fields `{status: number, kind: "rate_limited"|"auth"|"not_found"|"blocked"|"server"|"network"|"stream", retryAfter: number|null}`, `name === "AIStreamError"`.
  - `streamChat({scanId, message, conversationHistory = [], onEvent, signal}) -> Promise<void>` â€” POSTs `/ai/chat/stream`; calls `onEvent(event)` for each parsed `delta`/`done` frame in order; throws `AIStreamError` on HTTP failure, SSE `error` frame, or stream end without `done`; rethrows `AbortError` untouched.
  - `getAIFeatures() -> Promise<object>` â€” GETs `/ai/features`, resolves parsed JSON, throws `Error` on `!ok`.

- [ ] **Step 1: Export the base URL** â€” in `frontend/src/services/api.js:9`, change `const API_BASE_URL =` to `export const API_BASE_URL =`.

- [ ] **Step 2: Write the failing tests** â€” create `frontend/src/services/aiClient.test.js`:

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
Expected: FAIL â€” `Failed to resolve import "./aiClient"` (file does not exist).

- [ ] **Step 4: Implement** â€” create `frontend/src/services/aiClient.js`:

```js
/**
 * AI client (UX Track Phase 0).
 * Non-streaming AI calls stay on the axios instance in ./api (auth refresh, toasts).
 * SSE chat uses fetch directly â€” EventSource cannot send an Authorization header.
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

Run: `npm run lint` â€” Expected: â‰¤ 200 warnings, no errors.

```powershell
git add frontend/src/services/api.js frontend/src/services/aiClient.js frontend/src/services/aiClient.test.js
git commit -m "feat: aiClient SSE streaming + features client"
```

---

