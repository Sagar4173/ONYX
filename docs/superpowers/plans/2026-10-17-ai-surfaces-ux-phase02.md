# AI Surfaces UX — Plan 2 (Phase 2: Triage Labels + Finding Route) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship UX Track Phase 2 of `docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md` — per-finding triage labels (optimistic, reversible, bulk-capable), the standalone finding route that hosts Phases 3-4, and keyboard-fast triage (A/F/D/U/J/K/?, undo toast, hint strip) with the signature risk-recompute moment.

**Architecture:** Backend: one additive field (`cvss_score`) on the existing report-detail payload (the label endpoint `POST /api/reports/{scan_id}/findings/{finding_id}/label` already exists, tested, and invalidates the triage cache — no backend label work). Frontend: `labelsAPI` client + `useLabelFinding` (optimistic mutation w/ rollback) + `useTriageShortcuts` + `useRowSelection`/`useBulkLabel` (undo toast), one new shared primitive `LabelControls` (+ `SecretFindingChips` extraction), a new lazy page `pages/FindingDetail.jsx` at `/report/:reportId/finding/:findingId`, and integration into `FindingCard`, `TriageDashboard`, and the `ReportDetails` Findings tab.

**Tech Stack:** Frontend: Vite 5, React 18 (JS only), Tailwind 3, react-query v5, framer-motion, heroicons, react-hot-toast, react-router-dom v6, vitest 4 + Testing Library 16, Storybook 10. Backend: FastAPI, pytest.

**Spec:** `docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md` section 4 (Phase 2), read 2026-10-17. No spec amendment required: the `cvss_score` emission in Task 1 implements the spec's existing "CVSS vector" header requirement (data plumbing, not a contract change).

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

**Fact updates (2026-10-17, Plan 2):** backend full suite now **713 passed** (plan-1 work landed); frontend now **220 tests / 27 files**; lint baseline now **2951 errors + 10 warnings** (plan-1 fixes reduced drift — Plan 2 gates assert delta ≤ 0 vs **2951/10**); the "2955/708" figures inside the constraints above are the original Plan-1 recordings, superseded by this line for Plan-2 gate math. Label contract: `label ∈ {"accepted","false_positive","dismissed","untriaged"}` on the wire; backend persists `null` for `untriaged`/`null` (clears); response `{scan_id, finding_id, triage_label}`. Query keys: `["report", reportId]`, `["triage", scanId, ...]` (prefix-invalidate with `["triage", scanId]`).

## File Structure

**Backend (Task 1):**
- Modify: `backend/routes/reports/detail.py:120-137` (`finding_data` dict) · `backend/tests/test_finding_labels.py` (extend `TestReportDetailExposesLabel` + one new test)

**Frontend (Tasks 2-11):**
- Create: `src/utils/labels.js` · `src/hooks/useLabelFinding.js` + `useLabelFinding.test.jsx` · `src/hooks/useTriageShortcuts.js` + `useTriageShortcuts.test.jsx` · `src/hooks/useRowSelection.js` + `useRowSelection.test.jsx` · `src/hooks/useBulkLabel.js` + `useBulkLabel.test.jsx` · `src/components/triage/LabelControls.jsx` + `LabelControls.test.jsx` · `src/components/triage/ShortcutOverlay.jsx` + `ShortcutOverlay.test.jsx` · `src/components/reports/SecretFindingChips.jsx` · `src/pages/FindingDetail.jsx` + `FindingDetail.test.jsx` · `src/components/reports/FindingCard.test.jsx` · `src/components/reports/TriageDashboard.test.jsx` · `src/components/reports/ReportDetails.findings-keyboard.test.jsx` · `src/stories/LabelControls.stories.jsx` · `src/services/labelsAPI.test.js`
- Modify: `src/services/api.js` (export `api` instance + add `labelsAPI`) · `src/components/ui/StyleComponents.jsx` (`AnimatedCounter`: `decimals` + reduced-motion instant swap) + `src/components/ui/AnimatedCounter.test.jsx` · `src/components/reports/FindingCard.jsx` · `src/components/reports/TriageDashboard.jsx` · `src/components/reports/ReportDetails.jsx` · `src/layouts/MainLayout.jsx`

**Docs (Task 12):**
- Create: `docs/superpowers/plans/2026-10-17-ai-surfaces-ux-phase02-gates.md`

---

### Task 1: Backend — emit `cvss_score` in report detail payload

**Files:**
- Modify: `backend/routes/reports/detail.py:120-137` (`finding_data` dict, after `triage_label`)
- Test: `backend/tests/test_finding_labels.py` (`TestReportDetailExposesLabel`, import line 7)

**Interfaces:**
- Consumes: `VulnerabilityFinding.cvss_score: Optional[CVSSScore]` (`backend/models/report.py:56`; `CVSSScore` in `backend/models/base.py` = `{version, base_score, temporal_score, environmental_score, vector_string, attack_vector, ...}`).
- Produces: each detail finding payload gains `"cvss_score": {…CVSSScore fields…} | null`. Existing keys (incl. `triage_label`) unchanged. Spec §4 requires "CVSS vector" in the finding-route header — frontend Task 8 renders `cvss_score.base_score` + `cvss_score.vector_string`. The label endpoint itself is untouched (already exists at `backend/routes/finding_labels.py`, covered by `TestFindingLabelEndpoint`).

- [ ] **Step 1: Write the failing test** — in `backend/tests/test_finding_labels.py`:

Extend the import (line 7):

```python
from models.base import ScannerType, ScanStatus, SeverityLevel, CVSSScore
```

Replace class `TestReportDetailExposesLabel` with:

```python
class TestReportDetailExposesLabel:
    async def test_report_detail_includes_label(self):
        client = _setup_client()
        report = _make_report(
            finding=_make_finding(
                triage_label="accepted",
                cvss_score=CVSSScore(
                    base_score=9.8,
                    vector_string="CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
                ),
            )
        )

        with patch.object(
            ScanReport, "get", AsyncMock(return_value=report)
        ), patch(
            "routes.reports.detail.get_user_project_ids", AsyncMock(return_value=[])
        ):
            resp = client.get(f"/api/reports/{SCAN_ID}")

        assert resp.status_code == 200
        findings = resp.json()["scan_results"][0]["findings"]
        assert findings[0]["id"] == "f-1"
        assert "triage_label" in findings[0]
        assert findings[0]["triage_label"] == "accepted"
        assert findings[0]["cvss_score"]["base_score"] == 9.8
        assert findings[0]["cvss_score"]["vector_string"].startswith("CVSS:3.1")

    async def test_report_detail_cvss_null_when_absent(self):
        client = _setup_client()
        report = _make_report(finding=_make_finding())

        with patch.object(
            ScanReport, "get", AsyncMock(return_value=report)
        ), patch(
            "routes.reports.detail.get_user_project_ids", AsyncMock(return_value=[])
        ):
            resp = client.get(f"/api/reports/{SCAN_ID}")

        assert resp.status_code == 200
        findings = resp.json()["scan_results"][0]["findings"]
        assert findings[0]["cvss_score"] is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run (workdir `E:\Projects\ONYX\backend`): `& ".venv\Scripts\python.exe" -m pytest tests/test_finding_labels.py -q`
Expected: FAIL — `KeyError: 'cvss_score'` (new assertions reference a key the payload does not emit yet).

- [ ] **Step 3: Implement** — in `backend/routes/reports/detail.py`, inside `finding_data` (line 136), add one line after `"triage_label"`:

```python
                            "triage_label": getattr(finding, "triage_label", None),
                            "cvss_score": finding.cvss_score.model_dump() if getattr(finding, "cvss_score", None) else None,
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `& ".venv\Scripts\python.exe" -m pytest tests/test_finding_labels.py -q`
Expected: PASS (all — label endpoint tests untouched).

- [ ] **Step 5: Run the full backend suite for regressions**

Run: `& ".venv\Scripts\python.exe" -m pytest tests/ -q`
Expected: **714 passed** (713 baseline + 1 new test).

- [ ] **Step 6: Commit**

```powershell
git add backend/routes/reports/detail.py backend/tests/test_finding_labels.py
git commit -m "feat: expose cvss_score in report detail payload"
```

---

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

### Task 4: Frontend — `LabelControls` primitive (+ story)

**Files:**
- Create: `frontend/src/components/triage/LabelControls.jsx` · `frontend/src/components/triage/LabelControls.test.jsx` · `frontend/src/stories/LabelControls.stories.jsx`

**Interfaces:**
- Consumes: `LABEL_OPTIONS`, `UNTRIAGE_VALUE`, `displayLabel` from `../../utils/labels`; `Badge` from `../ui/StyleComponents`.
- Produces: `LabelControls({ value = null, onChange(label), compact = false, disabled = false })` — `role="group"` "Triage label"; three toggle buttons (Accept / False positive / Dismissed) with `aria-pressed` and accessible names (`Label as X` idle, `Your label: X` active); clicking the active button emits `untriaged`; full mode adds an explicit **Untriage** button when `value` set plus `Badge` **"Your label: \<past\>"**; compact mode = icon-only buttons (aria-label + title carry the name). Consumers pass `disabled={isPending}`.

- [ ] **Step 1: Write the failing test** — create `frontend/src/components/triage/LabelControls.test.jsx`:

```jsx
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { LabelControls } from "./LabelControls";

describe("LabelControls", () => {
  it("renders the three label actions and reports selection", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<LabelControls onChange={onChange} />);

    await user.click(screen.getByRole("button", { name: "Label as Accept" }));
    expect(onChange).toHaveBeenCalledWith("accepted");
    await user.click(screen.getByRole("button", { name: "Label as False positive" }));
    expect(onChange).toHaveBeenCalledWith("false_positive");
    await user.click(screen.getByRole("button", { name: "Label as Dismissed" }));
    expect(onChange).toHaveBeenCalledWith("dismissed");
  });

  it("shows current label, offers Untriage, and toggles via the active button", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<LabelControls value="accepted" onChange={onChange} />);

    expect(screen.getByRole("button", { name: "Your label: Accepted" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    expect(screen.getByText("Your label: Accepted")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Untriage" }));
    expect(onChange).toHaveBeenCalledWith("untriaged");

    await user.click(screen.getByRole("button", { name: "Your label: Accepted" }));
    expect(onChange).toHaveBeenLastCalledWith("untriaged");
  });

  it("renders a compact icon row with accessible names", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<LabelControls compact value="dismissed" onChange={onChange} />);

    const active = screen.getByRole("button", { name: "Your label: Dismissed" });
    expect(active).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByRole("button", { name: "Untriage" })).toBeNull();

    await user.click(screen.getByRole("button", { name: "Label as Accept" }));
    expect(onChange).toHaveBeenCalledWith("accepted");
  });

  it("ignores interaction while disabled", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<LabelControls disabled onChange={onChange} />);
    await user.click(screen.getByRole("button", { name: "Label as Accept" }));
    expect(onChange).not.toHaveBeenCalled();
  });
});
```

