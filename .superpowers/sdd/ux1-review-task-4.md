## Commits
9c9cc46 fix: guard useSSEStream against overlapping sends + abort on unmount
ae0d012 docs: amend AI Surfaces UX spec - useSSEStream return shape (no data key)
13bab6f feat: useSSEStream hook

## Diff stat
 .../specs/2026-10-16-ai-surfaces-ux-design.md      |   2 +-
 frontend/src/hooks/useSSEStream.js                 |  62 +++++++
 frontend/src/hooks/useSSEStream.test.jsx           | 186 +++++++++++++++++++++
 3 files changed, 249 insertions(+), 1 deletion(-)

## Full diff (U10)
diff --git a/docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md b/docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md
index be80ad1..3963dc9 100644
--- a/docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md
+++ b/docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md
@@ -32,21 +32,21 @@ Backend Phases 1-4 (commits `851cf27`ΓÇª`bbaaba1`, pushed) shipped: SSE chat str
 
 ---
 
 ## 2. Phase 0 ΓÇö Shared Foundations
 
 | Piece | Design |
 |---|---|
 | `src/services/aiClient.js` | Wraps all five domains: `streamChat()` (fetch + `ReadableStream`, manual `Authorization` header ΓÇö `EventSource` cannot set headers; follows `components/reports/ReportExport.jsx:17-26` precedent), `setFindingLabel()`, `runInvestigate()`, `mlStatus()/mlTrain()/mlAnomalies()`, `autoFixPropose()/autoFixApprove()`. All non-stream calls go through the existing axios instance (JWT refresh, error mapping). 429s parse `Retry-After` and surface a typed rate-limit error (not the generic toast). |
 | `GET /api/ai/features` (backend) | New route file `backend/routes/ai_features.py` (mounted `/api`): returns kill-switch/config booleans ΓÇö `investigate_agent_enabled`, `ml_isolation_forest_enabled`, `ml_min_training_scans`, `ml_training_window_days`, `auto_fix_requires_approval`, and limiter hints. Authed (same `get_current_user` dependency); no admin requirement. Small backend test alongside. |
 | `useAIFeatureFlags()` | react-query hook, `["ai-features"]`, staleTime 5 min, refetch on window focus (default react-query). Surfaces gate UI declaratively; toggles picked up without reload. |
