# AI Surfaces UX — Phase 5: ML Dashboard — Implementation Plan

**Date:** 2026-10-18
**Parent spec:** `docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md` §7 (lines 113–120) + §8 cross-cutting
**Predecessor:** `docs/superpowers/plans/2026-10-18-ai-surfaces-ux-phase04-gates.md` (committed `fd92821`)
**Status:** AWAITING APPROVAL — do not execute until the user approves this plan.
**Scope:** Frontend only. Backend ML routes/services/tests already exist and are NOT modified (backend baseline `719 passed` must be unchanged).

---

## Goal

An admin-only ML Dashboard at `/admin/ml` that honestly surfaces the anomaly-detection model:
gate flags + sklearn availability + trained state + active-model summary (status panel), a
gated Train action with honest post-training metrics (train panel), and recent alerts +
statistics with degraded-mode handling (anomalies panel). Wire it into Sidebar ("Administration"
section), CommandPalette, and `pageConfig`; delete the dead `config/navigation.js` (and its sole
re-exporter `config/index.js`).

---

## Verified backend contract (read-only for this phase)

`backend/routes/ml.py` — all routes require `user.role == UserRole.ADMIN` else `403 {"detail": "Admin access required"}`:

- `GET /api/ml/status` →
  ```json
  {
    "isolation_forest_enabled": false,
    "min_training_scans": 30,
    "training_window_days": 90,
    "model_trained": false,
    "sklearn_available": false,
    "active_model": {"model_id": "...", "training_data_size": 120, "anomaly_rate": 0.0833, "last_trained": "..."} 
  }
  ```
  (`active_model` is `null` until trained; fields are exactly the four keys above.)
- `POST /api/ml/train` →
  - `403 "Admin access required"` (non-admin)
  - `409 "IsolationForest is disabled (ML_ISOLATION_FOREST_ENABLED=false)"` (server flag off)
  - `409 "Training skipped: insufficient scan history or sklearn unavailable"` (engine returned None)
  - `200 {model_id, training_data_size, anomaly_rate, score_mean, score_std, last_trained}`
    (`anomaly_rate` is a fraction 0–1 rounded to 4dp; `score_mean`/`score_std` rounded 4dp.)
- `GET /api/ml/anomalies` → `get_anomaly_dashboard()` (`ml_anomaly_detection_engine.py:658-729`):
  - healthy: `{recent_alerts: [{alert_id, anomaly_type, severity, description, timestamp}] (max 10, last 7d, DESC), alert_statistics: {SEVERITY: count} (30d), active_model: {model_id, model_type, training_data_size, last_trained, anomaly_rate, score_mean, score_std} | null, total_recent_alerts, anomaly_detection_status: "active" | "training_required"}`
  - degraded (sqlite error/legacy schema): same keys, empty alerts/`null` model, `anomaly_detection_status: "degraded"`, plus `error: str`.
  - Severity values in alerts are uppercase strings: `"CRITICAL"`, `"HIGH"`, `"MEDIUM"`.

**Live environment (`backend/.env`):** `ML_ISOLATION_FOREST_ENABLED=false`, `ML_MIN_TRAINING_SCANS=30`,
`ML_TRAINING_WINDOW_DAYS=90`. Therefore live QA default path shows disabled gates + train 409;
the enabled/trained/alert paths are QA'd with canned Playwright routes (Phase 4 technique).

---

## Spec amendments (verified during research — deviations are deliberate)

- **A1 — "gate unmet → disabled + tooltip" is only pre-knowable for two signals.** `/status` exposes
  no scan-count, so the scan-history gate cannot be predicted client-side. Pre-click disable +
  tooltip only for `isolation_forest_enabled === false` and `sklearn_available === false`. The
  history gate surfaces via train `409` as an explanatory **disabled panel** (not an error), using
  `min_training_scans` + `training_window_days` from `/status`.
- **A2 — 403 → ErrorState** via the generic query-error path (`error.response.data.detail` is the
  ErrorState message). Note the global axios interceptor also toasts "Access denied…" on 403;
  dual signal is accepted (AdminRoute makes this path defense-in-depth only).