Note: in full (non-compact) mode with a value, the `Badge` text "Your label: Accepted" and the button's `aria-label` share the same string — query the badge via `screen.getByText("Your label: Accepted")` only if `getAllByText` shows two matches (aria-labels are not `getByText` matches, so no collision).

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/components/triage/`
Expected: FAIL — module `LabelControls` does not exist.

- [ ] **Step 3: Implement `frontend/src/components/triage/LabelControls.jsx`**

```jsx
import {
  ArrowUturnLeftIcon,
  CheckCircleIcon,
  MinusCircleIcon,
  XCircleIcon,
} from "@heroicons/react/24/outline";
import { Badge } from "../ui/StyleComponents";
import { LABEL_OPTIONS, UNTRIAGE_VALUE, displayLabel } from "../../utils/labels";

const OPTION_ICONS = {
  accepted: CheckCircleIcon,
  false_positive: XCircleIcon,
  dismissed: MinusCircleIcon,
};

const ACTIVE_CLASSES = {
  accepted: "bg-emerald-500/20 text-emerald-300 border-emerald-500/50",
  false_positive: "bg-rose-500/20 text-rose-300 border-rose-500/50",
  dismissed: "bg-gray-500/25 text-gray-200 border-gray-500/50",
};

const IDLE_CLASSES =
  "bg-gray-800/60 text-gray-300 border-gray-600/60 hover:border-gray-500 hover:text-white";

