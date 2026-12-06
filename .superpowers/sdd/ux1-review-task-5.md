## Commits
181682e feat: conversation store + feature flags hooks

## Diff stat
 frontend/src/hooks/useAIFeatures.js         | 10 ++++
 frontend/src/hooks/useAIFeatures.test.jsx   | 41 ++++++++++++++
 frontend/src/hooks/useConversation.js       | 87 +++++++++++++++++++++++++++++
 frontend/src/hooks/useConversation.test.jsx | 77 +++++++++++++++++++++++++
 4 files changed, 215 insertions(+)

## Full diff (U10)
diff --git a/frontend/src/hooks/useAIFeatures.js b/frontend/src/hooks/useAIFeatures.js
new file mode 100644
index 0000000..734e704
--- /dev/null
+++ b/frontend/src/hooks/useAIFeatures.js
@@ -0,0 +1,10 @@
+import { useQuery } from "@tanstack/react-query";
+import { getAIFeatures } from "../services/aiClient";
+
+export function useAIFeatures() {
+  return useQuery({
+    queryKey: ["ai-features"],
+    queryFn: getAIFeatures,
+    staleTime: 5 * 60 * 1000,
+  });
+}
diff --git a/frontend/src/hooks/useAIFeatures.test.jsx b/frontend/src/hooks/useAIFeatures.test.jsx
new file mode 100644
index 0000000..a1152cc
--- /dev/null
+++ b/frontend/src/hooks/useAIFeatures.test.jsx
@@ -0,0 +1,41 @@
+import { describe, it, expect, vi, beforeEach } from "vitest";
+import { renderHook, waitFor } from "@testing-library/react";
+import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
+
+vi.mock("@services/aiClient", async (importOriginal) => {
+  const actual = await importOriginal();
+  return { ...actual, getAIFeatures: vi.fn() };
+});
+
+const { getAIFeatures } = await import("@services/aiClient");
+import { useAIFeatures } from "./useAIFeatures";
+
+function wrapper({ children }) {
+  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
+  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
+}
+
+describe("useAIFeatures", () => {
+  beforeEach(() => vi.clearAllMocks());
+
+  it("resolves flags from getAIFeatures", async () => {
+    getAIFeatures.mockResolvedValue({
+      investigate_agent_enabled: true,
+      ml_isolation_forest_enabled: false,
+    });
+    const { result } = renderHook(() => useAIFeatures(), { wrapper });
+    await waitFor(() =>
+      expect(result.current.data).toEqual({
+        investigate_agent_enabled: true,
+        ml_isolation_forest_enabled: false,
+      })
+    );
+    expect(result.current.isError).toBe(false);
+  });
+
+  it("surfaces fetch failure as isError", async () => {
+    getAIFeatures.mockRejectedValue(new Error("features request failed (500)"));
+    const { result } = renderHook(() => useAIFeatures(), { wrapper });
+    await waitFor(() => expect(result.current.isError).toBe(true));
+  });
+});
diff --git a/frontend/src/hooks/useConversation.js b/frontend/src/hooks/useConversation.js
new file mode 100644
index 0000000..95e8147
--- /dev/null
+++ b/frontend/src/hooks/useConversation.js
@@ -0,0 +1,87 @@
+import { useCallback, useSyncExternalStore } from "react";
+
+const stores = new Map();
+let seq = 0;
+
+function getStore(scanId) {
+  if (!stores.has(scanId)) {
+    stores.set(scanId, { messages: [], listeners: new Set() });
+  }
+  return stores.get(scanId);
+}
+
+function notify(store) {
+  store.listeners.forEach((listener) => listener());
+}
+
+export function useConversation(scanId) {
+  const store = getStore(scanId);
+
+  const subscribe = useCallback(
+    (listener) => {
+      store.listeners.add(listener);
+      return () => store.listeners.delete(listener);
+    },
+    [store]
+  );
+  const getSnapshot = useCallback(() => store.messages, [store]);
+  const messages = useSyncExternalStore(subscribe, getSnapshot);
+
+  const update = useCallback(
+    (fn) => {
+      store.messages = fn(store.messages);
+      notify(store);
+    },
+    [store]
+  );
+
+  const mapMessage = useCallback(
+    (id, patch) => {
+      update((list) => list.map((m) => (m.id === id ? { ...m, ...patch(m) } : m)));
+    },
+    [update]
+  );
+
+  return {
+    messages,
+    pushUser: (content) => {
+      seq += 1;
+      update((list) => [...list, { id: `u-${seq}`, role: "user", content }]);
+    },
+    beginAssistant: () => {
+      seq += 1;
+      const id = seq;
+      update((list) => [
+        ...list,
+        {
+          id,
+          role: "assistant",
+          streaming: true,
+          text: "",
+          citations: null,
+          model: null,
+          isError: false,
+        },
+      ]);
+      return id;
+    },
+    appendDelta: (id, text) => mapMessage(id, (m) => ({ text: m.text + text })),
+    finishAssistant: (id, { reply, citations, model_used }) =>
+      mapMessage(id, (m) =>
+        m.streaming
+          ? { streaming: false, text: reply, content: reply, citations, model: model_used }
+          : m
+      ),
+    settleAssistant: (id) =>
+      mapMessage(id, (m) =>
+        m.streaming
+          ? { streaming: false, partial: true, ...(m.text ? { content: m.text } : {}) }
+          : m
+      ),
+    failAssistant: (id, detail) =>
+      mapMessage(id, () => ({ streaming: false, isError: true, content: detail })),
+    removeMessage: (id) => update((list) => list.filter((m) => m.id !== id)),
+    getMessage: (id) => store.messages.find((m) => m.id === id),
+    clear: () => update(() => []),
+  };
+}
diff --git a/frontend/src/hooks/useConversation.test.jsx b/frontend/src/hooks/useConversation.test.jsx
new file mode 100644
index 0000000..2b76887
--- /dev/null
+++ b/frontend/src/hooks/useConversation.test.jsx
@@ -0,0 +1,77 @@
+import { describe, it, expect } from "vitest";
+import { renderHook, act } from "@testing-library/react";
+import { useConversation } from "./useConversation";
+
+describe("useConversation", () => {
+  it("streams a message end-to-end and isolates stores per scan", () => {
+    const { result } = renderHook(() => useConversation("scan-A"));
+    const { result: other } = renderHook(() => useConversation("scan-B"));
+
+    act(() => result.current.pushUser("hello"));
+    let id;
+    act(() => {
+      id = result.current.beginAssistant();
+    });
+    act(() => result.current.appendDelta(id, "wor"));
+    act(() => result.current.appendDelta(id, "ld"));
+
+    expect(result.current.messages).toHaveLength(2);
+    expect(result.current.messages[1]).toMatchObject({ streaming: true, text: "world" });
+    expect(other.current.messages).toHaveLength(0);
+
+    act(() =>
+      result.current.finishAssistant(id, { reply: "world", citations: [{ n: 1 }], model_used: "m" })
+    );
+    expect(result.current.messages[1]).toMatchObject({
+      streaming: false,
+      content: "world",
+      model: "m",
+    });
+    expect(result.current.messages[1].citations).toEqual([{ n: 1 }]);
+  });
+
+  it("settleAssistant keeps partial text and is idempotent", () => {
+    const { result } = renderHook(() => useConversation("scan-partial"));
+    let id;
+    act(() => {
+      id = result.current.beginAssistant();
+    });
+    act(() => result.current.appendDelta(id, "half an answer"));
+    act(() => result.current.settleAssistant(id));
+    act(() => result.current.settleAssistant(id));
+    const msg = result.current.getMessage(id);
+    expect(msg).toMatchObject({ streaming: false, partial: true, content: "half an answer" });
+  });
+
+  it("finishAssistant after settle does not clobber", () => {
+    const { result } = renderHook(() => useConversation("scan-race"));
+    let id;
+    act(() => {
+      id = result.current.beginAssistant();
+    });
+    act(() => result.current.settleAssistant(id));
+    act(() =>
+      result.current.finishAssistant(id, { reply: "full", citations: [], model_used: "m" })
+    );
+    expect(result.current.getMessage(id).content).toBeUndefined();
+  });
+
+  it("failAssistant marks error; removeMessage drops; clear empties", () => {
+    const { result } = renderHook(() => useConversation("scan-fail"));
+    act(() => result.current.pushUser("q"));
+    let id;
+    act(() => {
+      id = result.current.beginAssistant();
+    });
+    act(() => result.current.failAssistant(id, "boom"));
+    expect(result.current.getMessage(id)).toMatchObject({
+      isError: true,
+      content: "boom",
+      streaming: false,
+    });
+    act(() => result.current.removeMessage(id));
+    expect(result.current.messages).toHaveLength(1);
+    act(() => result.current.clear());
+    expect(result.current.messages).toHaveLength(0);
+  });
+});