- **A3 — Sidebar active-match bug found during research:** `isActive` uses
  `location.pathname.startsWith(item.path)` so `/admin/ml` highlights BOTH "Admin Panel" and
  "ML Dashboard". Fix the shared expression to `startsWith(item.path + "/")` (preserves all
  existing routes, e.g. `/projects/123` still highlights Projects) and cover it with a test.
- **A4 — "ErrorState" is not a new component:** it exists at `frontend/src/layouts/UIComponents.jsx:341`
  (`{title = "Error", message, onRetry}`). Import it from `../layouts/UIComponents`.
- **A5 — delete `config/navigation.js` AND `config/index.js`** (index.js only re-exports navigation;
  repo-wide grep confirms zero importers of either).
- **A6 — `/status.active_model` carries only `{model_id, training_data_size, anomaly_rate, last_trained}`**
  (no `score_mean`/`score_std`). The status panel shows what the endpoint provides; the honest
  `score_mean`/`score_std` metrics appear in the Train panel from the train response (spec intent).
- **A7 — polling:** keep explicit `refetchInterval: 30000, staleTime: 30000` on both queries
  (matches AdminDashboard); these are cheap GETs, no paid-agent cost trap here. `retry: false` so
  ErrorState surfaces promptly with a manual Retry.
- **A8 — T5 layout deviation (ratified post-review):** StatusPanel and TrainPanel are stacked
  vertically in one card (with a divider) rather than the planned `grid md:grid-cols-2`. The
  stacked flow reads as a single status→train workflow, keeps the gate panel full width, and was
  the layout verified in live QA (desktop + 375 px). No change made; independent review finding
  recorded and accepted.

---

## Verified frontend integration points (exact)

- `frontend/src/services/api.js` — REST service-object pattern (`adminAPI`, `labelsAPI`); tests
  `services/labelsAPI.test.js` import `{ labelsAPI, api }` and spy on `api.get`. Add `mlAPI` here.
- `frontend/src/layouts/Sidebar.jsx` — `adminNavigation` array lines 77–103 (item shape
  `{name, path, icon, gradient}`; "Admin Panel" has `separator: true`); `isActive` expression lines
  130–132; `useAuth` imported from `../components/auth`; icons from `@heroicons/react/24/outline`
  (add `BeakerIcon`). Default export: `Sidebar({ collapsed, onToggle, mobileOpen, onMobileClose })`.
- `frontend/src/layouts/MainLayout.jsx` — lazy imports near line 30; admin route block lines 359–368:
  ```jsx
  <Route path="/admin" element={<ErrorBoundary><AdminRoute><AdminDashboard /></AdminRoute></ErrorBoundary>} />
  ```
  (`AdminRoute` already imported line 20 from `../components/auth`.)
- `frontend/src/components/common/CommandPalette.jsx` — `defaultActions` lines 12–21,
  shape `{id, label, category, path}`; uses `projectsAPI.list()` via `useQuery` (mock in tests);
  props `{isOpen, onClose}`.
- `frontend/src/layouts/UIComponents.jsx` — `pageConfig` lines 28–83, entry shape
  `{title, description, icon, breadcrumb}`; icons imported lines 14–25 (add `BeakerIcon`); `ErrorState` line 341.
- `frontend/src/components/ui/StyleComponents.jsx` — `AnimatedCounter({value, duration=1000, suffix="", decimals=0})`
  (renders immediately under reduced motion), `MetricCard({title, value, subtitle, icon, trend, direction, color})`,
  `StatCard({title, value, ...})`.
- `frontend/src/components/common/AIStateBlock.jsx` — `variant="degraded"` and `variant="disabled"`
  take `{title, description}`.
- `frontend/src/components/auth/AdminRoute.jsx` — already guards `/admin/*`; role check
  `user?.role === "admin" || user?.role === "ADMIN"`.
- `frontend/src/pages/AdminDashboard.jsx` lines 113–125 — page-level "Admin Access Required"
  fallback pattern to mirror; page pattern `const isAdmin = user?.role === "admin";` + `enabled: isAdmin`.
- `frontend/src/stories/` — flat CSF3 stories dir (title convention e.g. `AI/FixStatusRail`).
- `frontend/src/config/navigation.js` + `frontend/src/config/index.js` — dead; zero importers.