-| `useSSEStream()` | Single streaming hook: `fetch` ΓåÆ parse SSE frames ΓåÆ typed event callbacks; returns `{status: 'idle'\|'connecting'\|'streaming'\|'done'\|'error'\|'rate_limited', data, error, send(), abort()}`. Handles mid-stream disconnect (keeps partial), abort (stop button), 429-with-Retry-After, malformed-frame tolerance (log + surface schema-retry notice). |
+| `useSSEStream()` | Single streaming hook: `fetch` ΓåÆ parse SSE frames ΓåÆ typed event callbacks; returns `{status: 'idle'\|'connecting'\|'streaming'\|'done'\|'error'\|'rate_limited', error, send(), abort()}` ΓÇö no `data` key: delta text is caller-accumulated via the per-call `onEvent` (amended 2026-10-16, reconciled with the plan's Task 4/7 briefs after review flagged the mismatch). Handles mid-stream disconnect (keeps partial), abort (stop button), 429-with-Retry-After, malformed-frame tolerance (log + surface schema-retry notice). |
 | `AIStateBlock` | One component over existing primitives (`Card`, `Alert`, `EmptyState`, `Skeleton`) with variants: `loading` (long-analysis skeleton w/ shimmer), `empty`, `error` (+retry), `degraded` (provider fallback / degraded dashboard), `rate_limited` (delegates to QuotaNotice), `disabled` (feature off ΓÇö explains the flag). Storybook story required. |
 | `QuotaNotice` | 429 state: countdown from `Retry-After`, quota-window context copy, disabled-until-expiry action. Storybook story required. |
 | Design-system policy | Every **new** component uses canonical primitives (`Button`, `Card`, `Badge`, `Modal`, `Alert`, `EmptyState`, `Skeleton`, `ConfirmDialog`, `StatCard`, ΓÇª). Legacy AI components (**`AIChatPanel`, `TriageDashboard`, `FindingCard`**) are migrated to primitives only as their phases modify them ΓÇö no opportunistic rewrites of untouched pages. |
 | Nav maintenance | New nav entries (Phase 5) update `layouts/Sidebar.jsx` (authoritative), `CommandPalette.jsx:14-23` default actions, `layouts/UIComponents.jsx` `pageConfig`; stale `config/navigation.js` is deleted (dead code, July-spec-sanctioned). |
 
 **Infra note:** nginx `proxy_read_timeout 120s` ΓÇö safe for SSE only if frames arrive <120s apart (backend heartbeats); the chat client's 300s axios timeout becomes moot once streaming.
 
 ---
 
 ## 3. Phase 1 ΓÇö Chat: Streaming + Citations
diff --git a/frontend/src/hooks/useSSEStream.js b/frontend/src/hooks/useSSEStream.js
new file mode 100644
index 0000000..d542ffd
--- /dev/null
+++ b/frontend/src/hooks/useSSEStream.js
@@ -0,0 +1,62 @@
+import { useCallback, useEffect, useRef, useState } from "react";
+import { streamChat, AIStreamError } from "../services/aiClient";
+
+export function useSSEStream() {
+  const [status, setStatus] = useState("idle");
+  const [error, setError] = useState(null);
+  const controllerRef = useRef(null);
+
+  const send = useCallback(async ({ scanId, message, history, onEvent }) => {
+    controllerRef.current?.abort();
+    const controller = new AbortController();
+    controllerRef.current = controller;
+    setError(null);
+    setStatus("connecting");
+    let sawFrame = false;
+    try {
+      await streamChat({
+        scanId,
+        message,
+        conversationHistory: history,
+        signal: controller.signal,
+        onEvent: (event) => {
+          if (!sawFrame) {
+            sawFrame = true;
+            setStatus("streaming");
+          }
+          onEvent(event);
+        },
+      });
+      if (controllerRef.current === controller) setStatus("done");
+      return { status: "done", error: null };
+    } catch (err) {
+      const isCurrent = controllerRef.current === controller;
+      if (err.name === "AbortError") {
+        if (isCurrent) setStatus("done");
+        return { status: "aborted", error: null };
+      }
+      if (isCurrent) setError(err);
+      if (err instanceof AIStreamError && err.kind === "rate_limited") {
+        if (isCurrent) setStatus("rate_limited");
+        return { status: "rate_limited", error: err };
+      }
+      if (isCurrent) setStatus("error");
+      return { status: "error", error: err };
+    } finally {
+      if (controllerRef.current === controller) controllerRef.current = null;
+    }
+  }, []);
+
+  const abort = useCallback(() => {
+    controllerRef.current?.abort();
+  }, []);
+
+  useEffect(
+    () => () => {
+      controllerRef.current?.abort();
+    },
+    []
+  );
+
+  return { status, error, send, abort };
+}
diff --git a/frontend/src/hooks/useSSEStream.test.jsx b/frontend/src/hooks/useSSEStream.test.jsx
new file mode 100644
index 0000000..193930e
--- /dev/null
+++ b/frontend/src/hooks/useSSEStream.test.jsx
@@ -0,0 +1,186 @@
+import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
+import { renderHook, act } from "@testing-library/react";
+
+vi.mock("@services/aiClient", async (importOriginal) => {
+  const actual = await importOriginal();
+  return { ...actual, streamChat: vi.fn() };
+});
+
+const { streamChat, AIStreamError } = await import("@services/aiClient");
+import { useSSEStream } from "./useSSEStream";
+
+describe("useSSEStream", () => {
+  beforeEach(() => vi.clearAllMocks());
+  afterEach(() => vi.unstubAllGlobals());
+
+  it("walks idle ΓåÆ connecting ΓåÆ streaming ΓåÆ done and forwards events", async () => {
+    const statuses = [];
+    streamChat.mockImplementation(async ({ onEvent }) => {
+      statuses.push("during-send");
+      onEvent({ type: "delta", text: "a" });
+      onEvent({ type: "done", reply: "a", citations: [], model_used: "m" });
+    });
+    const { result } = renderHook(() => useSSEStream());
+    expect(result.current.status).toBe("idle");
+
+    const seen = [];
+    let outcome;
+    await act(async () => {
+      outcome = await result.current.send({
+        scanId: "s",
+        message: "x",
+        history: [],
+        onEvent: (e) => seen.push(e.type),
+      });
+    });
+
+    expect(result.current.status).toBe("done");
+    expect(outcome).toEqual({ status: "done", error: null });
+    expect(seen).toEqual(["delta", "done"]);
+  });
+
+  it("sets rate_limited with retryAfter on 429", async () => {
+    const err = new AIStreamError("Rate limit exceeded.", {
+      status: 429,
+      kind: "rate_limited",
+      retryAfter: 30,
+    });
+    streamChat.mockRejectedValue(err);
+    const { result } = renderHook(() => useSSEStream());
+    let outcome;
+    await act(async () => {
+      outcome = await result.current.send({
+        scanId: "s",
+        message: "x",
+        history: [],
+        onEvent: () => {},
+      });
+    });
+    expect(outcome.status).toBe("rate_limited");
+    expect(outcome.error.retryAfter).toBe(30);
+    expect(result.current.status).toBe("rate_limited");
+  });
+
+  it("sets error state on other failures", async () => {
+    streamChat.mockRejectedValue(new AIStreamError("boom", { kind: "server" }));
+    const { result } = renderHook(() => useSSEStream());
+    let outcome;
+    await act(async () => {
+      outcome = await result.current.send({
+        scanId: "s",
+        message: "x",
+        history: [],
+        onEvent: () => {},
+      });
+    });
+    expect(outcome.status).toBe("error");
+    expect(result.current.status).toBe("error");
+    expect(result.current.error.message).toBe("boom");
+  });
+
+  it("abort() resolves outcome aborted and lands on done", async () => {
+    let rejectStream;
+    streamChat.mockImplementation(
+      ({ signal }) =>
+        new Promise((resolve, reject) => {
+          rejectStream = reject;
+          signal.addEventListener("abort", () => {
+            const e = new Error("aborted");
+            e.name = "AbortError";
+            reject(e);
+          });
+        })
+    );
+    const { result } = renderHook(() => useSSEStream());
+    let outcome;
+    await act(async () => {
+      const p = result.current.send({ scanId: "s", message: "x", history: [], onEvent: () => {} });
+      result.current.abort();
+      outcome = await p;
+    });
+    expect(outcome).toEqual({ status: "aborted", error: null });
+    expect(result.current.status).toBe("done");
+    expect(rejectStream).toBeDefined();
+  });
+
+  it("overlapping send aborts the first stream and a stale settle cannot overwrite the second's state", async () => {
+    const first = { signal: null, reject: null };
+    let resolveSecond;
+    let calls = 0;
+    streamChat.mockImplementation(({ signal }) => {
+      calls += 1;
+      if (calls === 1) {
+        first.signal = signal;
+        return new Promise((_, reject) => {
+          first.reject = reject;
+        });
+      }
+      return new Promise((resolve) => {
+        resolveSecond = resolve;
+      });
+    });
+    const { result } = renderHook(() => useSSEStream());
+
+    let firstOutcome;
+    await act(async () => {
+      firstOutcome = result.current.send({
+        scanId: "s",
+        message: "a",
+        history: [],
+        onEvent: () => {},
+      });
+    });
+    expect(first.signal.aborted).toBe(false);
+
+    let secondOutcome;
+    await act(async () => {
+      secondOutcome = result.current.send({
+        scanId: "s",
+        message: "b",
+        history: [],
+        onEvent: () => {},
+      });
+    });
+    expect(first.signal.aborted).toBe(true);
+
+    await act(async () => {
+      resolveSecond();
+      secondOutcome = await secondOutcome;
+    });
+    expect(secondOutcome).toEqual({ status: "done", error: null });
+    expect(result.current.status).toBe("done");
+
+    await act(async () => {
+      first.reject(new AIStreamError("late failure", { kind: "server" }));
+      firstOutcome = await firstOutcome;
+    });
+    expect(firstOutcome).toEqual({ status: "error", error: expect.any(Error) });
+    expect(result.current.status).toBe("done");
+    expect(result.current.error).toBeNull();
+  });
+
+  it("aborts the in-flight request when the hook unmounts", async () => {
+    let capturedSignal;
+    streamChat.mockImplementation(
+      ({ signal }) =>
+        new Promise((_, reject) => {
+          capturedSignal = signal;
+          signal.addEventListener("abort", () => {
+            const e = new Error("aborted");
+            e.name = "AbortError";
+            reject(e);
+          });
+        })
+    );
+    const { result, unmount } = renderHook(() => useSSEStream());
+    await act(async () => {
+      result.current.send({ scanId: "s", message: "x", history: [], onEvent: () => {} });
+    });
+    expect(capturedSignal).toBeDefined();
+    expect(capturedSignal.aborted).toBe(false);
+
+    unmount();
+    expect(capturedSignal.aborted).toBe(true);
+    await act(async () => {});
+  });
+});