export function LabelControls({ value = null, onChange, compact = false, disabled = false }) {
  const handle = (optionValue) => {
    if (disabled) return;
    onChange?.(optionValue === value ? UNTRIAGE_VALUE : optionValue);
  };

  return (
    <div role="group" aria-label="Triage label" className="flex flex-wrap items-center gap-2">
      {LABEL_OPTIONS.map((option) => {
        const Icon = OPTION_ICONS[option.value];
        const isActive = value === option.value;
        const a11y = isActive ? `Your label: ${option.past}` : `Label as ${option.label}`;
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={isActive}
            aria-label={a11y}
            title={a11y}
            disabled={disabled}
            onClick={() => handle(option.value)}
            className={`inline-flex items-center justify-center gap-1.5 rounded-lg border font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 disabled:opacity-50 ${
              compact ? "h-7 w-7" : "px-3 py-1.5 text-sm"
            } ${isActive ? ACTIVE_CLASSES[option.value] : IDLE_CLASSES}`}
          >
            <Icon className="h-4 w-4" />
            {!compact && option.label}
          </button>
        );
      })}

      {value && !compact && (
        <button
          type="button"
          disabled={disabled}
          onClick={() => onChange?.(UNTRIAGE_VALUE)}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm text-gray-400 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 disabled:opacity-50"
        >
          <ArrowUturnLeftIcon className="h-4 w-4" />
          Untriage
        </button>
      )}

      {value && !compact && <Badge variant="info">Your label: {displayLabel(value)}</Badge>}
    </div>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cmd /c npm test -- src/components/triage/`
Expected: PASS (4 tests).

- [ ] **Step 5: Story + commit**

Create `frontend/src/stories/LabelControls.stories.jsx`:

```jsx
import { useState } from "react";
import { LabelControls } from "../components/triage/LabelControls";

export default {
  title: "Triage/LabelControls",
  component: LabelControls,
};

function Stateful(args) {
  const [value, setValue] = useState(args.value ?? null);
  return <LabelControls {...args} value={value} onChange={setValue} />;
}

export const FullUntriaged = { render: Stateful, args: { value: null } };
export const FullAccepted = { render: Stateful, args: { value: "accepted" } };
export const FullFalsePositive = { render: Stateful, args: { value: "false_positive" } };
export const Compact = { render: Stateful, args: { compact: true, value: "dismissed" } };
export const Disabled = { render: Stateful, args: { value: "accepted", disabled: true } };
```

Run: `cmd /c npm test -- src/components/triage/`
Expected: PASS.

```powershell
git add frontend/src/components/triage/LabelControls.jsx frontend/src/components/triage/LabelControls.test.jsx frontend/src/stories/LabelControls.stories.jsx
git commit -m "feat: LabelControls triage primitive"
```

---

### Task 5: Frontend — `AnimatedCounter` decimals + reduced-motion instant swap

**Files:**
- Modify: `frontend/src/components/ui/StyleComponents.jsx:557-612` (`AnimatedCounter`)
- Test: create `frontend/src/components/ui/AnimatedCounter.test.jsx`

**Interfaces:**
- Consumes: existing `AnimatedCounter` (used by `StatCard` with `suffix`/`animated` — behavior for those callers must be byte-equivalent when reduced-motion is off).
- Produces: `AnimatedCounter({ value, duration, suffix, decimals = 0 })`. New: (a) `decimals > 0` renders fixed-point **and** tweens without `Math.floor` (final value e.g. `87.2`, never `87.0`); (b) when `prefers-reduced-motion: reduce` matches → **instant swap** (renders final value, no tween, no zero-frame). Reduced-motion detection is a local jsdom-safe helper (`window.matchMedia` `typeof`-guarded) re-read on every render — deliberately not framer's hook, so tests control it via a `window.matchMedia` stub and `StatCard` tests are unaffected (jsdom/no-stub → `false` → existing path). Global framer layout animations remain covered by `MotionConfig reducedMotion="user"` (plan 1, `App.jsx`) + the `index.css` media query.

- [ ] **Step 1: Write the failing test** — create `frontend/src/components/ui/AnimatedCounter.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { AnimatedCounter } from "./StyleComponents";

const originalMatchMedia = window.matchMedia;

function stubReducedMotion(matches) {
  window.matchMedia = vi.fn().mockImplementation((media) => ({
    matches,
    media,
    onchange: null,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
  }));
}

beforeEach(() => stubReducedMotion(false));
afterEach(() => {
  window.matchMedia = originalMatchMedia;
});

describe("AnimatedCounter", () => {
  it("swaps instantly to the final decimal value under reduced motion", () => {
    stubReducedMotion(true);
    render(<AnimatedCounter value={87.2} decimals={1} />);
    expect(screen.getByText("87.2")).toBeInTheDocument();
  });

  it("starts from 0 and animates when motion is allowed", () => {
    render(<AnimatedCounter value={5} decimals={0} />);
    expect(screen.getByText("0")).toBeInTheDocument();
  });

  it("renders non-numeric strings as-is under reduced motion", () => {
    stubReducedMotion(true);
    render(<AnimatedCounter value="Loading" />);
    expect(screen.getByText("Loading")).toBeInTheDocument();
  });

  it("keeps percent-style values intact under reduced motion", () => {
    stubReducedMotion(true);
    render(<AnimatedCounter value="42%" />);
    expect(screen.getByText("42%")).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/components/ui/AnimatedCounter.test.jsx`
Expected: FAIL — reduced-motion cases render `0` (tween path starts at 0; no instant swap).

- [ ] **Step 3: Implement** — in `frontend/src/components/ui/StyleComponents.jsx`:

(a) Add a module-level helper just above `AnimatedCounter` (line ~556):

```js
const prefersReducedMotion = () =>
  typeof window !== "undefined" &&
  typeof window.matchMedia === "function" &&
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;
```

(b) Replace the whole `AnimatedCounter` (lines 557-612) with:

```jsx
export const AnimatedCounter = ({ value, duration = 1000, suffix = "", decimals = 0 }) => {
  const reduceMotion = prefersReducedMotion();
  const [count, setCount] = React.useState(0);
  const countRef = React.useRef(null);
  const hasAnimated = React.useRef(false);
  const shouldAnimate = suffix !== "";

  React.useEffect(() => {
    const numValue = typeof value === "string" ? parseFloat(value) : value;
    if (isNaN(numValue)) {
      setCount(value);
      return;
    }
    if (reduceMotion) {
      setCount(numValue);
      return;
    }

    const animate = () => {
      const end = numValue;
      const startTime = Date.now();

      const frame = () => {
        const elapsed = Date.now() - startTime;
        const progress = Math.min(elapsed / duration, 1);
        const easeOut = 1 - Math.pow(1 - progress, 4);
        const next = easeOut * end;
        setCount(decimals > 0 ? Number(next.toFixed(decimals)) : Math.floor(next));
        if (progress < 1) requestAnimationFrame(frame);
      };
      frame();
    };

    if (shouldAnimate) {
      if (countRef.current) {
        const observer = new IntersectionObserver(
          (entries) => {
            if (entries[0].isIntersecting && !hasAnimated.current) {
              hasAnimated.current = true;
              animate();
            }
          },
          { threshold: 0.5 }
        );
        observer.observe(countRef.current);
        return () => observer.disconnect();
      }
    } else {
      animate();
    }
  }, [value, duration, shouldAnimate, reduceMotion, decimals]);

  const renderDisplay = () => {
    if (reduceMotion) {
      if (typeof value === "number") {
        return decimals > 0 ? value.toFixed(decimals) : value.toLocaleString();
      }
      return value;
    }
    if (typeof value === "string" && value.includes("%")) {
      return `${count}%`;
    }
    if (typeof count === "number") {
      return decimals > 0 ? count.toFixed(decimals) : count.toLocaleString();
    }
    return count;
  };

  return (
    <span ref={countRef}>
      {renderDisplay()}
      {suffix}
    </span>
  );
};
```

- [ ] **Step 4: Run tests to verify they pass + regressions**

Run: `cmd /c npm test -- src/components/ui/AnimatedCounter.test.jsx`
Expected: PASS (4 tests).

Run: `cmd /c npm test -- src/styles/ src/components/ui/`
Expected: PASS — `StatCard`/`Badge`/`Modal` etc. unchanged (motion-allowed path equivalent; jsdom default resolves `matches: false`).

- [ ] **Step 5: Commit**

```powershell
git add frontend/src/components/ui/StyleComponents.jsx frontend/src/components/ui/AnimatedCounter.test.jsx
git commit -m "feat: AnimatedCounter decimals with reduced-motion swap"
```

---

### Task 6: Frontend — `useTriageShortcuts` + `ShortcutOverlay` + hint strip

**Files:**
- Create: `frontend/src/hooks/useTriageShortcuts.js` · `frontend/src/hooks/useTriageShortcuts.test.jsx` · `frontend/src/components/triage/ShortcutOverlay.jsx` · `frontend/src/components/triage/ShortcutOverlay.test.jsx`

**Interfaces:**
- Consumes: `Modal` from `ui/StyleComponents` (Esc → `onClose` handled inside Modal at `StyleComponents.jsx:422`; focus-in + trap fixed in plan 1).
- Produces:
  - `useTriageShortcuts({ enabled, onLabel, onMove, onToggleHelp })` — one `document` keydown listener: ignores modified keys (`meta/ctrl/alt` — `shift` allowed for `?`), ignores `input`/`textarea`/`select`/contentEditable targets; maps `a/f/d/u` → `onLabel("accepted"/"false_positive"/"dismissed"/"untriaged")`, `j`→`onMove(1)`, `k`→`onMove(-1)`, `?`→`onToggleHelp()`; each matching key `preventDefault()`s. Handlers may be recreated per render (effect re-registers).
  - `ShortcutOverlay({ isOpen, onClose })` — `Modal size="sm"` titled "Triage shortcuts" listing J/K, A, F, D, U, ?, Esc rows.
  - `KeyboardHintStrip()` — footer text: `J/K move · A accept · F false positive · D dismiss · U untriage · ? shortcuts`.
- Safety note: only one surface mounts per tab (`ReportDetails` unmounts inactive tabs), so never two listeners at once.

- [ ] **Step 1: Write the failing tests** — create `frontend/src/hooks/useTriageShortcuts.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, fireEvent } from "@testing-library/react";
import { useTriageShortcuts } from "./useTriageShortcuts";

function setup(enabled = true) {
  const onLabel = vi.fn();
  const onMove = vi.fn();
  const onToggleHelp = vi.fn();
  renderHook(() => useTriageShortcuts({ enabled, onLabel, onMove, onToggleHelp }));
  return { onLabel, onMove, onToggleHelp };
}

beforeEach(() => vi.clearAllMocks());

describe("useTriageShortcuts", () => {
  it("maps label and movement keys", () => {
    const { onLabel, onMove } = setup();
    fireEvent.keyDown(document, { key: "a" });
    fireEvent.keyDown(document, { key: "F" });
    fireEvent.keyDown(document, { key: "d" });
    fireEvent.keyDown(document, { key: "u" });
    fireEvent.keyDown(document, { key: "j" });
    fireEvent.keyDown(document, { key: "K" });
    expect(onLabel.mock.calls).toEqual([
      ["accepted"],
      ["false_positive"],
      ["dismissed"],
      ["untriaged"],
    ]);
    expect(onMove.mock.calls).toEqual([[1], [-1]]);
  });

  it("opens help on ?", () => {
    const { onToggleHelp } = setup();
    fireEvent.keyDown(document, { key: "?" });
    expect(onToggleHelp).toHaveBeenCalledTimes(1);
  });

  it("suppresses keys while typing and with modifiers", () => {
    const { onLabel, onMove } = setup();
    const input = document.createElement("input");
    document.body.appendChild(input);
    fireEvent.keyDown(input, { key: "a" });
    fireEvent.keyDown(document, { key: "j", ctrlKey: true });
    fireEvent.keyDown(document, { key: "j", metaKey: true });
    expect(onLabel).not.toHaveBeenCalled();
    expect(onMove).not.toHaveBeenCalled();
  });

  it("does nothing when disabled", () => {
    const { onLabel, onMove, onToggleHelp } = setup(false);
    fireEvent.keyDown(document, { key: "a" });
    fireEvent.keyDown(document, { key: "?" });
    expect(onLabel).not.toHaveBeenCalled();
    expect(onMove).not.toHaveBeenCalled();
    expect(onToggleHelp).not.toHaveBeenCalled();
  });
});
```

Create `frontend/src/components/triage/ShortcutOverlay.test.jsx`:

```jsx
import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { ShortcutOverlay, KeyboardHintStrip } from "./ShortcutOverlay";

describe("ShortcutOverlay", () => {
  it("lists the triage keys in a dialog and closes on Escape", () => {
    const onClose = vi.fn();
    render(<ShortcutOverlay isOpen onClose={onClose} />);

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("Triage shortcuts")).toBeInTheDocument();
    expect(screen.getByText("Next / previous finding")).toBeInTheDocument();
    expect(screen.getByText("Accept (mark true positive)")).toBeInTheDocument();
    expect(screen.getByText("Untriage (clear your label)")).toBeInTheDocument();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalled();
  });

  it("renders nothing when closed", () => {
    render(<ShortcutOverlay isOpen={false} onClose={vi.fn()} />);
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("KeyboardHintStrip", () => {
  it("shows the discoverable hint line", () => {
    render(<KeyboardHintStrip />);
    expect(
      screen.getByText(
        /J\/K move · A accept · F false positive · D dismiss · U untriage · \? shortcuts/
      )
    ).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/hooks/useTriageShortcuts.test.jsx src/components/triage/ShortcutOverlay.test.jsx`
Expected: FAIL — both modules do not exist.

- [ ] **Step 3: Implement `frontend/src/hooks/useTriageShortcuts.js`**

```js
import { useEffect } from "react";

const LABEL_KEYS = {
  a: "accepted",
  f: "false_positive",
  d: "dismissed",
  u: "untriaged",
};

export function useTriageShortcuts({ enabled, onLabel, onMove, onToggleHelp }) {
  useEffect(() => {
    if (!enabled) return undefined;

    const handler = (event) => {
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      const target = event.target;
      const tag = target?.tagName?.toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select" || target?.isContentEditable) {
        return;
      }

      const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;

      if (key === "?") {
        event.preventDefault();
        onToggleHelp?.();
        return;
      }
      if (LABEL_KEYS[key]) {
        event.preventDefault();
        onLabel?.(LABEL_KEYS[key]);
        return;
      }
      if (key === "j") {
        event.preventDefault();
        onMove?.(1);
        return;
      }
      if (key === "k") {
        event.preventDefault();
        onMove?.(-1);
      }
    };

    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, [enabled, onLabel, onMove, onToggleHelp]);
}
```

- [ ] **Step 4: Implement `frontend/src/components/triage/ShortcutOverlay.jsx`**

```jsx
import { Modal } from "../ui/StyleComponents";

const SHORTCUT_ROWS = [
  ["J / K", "Next / previous finding"],
  ["A", "Accept (mark true positive)"],
  ["F", "False positive"],
  ["D", "Dismissed"],
  ["U", "Untriage (clear your label)"],
  ["?", "Show / hide this overlay"],
  ["Esc", "Close"],
];

export function ShortcutOverlay({ isOpen, onClose }) {
  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Triage shortcuts" size="sm">
      <dl className="space-y-2">
        {SHORTCUT_ROWS.map(([keys, description]) => (
          <div key={keys} className="flex items-center justify-between gap-4 text-sm">
            <dt>
              <kbd className="px-2 py-0.5 bg-gray-700/60 border border-gray-600 rounded text-xs font-mono text-gray-200">
                {keys}
              </kbd>
            </dt>
            <dd className="text-gray-300 text-right">{description}</dd>
          </div>
        ))}
      </dl>
    </Modal>
  );
}

export function KeyboardHintStrip() {
  return (
    <p className="text-[11px] text-gray-500 text-center pt-2">
      J/K move · A accept · F false positive · D dismiss · U untriage · ? shortcuts
    </p>
  );
}
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cmd /c npm test -- src/hooks/useTriageShortcuts.test.jsx src/components/triage/ShortcutOverlay.test.jsx`
Expected: PASS (4 + 3 tests).

- [ ] **Step 6: Commit**

```powershell
git add frontend/src/hooks/useTriageShortcuts.js frontend/src/hooks/useTriageShortcuts.test.jsx frontend/src/components/triage/ShortcutOverlay.jsx frontend/src/components/triage/ShortcutOverlay.test.jsx
git commit -m "feat: triage keyboard shortcuts overlay and hint strip"
```

---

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

### Task 8: Frontend — `SecretFindingChips` + `FindingDetail` page + route

**Files:**
- Create: `frontend/src/components/reports/SecretFindingChips.jsx` · `frontend/src/pages/FindingDetail.jsx` · `frontend/src/pages/FindingDetail.test.jsx`
- Modify: `frontend/src/layouts/MainLayout.jsx` (lazy import after line 40; route after line 339)

**Interfaces:**
- Consumes: `reportsAPI.getReport` (detail route accepts **ObjectId or scan_id** — `detail.py` falls back to `ScanReport.scan_id`, so either id form works); `useLabelFinding` (Task 3); `LabelControls` (Task 4); `SeverityBadge` from `../components/reports/ReportBadges` (imports `utils` from services/api — test mock factory must include it); `Badge`/`Button`/`EmptyState`/`Skeleton` from `ui/StyleComponents`; payload fields incl. new `cvss_score` (Task 1), `code_snippet`, `remediation`, `cwe_id`, `cve_id`, `triage_label`.
- Produces: route `/report/:reportId/finding/:findingId` (lazy, inside existing `ErrorBoundary`); page layout = back-link · **header block** (SeverityBadge, scanner, `SecretFindingChips`, "Your label" Badge when labeled, CWE/CVE, `CVSS <base_score> (<vector_string>)`, `file:line`) · **body sections** (Description, Code context `<pre>`, Remediation) · **right action rail** (`LabelControls` full + "Your label is human truth for ML — AI rank stays separate." note; Phase 3 Investigate / Phase 4 Fix rail sections slot here later — no placeholder UI). Loading → `Skeleton` blocks; `isError` **or finding absent** → `EmptyState` "Finding not found" + Button "Back to report".

- [ ] **Step 1: Write the failing test** — create `frontend/src/pages/FindingDetail.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { reportsAPI, labelsAPI } from "../services/api";
import FindingDetail from "./FindingDetail";

vi.mock("../services/api", () => ({
  reportsAPI: { getReport: vi.fn() },
  labelsAPI: { setFindingLabel: vi.fn() },
  utils: { getStatusColor: () => "text-gray-400" },
}));

vi.mock("react-hot-toast", () => {
  const toastMock = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toastMock };
});

const REPORT = {
  scan_id: "scan-1",
  status: "completed",
  project_name: "demo",
  created_at: "2026-10-17T00:00:00Z",
  scan_results: [
    {
      scanner: "semgrep",
      status: "completed",
      findings: [
        {
          id: "f-1",
          severity: "high",
          scanner: "semgrep",
          title: "SQL Injection",
          description: "User input flows into query",
          file_path: "app.py",
          line_number: 42,
          code_snippet: 'query = f"SELECT * FROM t WHERE id={uid}"',
          remediation: "Use parameterized queries",
          cwe_id: "89",
          cve_id: null,
          triage_label: null,
          cvss_score: {
            version: "3.1",
            base_score: 9.8,
            vector_string: "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
          },
        },
      ],
    },
  ],
};

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/report/r1/finding/f-1"]}>
        <Routes>
          <Route path="/report/:reportId/finding/:findingId" element={<FindingDetail />} />
          <Route path="/report/:reportId" element={<div>report page</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  reportsAPI.getReport.mockResolvedValue(REPORT);
  labelsAPI.setFindingLabel.mockResolvedValue({ triage_label: "accepted" });
});

describe("FindingDetail", () => {
  it("renders the header block, body sections, and action rail", async () => {
    renderPage();
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "SQL Injection" })).toBeInTheDocument()
    );

    expect(screen.getByText("High")).toBeInTheDocument();
    expect(screen.getByText("CWE-89")).toBeInTheDocument();
    expect(screen.getByText(/CVSS 9\.8/)).toBeInTheDocument();
    expect(screen.getByText("app.py:42")).toBeInTheDocument();
    expect(screen.getByText("User input flows into query")).toBeInTheDocument();
    expect(screen.getByText('query = f"SELECT * FROM t WHERE id={uid}"')).toBeInTheDocument();
    expect(screen.getByText("Use parameterized queries")).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Triage label" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Back to report/ })).toBeInTheDocument();
  });

  it("labels the finding from the action rail", async () => {
    const user = userEvent.setup();
    renderPage();
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "SQL Injection" })).toBeInTheDocument()
    );

    await user.click(screen.getByRole("button", { name: "Label as Accept" }));
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("scan-1", "f-1", "accepted");
  });

  it("shows the 404 empty state when the finding is absent", async () => {
    const user = userEvent.setup();
    reportsAPI.getReport.mockResolvedValue({
      ...REPORT,
      scan_results: [{ scanner: "semgrep", status: "completed", findings: [] }],
    });
    renderPage();

    await waitFor(() => expect(screen.getByText("Finding not found")).toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Back to report" }));
    expect(screen.getByText("report page")).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/pages/FindingDetail.test.jsx`
Expected: FAIL — module does not exist.

- [ ] **Step 3: Implement `frontend/src/components/reports/SecretFindingChips.jsx`** (extracted from `FindingCard.jsx:39-51` so the finding-route header reuses it; FindingCard swaps to it in Task 9):

```jsx
import { ExclamationTriangleIcon, InformationCircleIcon } from "@heroicons/react/24/outline";

export function SecretFindingChips({ finding }) {
  const isSecretFinding =
    finding.scanner?.toLowerCase() === "gitleaks" ||
    finding.title?.toLowerCase().includes("secret") ||
    finding.title?.toLowerCase().includes("credential");

  if (!isSecretFinding) return null;

  const isPlaceholder = finding.metadata?.is_placeholder;
  const isExampleFile = finding.metadata?.is_example_file;
  const isLikelyReal = finding.metadata?.is_likely_real !== false;

  if (!isLikelyReal) {
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-cyan-500/20 text-cyan-300 border border-cyan-500/30">
        <InformationCircleIcon className="h-3 w-3 mr-1" />
        {isPlaceholder ? "Placeholder Credential" : "Example File"}
      </span>
    );
  }

  if (isExampleFile) {
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-orange-500/20 text-orange-300 border border-orange-500/30">
        <ExclamationTriangleIcon className="h-3 w-3 mr-1" />
        Verify - May Be Real
      </span>
    );
  }

  return null;
}
```

- [ ] **Step 4: Implement `frontend/src/pages/FindingDetail.jsx`**

```jsx
import { useMemo } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeftIcon } from "@heroicons/react/24/outline";
import { reportsAPI } from "../services/api";
import { Badge, Button, EmptyState, Skeleton } from "../components/ui/StyleComponents";
import { SeverityBadge } from "../components/reports/ReportBadges";
import { SecretFindingChips } from "../components/reports/SecretFindingChips";
import { LabelControls } from "../components/triage/LabelControls";
import { useLabelFinding } from "../hooks/useLabelFinding";
import { displayLabel } from "../utils/labels";

function findFinding(report, findingId) {
  if (!report) return null;
  const pools = [];
  if (Array.isArray(report.findings)) pools.push(report.findings);
  for (const scanResult of report.scan_results ?? []) {
    if (Array.isArray(scanResult.findings)) pools.push(scanResult.findings);
  }
  for (const pool of pools) {
    const hit = pool.find((f) => f.id === findingId);
    if (hit) return hit;
  }
  return null;
}

function Section({ title, children }) {
  return (
    <section className="bg-gray-800/40 backdrop-blur-sm border border-gray-700/50 rounded-xl p-6">
      <h2 className="text-xs font-medium text-gray-400 uppercase tracking-wider mb-3">{title}</h2>
      {children}
    </section>
  );
}

export default function FindingDetail() {
  const { reportId, findingId } = useParams();
  const navigate = useNavigate();

  const { data: report, isLoading, isError } = useQuery({
    queryKey: ["report", reportId],
    queryFn: () => reportsAPI.getReport(reportId),
    retry: false,
  });

  const finding = useMemo(() => findFinding(report, findingId), [report, findingId]);
  const { labelFinding, isPending } = useLabelFinding({ reportId, scanId: report?.scan_id });

  if (isLoading) {
    return (
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-4">
        <Skeleton variant="text" className="w-32" />
        <Skeleton variant="title" />
        <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_320px] gap-6">
          <div className="space-y-4">
            <Skeleton variant="card" />
            <Skeleton variant="card" />
          </div>
          <Skeleton variant="card" />
        </div>
      </div>
    );
  }

  if (isError || !finding) {
    return (
      <div className="max-w-3xl mx-auto px-4 py-16">
        <EmptyState
          icon={<ArrowLeftIcon className="h-10 w-10" />}
          title="Finding not found"
          description="This finding is not part of the selected report."
          action={
            <Button variant="secondary" onClick={() => navigate(`/report/${reportId}`)}>
              Back to report
            </Button>
          }
        />
      </div>
    );
  }

  const cvss = finding.cvss_score;
  const location = finding.file_path
    ? `${finding.file_path}${finding.line_number ? `:${finding.line_number}` : ""}`
    : null;

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      <Link
        to={`/report/${reportId}`}
        className="inline-flex items-center gap-1.5 text-sm text-gray-400 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 rounded"
      >
        <ArrowLeftIcon className="h-4 w-4" />
        Back to report
      </Link>

      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_320px] gap-6 items-start">
        <div className="space-y-6">
          <div className="bg-gray-800/40 backdrop-blur-sm border border-gray-700/50 rounded-xl p-6 space-y-4">
            <div className="flex items-center gap-2 flex-wrap">
              <SeverityBadge severity={finding.severity} />
              <span className="text-sm text-gray-400">{finding.scanner}</span>
              <SecretFindingChips finding={finding} />
              {finding.triage_label && (
                <Badge variant="info">Your label: {displayLabel(finding.triage_label)}</Badge>
              )}
            </div>

            <h1 className="text-2xl font-bold text-white break-words">{finding.title}</h1>

            <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-gray-400">
              {finding.cwe_id && <span>CWE-{finding.cwe_id}</span>}
              {finding.cve_id && <span>{finding.cve_id}</span>}
              {cvss && (
                <span title={cvss.vector_string ?? undefined}>
                  CVSS {cvss.base_score}
                  {cvss.vector_string ? ` (${cvss.vector_string})` : ""}
                </span>
              )}
              {location && <span className="font-mono break-all">{location}</span>}
            </div>
          </div>

          <Section title="Description">
            <p className="text-sm text-gray-300 leading-relaxed whitespace-pre-line">
              {finding.description}
            </p>
          </Section>

          {finding.code_snippet && (
            <Section title="Code context">
              <pre className="bg-gray-900/70 border border-gray-700/60 rounded-lg p-4 overflow-x-auto text-xs text-gray-200">
                <code>{finding.code_snippet}</code>
              </pre>
            </Section>
          )}

          {finding.remediation && (
            <Section title="Remediation">
              <p className="text-sm text-gray-300 leading-relaxed whitespace-pre-line">
                {finding.remediation}
              </p>
            </Section>
          )}
        </div>

        <aside className="space-y-4 lg:sticky lg:top-6">
          <div className="bg-gray-800/40 backdrop-blur-sm border border-gray-700/50 rounded-xl p-4">
            <h2 className="text-sm font-semibold text-white mb-1">Triage</h2>
            <p className="text-xs text-gray-500 mb-3">
              Your label is human truth for ML — AI rank stays separate.
            </p>
            <LabelControls
              value={finding.triage_label}
              disabled={isPending}
              onChange={(label) => labelFinding({ findingId, label })}
            />
          </div>
          {/* Phase 3 (Investigate) and Phase 4 (Fix-PR) rail sections mount here later. */}
        </aside>
      </div>
    </div>
  );
}
```

- [ ] **Step 5: Wire the route in `frontend/src/layouts/MainLayout.jsx`**

(a) after line 40 (`SecretHistoryPanel` lazy import), add:

```jsx
const FindingDetail = lazy(() => import("../pages/FindingDetail"));
```

(b) after the `/report/:reportId` Route (lines 332-339), insert:

```jsx
                <Route
                  path="/report/:reportId/finding/:findingId"
                  element={
                    <ErrorBoundary>
                      <FindingDetail />
                    </ErrorBoundary>
                  }
                />
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `cmd /c npm test -- src/pages/FindingDetail.test.jsx`
Expected: PASS (3 tests).

