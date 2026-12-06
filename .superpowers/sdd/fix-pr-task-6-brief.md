### Task 6: `useFixRun` hydration + persisted reject

**Files:**
- Modify: `frontend/src/hooks/useFixRun.js`
- Test: `frontend/src/hooks/useFixRun.test.jsx`

**Interfaces:**
- Consumes: `autoFixGetState`, `autoFixDiscard` (Task 5); server states `none | awaiting_approval | pr_created | verified`.
- Produces: hook behavior â€” `run` hydrates once from server on mount when cache is empty; `reject()` now calls `autoFixDiscard` (success â†’ clear run/error + success toast; failure â†’ keep run + `toast.error("Could not discard the proposal")`); GET failures resolve to `EMPTY_STATE` (no `error`).

- [ ] **Step 1: Update the test mocks and rewrite the two behavior-changed tests**

In `frontend/src/hooks/useFixRun.test.jsx`:

Replace the mock factory (lines 5-8) with:

```js
vi.mock("../services/aiClient", () => ({
  autoFixPropose: vi.fn(),
  autoFixApprove: vi.fn(),
  autoFixGetState: vi.fn(),
  autoFixDiscard: vi.fn(),
}));
```

Replace the import (line 13) with:

```js
import { autoFixPropose, autoFixApprove, autoFixGetState, autoFixDiscard } from "../services/aiClient";
```

Replace `beforeEach` (lines 35-37) with:

```js
beforeEach(() => {
  vi.clearAllMocks();
  autoFixGetState.mockResolvedValue({ status: "none", finding_id: "f-1" });
});
```

Replace the test `"stays idle with no calls on mount"` (lines 57-63) with:

```js
  it("hydrates a no-state finding from the server on mount", async () => {
    const { wrapper } = makeWrapper();
    const { result } = renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1" }), { wrapper });

    await waitFor(() =>
      expect(autoFixGetState).toHaveBeenCalledWith({ scanId: "s1", findingId: "f-1" })
    );
    expect(result.current.run).toBeNull();
    expect(result.current.error).toBeNull();
    expect(autoFixPropose).not.toHaveBeenCalled();
  });
```

Replace the test `"rejects client-side with a toast"` (lines 162-173) with:

```js
  it("discards a pending proposal server-side on reject", async () => {
    autoFixPropose.mockResolvedValue(AWAITING);
    autoFixDiscard.mockResolvedValue({ status: "discarded" });
    const { wrapper } = makeWrapper();
    const { result } = renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1" }), { wrapper });

    act(() => result.current.propose({ scanId: "s1", findingId: "f-1" }));
    await waitFor(() => expect(result.current.run).not.toBeNull());
    act(() => result.current.reject());
    await waitFor(() => expect(result.current.run).toBeNull());
    expect(autoFixDiscard).toHaveBeenCalledWith({ scanId: "s1", findingId: "f-1" });
    expect(result.current.history.at(-1)).toMatchObject({ action: "reject", status: "dismissed" });
    expect(toast.success).toHaveBeenCalledWith("Proposal rejected â€” nothing was applied");
  });
```

In the test `"restores cached state on remount without re-proposing"` (lines 175-187) insert after `first.unmount();`:

```js
    autoFixGetState.mockClear();
```

and change the final two assertions to:

```js
    expect(second.result.current.run?.status).toBe("awaiting_approval");
    expect(autoFixPropose).not.toHaveBeenCalled();
    expect(autoFixGetState).not.toHaveBeenCalled();
```

- [ ] **Step 2: Add the new hydration/reject tests**

Append inside the `describe("useFixRun", ...)` block:

```js
  it("hydrates a pending proposal from the server on mount", async () => {
    autoFixGetState.mockResolvedValue({
      status: "awaiting_approval",
      finding_id: "f-1",
      file_path: "src/app.py",
      diff: "@@ -1,1 +1,1 @@\n-a\n+b",
      model_used: "groq/openai/gpt-oss-120b",
      created_at: "2026-10-19T00:00:00Z",
    });
    const { wrapper } = makeWrapper();
    const { result } = renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1" }), { wrapper });

    await waitFor(() => expect(result.current.run?.status).toBe("awaiting_approval"));
    expect(result.current.run.diff).toContain("+b");
    expect(result.current.run.model_used).toBe("groq/openai/gpt-oss-120b");
    expect(result.current.history).toEqual([]);
    expect(autoFixPropose).not.toHaveBeenCalled();
    expect(autoFixApprove).not.toHaveBeenCalled();
  });

  it("hydrates an opened PR without diff or session history", async () => {
    autoFixGetState.mockResolvedValue({
      status: "verified",
      finding_id: "f-1",
      file_path: "src/app.py",
      pr_url: "https://x/pull/1",
    });
    const { wrapper } = makeWrapper();
    const { result } = renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1" }), { wrapper });

    await waitFor(() => expect(result.current.run?.status).toBe("verified"));
    expect(result.current.run.pr_url).toBe("https://x/pull/1");
    expect(result.current.run.diff).toBe("");
    expect(result.current.history).toEqual([]);
  });

  it("fails soft when the state read fails", async () => {
    autoFixGetState.mockRejectedValue(axiosError(502, "Auto-fix failed"));
    const { client, wrapper } = makeWrapper();
    const { result } = renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1" }), { wrapper });

    await waitFor(() =>
      expect(client.getQueryState(["fix-run", "s1", "f-1"])?.status).toBe("success")
    );
    expect(result.current.run).toBeNull();
    expect(result.current.error).toBeNull();
  });

  it("keeps the run and warns when discard fails", async () => {
    autoFixPropose.mockResolvedValue(AWAITING);
    autoFixDiscard.mockRejectedValue(axiosError(502, "boom"));
    const { wrapper } = makeWrapper();
    const { result } = renderHook(() => useFixRun({ scanId: "s1", findingId: "f-1" }), { wrapper });

    act(() => result.current.propose({ scanId: "s1", findingId: "f-1" }));
    await waitFor(() => expect(result.current.run).not.toBeNull());
    act(() => result.current.reject());
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Could not discard the proposal"));
    expect(result.current.run?.status).toBe("awaiting_approval");
    expect(result.current.error).toBeNull();
  });
```

- [ ] **Step 3: Run the tests to verify they fail**

Run (workdir `frontend`): `cmd /c "npx vitest run src/hooks/useFixRun.test.jsx"`

Expected: FAIL â€” `autoFixGetState` never called / `autoFixDiscard` undefined.

- [ ] **Step 4: Implement the hook changes**

In `frontend/src/hooks/useFixRun.js`:

Replace the import (line 3):

```js
import { autoFixApprove, autoFixDiscard, autoFixGetState, autoFixPropose } from "../services/aiClient";
```

Add above `export function useFixRun` (after `PROPOSE_TOASTS`):

```js
const mapStateToRun = (state) => {
  if (!state || state.status === "none") return null;
  if (state.status === "awaiting_approval") {
    return {
      status: state.status,
      finding_id: state.finding_id,
      file_path: state.file_path || "",
      diff: state.diff || "",
      model_used: state.model_used || "",
      created_at: state.created_at ?? null,
    };
  }
  return {
    status: state.status,
    finding_id: state.finding_id,
    file_path: state.file_path || "",
    pr_url: state.pr_url ?? null,
  };
};
```

Replace the `useQuery` block (lines 40-49) with:

```js
  const { data } = useQuery({
    queryKey,
    queryFn: async () => {
      try {
        const state = await autoFixGetState({ scanId, findingId });
        return { ...EMPTY_STATE, run: mapStateToRun(state) };
      } catch {
        return EMPTY_STATE;
      }
    },
    enabled: Boolean(scanId && findingId),
    staleTime: Infinity,
    gcTime: CACHE_MS,
    retry: false,
    refetchInterval: false,
    refetchOnReconnect: false,
  });
```

Replace the `reject` function (lines 115-121) with:

```js
  const discard = useMutation({
    mutationFn: () => {
      if (!scanId || !findingId) throw new Error("Fix run requires scanId and findingId");
      return autoFixDiscard({ scanId, findingId });
    },
    retry: false,
    onSuccess: () => {
      update({ scanId, findingId }, (prev) =>
        withHistory({ ...prev, run: null, error: null }, "reject", "dismissed", true)
      );
      toast.success("Proposal rejected â€” nothing was applied");
    },
    onError: () => {
      toast.error("Could not discard the proposal");
    },
  });

  const reject = () => {
    if (!scanId || !findingId) return;
    discard.mutate();
  };
```

- [ ] **Step 5: Run the tests to verify they pass**

Run (workdir `frontend`): `cmd /c "npx vitest run src/hooks/useFixRun.test.jsx"`

Expected: all pass (12 â†’ 16 in this file).

- [ ] **Step 6: Prettier + commit**

```powershell
cmd /c "npx prettier --write src/hooks/useFixRun.js src/hooks/useFixRun.test.jsx"
git add frontend/src/hooks/useFixRun.js frontend/src/hooks/useFixRun.test.jsx
git commit -m "feat(fix-pr): hydrate fix state into useFixRun and persist reject"
```

---


