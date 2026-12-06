### Task 2: Frontend — `labelsAPI` client

**Files:**
- Modify: `frontend/src/services/api.js:55` (export instance) and after `triageAPI` (line 2054)
- Test: create `frontend/src/services/labelsAPI.test.js`

**Interfaces:**
- Consumes: `POST /api/reports/{scan_id}/findings/{finding_id}/label`, body `{label}` where `label ∈ "accepted"|"false_positive"|"dismissed"|"untriaged"|null`, response `{scan_id, finding_id, triage_label}` (backend `routes/finding_labels.py` `LabelRequest`/`LabelResponse`).
- Produces: `labelsAPI.setFindingLabel(scanId, findingId, label) -> Promise<LabelResponse>`; also exports the raw `api` axios instance (needed to unit-test URL building — axios instance methods are own properties, spy-able).

- [ ] **Step 1: Write the failing test** — create `frontend/src/services/labelsAPI.test.js`:

```js
import { describe, it, expect, vi, beforeEach } from "vitest";
import { labelsAPI, api } from "./api";

describe("labelsAPI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("posts the label to the per-finding endpoint", async () => {
    const postSpy = vi.spyOn(api, "post").mockResolvedValue({
      data: { scan_id: "s1", finding_id: "f1", triage_label: "accepted" },
    });

    const result = await labelsAPI.setFindingLabel("s1", "f1", "accepted");

    expect(postSpy).toHaveBeenCalledWith("/reports/s1/findings/f1/label", {
      label: "accepted",
    });
    expect(result).toEqual({ scan_id: "s1", finding_id: "f1", triage_label: "accepted" });
  });

  it("sends untriaged to clear a label and propagates errors", async () => {
    const postSpy = vi.spyOn(api, "post").mockResolvedValue({
      data: { scan_id: "s1", finding_id: "f1", triage_label: null },
    });
    await labelsAPI.setFindingLabel("s1", "f1", "untriaged");
    expect(postSpy).toHaveBeenCalledWith("/reports/s1/findings/f1/label", {
      label: "untriaged",
    });

    vi.spyOn(api, "post").mockRejectedValue(new Error("boom"));
    await expect(labelsAPI.setFindingLabel("s1", "f1", "dismissed")).rejects.toThrow(
      "boom"
    );
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/services/labelsAPI.test.js`
Expected: FAIL — `labelsAPI`/`api` are not exported yet.

- [ ] **Step 3: Implement** — in `frontend/src/services/api.js`:

(a) line 55: `const api = axios.create({` → `export const api = axios.create({`
(b) after the `triageAPI` closing `};` (line 2054), add:

```js
/**
 * Finding labels API
 * Per-finding triage labels (accepted / false_positive / dismissed / untriaged)
 */
export const labelsAPI = {
  setFindingLabel: async (scanId, findingId, label) => {
    try {
      const response = await api.post(`/reports/${scanId}/findings/${findingId}/label`, {
        label,
      });
      return response.data;
    } catch (error) {
      console.error("Error setting finding label:", error);
      throw error;
    }
  },
};
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cmd /c npm test -- src/services/labelsAPI.test.js`
Expected: PASS (2 tests). If `vi.spyOn(api, "post")` errors with "not declared configurable", replace the spies with `api.post = vi.fn(...)` in the test and restore the original in `afterEach` (axios own-property methods normally allow `vi.spyOn`).

- [ ] **Step 5: Commit**

```powershell
git add frontend/src/services/api.js frontend/src/services/labelsAPI.test.js
git commit -m "feat: labels API client"
```

---