- [ ] **Step 7: Commit**

```powershell
git add frontend/src/components/reports/SecretFindingChips.jsx frontend/src/pages/FindingDetail.jsx frontend/src/pages/FindingDetail.test.jsx frontend/src/layouts/MainLayout.jsx
git commit -m "feat: finding detail route with action rail"
```

---

### Task 9: Frontend — `FindingCard` deep link + compact labels

**Files:**
- Modify: `frontend/src/components/reports/FindingCard.jsx` (props, title → `Link`, chips swap, compact row, `data-finding-card`) · `frontend/src/components/reports/ReportDetails.jsx:383` (pass `reportId`/`scanId`)
- Test: create `frontend/src/components/reports/FindingCard.test.jsx`

**Interfaces:**
- Consumes: `Link` from `react-router-dom`; `LabelControls` compact (Task 4); `useLabelFinding` (Task 3); `SecretFindingChips` (Task 8).
- Produces: `FindingCard({ finding, index, reportId, scanId, focused = false, onSelect })` — title becomes a deep link to `/report/${reportId}/finding/${finding.id}`; the two inline secret-chip blocks are replaced by `<SecretFindingChips finding={finding} />` (identical rendering); a compact `LabelControls` row renders above the description; container gains `data-finding-card`, `onMouseDown={() => onSelect?.()}` and focus-ring class when `focused` (wired by Task 11). `reportId`/`scanId` are passed from `ReportDetails` — existing callers of `FindingCard` outside `ReportDetails` are none (only `ReportDetails.jsx:383`).