---

## File map

**New source:** `frontend/src/components/admin/MLStatusPanel.jsx`, `MLTrainPanel.jsx`,
`MLAnomaliesPanel.jsx`; `frontend/src/pages/MLDashboard.jsx`.
**New tests:** `frontend/src/services/mlAPI.test.js`, `frontend/src/components/admin/MLStatusPanel.test.jsx`,
`MLTrainPanel.test.jsx`, `MLAnomaliesPanel.test.jsx`, `frontend/src/pages/MLDashboard.test.jsx`,
`frontend/src/layouts/Sidebar.test.jsx`, `frontend/src/components/common/CommandPalette.test.jsx`.
**New stories:** `frontend/src/stories/MLStatusPanel.stories.jsx`, `MLTrainPanel.stories.jsx`,
`MLAnomaliesPanel.stories.jsx`.
**Modified:** `frontend/src/services/api.js`, `frontend/src/layouts/MainLayout.jsx`,
`frontend/src/layouts/Sidebar.jsx`, `frontend/src/layouts/UIComponents.jsx`,
`frontend/src/components/common/CommandPalette.jsx`.
**Deleted:** `frontend/src/config/navigation.js`, `frontend/src/config/index.js`.

---

## Tasks

Workflow per task (same as Phases 3–4): write failing tests → confirm RED →
implement → GREEN → `npx eslint <files>` (0 problems) → `npx prettier --write <files>` → commit.
Commands: `cmd /c "npx vitest run <file>"`. Do NOT push.

---

### T1 — `mlAPI` client

**Files:** `frontend/src/services/api.js` (append after `labelsAPI`), `frontend/src/services/mlAPI.test.js` (new).

**RED — `mlAPI.test.js`** (mirrors `labelsAPI.test.js` spy pattern):

```js
import { describe, it, expect, vi, beforeEach } from "vitest";
import { mlAPI, api } from "./api";

vi.mock("./api", async (importOriginal) => {
  const actual = await importOriginal();
  return { ...actual, api: { ...actual.api, get: vi.fn(), post: vi.fn() } };
});

describe("mlAPI", () => {
  beforeEach(() => vi.clearAllMocks());

  it("getStatus fetches /ml/status", async () => {
    api.get.mockResolvedValue({ data: { model_trained: false } });
    const result = await mlAPI.getStatus();
    expect(api.get).toHaveBeenCalledWith("/ml/status");
    expect(result).toEqual({ model_trained: false });
  });

  it("train posts to /ml/train with a long timeout", async () => {
    api.post.mockResolvedValue({ data: { model_id: "m1" } });
    const result = await mlAPI.train();
    expect(api.post).toHaveBeenCalledWith("/ml/train", null, { timeout: 300000 });
    expect(result).toEqual({ model_id: "m1" });
  });

  it("getAnomalies fetches /ml/anomalies", async () => {
    api.get.mockResolvedValue({ data: { recent_alerts: [] } });
    const result = await mlAPI.getAnomalies();
    expect(api.get).toHaveBeenCalledWith("/ml/anomalies");
    expect(result).toEqual({ recent_alerts: [] });
  });

  it("rethrows request errors", async () => {
    api.get.mockRejectedValue(new Error("network"));
    await expect(mlAPI.getStatus()).rejects.toThrow("network");
  });
});
```

> Note: if the module-mock of `./api` proves awkward (axios instance), use the simpler
> `vi.spyOn(api, "get")` style from `labelsAPI.test.js` — whichever matches that file exactly.

**GREEN — append to `services/api.js`:**

```js
export const mlAPI = {
  getStatus: async () => {
    try {
      const response = await api.get("/ml/status");
      return response.data;
    } catch (error) {
      console.error("Error fetching ML status:", error);
      throw error;
    }
  },
  train: async () => {
    try {
      const response = await api.post("/ml/train", null, { timeout: 300000 });
      return response.data;
    } catch (error) {
      console.error("Error training ML model:", error);
      throw error;
    }
  },
  getAnomalies: async () => {
    try {
      const response = await api.get("/ml/anomalies");
      return response.data;
    } catch (error) {
      console.error("Error fetching ML anomalies:", error);
      throw error;
    }
  },
};
```

