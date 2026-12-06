### Task 7: Frontend — `useRowSelection` + `useBulkLabel` (undo toast)

**Files:**
- Create: `frontend/src/hooks/useRowSelection.js` · `frontend/src/hooks/useRowSelection.test.jsx` · `frontend/src/hooks/useBulkLabel.js` · `frontend/src/hooks/useBulkLabel.test.jsx`

**Interfaces:**
- Consumes: `labelsAPI.setFindingLabel`; report cache `["report", reportId]` + triage caches `["triage", scanId]` (both sources consulted for prior labels); react-hot-toast custom toast with `duration: 5000`.
- Produces:
  - `useRowSelection() -> { selectedIds:Set, count, isSelected(id), toggle(id, {shift, orderedIds}), clear() }` — shift-click extends from the last anchor across `orderedIds`.
  - `useBulkLabel({ reportId, scanId }) -> { applyLabels(findingIds, label) }` — applies **sequentially** (per spec), records prior labels from caches (report `findings`/`scan_results`, triage `ranked_findings` fallback; cache miss → prior `null`), invalidates both keys, then: 0 ok → `toast.error("Couldn't label N finding(s)")` (no undo); partial → `toast.error("K/N labels saved")` + undo toast; full → undo toast only. Undo toast = custom toast `Labeled N finding(s) as <past>` + **Undo** button, `{ duration: 5000 }`; undo restores priors **sequentially**, then `toast.success("Change undone")` or the exact spec copy `toast.error("<restored>/<total> restored")` on partial failure; always re-invalidates.

- [ ] **Step 1: Write the failing tests** — create `frontend/src/hooks/useRowSelection.test.jsx`:

```jsx
import { describe, it, expect } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useRowSelection } from "./useRowSelection";

const IDS = ["f1", "f2", "f3", "f4"];

describe("useRowSelection", () => {
  it("toggles single rows", () => {
    const { result } = renderHook(() => useRowSelection());
    act(() => result.current.toggle("f2"));
    expect(result.current.isSelected("f2")).toBe(true);
    expect(result.current.count).toBe(1);
    act(() => result.current.toggle("f2"));
    expect(result.current.count).toBe(0);
  });

  it("extends a range on shift-click from the anchor", () => {
    const { result } = renderHook(() => useRowSelection());
    act(() => result.current.toggle("f2", { orderedIds: IDS }));
    act(() => result.current.toggle("f4", { shift: true, orderedIds: IDS }));
    expect([...result.current.selectedIds].sort()).toEqual(["f2", "f3", "f4"]);
    act(() => result.current.toggle("f1", { shift: true, orderedIds: IDS }));
    expect(result.current.count).toBe(4);
  });

  it("clears everything", () => {
    const { result } = renderHook(() => useRowSelection());
    act(() => result.current.toggle("f1"));
    act(() => result.current.clear());
    expect(result.current.count).toBe(0);
  });
});
```