- [ ] **Step 1: Write the failing test** — create `frontend/src/components/reports/FindingCard.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { labelsAPI } from "../../services/api";
import FindingCard from "./FindingCard";

vi.mock("../../services/api", () => ({
  labelsAPI: { setFindingLabel: vi.fn() },
}));

vi.mock("react-hot-toast", () => {
  const toastMock = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toastMock };
});

const FINDING = {
  id: "f-1",
  severity: "high",
  scanner: "semgrep",
  title: "SQL Injection",
  description: "User input flows into query",
  file_path: "app.py",
  line_number: 12,
  remediation: "Use parameterized queries",
  triage_label: null,
};

function renderCard(props = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <FindingCard finding={FINDING} index={0} reportId="r1" scanId="s1" {...props} />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  labelsAPI.setFindingLabel.mockResolvedValue({ triage_label: "accepted" });
});

describe("FindingCard", () => {
  it("deep-links the title to the finding route", () => {
    renderCard();
    expect(screen.getByRole("link", { name: "SQL Injection" })).toHaveAttribute(
      "href",
      "/report/r1/finding/f-1"
    );
    expect(screen.getByText("app.py")).toBeInTheDocument();
  });

  it("labels compactly via the inline controls", async () => {
    const user = userEvent.setup();
    renderCard();
    await user.click(screen.getByRole("button", { name: "Label as Accept" }));
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f-1", "accepted");
  });

  it("renders secret heuristic chips from the shared component", () => {
    renderCard({
      finding: {
        ...FINDING,
        scanner: "gitleaks",
        title: "Secret key leaked",
        metadata: { is_likely_real: false, is_placeholder: true },
      },
    });
    expect(screen.getByText("Placeholder Credential")).toBeInTheDocument();
  });

  it("marks the focused card and reports selection", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const { container } = renderCard({ focused: true, onSelect });
    expect(container.querySelector("[data-finding-card]")).toHaveClass("ring-1");
    await user.click(screen.getByRole("heading", { name: /SQL Injection/ }));
    expect(onSelect).toHaveBeenCalled();
  });
});
```

Note: line number renders as `:12` appended inside the file-path span — do not assert on `:12` as its own text node (it is a text sibling). The title `h4` contains the `Link`; clicking the heading works because the click bubbles from the link... assert selection via `onMouseDown` — if `userEvent.click` does not trigger `onMouseDown` assertions reliably, use `fireEvent.mouseDown(screen.getByRole("link", ...))` instead.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/components/reports/FindingCard.test.jsx`
Expected: FAIL — title is not a link; no compact controls; no `data-finding-card`.

- [ ] **Step 3: Implement `FindingCard.jsx` changes**

(a) add imports:

```jsx
import { Link } from "react-router-dom";
import { SecretFindingChips } from "./SecretFindingChips";
import { LabelControls } from "../triage/LabelControls";
import { useLabelFinding } from "../../hooks/useLabelFinding";
```

(b) signature (line 10) becomes:

```jsx
const FindingCard = ({ finding, index, reportId, scanId, focused = false, onSelect }) => {
  const { labelFinding, isPending } = useLabelFinding({ reportId, scanId });
```

(c) on the `motion.div` root (line 20): add `data-finding-card` and `onMouseDown={() => onSelect?.()}` props, and extend `className` (line 25) with `` `${focused ? " ring-1 ring-cyan-500/50" : ""}` ``.

(d) delete the two inline chip blocks (current lines 39-51) and put `<SecretFindingChips finding={finding} />` in their place inside the chip row.

(e) title (current line 54) becomes:

```jsx
          <h4 className="text-base sm:text-lg font-semibold mb-2 break-words">
            <Link
              to={`/report/${reportId}/finding/${finding.id}`}
              className="text-white hover:text-cyan-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 rounded"
            >
              {finding.title}
            </Link>
          </h4>
```

(f) immediately after the title `h4` (before the entropy block), add the compact row:

```jsx
          <div className="mb-3" onMouseDown={(e) => e.stopPropagation()}>
            <LabelControls
              compact
              value={finding.triage_label}
              disabled={isPending}
              onChange={(label) => labelFinding({ findingId: finding.id, label })}
            />
          </div>
```

(g) `ReportDetails.jsx:383` — replace:

```jsx
< FindingCard finding={finding} index={i} />
```

with (no leading space):

```jsx
<FindingCard finding={finding} index={i} reportId={reportId} scanId={report.scan_id} />
```

- [ ] **Step 4: Run tests to verify they pass + regressions**

Run: `cmd /c npm test -- src/components/reports/`
Expected: PASS (4 FindingCard + any others in the folder).

- [ ] **Step 5: Commit**

```powershell
git add frontend/src/components/reports/FindingCard.jsx frontend/src/components/reports/ReportDetails.jsx frontend/src/components/reports/FindingCard.test.jsx
git commit -m "feat: FindingCard deep links and compact labels"
```

---

### Task 10: Frontend — `TriageDashboard` integration (labels, keyboard, bulk, motion)

**Files:**
- Modify: `frontend/src/components/reports/TriageDashboard.jsx`
- Test: create `frontend/src/components/reports/TriageDashboard.test.jsx`

**Interfaces:**
- Consumes: `useLabelFinding`, `useRowSelection`, `useBulkLabel`, `useTriageShortcuts`, `ShortcutOverlay`, `KeyboardHintStrip`, `LabelControls`, `AnimatedCounter`, `Badge` (StyleComponents), `LABEL_OPTIONS`/`displayLabel` — Tasks 3-7.
- Produces: `TriageDashboard({ scanId, reportId = scanId })` — `reportId` powers deep links (Task 11's `ReportDetails` passes it; defaulting to `scanId` keeps links valid because the detail route accepts scan_id). Row = checkbox + AI rank `#N` (sr-only "AI rank") + `ScoreBadge` (`AnimatedCounter decimals=1`, sr-only "AI score", `title="AI score — rank #N"`) + priority chip + **title deep link** + "Your label: X" `Badge` + SLA + chevron `button` (`aria-expanded`, `aria-label`); the row header is a `div` (never nested interactive elements) — chevron button and row-level `onClick` (ignoring `a/button/input/label` targets) toggle expand and set the keyboard cursor; expanded block gains `LabelControls` full under **"Your label (human truth)"**; list rows are `motion.div layout` so refetch-driven rank changes animate (globally disabled under `MotionConfig reducedMotion="user"` from plan 1); `useTriageShortcuts` drives `cursorId` (J/K move + guarded `scrollIntoView`, A/F/D/U apply to cursor, `toast.error("No row focused — press J first")` when none); bulk toolbar appears at `count > 0` ("N selected" + three `LABEL_OPTIONS` buttons + Clear) → `applyLabels([...selectedIds], value)` then `selection.clear()`; footer `KeyboardHintStrip` + `ShortcutOverlay`.

- [ ] **Step 1: Write the failing test** — create `frontend/src/components/reports/TriageDashboard.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { triageAPI, labelsAPI } from "../../services/api";
import TriageDashboard from "./TriageDashboard";

vi.mock("../../services/api", () => ({
  triageAPI: { getTriage: vi.fn(), rescoreTriage: vi.fn() },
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

const TRIAGE = {
  total_findings: 3,
  priority_counts: { immediate: 1, high: 1, medium: 1, low: 0, informational: 0 },
  executive_summary: "Top risks focus on auth.",
  ranked_findings: [
    {
      finding_id: "f-1",
      title: "SQL Injection",
      file_path: "app.py",
      composite_score: 91.2,
      priority: "immediate",
      sla_deadline: "2026-10-20",
      triage_label: null,
      score_breakdown: {
        severity: 9, cvss: 8, exploitability: 7, business_impact: 6,
        compliance_risk: 5, epss: 4, false_positive_adjustment: 0,
      },
      ai_triage_summary: "Internet-facing sink.",
    },
    {
      finding_id: "f-2",
      title: "Hardcoded key",
      file_path: "config.py",
      composite_score: 74.5,
      priority: "high",
      triage_label: null,
      score_breakdown: {
        severity: 7, cvss: 6, exploitability: 5, business_impact: 5,
        compliance_risk: 4, epss: 3, false_positive_adjustment: 0,
      },
    },
    {
      finding_id: "f-3",
      title: "Weak hash",
      file_path: "util.py",
      composite_score: 52.1,
      priority: "medium",
      triage_label: null,
      score_breakdown: {
        severity: 5, cvss: 4, exploitability: 4, business_impact: 3,
        compliance_risk: 3, epss: 2, false_positive_adjustment: 0,
      },
    },
  ],
};

function renderDashboard() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <TriageDashboard scanId="s1" reportId="r1" />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  triageAPI.getTriage.mockResolvedValue(TRIAGE);
  labelsAPI.setFindingLabel.mockResolvedValue({ triage_label: "accepted" });
});

describe("TriageDashboard", () => {
  it("renders ranked rows with deep links and labels from the expanded rail", async () => {
    const user = userEvent.setup();
    renderDashboard();
    await waitFor(() => expect(screen.getByText("SQL Injection")).toBeInTheDocument());

    expect(screen.getByRole("link", { name: "SQL Injection" })).toHaveAttribute(
      "href",
      "/report/r1/finding/f-1"
    );

    await user.click(
      screen.getByRole("button", { name: "Expand details for SQL Injection" })
    );
    await user.click(await screen.findByRole("button", { name: "Label as Accept" }));
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f-1", "accepted");
  });

  it("labels the keyboard cursor and warns when nothing is focused", async () => {
    renderDashboard();
    await waitFor(() => expect(screen.getByText("SQL Injection")).toBeInTheDocument());

    fireEvent.keyDown(document, { key: "a" });
    expect(toast.error).toHaveBeenCalledWith("No row focused — press J first");
    expect(labelsAPI.setFindingLabel).not.toHaveBeenCalled();

    fireEvent.keyDown(document, { key: "j" });
    fireEvent.keyDown(document, { key: "a" });
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f-1", "accepted");
  });

  it("opens the shortcut overlay on ?", async () => {
    renderDashboard();
    await waitFor(() => expect(screen.getByText("SQL Injection")).toBeInTheDocument());
    fireEvent.keyDown(document, { key: "?" });
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("Triage shortcuts")).toBeInTheDocument();
  });

  it("bulk-labels selected rows from the toolbar", async () => {
    const user = userEvent.setup();
    renderDashboard();
    await waitFor(() => expect(screen.getByText("SQL Injection")).toBeInTheDocument());

    await user.click(screen.getByRole("checkbox", { name: "Select SQL Injection" }));
    await user.click(screen.getByRole("checkbox", { name: "Select Hardcoded key" }));
    expect(screen.getByText("2 selected")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "False positive" }));
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledTimes(2);
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f-1", "false_positive");
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f-2", "false_positive");
    await waitFor(() => expect(screen.queryByText("2 selected")).toBeNull());
  });
});
```

Caution: the bulk toolbar's "False positive" button and (if expanded) rail controls could collide by name — the toolbar test never expands a row, so `getByRole("button", { name: "False positive" })` is unique there. In test 1, scope the rail click with `await screen.findByRole(...)` after expansion.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/components/reports/TriageDashboard.test.jsx`
Expected: FAIL — current component has no `reportId` links, no checkboxes, no keyboard/label wiring.

- [ ] **Step 3: Implement `TriageDashboard.jsx` changes**

(a) imports — merge into the existing head (currently lines 1-4: `useState`, `useQuery`, `triageAPI`, `toast`):

```jsx
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { useQuery } from "@tanstack/react-query";
import { triageAPI } from "../../services/api";
import toast from "react-hot-toast";
import { Badge, AnimatedCounter } from "../ui/StyleComponents";
import { LabelControls } from "../triage/LabelControls";
import { ShortcutOverlay, KeyboardHintStrip } from "../triage/ShortcutOverlay";
import { useLabelFinding } from "../../hooks/useLabelFinding";
import { useRowSelection } from "../../hooks/useRowSelection";
import { useBulkLabel } from "../../hooks/useBulkLabel";
import { useTriageShortcuts } from "../../hooks/useTriageShortcuts";
import { LABEL_OPTIONS, displayLabel } from "../../utils/labels";
```

(b) replace `ScoreBadge` (lines 29-35):

```jsx
function ScoreBadge({ score, rank }) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${getScoreColor(score)}`}
      title={`AI score — rank #${rank}`}
    >
      <AnimatedCounter value={score} decimals={1} />
      <span className="sr-only">AI score</span>
    </span>
  );
}
```

(c) component signature + new state/hooks — replace line 123 and insert after the existing state block (lines 124-132), keeping `context`/`rescoreLoading` and the existing `useQuery` (lines 134-138) intact:

```jsx
export default function TriageDashboard({ scanId, reportId = scanId }) {
  const [expandedId, setExpandedId] = useState(null);
  const [cursorId, setCursorId] = useState(null);
  const [helpOpen, setHelpOpen] = useState(false);
  const [showContext, setShowContext] = useState(false);
  const [context, setContext] = useState({
    asset_criticality: "medium",
    data_classification: "internal",
    exposure_level: "internal_network",
    compliance_frameworks: [],
  });
  const [rescoreLoading, setRescoreLoading] = useState(false);

  const selection = useRowSelection();
  const { labelFinding, isPending: labelPending } = useLabelFinding({ reportId, scanId });
  const { applyLabels } = useBulkLabel({ reportId, scanId });

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["triage", scanId, context],
    queryFn: () => triageAPI.getTriage(scanId),
    enabled: !!scanId,
  });