**Commit:** `feat(ml-ui): add mlAPI client`

---

### T2 — `MLStatusPanel` (presentational)

**Files:** `frontend/src/components/admin/MLStatusPanel.jsx` + `MLStatusPanel.test.jsx` (colocated).

**Contract:** `MLStatusPanel({ status })` where `status` is the `/ml/status` payload.
Renders: three `MetricCard`s (Isolation Forest Enabled/Disabled, scikit-learn Available/Unavailable,
Model Trained/Not trained); a gate-info line "Minimum {min_training_scans} scans within the last
{training_window_days} days required to train."; active-model block (model_id, "{training_data_size}
scans", anomaly rate formatted as percent, last_trained `toLocaleString()`), or `EmptyState`
"No model trained yet" when `active_model` is null; permanent copy line: "Model state is in-memory
and resets on backend restart until retrained."

**RED tests (5):**
1. enabled status → texts "Enabled", "Available", "Trained".
2. disabled status → "Disabled", "Unavailable", "Not trained".
3. active_model present → model_id, "120 scans", "8.33%" (from `0.0833`), formatted date.
4. `active_model: null` → "No model trained yet".
5. in-memory copy rendered; gate line shows "30" and "90".

**GREEN sketch:**

```jsx
import { MetricCard, EmptyState } from "../ui/StyleComponents";
import { ServerStackIcon, BeakerIcon, CpuChipIcon } from "@heroicons/react/24/outline";

const MLStatusPanel = ({ status }) => {
  const model = status.active_model;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <MetricCard title="Isolation Forest" value={status.isolation_forest_enabled ? "Enabled" : "Disabled"}
          color={status.isolation_forest_enabled ? "green" : "red"} icon={…} />
        <MetricCard title="scikit-learn" value={status.sklearn_available ? "Available" : "Unavailable"} … />
        <MetricCard title="Model" value={status.model_trained ? "Trained" : "Not trained"} … />
      </div>
      <p className="text-sm text-gray-400">
        Minimum {status.min_training_scans} scans within the last {status.training_window_days} days required to train.
      </p>
      {model ? ( /* model summary grid: id, training_data_size + " scans",
                  (model.anomaly_rate * 100).toFixed(2) + "%", toLocaleString */ )
        : <EmptyState title="No model trained yet" description="Train a model to enable anomaly detection." />}
      <p className="text-xs text-gray-500">Model state is in-memory and resets on backend restart until retrained.</p>
    </div>
  );
};
export default MLStatusPanel;
```

**Commit:** `feat(ml-ui): add MLStatusPanel`

---

### T3 — `MLTrainPanel` (owns train mutation)

**Files:** `frontend/src/components/admin/MLTrainPanel.jsx` + `MLTrainPanel.test.jsx`.

**Contract:** `MLTrainPanel({ status })`. Owns `useMutation({ mutationFn: mlAPI.train })` +
`useQueryClient`. Local state: `metrics` (train response), `gateBlocked` (409 detail string).

Behavior:
- Disabled (button `disabled` + `title` tooltip) when `!status.isolation_forest_enabled`
  ("Isolation Forest is disabled on the server (ML_ISOLATION_FOREST_ENABLED=false)") or
  `!status.sklearn_available` ("scikit-learn is not installed on the server").
- Pending → button disabled, spinner + "Training…" (request may legitimately take minutes; the
  `300000` per-request timeout from T1 covers it).
- `onSuccess(data)` → `setMetrics(data)`; `toast.success("Model trained")`; invalidate
  `["ml-status"]` and `["ml-anomalies"]`.
- `onError`: `error.response?.status === 409` → `setGateBlocked(error.response.data.detail)`
  (NO error toast — expected gate); else `toast.error(error.response?.data?.detail || "Training failed")`.
- `gateBlocked` → render `AIStateBlock variant="disabled" title="Training unavailable"`
  `description={gateBlocked}` + secondary line "Requires at least {status.min_training_scans} scans
  within the last {status.training_window_days} days." and the button disabled.