Create `frontend/src/hooks/useBulkLabel.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { labelsAPI } from "../services/api";
import { useBulkLabel } from "./useBulkLabel";

vi.mock("../services/api", () => ({
  labelsAPI: { setFindingLabel: vi.fn() },
}));

vi.mock("react-hot-toast", () => {
  const toastMock = Object.assign(vi.fn(), {
    success: vi.fn(),
    error: vi.fn(),
    dismiss: vi.fn(),
  });
  return { default: toastMock };
});

const REPORT = {
  scan_id: "s1",
  scan_results: [
    {
      findings: [
        { id: "f1", triage_label: null },
        { id: "f2", triage_label: "accepted" },
      ],
    },
  ],
};

function setup() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  queryClient.setQueryData(["report", "r1"], REPORT);
  const wrapper = ({ children }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
  const hook = renderHook(() => useBulkLabel({ reportId: "r1", scanId: "s1" }), {
    wrapper,
  });
  return { queryClient, hook };
}

beforeEach(() => {
  vi.clearAllMocks();
  labelsAPI.setFindingLabel.mockResolvedValue({ triage_label: "dismissed" });
});

describe("useBulkLabel", () => {
  it("applies sequentially and shows a 5s undo toast that restores prior labels", async () => {
    const { hook } = setup();

    await act(async () => {
      await hook.result.current.applyLabels(["f1", "f2"], "dismissed");
    });

    expect(labelsAPI.setFindingLabel.mock.calls).toEqual([
      ["s1", "f1", "dismissed"],
      ["s1", "f2", "dismissed"],
    ]);
    expect(toast).toHaveBeenCalledWith(expect.any(Function), { duration: 5000 });

    const undoToast = toast.mock.calls[0][0];
    const view = undoToast({ id: "t1" });
    await act(async () => {
      await view.props.children[1].props.onClick();
    });

    expect(toast.dismiss).toHaveBeenCalledWith("t1");
    const restoreCalls = labelsAPI.setFindingLabel.mock.calls.slice(2);
    expect(restoreCalls).toEqual([
      ["s1", "f1", null],
      ["s1", "f2", "accepted"],
    ]);
    expect(toast.success).toHaveBeenCalledWith("Change undone");
  });

  it("reports partial apply and still offers undo", async () => {
    const { hook } = setup();
    labelsAPI.setFindingLabel
      .mockResolvedValueOnce({ triage_label: "dismissed" })
      .mockRejectedValueOnce(new Error("500"));

    await act(async () => {
      await hook.result.current.applyLabels(["f1", "f2"], "dismissed");
    });

    expect(toast.error).toHaveBeenCalledWith("1/2 labels saved");
    expect(toast).toHaveBeenCalledWith(expect.any(Function), { duration: 5000 });
  });

  it("reports N/M restored when an undo write fails", async () => {
    const { hook } = setup();
    labelsAPI.setFindingLabel.mockResolvedValueOnce({ triage_label: "dismissed" });

    await act(async () => {
      await hook.result.current.applyLabels(["f1", "f2"], "dismissed");
    });
    vi.clearAllMocks();
    labelsAPI.setFindingLabel
      .mockRejectedValueOnce(new Error("500"))
      .mockResolvedValueOnce({ triage_label: "accepted" });

    const undoToast = toast.mock.calls[0][0];
    await act(async () => {
      await undoToast({ id: "t1" }).props.children[1].props.onClick();
    });

    expect(toast.error).toHaveBeenCalledWith("1/2 restored");
  });

  it("errors without an undo toast when everything fails", async () => {
    const { hook } = setup();
    labelsAPI.setFindingLabel.mockRejectedValue(new Error("500"));

    await act(async () => {
      await hook.result.current.applyLabels(["f1", "f2"], "accepted");
    });

    expect(toast.error).toHaveBeenCalledWith("Couldn't label 2 findings");
    expect(toast).not.toHaveBeenCalled();
  });
});
```