```

(d) after the query, before `handleRescore`, add:

```jsx
  const findings = data?.ranked_findings ?? [];
  const orderedIds = findings.map((f) => f.finding_id);

  const moveCursor = (delta) => {
    if (!orderedIds.length) return;
    setCursorId((prev) => {
      const idx = prev && orderedIds.includes(prev) ? orderedIds.indexOf(prev) : -1;
      const base = idx === -1 ? (delta > 0 ? -1 : orderedIds.length) : idx;
      const next = Math.min(Math.max(base + delta, 0), orderedIds.length - 1);
      return orderedIds[next];
    });
  };

  useTriageShortcuts({
    enabled: !!data,
    onLabel: (label) => {
      if (!cursorId) {
        toast.error("No row focused — press J first");
        return;
      }
      labelFinding({ findingId: cursorId, label });
    },
    onMove: moveCursor,
    onToggleHelp: () => setHelpOpen((open) => !open),
  });

  useEffect(() => {
    if (!cursorId) return;
    const row = document.getElementById(`triage-row-${cursorId}`);
    row?.scrollIntoView?.({ block: "nearest" });
  }, [cursorId]);
```

(e) replace the ranked-findings list block (current lines 220-275: from `{/* Ranked findings list */}` through the closing of the `space-y-2` div) with:

```jsx
          {/* Ranked findings list */}
          {findings.length === 0 ? (
            <p className="text-gray-500 text-center py-8">No findings to display.</p>
          ) : (
            <div className="space-y-2">
              {selection.count > 0 && (
                <div
                  role="group"
                  aria-label="Bulk label actions"
                  className="flex flex-wrap items-center gap-3 p-3 bg-gray-800/60 border border-gray-700/60 rounded-lg"
                >
                  <span className="text-sm text-gray-300">{selection.count} selected</span>
                  {LABEL_OPTIONS.map((option) => (
                    <button
                      key={option.value}
                      type="button"
                      className="px-3 py-1.5 rounded-lg border border-gray-600/60 bg-gray-800/60 text-sm text-gray-300 hover:text-white hover:border-gray-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500"
                      onClick={async () => {
                        await applyLabels([...selection.selectedIds], option.value);
                        selection.clear();
                      }}
                    >
                      {option.label}
                    </button>
                  ))}
                  <button
                    type="button"
                    className="px-3 py-1.5 text-sm text-gray-400 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 rounded-lg"
                    onClick={selection.clear}
                  >
                    Clear
                  </button>
                </div>
              )}

              {findings.map((f, idx) => {
                const pc = PRIORITY_COLORS[f.priority.toLowerCase()] || PRIORITY_COLORS.informational;
                const isExpanded = expandedId === f.finding_id;
                const isCursor = cursorId === f.finding_id;
                return (
                  <motion.div
                    layout
                    key={f.finding_id}
                    id={`triage-row-${f.finding_id}`}
                    onClick={(e) => {
                      if (e.target.closest("a, button, input, label")) return;
                      setExpandedId(isExpanded ? null : f.finding_id);
                      setCursorId(f.finding_id);
                    }}
                    className={`bg-gray-800/30 border rounded-lg overflow-hidden transition-colors hover:border-gray-600/50 ${
                      isCursor ? "border-cyan-500/50 ring-1 ring-cyan-500/40" : "border-gray-700/50"
                    }`}
                  >
                    <div className="flex items-center gap-3 p-3">
                      <input
                        type="checkbox"
                        aria-label={`Select ${f.title}`}
                        checked={selection.isSelected(f.finding_id)}
                        onClick={(e) => {
                          e.stopPropagation();
                          selection.toggle(f.finding_id, { shift: e.shiftKey, orderedIds });
                        }}
                        className="rounded border-gray-600 bg-gray-800 focus-visible:ring-2 focus-visible:ring-cyan-500"
                      />

                      <span className="text-xs text-gray-500 w-5 shrink-0">
                        #{idx + 1}
                        <span className="sr-only"> AI rank</span>
                      </span>

                      <ScoreBadge score={f.composite_score} rank={idx + 1} />

                      <span
                        className={`px-1.5 py-0.5 rounded text-xs font-medium border shrink-0 ${pc.bg} ${pc.text} ${pc.border}`}
                      >
                        {f.priority}
                      </span>

                      <div className="flex-1 min-w-0">
                        <p className="text-sm text-white truncate">
                          <Link
                            to={`/report/${reportId}/finding/${f.finding_id}`}
                            className="hover:text-cyan-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 rounded"
                            onClick={(e) => e.stopPropagation()}
                          >
                            {f.title}
                          </Link>
                        </p>
                        <p className="text-xs text-gray-500 truncate">{f.file_path}</p>
                      </div>

                      {f.triage_label && (
                        <Badge variant="info" className="shrink-0">
                          Your label: {displayLabel(f.triage_label)}
                        </Badge>
                      )}

                      {f.sla_deadline && (
                        <span className="text-xs text-gray-500 shrink-0">SLA: {f.sla_deadline}</span>
                      )}

                      <button
                        type="button"
                        aria-expanded={isExpanded}
                        aria-label={`${isExpanded ? "Collapse" : "Expand"} details for ${f.title}`}
                        onClick={() => {
                          setExpandedId(isExpanded ? null : f.finding_id);
                          setCursorId(f.finding_id);
                        }}
                        className="p-1 rounded hover:bg-gray-700/60 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 shrink-0"
                      >
                        <svg
                          className={`w-4 h-4 text-gray-500 transition-transform ${isExpanded ? "rotate-180" : ""}`}
                          fill="none"
                          viewBox="0 0 24 24"
                          stroke="currentColor"
                        >
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                        </svg>
                      </button>
                    </div>

                    {isExpanded && (
                      <div className="px-3 pb-3 space-y-3 border-t border-gray-700/50 pt-3">
                        <div className="space-y-1">
                          <h5 className="text-xs font-medium text-gray-400 uppercase">Score Breakdown</h5>
                          <BreakdownBar label="Severity" value={f.score_breakdown.severity} color="bg-red-500" />
                          <BreakdownBar label="CVSS" value={f.score_breakdown.cvss} color="bg-purple-500" />
                          <BreakdownBar label="Exploitability" value={f.score_breakdown.exploitability} color="bg-orange-500" />
                          <BreakdownBar label="Business Impact" value={f.score_breakdown.business_impact} color="bg-blue-500" />
                          <BreakdownBar label="Compliance Risk" value={f.score_breakdown.compliance_risk} color="bg-green-500" />
                          <BreakdownBar label="EPSS" value={f.score_breakdown.epss} color="bg-pink-500" />
                          <BreakdownBar label="FP Adjustment" value={f.score_breakdown.false_positive_adjustment * 100} max={100} color="bg-gray-500" />
                        </div>
                        {f.ai_triage_summary && (
                          <div>
                            <h5 className="text-xs font-medium text-gray-400 uppercase mb-1">AI Triage Summary</h5>
                            <p className="text-sm text-gray-300 leading-relaxed">{f.ai_triage_summary}</p>
                          </div>
                        )}
                        <div>
                          <h5 className="text-xs font-medium text-gray-400 uppercase mb-2">
                            Your label (human truth)
                          </h5>
                          <LabelControls
                            value={f.triage_label}
                            disabled={labelPending}
                            onChange={(label) => labelFinding({ findingId: f.finding_id, label })}
                          />
                        </div>
                      </div>
                    )}
                  </motion.div>
                );
              })}
            </div>
          )}