- `metrics` → metrics row: "Anomaly rate" `<AnimatedCounter value={metrics.anomaly_rate * 100} decimals={2} suffix="%" />`;
  "Score mean" `<AnimatedCounter value={metrics.score_mean} decimals={4} />`;
  "Score std" `<AnimatedCounter value={metrics.score_std} decimals={4} />`; "Training scans" `{metrics.training_data_size}`.

**RED tests (8):** flag-off disabled + tooltip text; sklearn-missing disabled + tooltip; enabled →
click calls `mlAPI.train` once; pending state ("Training…" + disabled); success renders metrics
(`await waitFor(... /8\.33%/ , { timeout: 3000 })` — `AnimatedCounter` runs a ~1s animation under
jsdom; keep real timers); success invalidates both query keys (spy `invalidateQueries` on a real
`QueryClient`); 409 → disabled panel with detail + "30" + "90", `toast.error` NOT called; 500 →
`toast.error` called and button re-enabled.

Test wrapper: `new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })`;
`vi.mock("../../services/api", () => ({ mlAPI: { train: vi.fn(), getStatus: vi.fn(), getAnomalies: vi.fn() } }))`;
`vi.mock("react-hot-toast", () => ({ default: { success: vi.fn(), error: vi.fn() } }))`.

**Commit:** `feat(ml-ui): add MLTrainPanel`

---

### T4 — `MLAnomaliesPanel` (presentational)

**Files:** `frontend/src/components/admin/MLAnomaliesPanel.jsx` + `MLAnomaliesPanel.test.jsx`.

**Contract:** `MLAnomaliesPanel({ data })` where `data` is the `/ml/anomalies` payload.

- `"degraded"` → `<AIStateBlock variant="degraded" title="Anomaly detection unavailable" description={data.error} />`.
- `"training_required"` → `EmptyState` "No model trained yet" / "Train a model to enable anomaly alerts."
- `"active"`:
  - statistics row: `Badge` per `alert_statistics` entry (`variant={severity.toLowerCase()}` —
    Badge supports critical/high/medium/low), text `"{severity} {count}"`; plus
    `"{total_recent_alerts} alerts in the last 7 days"`.
  - alerts list (max 10 from server): severity `Badge`, `anomaly_type`, `description`,
    `new Date(timestamp).toLocaleString()`.
  - `recent_alerts.length === 0` → `EmptyState` "No anomalies detected in the last 7 days."

**RED tests (5):** degraded (title + error text); training_required (empty-state text); active with
alerts (severity badge "CRITICAL", type "severity_spike", description, "3 alerts in the last 7 days");
active empty (empty-state text); statistics badges render counts.

**Commit:** `feat(ml-ui): add MLAnomaliesPanel`

---

### T5 — `MLDashboard` page

**Files:** `frontend/src/pages/MLDashboard.jsx` + `MLDashboard.test.jsx`.

**Contract:**

```jsx
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "../components/auth";
import { mlAPI } from "../services/api";
import { PageHeader, PageContainer, ErrorState, LoadingState } from "../layouts/UIComponents";
// panels from ../components/admin/*
```

- `const isAdmin = user?.role === "admin" || user?.role === "ADMIN";`
- Non-admin → page-level "Admin Access Required" fallback (mirror AdminDashboard lines 113–125),
  queries gated by `enabled: isAdmin`.
- `statusQuery`: `queryKey: ["ml-status"]`, `refetchInterval: 30000`, `staleTime: 30000`, `retry: false`.
- `anomaliesQuery`: `queryKey: ["ml-anomalies"]`, same options.
- Loading (either query `isLoading && !isError`) → `<LoadingState message="Loading ML status..." cards={3} />`
  for the status area; anomalies area gets its own `LoadingState`.
- Error → per-section `<ErrorState title="Failed to load ML status" message={statusQuery.error?.response?.data?.detail || statusQuery.error?.message} onRetry={() => statusQuery.refetch()} />`
  (and "Failed to load anomaly data" for the anomalies section). 403 lands here (A2).
