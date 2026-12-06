### Task 3: Frontend — `utils/labels.js` + `useLabelFinding` optimistic hook

**Files:**
- Create: `frontend/src/utils/labels.js` · `frontend/src/hooks/useLabelFinding.js` · `frontend/src/hooks/useLabelFinding.test.jsx`

**Interfaces:**
- Consumes: `labelsAPI.setFindingLabel` (Task 2); react-query `["report", reportId]` and `["triage", scanId, ...]` caches.
- Produces:
  - `utils/labels.js`: `LABEL_OPTIONS` (`[{value, label, past}]` for accepted/false_positive/dismissed), `UNTRIAGE_VALUE = "untriaged"`, `displayLabel(label) -> "Accepted"|"False positive"|"Dismissed"|"Untriaged"`, `normalizeLabel(label) -> value|null`.
  - `useLabelFinding({ reportId, scanId }) -> { labelFinding, isPending }` where `labelFinding({ findingId, label })`. Optimistic: writes `triage_label` into the report cache (top-level `report.findings` **and** `scan_results[].findings` — `getFilteredFindings` reads either) and into every `["triage", scanId]`-prefixed cache's `ranked_findings[]` (keyed by `finding_id`); rolls back both caches + `toast.error("Couldn't save your label — change reverted")` on error; `toast.success("Your label: <past>" | "Label cleared (untriaged)")` on success; `onSettled` invalidates `["report", reportId]` and `["triage", scanId]` (prefix match covers `["triage", scanId, context]` used by `TriageDashboard`).

- [ ] **Step 1: Write the failing test** — create `frontend/src/hooks/useLabelFinding.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { labelsAPI } from "../services/api";
import { useLabelFinding } from "./useLabelFinding";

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
    { findings: [{ id: "f1", triage_label: null }, { id: "f2", triage_label: "accepted" }] },
  ],
};

const TRIAGE_KEY = ["triage", "s1", { asset_criticality: "medium" }];

const TRIAGE = {
  ranked_findings: [{ finding_id: "f1", triage_label: null, composite_score: 70 }],
};

function setup() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  queryClient.setQueryData(["report", "r1"], REPORT);
  queryClient.setQueryData(TRIAGE_KEY, TRIAGE);
  const wrapper = ({ children }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
  const hook = renderHook(() => useLabelFinding({ reportId: "r1", scanId: "s1" }), {
    wrapper,
  });
  return { queryClient, hook };
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("useLabelFinding", () => {
  it("applies the label optimistically to both caches, then settles", async () => {
    labelsAPI.setFindingLabel.mockResolvedValue({
      scan_id: "s1",
      finding_id: "f1",
      triage_label: "accepted",
    });
    const { queryClient, hook } = setup();

    hook.result.current.labelFinding({ findingId: "f1", label: "accepted" });

    const reportNow = queryClient.getQueryData(["report", "r1"]);
    expect(reportNow.scan_results[0].findings[0].triage_label).toBe("accepted");
    expect(queryClient.getQueryData(TRIAGE_KEY).ranked_findings[0].triage_label).toBe(
      "accepted"
    );

    await waitFor(() => expect(hook.result.current.isPending).toBe(false));
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f1", "accepted");
    expect(toast.success).toHaveBeenCalledWith("Your label: Accepted");
  });

  it("rolls both caches back and toasts on failure", async () => {
    labelsAPI.setFindingLabel.mockRejectedValue(new Error("500"));
    const { queryClient, hook } = setup();

    hook.result.current.labelFinding({ findingId: "f1", label: "dismissed" });

    await waitFor(() => expect(toast.error).toHaveBeenCalled());
    const reportNow = queryClient.getQueryData(["report", "r1"]);
    expect(reportNow.scan_results[0].findings[0].triage_label).toBeNull();
    expect(queryClient.getQueryData(TRIAGE_KEY).ranked_findings[0].triage_label).toBeNull();
    expect(toast.error).toHaveBeenCalledWith("Couldn't save your label — change reverted");
  });

  it("clears optimistically with untriaged and invalidates both keys", async () => {
    labelsAPI.setFindingLabel.mockResolvedValue({
      scan_id: "s1",
      finding_id: "f2",
      triage_label: null,
    });
    const { queryClient, hook } = setup();

    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
    hook.result.current.labelFinding({ findingId: "f2", label: "untriaged" });

    const reportNow = queryClient.getQueryData(["report", "r1"]);
    expect(reportNow.scan_results[0].findings[1].triage_label).toBeNull();

    await waitFor(() => expect(hook.result.current.isPending).toBe(false));
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f2", "untriaged");
    expect(toast.success).toHaveBeenCalledWith("Label cleared (untriaged)");
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["report", "r1"] });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["triage", "s1"] });
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/hooks/useLabelFinding.test.jsx`
Expected: FAIL — `useLabelFinding` module does not exist.