```

Checkbox note: **only** the `onClick` handler shown above (no `onChange` — React warns on controlled checkboxes without `onChange` only if `readOnly` is absent; if the warning surfaces in tests, add `readOnly` alongside `checked`). The handler reads `e.shiftKey` for range-select and `stopPropagation` prevents the row's expand handler from firing.

(f) render the overlay + hint strip just before the component root's closing `</div>` (after the business-context sidebar block, before line 294's close):

```jsx
      <ShortcutOverlay isOpen={helpOpen} onClose={() => setHelpOpen(false)} />
      <KeyboardHintStrip />
```

- [ ] **Step 4: Wire `reportId` in `ReportDetails.jsx`** — the triage tab render (currently `<TriageDashboard scanId={report.scan_id} />`, around line 411) becomes:

```jsx
<TriageDashboard scanId={report.scan_id} reportId={reportId} />
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cmd /c npm test -- src/components/reports/TriageDashboard.test.jsx`
Expected: PASS (4 tests).

- [ ] **Step 6: Commit**

```powershell
git add frontend/src/components/reports/TriageDashboard.jsx frontend/src/components/reports/TriageDashboard.test.jsx frontend/src/components/reports/ReportDetails.jsx
git commit -m "feat: triage rows integrate labels keyboard bulk and motion"
```

---

### Task 11: Frontend — `ReportDetails` findings tab: keyboard triage + focus cursor

**Files:**
- Modify: `frontend/src/components/reports/ReportDetails.jsx` (state, keyboard wiring, card props, hint strip/overlay in the findings branch)
- Test: create `frontend/src/components/reports/ReportDetails.findings-keyboard.test.jsx`

**Interfaces:**
- Consumes: `useLabelFinding`, `useTriageShortcuts`, `ShortcutOverlay`, `KeyboardHintStrip` — Tasks 3/6; `focused`/`onSelect` props added to `FindingCard` in Task 9; `toast` from react-hot-toast.
- Produces: findings tab becomes keyboard-driven — `focusIndex` state (mouse selection sets it, J/K move within `filteredFindings`), A/F/D/U label the focused finding (guarded by `toast.error("No finding focused — press J first")` when `focusIndex === null`), `?` opens the overlay, all enabled only when `activeTab === "findings" && !!report` (no keys leak into chat/SLA tabs); focused card scrolls into view via `document.querySelectorAll("[data-finding-card]")[focusIndex].scrollIntoView({block:"nearest"})`; keyboard shortcuts are suppressed while typing because `useTriageShortcuts` (Task 6) already guards `INPUT`/`TEXTAREA`/`SELECT`/`contentEditable`.

- [ ] **Step 1: Write the failing test** — create `frontend/src/components/reports/ReportDetails.findings-keyboard.test.jsx`:

```jsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { reportsAPI, labelsAPI, utils } from "../../services/api";
import ReportDetails from "./ReportDetails";

vi.mock("../../services/api", () => ({
  reportsAPI: { getReport: vi.fn() },
  labelsAPI: { setFindingLabel: vi.fn() },
  triageAPI: { getTriage: vi.fn(), rescoreTriage: vi.fn() },
  enterpriseAPI: {},
  utils: { formatDate: (d) => String(d ?? ""), getStatusColor: () => "text-gray-400" },
  API_BASE_URL: "",
  websocketService: { connect: vi.fn(), disconnect: vi.fn() },
}));

vi.mock("react-hot-toast", () => {
  const toastMock = Object.assign(vi.fn(), {
    success: vi.fn(),
    error: vi.fn(),
    dismiss: vi.fn(),
  });
  return { default: toastMock };
});

vi.mock("../../layouts", () => ({
  PageContainer: ({ children }) => <div>{children}</div>,
  PageHeader: ({ children }) => <div>{children}</div>,
  LoadingState: () => <div>loading</div>,
  ErrorState: ({ message }) => <div>{message}</div>,
}));

vi.mock("../../components/ai/ParticleBackground", () => ({ default: () => null }));
vi.mock("../../components/dashboard/ComplianceMapping", () => ({ default: () => null }));
vi.mock("../../components/reports/ReportCharts", () => ({ default: () => null }));
vi.mock("../../components/reports/ReportExport", () => ({ default: () => null }));
vi.mock("../../components/reports/ReportBadges", () => ({
  SeverityBadge: ({ severity }) => <span>{severity}</span>,
  StatusBadge: ({ status }) => <span>{status}</span>,
}));
vi.mock("../../components/scanner/SecretDetectionSummary", () => ({ default: () => null }));
vi.mock("../../components/scanner/ScannerResultCard", () => ({ default: () => null }));
vi.mock("../../components/scanner/ScanComparison", () => ({ default: () => null }));
vi.mock("../../components/reports/TriageDashboard", () => ({ default: () => null }));
vi.mock("../../components/reports/AISection", () => ({ default: () => null }));
vi.mock("../../components/reports/AIChatPanel", () => ({ default: () => null }));
vi.mock("../../components/slack/SlackShareModal", () => ({ default: () => null }));
vi.mock("../../utils/pdfReportGenerator", () => ({ generatePdfReport: vi.fn() }));

const FINDING = (id, title) => ({
  id,
  severity: "high",
  scanner: "semgrep",
  title,
  description: "desc",
  file_path: `${title}.py`,
  line_number: 1,
  remediation: "fix it",
  triage_label: null,
});

const REPORT = {
  scan_id: "s1",
  status: "completed",
  project_name: "demo",
  created_at: "2026-10-17T00:00:00Z",
  scan_results: [
    { scanner: "semgrep", status: "completed", findings: [FINDING("f-1", "SQL Injection"), FINDING("f-2", "Weak hash")] },
  ],
};

function renderReport() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/report/r1"]}>
        <Routes>
          <Route path="/report/:reportId" element={<ReportDetails />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  reportsAPI.getReport.mockResolvedValue(REPORT);
  labelsAPI.setFindingLabel.mockResolvedValue({ triage_label: "accepted" });
});

async function openFindingsTab(user) {
  renderReport();
  await waitFor(() => expect(reportsAPI.getReport).toHaveBeenCalled());
  await user.click(screen.getByRole("tab", { name: /findings/i }));
  await waitFor(() => expect(screen.getByText("SQL Injection")).toBeInTheDocument());
}

describe("ReportDetails findings keyboard", () => {
  it("deep-links titles and shows the hint strip", async () => {
    const user = (await import("@testing-library/user-event")).default.setup();
    await openFindingsTab(user);
    expect(screen.getByRole("link", { name: "SQL Injection" })).toHaveAttribute(
      "href",
      "/report/r1/finding/f-1"
    );
    expect(screen.getByText(/Press .* to see shortcuts/i)).toBeInTheDocument();
  });

  it("refuses to label with no focus, then labels after J", async () => {
    const user = (await import("@testing-library/user-event")).default.setup();
    await openFindingsTab(user);

    fireEvent.keyDown(document, { key: "a" });
    expect(toast.error).toHaveBeenCalledWith("No finding focused — press J first");
    expect(labelsAPI.setFindingLabel).not.toHaveBeenCalled();

    fireEvent.keyDown(document, { key: "j" });
    fireEvent.keyDown(document, { key: "a" });
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f-1", "accepted");
  });

  it("opens the shortcut overlay on ?", async () => {
    const user = (await import("@testing-library/user-event")).default.setup();
    await openFindingsTab(user);
    fireEvent.keyDown(document, { key: "?" });
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("Triage shortcuts")).toBeInTheDocument();
  });
});
```

Notes for the implementer:
- The exact tab accessible name comes from `TABS` (`ReportDetails.jsx:38-40`); adjust the regex to the real label if `/findings/i` misses.
- If `ReportDetails` renders additional child components not mocked above (or imports modules the factory omits), the test fails on import — extend the `vi.mock` list by reading the file's import block first; keep every mock entry in the factory (a partially specified factory drops unspecified exports and breaks `StatusBadge` consumers).
- `ActiveTab` click: if the tab is a `<button role="tab">` without pointer handlers under jsdom, use `fireEvent.click` instead of `user.click`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cmd /c npm test -- src/components/reports/ReportDetails.findings-keyboard.test.jsx`
Expected: FAIL — no deep links/hint/keyboard handling yet (Task 9 already landed links, so the first test may pass after Task 9; the guard test is the true-red one — confirm at least tests 2-3 fail).

