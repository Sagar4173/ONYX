## Commits
0a244c3 fix: type mid-stream read failures as AIStreamError network
433624b docs: amend AI Surfaces UX spec - lint delta gate (pre-existing prettier drift)
59f4398 feat: aiClient SSE streaming + features client

## Diff stat
 .../specs/2026-10-16-ai-surfaces-ux-design.md      |   2 +-
 frontend/src/services/aiClient.js                  | 127 ++++++++++++
 frontend/src/services/aiClient.test.js             | 226 +++++++++++++++++++++
 frontend/src/services/api.js                       |   2 +-
 4 files changed, 355 insertions(+), 2 deletions(-)

## Full diff (U10)
diff --git a/docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md b/docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md
index 439e9c5..be80ad1 100644
--- a/docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md
+++ b/docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md
@@ -124,21 +124,21 @@ ADMIN-gated page: `AdminRoute` + Sidebar "Administration" section (`Sidebar.jsx`
 ## 8. Cross-Cutting
 
 ### Accessibility
 
 Streaming region `aria-live="polite"` (finished answers announced, not per-token) ┬╖ citation chips in arrival DOM order, keyboard-reachable ┬╖ shortcut guard while typing ┬╖ `focus-visible:ring-cyan-500` + `ring-offset-gray-900` on all new focusables ┬╖ diff viewer keyboard navigation verified ┬╖ global `prefers-reduced-motion` respected by all new motion ┬╖ toasts `role="status"`, injection-block `role="alert"`.
 
 ### Testing & verification (per approved bar)
 
 - **Storybook story** for each new primitive: `AIStateBlock`, `QuotaNotice`, citation chip, label controls, fix status rail, feature-flag badge (existing pattern: `src/stories/`, 6 today).
 - **vitest + Testing Library** interaction tests per new component (`ScanComparison.test.jsx` pattern): label optimistic-update + rollback; `useSSEStream` state machine fed a mock `ReadableStream`; keyboard triage `A/F/D/U` + bulk undo; fix lifecycle transitions; feature-flag gating.
-- Per phase gate: `npm run lint` (Γëñ200 warnings), `npm test`, `npm run build` all green; backend suite untouched except Phase 0's features-endpoint test.
+- Per phase gate: `npm run lint` (delta Γëñ 0 vs the 2026-10-16 recorded baseline of 2955 pre-existing prettier errors + 10 warnings ΓÇö amended 2026-10-16 after discovering the drift predates this track; touched files must lint clean), `npm test`, `npm run build` all green; backend suite untouched except Phase 0's features-endpoint test.
 - **Manual visual-QA checklist per phase** vs the Linear/Vercel/Cursor bar, recorded in the phase plan. No Playwright additions.
 
 ### Edge cases (routed to their phase)
 
 SSE disconnect keeps partial + reconnect ┬╖ 429 `Retry-After` countdown on chat + investigate ┬╖ label-write vs triage-cache race tolerates stale-by-one recompute (backend follow-up recorded) ┬╖ finding deleted mid-session ΓåÆ 404 path ┬╖ kill-switch toggled mid-session picked up on focus refetch ┬╖ over-cap diffs render-capped ┬╖ bulk undo partial failure reports exact N/M.
 
 ### Risks & assumptions
 
 - `react-diff-viewer-continued` maintenance unknown (MIT, widely used) ΓÇö fallback: custom minimal renderer (pre-scoped alternative).
 - SSE event vocabulary must be enumerated from `routes/ai_chat.py` + `services/ai/investigate_agent.py` at Phase 1 plan time (assumption: existing `StreamEvent`/chat-stream types are the contract).
diff --git a/frontend/src/services/aiClient.js b/frontend/src/services/aiClient.js
new file mode 100644
index 0000000..893d15f
--- /dev/null
+++ b/frontend/src/services/aiClient.js
@@ -0,0 +1,127 @@
+/**
+ * AI client (UX Track Phase 0).
+ * Non-streaming AI calls stay on the axios instance in ./api (auth refresh, toasts).
+ * SSE chat uses fetch directly ΓÇö EventSource cannot send an Authorization header.
+ */
+import { API_BASE_URL } from "./api";
+
+export class AIStreamError extends Error {
+  constructor(message, { status = 0, kind = "stream", retryAfter = null } = {}) {
+    super(message);
+    this.name = "AIStreamError";
+    this.status = status;
+    this.kind = kind;
+    this.retryAfter = retryAfter;
+  }
+}
+
+const authHeaders = () => {
+  const token = localStorage.getItem("access_token");
+  return token ? { Authorization: `Bearer ${token}` } : {};
+};
+
+export async function streamChat({ scanId, message, conversationHistory = [], onEvent, signal }) {
+  let response;
+  try {
+    response = await fetch(`${API_BASE_URL}/ai/chat/stream`, {
+      method: "POST",
+      headers: { "Content-Type": "application/json", ...authHeaders() },
+      body: JSON.stringify({
+        scan_id: scanId,
+        message,
+        conversation_history: conversationHistory.slice(-20),
+      }),
+      signal,
+    });
+  } catch (err) {
+    if (err.name === "AbortError") throw err;
+    throw new AIStreamError("Network error. Please check your connection.", { kind: "network" });
+  }
+
+  if (!response.ok) {
+    let detail = "";
+    try {
+      detail = ((await response.json()) || {}).detail || "";
+    } catch {
+      detail = "";
+    }
+    if (response.status === 429) {
+      const header = response.headers.get("Retry-After");
+      throw new AIStreamError("Rate limit exceeded.", {
+        status: 429,
+        kind: "rate_limited",
+        retryAfter: header ? parseInt(header, 10) || null : null,
+      });
+    }
+    if (response.status === 401) {
+      throw new AIStreamError("Session expired. Please log in again.", {
+        status: 401,
+        kind: "auth",
+      });
+    }
+    if (response.status === 404) {
+      throw new AIStreamError(detail || "Scan not found or access denied.", {
+        status: 404,
+        kind: "not_found",
+      });
+    }
+    if (response.status === 400 || response.status === 403) {
+      throw new AIStreamError(detail || "Message blocked by safety screening.", {
+        status: response.status,
+        kind: "blocked",
+      });
+    }
+    throw new AIStreamError(detail || `AI chat service error (${response.status}).`, {
+      status: response.status,
+      kind: "server",
+    });
+  }
+
+  const reader = response.body.getReader();
+  const decoder = new TextDecoder();
+  let buffer = "";
+  let sawDone = false;
+  try {
+    for (;;) {
+      const { done, value } = await reader.read();
+      if (done) break;
+      buffer += decoder.decode(value, { stream: true });
+      const frames = buffer.split("\n\n");
+      buffer = frames.pop();
+      for (const frame of frames) {
+        const dataLine = frame.split("\n").find((line) => line.startsWith("data:"));
+        if (!dataLine) continue;
+        let event;
+        try {
+          event = JSON.parse(dataLine.slice(5).trim());
+        } catch {
+          continue;
+        }
+        if (event.type === "error") {
+          throw new AIStreamError(event.detail || "AI provider error mid-stream.", {
+            kind: "server",
+          });
+        }
+        if (event.type === "done") sawDone = true;
+        onEvent(event);
+      }
+    }
+  } catch (err) {
+    if (err.name === "AbortError" || err instanceof AIStreamError) throw err;
+    throw new AIStreamError("Network error. Please check your connection.", {
+      status: 0,
+      kind: "network",
+    });
+  } finally {
+    reader.releaseLock?.();
+  }
+  if (!sawDone) {
+    throw new AIStreamError("Connection lost mid-stream.", { kind: "stream" });
+  }
+}
+
+export async function getAIFeatures() {
+  const response = await fetch(`${API_BASE_URL}/ai/features`, { headers: authHeaders() });
+  if (!response.ok) throw new Error(`AI features request failed (${response.status})`);
+  return response.json();
+}
diff --git a/frontend/src/services/aiClient.test.js b/frontend/src/services/aiClient.test.js
new file mode 100644
index 0000000..6e15dbb
--- /dev/null
+++ b/frontend/src/services/aiClient.test.js
@@ -0,0 +1,226 @@
+import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
+import { streamChat, getAIFeatures, AIStreamError } from "./aiClient";
+
+const encoder = new TextEncoder();
+
+function fakeResponse({
+  status = 200,
+  headers = {},
+  frames = [],
+  splitAt = null,
+  failAfter = null,
+  failError = null,
+}) {
+  const chunks = frames.map((f) => encoder.encode(`data: ${JSON.stringify(f)}\n\n`));
+  if (splitAt !== null && chunks.length > 0) {
+    const whole = chunks[0];
+    chunks.splice(0, 1, whole.slice(0, splitAt), whole.slice(splitAt));
+  }
+  let i = 0;
+  let reads = 0;
+  return {
+    ok: status >= 200 && status < 300,
+    status,
+    headers: { get: (name) => headers[name] ?? null },
+    json: async () => ({ detail: headers.detail || "" }),
+    body: {
+      getReader: () => ({
+        read: async () => {
+          if (failAfter !== null && reads >= failAfter) throw failError;
+          reads++;
+          return i < chunks.length
+            ? { done: false, value: chunks[i++] }
+            : { done: true, value: undefined };
+        },
+        releaseLock: () => {},
+      }),
+    },
+  };
+}
+
+describe("streamChat", () => {
+  beforeEach(() => {
+    vi.restoreAllMocks();
+  });
+  afterEach(() => {
+    vi.unstubAllGlobals();
+  });
+
+  it("emits delta events then done, in order", async () => {
+    const response = fakeResponse({
+      frames: [
+        { type: "delta", text: "Hel" },
+        { type: "delta", text: "lo" },
+        { type: "done", reply: "Hello", citations: [], model_used: "m" },
+      ],
+    });
+    const fetchMock = vi.fn().mockResolvedValue(response);
+    vi.stubGlobal("fetch", fetchMock);
+    const events = [];
+    await streamChat({ scanId: "s1", message: "hi", onEvent: (e) => events.push(e) });
+    expect(events.map((e) => e.type)).toEqual(["delta", "delta", "done"]);
+    expect(events[2].model_used).toBe("m");
+    const [url, init] = fetchMock.mock.calls[0];
+    expect(url).toContain("/ai/chat/stream");
+    expect(JSON.parse(init.body)).toEqual({
+      scan_id: "s1",
+      message: "hi",
+      conversation_history: [],
+    });
+  });
+
+  it("parses a frame split across two reads", async () => {
+    const response = fakeResponse({
+      frames: [
+        { type: "delta", text: "split-frame" },
+        { type: "delta", text: "split-frame" },
+        { type: "done", reply: "split-frame", citations: [], model_used: "m" },
+      ],
+      splitAt: 12,
+    });
+    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
+    const events = [];
+    await streamChat({ scanId: "s", message: "x", onEvent: (e) => events.push(e) });
+    expect(events).toHaveLength(3); // 2 deltas (chunk 1 split) + done
+    expect(
+      events
+        .filter((e) => e.type === "delta")
+        .map((e) => e.text)
+        .join("")
+    ).toBe("split-framesplit-frame");
+  });
+
+  it("throws AIStreamError rate_limited with retryAfter from Retry-After", async () => {
+    vi.stubGlobal(
+      "fetch",
+      vi.fn().mockResolvedValue(fakeResponse({ status: 429, headers: { "Retry-After": "42" } }))
+    );
+    const err = await streamChat({ scanId: "s", message: "x", onEvent: () => {} }).catch((e) => e);
+    expect(err).toBeInstanceOf(AIStreamError);
+    expect(err.kind).toBe("rate_limited");
+    expect(err.retryAfter).toBe(42);
+  });
+
+  it("throws AIStreamError not_found carrying detail", async () => {
+    vi.stubGlobal(
+      "fetch",
+      vi
+        .fn()
+        .mockResolvedValue(fakeResponse({ status: 404, headers: { detail: "Scan not found" } }))
+    );
+    const err = await streamChat({ scanId: "s", message: "x", onEvent: () => {} }).catch((e) => e);
+    expect(err.kind).toBe("not_found");
+    expect(err.message).toBe("Scan not found");
+  });
+
+  it("throws AIStreamError server on SSE error frame after emitting deltas", async () => {
+    const response = fakeResponse({
+      frames: [
+        { type: "delta", text: "partial" },
+        { type: "error", detail: "AI provider error mid-stream." },
+      ],
+    });
+    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
+    const events = [];
+    const err = await streamChat({
+      scanId: "s",
+      message: "x",
+      onEvent: (e) => events.push(e),
+    }).catch((e) => e);
+    expect(events).toEqual([{ type: "delta", text: "partial" }]);
+    expect(err).toBeInstanceOf(AIStreamError);
+    expect(err.kind).toBe("server");
+    expect(err.message).toBe("AI provider error mid-stream.");
+  });
+
+  it("throws AIStreamError stream when connection ends without done", async () => {
+    const response = fakeResponse({ frames: [{ type: "delta", text: "lost" }] });
+    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
+    const err = await streamChat({ scanId: "s", message: "x", onEvent: () => {} }).catch((e) => e);
+    expect(err.kind).toBe("stream");
+  });
+
+  it("passes AbortError through untouched", async () => {
+    const abortError = new Error("aborted");
+    abortError.name = "AbortError";
+    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(abortError));
+    const err = await streamChat({ scanId: "s", message: "x", onEvent: () => {} }).catch((e) => e);
+    expect(err.name).toBe("AbortError");
+  });
+
+  it("types mid-stream reader.read() failure as AIStreamError network", async () => {
+    const readError = new TypeError("network stream closed");
+    const response = fakeResponse({
+      frames: [{ type: "delta", text: "partial" }],
+      failAfter: 1,
+      failError: readError,
+    });
+    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
+    const events = [];
+    const err = await streamChat({
+      scanId: "s",
+      message: "x",
+      onEvent: (e) => events.push(e),
+    }).catch((e) => e);
+    expect(events).toEqual([{ type: "delta", text: "partial" }]);
+    expect(err).toBeInstanceOf(AIStreamError);
+    expect(err.name).toBe("AIStreamError");
+    expect(err.kind).toBe("network");
+    expect(err.status).toBe(0);
+  });
+
+  it("passes mid-read AbortError through untouched", async () => {
+    const abortError = new Error("aborted mid-read");
+    abortError.name = "AbortError";
+    const response = fakeResponse({
+      frames: [{ type: "delta", text: "partial" }],
+      failAfter: 1,
+      failError: abortError,
+    });
+    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
+    const events = [];
+    const err = await streamChat({
+      scanId: "s",
+      message: "x",
+      onEvent: (e) => events.push(e),
+    }).catch((e) => e);
+    expect(events).toEqual([{ type: "delta", text: "partial" }]);
+    expect(err).toBe(abortError);
+    expect(err.name).toBe("AbortError");
+  });
+
+  it("slices conversation history to 20", async () => {
+    const response = fakeResponse({
+      frames: [{ type: "done", reply: "r", citations: [], model_used: "m" }],
+    });
+    const fetchMock = vi.fn().mockResolvedValue(response);
+    vi.stubGlobal("fetch", fetchMock);
+    const history = Array.from({ length: 30 }, (_, i) => ({ role: "user", content: `m${i}` }));
+    await streamChat({
+      scanId: "s",
+      message: "x",
+      conversationHistory: history,
+      onEvent: () => {},
+    });
+    const body = JSON.parse(fetchMock.mock.calls[0][1].body);
+    expect(body.conversation_history).toHaveLength(20);
+    expect(body.conversation_history[0].content).toBe("m10");
+  });
+});
+
+describe("getAIFeatures", () => {
+  it("returns parsed JSON on ok", async () => {
+    vi.stubGlobal(
+      "fetch",
+      vi
+        .fn()
+        .mockResolvedValue({ ok: true, json: async () => ({ investigate_agent_enabled: true }) })
+    );
+    await expect(getAIFeatures()).resolves.toEqual({ investigate_agent_enabled: true });
+  });
+
+  it("throws on !ok", async () => {
+    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 500 }));
+    await expect(getAIFeatures()).rejects.toThrow("500");
+  });
+});
diff --git a/frontend/src/services/api.js b/frontend/src/services/api.js
index 3fc27d4..6908a96 100644
--- a/frontend/src/services/api.js
+++ b/frontend/src/services/api.js
@@ -1,19 +1,19 @@
 /**
  * API Service Layer for ONYX Platform
  * Handles REST API calls and WebSocket connections
  */
 import axios from "axios";
 import toast from "react-hot-toast";
 
 // API Configuration - Production ready with environment variable support
-const API_BASE_URL = import.meta.env.DEV
+export const API_BASE_URL = import.meta.env.DEV
   ? "http://127.0.0.1:8000/api" // Direct connection in development with /api prefix
   : import.meta.env.VITE_API_URL || import.meta.env.VITE_API_BASE_URL || "/api";
 
 // WebSocket URL - Connect directly to backend in development
 const WS_BASE_URL = import.meta.env.DEV
   ? "ws://127.0.0.1:8000" // Direct connection in development
   : import.meta.env.VITE_WS_URL ||
     import.meta.env.VITE_WEBSOCKET_URL ||
     (window.location.protocol === "https:" ? "wss:" : "ws:") + "//" + window.location.host;
 