- [ ] **Step 3: Implement `frontend/src/utils/labels.js`**

```js
export const LABEL_OPTIONS = [
  { value: "accepted", label: "Accept", past: "Accepted" },
  { value: "false_positive", label: "False positive", past: "False positive" },
  { value: "dismissed", label: "Dismissed", past: "Dismissed" },
];

export const UNTRIAGE_VALUE = "untriaged";

export function displayLabel(label) {
  if (!label || label === UNTRIAGE_VALUE) return "Untriaged";
  const option = LABEL_OPTIONS.find((o) => o.value === label);
  return option ? option.past : label;
}

export function normalizeLabel(label) {
  return !label || label === UNTRIAGE_VALUE ? null : label;
}
```

- [ ] **Step 4: Implement `frontend/src/hooks/useLabelFinding.js`**

```js
import { useMutation, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { labelsAPI } from "../services/api";
import { displayLabel, normalizeLabel } from "../utils/labels";

function replaceFindingLabel(report, findingId, label) {
  if (!report) return report;
  const next = { ...report };
  if (Array.isArray(report.findings)) {
    next.findings = report.findings.map((f) =>
      f.id === findingId ? { ...f, triage_label: label } : f
    );
  }
  if (Array.isArray(report.scan_results)) {
    next.scan_results = report.scan_results.map((sr) =>
      Array.isArray(sr.findings)
        ? {
            ...sr,
            findings: sr.findings.map((f) =>
              f.id === findingId ? { ...f, triage_label: label } : f
            ),
          }
        : sr
    );
  }
  return next;
}

function replaceRankedLabel(triage, findingId, label) {
  if (!triage || !Array.isArray(triage.ranked_findings)) return triage;
  return {
    ...triage,
    ranked_findings: triage.ranked_findings.map((f) =>
      f.finding_id === findingId ? { ...f, triage_label: label } : f
    ),
  };
}

export function useLabelFinding({ reportId, scanId }) {
  const queryClient = useQueryClient();

  const mutation = useMutation({
    mutationFn: ({ findingId, label }) => labelsAPI.setFindingLabel(scanId, findingId, label),

    onMutate: async ({ findingId, label }) => {
      const normalized = normalizeLabel(label);
      await queryClient.cancelQueries({ queryKey: ["report", reportId] });
      await queryClient.cancelQueries({ queryKey: ["triage", scanId] });
      const prevReport = queryClient.getQueryData(["report", reportId]);
      const prevTriage = queryClient.getQueriesData({ queryKey: ["triage", scanId] });

      if (prevReport) {
        queryClient.setQueryData(
          ["report", reportId],
          replaceFindingLabel(prevReport, findingId, normalized)
        );
      }
      queryClient.setQueriesData({ queryKey: ["triage", scanId] }, (old) =>
        replaceRankedLabel(old, findingId, normalized)
      );
      return { prevReport, prevTriage };
    },

    onError: (error, _vars, context) => {
      if (context?.prevReport) {
        queryClient.setQueryData(["report", reportId], context.prevReport);
      }
      if (context?.prevTriage) {
        for (const [key, data] of context.prevTriage) {
          queryClient.setQueryData(key, data);
        }
      }
      toast.error("Couldn't save your label — change reverted");
    },

    onSuccess: (data, { label }) => {
      toast.success(
        normalizeLabel(label) === null
          ? "Label cleared (untriaged)"
          : `Your label: ${displayLabel(label)}`
      );
    },

    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["report", reportId] });
      queryClient.invalidateQueries({ queryKey: ["triage", scanId] });
    },
  });

  return { labelFinding: mutation.mutate, isPending: mutation.isPending };
}
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cmd /c npm test -- src/hooks/useLabelFinding.test.jsx`
Expected: PASS (3 tests).

- [ ] **Step 6: Commit**

```powershell
git add frontend/src/utils/labels.js frontend/src/hooks/useLabelFinding.js frontend/src/hooks/useLabelFinding.test.jsx
git commit -m "feat: optimistic label mutation hook"
```

---