- Body: `PageHeader title="ML Dashboard" description="Anomaly detection model status, training, and recent alerts" icon={BeakerIcon}`;
  `grid md:grid-cols-2` → StatusPanel + TrainPanel; AnomaliesPanel full width below.

**RED tests (6):** non-admin fallback + no API calls; loading text; admin happy path renders status
values + alerts; status error → ErrorState, click Retry → refetch (mock rejects once then resolves)
→ panel appears; anomalies error isolated (status panel still renders); degraded anomalies →
"Anomaly detection unavailable" + error text.

Test setup: `vi.mock("../services/api", …mlAPI)`; `vi.mock("../components/auth", async (importOriginal) => ({ ...(await importOriginal()), useAuth: vi.fn() }))`;
`QueryClientProvider` wrapper with `retry: false`; `useAuth.mockReturnValue({ user: { role: "admin" } })`.

**Commit:** `feat(ml-ui): add MLDashboard page`

---

### T6 — Navigation wiring + dead config deletion + Sidebar active fix

**Files:** `frontend/src/layouts/MainLayout.jsx`, `frontend/src/layouts/Sidebar.jsx`,
`frontend/src/layouts/UIComponents.jsx`, `frontend/src/components/common/CommandPalette.jsx`,
delete `frontend/src/config/navigation.js` + `frontend/src/config/index.js` (use `Move-Item` to
`$env:TEMP\opencode\` per shell policy, not `Remove-Item`).

1. **MainLayout** — lazy import `const MLDashboard = lazy(() => import("../pages/MLDashboard"));`
   and after the `/admin` route (lines 359–368), same shape:
   `<Route path="/admin/ml" element={<ErrorBoundary><AdminRoute><MLDashboard /></AdminRoute></ErrorBoundary>} />`.
2. **Sidebar** — add `BeakerIcon` to the heroicons import; append to `adminNavigation`:
   `{ name: "ML Dashboard", path: "/admin/ml", icon: BeakerIcon, gradient: "from-violet-500 to-purple-500" }`.
   Fix `isActive` (A3): `(item.path !== "/dashboard" && location.pathname.startsWith(item.path + "/"))`.
3. **CommandPalette** — append to `defaultActions`:
   `{ id: "nav-ml-dashboard", label: "Go to ML Dashboard", category: "Navigation", path: "/admin/ml" }`.
4. **UIComponents** — add `BeakerIcon` import; add `pageConfig` entry:
   `"/admin/ml": { title: "ML Dashboard", description: "Anomaly detection model status, training, and recent alerts", icon: BeakerIcon, breadcrumb: ["Admin", "ML Dashboard"] }`.

**RED tests:**
- `Sidebar.test.jsx` (new): mock `../components/auth` (`useAuth`); render
  `<Sidebar collapsed={false} onToggle={vi.fn()} mobileOpen={false} onMobileClose={vi.fn()} />`
  in `MemoryRouter initialEntries={["/admin/ml"]}`.
  1. admin → "ML Dashboard" link present; 2. analyst → absent; 3. on `/admin/ml` exactly ONE
  nav link has `aria-current="page"` and its name is "ML Dashboard" (regression for A3).
- `CommandPalette.test.jsx` (new): `vi.mock("../../services/api", () => ({ projectsAPI: { list: vi.fn().mockResolvedValue({ data: { projects: [] } }) } }))`;
  render `{isOpen: true, onClose: vi.fn()}` in `QueryClientProvider` + `MemoryRouter`;
  expect "Go to ML Dashboard" in document.

**Verify:** targeted vitest both files; then `npx eslint` + `npx prettier --write` all touched files;
sanity `cmd /c "npm run build"` (lazy import resolves; deleted config has no importers — build proves it).

**Commit:** `feat(ml-ui): wire ML dashboard navigation; remove dead config`

---

### T7 — Storybook stories

**Files:** `frontend/src/stories/MLStatusPanel.stories.jsx`, `MLTrainPanel.stories.jsx`, `MLAnomaliesPanel.stories.jsx`.

CSF3, titles `Admin/MLStatusPanel`, `Admin/MLTrainPanel`, `Admin/MLAnomaliesPanel`; standard
decorator `<div className="bg-gray-900 p-6"><Story /></div>`; `MLTrainPanel` stories additionally
wrapped in `QueryClientProvider` (owns mutation). Named exports:
- Status: `Disabled` (live default), `Ready`, `Trained` (with active_model).
- Train: `Gated` (flag off), `Ready`, `TrainedMetrics` (can't force mutation state in Storybook —
  document props-driven variants only; include 409 panel variant via a small story arg if feasible,
  else omit).
- Anomalies: `Active` (with alerts + stats), `EmptyActive`, `TrainingRequired`, `Degraded`.

**Verify:** `cmd /c "npm run build-storybook"` exit 0.
**Commit:** `feat(ml-ui): add ML dashboard stories`

---

### T8 — Gates, manual QA, independent review, gates doc

1. Full gates at HEAD (above baselines, no regressions):
   - `cmd /c "npm test"` — expect ~389 passing / 57 files (adds ~32 tests), 0 failures.
   - `cmd /c "npm run lint"` — repo totals unchanged: 2907 errors / 10 warnings.
   - `cmd /c "npm run build"` and `cmd /c "npm run build-storybook"` — exit 0.
   - Backend untouched: workdir `E:\Projects\ONYX\backend`, `.\\.venv\\Scripts\\python.exe -m pytest tests/ -q` → 719 passed.
2. Manual QA (Playwright MCP against live stack; session may expire mid-QA — re-login
    `qa.live@example.com / <redacted>`; canned routes use the Phase 4 technique with CORS +
   `OPTIONS` preflight fulfill):
   1. **Live default (ML disabled):** `/admin/ml` → status cards Disabled/Unavailable/Not trained,
      gate line "30"/"90", Train disabled + tooltip, anomalies `training_required` empty state.
   2. **Canned enabled + trained `/ml/status`:** cards flip; Train enabled.
   3. **Canned train success:** click Train → spinner → metrics with animated counters
      (anomaly_rate as %), status + anomalies queries refetch.
   4. **Canned train 409 (history gate):** explanatory disabled panel with min/window; no error toast.
   5. **Canned train 500:** error toast; button re-enabled.
   6. **Canned status failure → Retry:** ErrorState → flip route to success → panels render.
   7. **Canned degraded anomalies:** AIStateBlock degraded with `error` text.
   8. **403 defense:** canned 403 on status → ErrorState with detail message.
   9. **Non-admin:** if `qa.live` is not admin, verify AdminRoute AccessDenied on `/admin/ml`;
      if it is admin, use canned `/api/auth/me` variant or a seeded non-admin account for this one check.
   10. **Nav:** Sidebar single active item on `/admin/ml` (A3 fix); "ML Dashboard" under
       Administration; CommandPalette shows and navigates to it; pageConfig header renders.
   11. **Mobile 375px:** panels stack, no horizontal overflow.
   12. **Console + reduced-motion:** only expected errors; counters respect reduced motion.
3. Independent reviewer subagent over the phase commit range (package file
   `git diff <from>..<to> > .superpowers/sdd/review-package-<from>-<to>.md`); apply fixes TDD if findings.
4. Gates doc `docs/superpowers/plans/2026-10-18-ai-surfaces-ux-phase05-gates.md` (committed),
   mirroring Phase 4 format incl. deferred nits.

---

## Risks / notes

- `AnimatedCounter` animates ~1s under jsdom (real timers) — success-metric assertions use
  `waitFor` with a 3s timeout (T3); reduced-motion short-circuits at runtime.
- sqlite `datetime('now')` timestamps have no timezone marker; `new Date(...).toLocaleString()`
  renders them in local time — cosmetic only, note in QA.
- The A3 active-match change touches shared Sidebar logic: covered by the new test + full suite.
- Deleting `config/*` is safe (zero importers, verified); build gate proves it.
- No backend, env, or schema changes; rollback is plain `git revert` of phase commits.

## Gate summary (acceptance)

- ML dashboard reachable at `/admin/ml` for admins only; honest disabled/degraded/error states.
- New tests green; repo totals: `npm test` 0 failures, lint 2907/10 unchanged, both builds exit 0.
- Backend `719 passed` unchanged.
- Gates doc committed; plan document remains untracked per convention.