- [ ] **Step 3: Implement `ReportDetails.jsx` changes**

(a) imports — add to the existing head (line 5 has `{ reportsAPI, utils }`):

```jsx
import { Link } from "react-router-dom";
import toast from "react-hot-toast";
import { useLabelFinding } from "../../hooks/useLabelFinding";
import { useTriageShortcuts } from "../../hooks/useTriageShortcuts";
import { ShortcutOverlay, KeyboardHintStrip } from "../triage/ShortcutOverlay";
```

(b) inside the component (after `activeTab` state, line 62) add:

```jsx
  const [focusIndex, setFocusIndex] = useState(null);
  const [helpOpen, setHelpOpen] = useState(false);
  const { labelFinding, isPending: labelPending } = useLabelFinding({
    reportId,
    scanId: report?.scan_id,
  });
```

`report` must be declared before this point — if the `useQuery` for the report sits below line 62, place this block after the query declaration instead (ordering rule: hooks stay unconditional and before any early return).

(c) after `filteredFindings` (line 133) add:

```jsx
  const moveFocus = (delta) => {
    setFocusIndex((prev) => {
      const last = filteredFindings.length - 1;
      if (last < 0) return null;
      if (prev === null || prev === undefined) return delta > 0 ? 0 : last;
      return Math.min(Math.max(prev + delta, 0), last);
    });
  };

  useTriageShortcuts({
    enabled: activeTab === "findings" && !!report,
    onLabel: (label) => {
      if (focusIndex === null || !filteredFindings[focusIndex]) {
        toast.error("No finding focused — press J first");
        return;
      }
      const target = filteredFindings[focusIndex];
      labelFinding({ findingId: target.id, label });
    },
    onMove: moveFocus,
    onToggleHelp: () => setHelpOpen((open) => !open),
  });

  useEffect(() => {
    if (focusIndex === null || activeTab !== "findings") return;
    const card = document.querySelectorAll("[data-finding-card]")[focusIndex];
    card?.scrollIntoView?.({ block: "nearest" });
  }, [focusIndex, activeTab]);
```

Also add `useEffect` to the `react` import (line 1).

(d) card mapping inside the findings branch (line ~383, post-Task-9 shape) — add the four new props (`reportId`/`scanId` were added in Task 9; add `focused`/`onSelect`):

```jsx
{filteredFindings.map((finding, i) => (
  <FindingCard
    key={finding.id}
    finding={finding}
    index={i}
    reportId={reportId}
    scanId={report.scan_id}
    focused={focusIndex === i}
    onSelect={() => setFocusIndex(i)}
  />
))}
```

(keep whatever wrapper/key aliasing exists in the current file — only add the two new props to the existing element.)

(e) at the end of the findings branch (just before the branch's closing tag, after the card list / empty state), render:

```jsx
<KeyboardHintStrip />
<ShortcutOverlay isOpen={helpOpen} onClose={() => setHelpOpen(false)} />
```

- [ ] **Step 4: Run tests to verify they pass + regressions**

Run: `cmd /c npm test -- src/components/reports/`
Expected: PASS — all `ReportDetails`/`FindingCard`/`TriageDashboard` suites green.

- [ ] **Step 5: Commit**

```powershell
git add frontend/src/components/reports/ReportDetails.jsx frontend/src/components/reports/ReportDetails.findings-keyboard.test.jsx
git commit -m "feat: findings tab keyboard triage and focus cursor"
```

---

### Task 12: Gates — verification + visual QA doc

**Files:**
- Create: `docs/superpowers/plans/2026-10-17-ai-surfaces-ux-phase02-gates.md`
- Modify: none in `src/` (formatting only — `npx prettier --write` on every file this plan touched)

**Interfaces:**
- Consumes: all Tasks 1-11; baseline numbers — backend **713 passed**, evals **36**, frontend **220/220 (27 files)**, lint **2951 errors / 10 warnings**, build exit 0.
- Produces: recorded gate evidence + human visual-QA checklist (mirrors the Plan-1 gate doc precedent). Backend must read **714 passed** (Task 1 adds one test); frontend count = 220 baseline + new tests from Tasks 3/4/5/6/7/8/9/10/11 — record the actual number, do not hardcode.

- [ ] **Step 1: Prettier on touched files**

Run (from `frontend/`): `cmd /c npx prettier --write src/services/api.js src/utils/labels.js src/hooks/useLabelFinding.js src/hooks/useLabelFinding.test.jsx src/hooks/useTriageShortcuts.js src/hooks/useTriageShortcuts.test.jsx src/hooks/useRowSelection.js src/hooks/useRowSelection.test.jsx src/hooks/useBulkLabel.js src/hooks/useBulkLabel.test.jsx src/components/triage/LabelControls.jsx src/components/triage/ShortcutOverlay.jsx src/components/triage/LabelControls.stories.jsx src/components/ui/StyleComponents.jsx src/components/reports/SecretFindingChips.jsx src/components/reports/FindingCard.jsx src/components/reports/FindingCard.test.jsx src/components/reports/TriageDashboard.jsx src/components/reports/TriageDashboard.test.jsx src/components/reports/ReportDetails.jsx src/components/reports/ReportDetails.findings-keyboard.test.jsx src/pages/FindingDetail.jsx src/pages/FindingDetail.test.jsx src/layouts/MainLayout.jsx`

(drop any path that does not exist by then — the command must exit 0 with zero "not found" errors.)

- [ ] **Step 2: Full gate battery**

```powershell
# backend (from E:\Projects\ONYX\backend)
& ".venv\Scripts\python.exe" -m pytest tests/ -q          # expect: 714 passed
& ".venv\Scripts\python.exe" -m pytest tests/ -q -m eval  # expect: 36 passed

# frontend (from E:\Projects\ONYX\frontend)
cmd /c npm test     # expect: all suites pass (220 baseline + new)
cmd /c npm run lint # expect: <= 2951 errors / 10 warnings AND zero new warnings in touched files
cmd /c npm run build # expect: exit 0
```

If any gate fails: fix before proceeding (never record a failing gate as done). Lint delta rule: total errors must not exceed 2951 (warnings ≤ 10); additionally spot-check `cmd /c npx eslint <touched files>` reports 0 problems in files this plan created/edited.

- [ ] **Step 3: Create `docs/superpowers/plans/2026-10-17-ai-surfaces-ux-phase02-gates.md`**

Template (fill in real numbers/commands as run):

```markdown
# UX Track Plan 2 — Gates & Visual QA

Date: <date> · branch: master · commits: <task commits 1..11>

## Automated gates
| Gate | Command | Expected | Actual | Status |
|---|---|---|---|---|
| Backend unit | pytest tests/ -q | 714 passed | <n> | <ok/fail> |
| Backend evals | pytest tests/ -q -m eval | 36 passed | <n> | <ok/fail> |
| Frontend unit | npm test | all pass | <n>/<n> | <ok/fail> |
| Frontend lint | npm run lint | <= 2951 err / 10 warn | <n>/<n> | <ok/fail> |
| Frontend build | npm run build | exit 0 | exit <n> | <ok/fail> |

## Visual QA checklist (manual, dev servers up)
- [ ] /report/:reportId/finding/:findingId deep link from FindingCard title renders header, sections, action rail
- [ ] Unknown finding id → "Finding not found" EmptyState → Back to report
- [ ] Label from action rail: instant chip update, rollback toast on API failure (kill uvicorn to test)
- [ ] Triage tab: score AnimatedCounter re-ranks with layout animation on refetch; reduced-motion media emulation → instant swap, no count-up
- [ ] Triage rows: title deep links, expanded "Your label (human truth)" controls work
- [ ] Keyboard: A/F/D/U label, J/K move + scroll, ? overlay, hint strip; typing in chat/search does NOT trigger; guard toast when unfocused
- [ ] Bulk: checkbox + shift-range select, toolbar apply, 5s undo toast restores all, partial failure shows "N/M restored"
- [ ] LabelControls story renders in isolation
- [ ] Focus-visible rings on all new interactive elements
```

- [ ] **Step 4: Commit the gate doc**

```powershell
git add docs/superpowers/plans/2026-10-17-ai-surfaces-ux-phase02-gates.md
git commit -m "docs: UX Track plan 2 gates"
```

---

## Self-Review (author, before presenting for approval)

Before hand-off, verify and fix in this document:

1. **Spec coverage (spec §4, lines 62-87)** — every bullet maps to ≥1 task: route+lazy+ErrorBoundary (T8) · header/body/action-rail layout (T8) · 404 + back-link (T8) · deep links from triage rows + FindingCard titles (T9/T10) · Accept/False positive/Dismissed/Untriage via `POST /reports/{scan_id}/findings/{finding_id}/label` (T2-T4) · optimistic + rollback toast (T3) · invalidate `["report", id]` + `["triage", scanId]` (T3) · AnimatedCounter + framer layout recompute + reduced-motion instant swap (T5/T10) · compact icon-row vs full controls (T9/T4/T10) · "AI rank"/"Your label" copy (T5/T10) · keyboard A/F/D/U/J/K/? with input suppression (T6/T10/T11) · bulk + 5s undo + "N/M restored" (T7/T10) · footer hint strip (T6/T10/T11). Record any gap or explicitly note out-of-scope (Phase 3/5 items).
2. **Placeholder scan** — no "TBD"/"..." in code blocks; verified clean (T11 step 3(d) was rewritten to plain instructions during authoring).
3. **Contract consistency** — label wire values (`accepted`/`false_positive`/`dismissed`/`untriaged`) match `LabelRequest` Literal across T2-T4, T10, T11; `triage_label: null` vs `"untriaged"` handled (T4 renders both as "Untriaged"); query keys `["report", id]`, `["triage", scanId, context]` consistent with invalidation in T3; `cvss_score` shape matches Task 1 output; `reportId` vs `scanId` link forms align with detail-route dual-id support (T8/T9/T10).
4. **Task ordering** — T1→T12 dependencies hold (T8 needs T3/T4; T9 needs T3/T4/T8; T10 needs T3-T7/T9; T11 needs T6/T9; T12 last).

Then: present the complete plan to the user for approval — do **not** start Task 1 until approved.