Note: `vi.clearAllMocks()` inside test 3 also clears the `toast` fn mock — re-calling `toast.mock.calls[0][0]` after clear grabs the *next* toast (the undo toast created during that test's apply, since apply ran before the clear). To avoid ambiguity, capture the undo toast reference **before** clearing: restructure test 3 as: apply (capture `const undoToast = toast.mock.calls[0][0]` immediately), then reconfigure `labelsAPI` mocks via `mockRejectedValueOnce`/`mockResolvedValueOnce` (no `clearAllMocks`), then invoke `undoToast`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/hooks/useRowSelection.test.jsx src/hooks/useBulkLabel.test.jsx`
Expected: FAIL — modules do not exist.

- [ ] **Step 3: Implement `frontend/src/hooks/useRowSelection.js`**

```js
import { useCallback, useRef, useState } from "react";

export function useRowSelection() {
  const [selectedIds, setSelectedIds] = useState(() => new Set());
  const anchorIdRef = useRef(null);

  const toggle = useCallback((id, { shift = false, orderedIds = [] } = {}) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      const anchor = anchorIdRef.current;
      const hasRange =
        shift &&
        anchor &&
        orderedIds.includes(anchor) &&
        orderedIds.includes(id) &&
        anchor !== id;

      if (hasRange) {
        const a = orderedIds.indexOf(anchor);
        const b = orderedIds.indexOf(id);
        const [lo, hi] = a <= b ? [a, b] : [b, a];
        for (const rowId of orderedIds.slice(lo, hi + 1)) next.add(rowId);
      } else if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      anchorIdRef.current = id;
      return next;
    });
  }, []);

  const clear = useCallback(() => {
    anchorIdRef.current = null;
    setSelectedIds(new Set());
  }, []);

  return {
    selectedIds,
    count: selectedIds.size,
    isSelected: (id) => selectedIds.has(id),
    toggle,
    clear,
  };
}
```

- [ ] **Step 4: Implement `frontend/src/hooks/useBulkLabel.js`**

```js
import { useCallback } from "react";
import { useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { labelsAPI } from "../services/api";
import { displayLabel } from "../utils/labels";

function collectPriorLabels(queryClient, reportId, scanId, findingIds) {
  const known = new Map();

  const report = queryClient.getQueryData(["report", reportId]);
  for (const f of report?.findings ?? []) known.set(f.id, f.triage_label ?? null);
  for (const sr of report?.scan_results ?? []) {
    for (const f of sr.findings ?? []) known.set(f.id, f.triage_label ?? null);
  }

  const triageEntries = queryClient.getQueriesData({ queryKey: ["triage", scanId] });
  for (const [, triage] of triageEntries) {
    for (const rf of triage?.ranked_findings ?? []) {
      if (!known.has(rf.finding_id)) known.set(rf.finding_id, rf.triage_label ?? null);
    }
  }

  return findingIds.map((id) => ({ findingId: id, label: known.get(id) ?? null }));
}

export function useBulkLabel({ reportId, scanId }) {
  const queryClient = useQueryClient();

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["report", reportId] });
    queryClient.invalidateQueries({ queryKey: ["triage", scanId] });
  };

  const applyLabels = useCallback(
    async (findingIds, label) => {
      if (!findingIds.length) return;

      const prior = collectPriorLabels(queryClient, reportId, scanId, findingIds);
      const total = findingIds.length;
      let ok = 0;

      for (const findingId of findingIds) {
        try {
          await labelsAPI.setFindingLabel(scanId, findingId, label);
          ok += 1;
        } catch (error) {
          console.error("Bulk label failed for", findingId, error);
        }
      }
      invalidate();

      const restore = async () => {
        let restored = 0;
        for (const entry of prior) {
          try {
            await labelsAPI.setFindingLabel(scanId, entry.findingId, entry.label);
            restored += 1;
          } catch (error) {
            console.error("Undo failed for", entry.findingId, error);
          }
        }
        invalidate();
        if (restored === total) {
          toast.success("Change undone");
        } else {
          toast.error(`${restored}/${total} restored`);
        }
      };

      if (ok === 0) {
        toast.error(`Couldn't label ${total} finding${total === 1 ? "" : "s"}`);
        return;
      }
      if (ok < total) {
        toast.error(`${ok}/${total} labels saved`);
      }

      toast(
        (t) => (
          <span className="flex items-center gap-3 text-sm text-gray-200">
            <span>
              Labeled {ok} finding{ok === 1 ? "" : "s"} as {displayLabel(label)}
            </span>
            <button
              type="button"
              className="font-semibold underline text-cyan-300 hover:text-cyan-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500"
              onClick={() => {
                toast.dismiss(t.id);
                restore();
              }}
            >
              Undo
            </button>
          </span>
        ),
        { duration: 5000 }
      );
    },
    [queryClient, reportId, scanId]
  );

  return { applyLabels };
}
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cmd /c npm test -- src/hooks/`
Expected: PASS — new 3 + 4 tests plus pre-existing `useAIFeatures`/`useConversation`/`useSSEStream`.

- [ ] **Step 6: Commit**

```powershell
git add frontend/src/hooks/useRowSelection.js frontend/src/hooks/useRowSelection.test.jsx frontend/src/hooks/useBulkLabel.js frontend/src/hooks/useBulkLabel.test.jsx
git commit -m "feat: row selection and bulk labeling with undo"
```

---

