### Task 4: Frontend â€” `useSSEStream` hook

**Files:**
- Create: `frontend/src/hooks/useSSEStream.js`, `frontend/src/hooks/useSSEStream.test.jsx`

**Interfaces:**
- Consumes: `streamChat`, `AIStreamError` from `services/aiClient`.
- Produces (exact, used by Task 7): `useSSEStream() -> {status, error, send, abort}` where
  - `status`: `"idle" | "connecting" | "streaming" | "done" | "error" | "rate_limited"`
  - `send({scanId, message, history, onEvent}) -> Promise<{status: "done"|"aborted"|"error"|"rate_limited", error: AIStreamError|null}>` â€” `status` state machine advances (connecting â†’ streaming on first frame â†’ done/error/rate_limited); on `AbortError` resolves `{status:"aborted"}` and sets state `done`.
  - `abort()` â€” aborts the in-flight stream (no-op if idle).

- [ ] **Step 1: Write the failing test** â€” create `frontend/src/hooks/useSSEStream.test.jsx`:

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

  it("walks idle â†’ connecting â†’ streaming â†’ done and forwards events", async () => {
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
Expected: FAIL â€” `Failed to resolve import "./useSSEStream"`.

- [ ] **Step 3: Implement** â€” create `frontend/src/hooks/useSSEStream.js`:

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

