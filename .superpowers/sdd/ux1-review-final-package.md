## Commits (branch range)
0dd18d1 docs: UX Track plan 1 gate results
e415608 feat: live citation chips + CWE side panel
735ff28 feat: streaming chat integration with stop + AI states
ae56fb8 feat: AIStateBlock + QuotaNotice primitives
181682e feat: conversation store + feature flags hooks
9c9cc46 fix: guard useSSEStream against overlapping sends + abort on unmount
ae0d012 docs: amend AI Surfaces UX spec - useSSEStream return shape (no data key)
13bab6f feat: useSSEStream hook
0a244c3 fix: type mid-stream read failures as AIStreamError network
433624b docs: amend AI Surfaces UX spec - lint delta gate (pre-existing prettier drift)
59f4398 feat: aiClient SSE streaming + features client
e299650 feat: AI features discovery endpoint
a07c343 feat: citation text field for UX side-panel

## Diff stat
 backend/app.py                                     |   2 +
 backend/routes/ai_features.py                      |  20 ++
 backend/services/ai/chat_grounding.py              |   1 +
 backend/tests/test_ai_features.py                  |  57 ++++
 backend/tests/test_chat_grounding.py               |  17 +
 .../2026-10-16-ai-surfaces-ux-phase01-gates.md     |  31 ++
 .../specs/2026-10-16-ai-surfaces-ux-design.md      |   4 +-
 frontend/src/components/common/AIStateBlock.jsx    | 102 ++++++
 .../src/components/common/AIStateBlock.test.jsx    |  44 +++
 frontend/src/components/common/QuotaNotice.jsx     |  34 ++
 .../src/components/common/QuotaNotice.test.jsx     |  27 ++
 frontend/src/components/reports/AIChatPanel.jsx    | 353 +++++++++++++--------
 .../src/components/reports/AIChatPanel.test.jsx    | 110 +++++++
 frontend/src/components/reports/CitationChip.jsx   |  18 ++
 frontend/src/components/reports/CitationPanel.jsx  |  21 ++
 .../src/components/reports/CitationPanel.test.jsx  |  30 ++
 frontend/src/components/reports/MessageContent.jsx |  60 ++++
 .../src/components/reports/MessageContent.test.jsx |  69 ++++
 frontend/src/hooks/useAIFeatures.js                |  10 +
 frontend/src/hooks/useAIFeatures.test.jsx          |  41 +++
 frontend/src/hooks/useConversation.js              |  87 +++++
 frontend/src/hooks/useConversation.test.jsx        |  77 +++++
 frontend/src/hooks/useSSEStream.js                 |  62 ++++
 frontend/src/hooks/useSSEStream.test.jsx           | 186 +++++++++++
 frontend/src/services/aiClient.js                  | 127 ++++++++
 frontend/src/services/aiClient.test.js             | 226 +++++++++++++
 frontend/src/services/api.js                       |   2 +-
 frontend/src/stories/AIStateBlock.stories.jsx      |  33 ++
 frontend/src/stories/CitationChip.stories.jsx      |  24 ++
 frontend/src/stories/QuotaNotice.stories.jsx       |  12 +
 30 files changed, 1758 insertions(+), 129 deletions(-)

## Full diff (U10)
diff --git a/backend/app.py b/backend/app.py
index 73b46be..d777405 100644
--- a/backend/app.py
+++ b/backend/app.py
@@ -43,20 +43,21 @@ from routes.advanced_scanning import router as advanced_scanning_router
 from routes.advanced_security import router as advanced_security_router  # Consolidated security routes
 from routes.auth import router as auth_router
 from routes.compliance import router as compliance_router
 from routes.enterprise import router as enterprise_router
 from routes.enterprise_security import router as enterprise_security_router
 from routes.projects import router as projects_router
 
 # Import route modules
 from routes.ai_chat import router as ai_chat_router
 from routes.ai_investigate import router as ai_investigate_router
+from routes.ai_features import router as ai_features_router
 from routes.auto_fix import router as auto_fix_router
 from routes.finding_labels import router as finding_labels_router
 from routes.analytics import router as analytics_router
 from routes.reports import router as reports_router
 from routes.scanners import router as scanners_router
 from routes.security import router as security_router
 from routes.stats import router as stats_router
 from routes.users import router as users_router
 from routes.webhook import router as webhook_router
 from routes.triage import router as triage_router
@@ -199,20 +200,21 @@ app.include_router(advanced_scanning_router, prefix="/api")
 # Compliance and Enterprise routes
 app.include_router(compliance_router, prefix="/api")
 app.include_router(enterprise_router, prefix="/api")
 app.include_router(enterprise_security_router, prefix="/api")
 
 # Analytics, scanners, stats
 app.include_router(auto_fix_router, prefix="/api")
 app.include_router(finding_labels_router, prefix="/api")
 app.include_router(ai_chat_router, prefix="/api")
 app.include_router(ai_investigate_router, prefix="/api")
+app.include_router(ai_features_router, prefix="/api")
 app.include_router(analytics_router, prefix="/api")
 app.include_router(scanners_router, prefix="/api")
 app.include_router(stats_router, prefix="/api")
 app.include_router(triage_router, prefix="/api")
 app.include_router(schedules_router, prefix="/api")
 app.include_router(secret_history_router, prefix="/api")
 app.include_router(ml_router, prefix="/api")
 
 # Add trailing slash redirect middleware
 from fastapi.responses import RedirectResponse
diff --git a/backend/routes/ai_features.py b/backend/routes/ai_features.py
new file mode 100644
index 0000000..c270f2a
--- /dev/null
+++ b/backend/routes/ai_features.py
@@ -0,0 +1,20 @@
+"""AI feature-flag/config discovery for the frontend (UX Track, spec Phase 0)."""
+from fastapi import APIRouter, Depends
+
+from config import settings
+from models.user import User
+from routes.dependencies import get_current_user
+
+router = APIRouter(prefix="/ai", tags=["AI Features"])
+
+
+@router.get("/features")
+async def ai_features(user: User = Depends(get_current_user)) -> dict:
+    return {
+        "investigate_agent_enabled": settings.investigate_agent_enabled,
+        "ml_isolation_forest_enabled": settings.ml_isolation_forest_enabled,
+        "ml_min_training_scans": settings.ml_min_training_scans,
+        "ml_training_window_days": settings.ml_training_window_days,
+        "auto_fix_requires_approval": settings.auto_fix_requires_approval,
+        "ai_rate_limit_rpd": settings.ai_rate_limit_rpd,
+    }
diff --git a/backend/services/ai/chat_grounding.py b/backend/services/ai/chat_grounding.py
index 060e084..8d9017c 100644
--- a/backend/services/ai/chat_grounding.py
+++ b/backend/services/ai/chat_grounding.py
@@ -52,15 +52,16 @@ def extract_citations(
             if n not in seen:
                 seen.add(n)
                 chunk = chunks[idx]
                 citations.append({
                     "n": n,
                     "chunk_id": chunk.get("chunk_id"),
                     "header": chunk.get("header"),
                     "source": chunk.get("source"),
                     "source_id": chunk.get("source_id"),
                     "cwe_id": chunk.get("cwe_id"),
+                    "text": " ".join(str(chunk.get("text") or "").split())[:1500],
                 })
             return f"[{n}]"
         return ""  # out-of-range marker: drop, never show a dangling [n]
 
     return CITATION_RE.sub(_collect, answer or ""), citations
diff --git a/backend/tests/test_ai_features.py b/backend/tests/test_ai_features.py
new file mode 100644
index 0000000..d3a0e77
--- /dev/null
+++ b/backend/tests/test_ai_features.py
@@ -0,0 +1,57 @@
+"""AI feature-flag discovery endpoint (UX Track Phase 0)."""
+from unittest.mock import MagicMock
+
+from fastapi.testclient import TestClient
+
+from app import app
+from config import settings
+from models.user import User, UserRole
+from routes.dependencies import get_current_user
+
+
+def _setup_client(role=UserRole.DEVELOPER):
+    app.dependency_overrides.clear()
+    user = MagicMock(spec=User)
+    user.id = "user-test-123"
+    user.user_id = "user-test-123"
+    user.email = "test@example.com"
+    user.role = role
+
+    async def _override():
+        return user
+
+    app.dependency_overrides[get_current_user] = _override
+    return TestClient(app)
+
+
+def test_features_returns_contract():
+    client = _setup_client()
+    try:
+        resp = client.get("/api/ai/features")
+        assert resp.status_code == 200
+        data = resp.json()
+        assert set(data) == {
+            "investigate_agent_enabled",
+            "ml_isolation_forest_enabled",
+            "ml_min_training_scans",
+            "ml_training_window_days",
+            "auto_fix_requires_approval",
+            "ai_rate_limit_rpd",
+        }
+        assert data["investigate_agent_enabled"] == settings.investigate_agent_enabled
+        assert data["ml_isolation_forest_enabled"] == settings.ml_isolation_forest_enabled
+        assert data["ml_min_training_scans"] == settings.ml_min_training_scans
+        assert data["ml_training_window_days"] == settings.ml_training_window_days
+        assert data["auto_fix_requires_approval"] == settings.auto_fix_requires_approval
+        assert data["ai_rate_limit_rpd"] == settings.ai_rate_limit_rpd
+    finally:
+        app.dependency_overrides.clear()
+
+
+def test_features_requires_auth():
+    app.dependency_overrides.clear()
+    try:
+        resp = TestClient(app).get("/api/ai/features")
+        assert resp.status_code == 401
+    finally:
+        app.dependency_overrides.clear()
diff --git a/backend/tests/test_chat_grounding.py b/backend/tests/test_chat_grounding.py
index dac500e..6c87cc9 100644
--- a/backend/tests/test_chat_grounding.py
+++ b/backend/tests/test_chat_grounding.py
@@ -56,10 +56,27 @@ def test_extract_citations_ignores_out_of_range_markers():
     assert "[[9]]" not in answer
     assert "[9]" not in answer and "[0]" not in answer
     assert "See" in answer and "." in answer
     assert citations == []
 
 
 def test_extract_citations_no_markers_returns_unchanged():
     answer, citations = extract_citations("Plain answer.", [_chunk(1)])
     assert answer == "Plain answer."
     assert citations == []
+
+
+def test_extract_citations_includes_capped_normalized_text():
+    long_text = "word " * 600  # 3000 chars
+    answer, citations = extract_citations("Fixed [[1]] now.", [_chunk(1, text=long_text)])
+    assert [c["n"] for c in citations] == [1]
+    text = citations[0]["text"]
+    assert len(text) <= 1500
+    assert "  " not in text
+    assert text.startswith("word word")
+
+
+def test_extract_citations_text_empty_when_chunk_has_none():
+    chunk = _chunk(1)
+    chunk.pop("text")
+    _, citations = extract_citations("See [[1]].", [chunk])
+    assert citations[0]["text"] == ""
diff --git a/docs/superpowers/plans/2026-10-16-ai-surfaces-ux-phase01-gates.md b/docs/superpowers/plans/2026-10-16-ai-surfaces-ux-phase01-gates.md
new file mode 100644
index 0000000..70a7b56
--- /dev/null
+++ b/docs/superpowers/plans/2026-10-16-ai-surfaces-ux-phase01-gates.md
@@ -0,0 +1,31 @@
+# Plan 1 Gate Results (Phase 0 + Phase 1)
+
+**Date:** 2026-10-16 ┬╖ **HEAD:** e415608 (controller gates run after Task 8; Task 9 record)
+
+| Gate | Result |
+|---|---|
+| Backend suite | **712 passed** (708 baseline + 2 citation + 2 features) ΓÇö `pytest tests/ -q`, 25.86s |
+| Evals | **36 passed** ΓÇö `pytest evals/ -q -m eval` |
+| Frontend tests | **213 passed (27 files)** ΓÇö `npm test` |
+| Frontend lint | **2951 errors / 10 warnings** vs recorded baseline 2955/10 ΓåÆ **delta ΓêÆ4 errors, 0 new** (delta gate per Global Constraints; 0 errors deferred to prettier-baseline-reset chore) |
+| Frontend build | **exit 0** (`npm run build`; pre-existing chunk-size + CJS-deprecation warnings only) |
+| Storybook build | exit 0 (run during Task 6; `AI/` stories collect) |
+| Visual QA (7 checks) | see below |
+
+## Visual QA checklist
+
+| # | Check | Result |
+|---|---|---|
+| 1 | Chat streams tokens visibly with caret; Stop mid-stream keeps partial + "Partial response" note | **DEFERRED** ΓÇö needs running API + auth + existing scan + configured AI provider; API cold-start in this environment blocks on threat-feed (CISA KEV/OSV/GitHub advisory) network ingestion. Behavior unit-tested (Task 7 suite: stop swap, settle partial path). Schedule live pass before UX Track sign-off. |
+| 2 | Citation chips appear during streaming as `[n]ΓÇª` and hydrate to full labels on completion | **DEFERRED** (same session constraints). parseSegments + hydration unit-tested (Task 8 suite). |
+| 3 | Chip click opens CWE side-panel modal with source text; Esc closes; focus returns to chip | **DEFERRED** for live chat (same constraints); panel dialog role + EscΓåÆonClose unit-tested; Modal focus-restore verified in primitive (StyleComponents.jsx:416,438). |
+| 4 | 429 shows countdown notice; error states show retry | **PARTIAL** ΓÇö QuotaNotice countdown verified live in Storybook (`AI/QuotaNotice` ticking: "retry in 19s" observed); full 429-over-the-wire needs live API. |
+| 5 | All new motion neutralized under OS reduced-motion | **BY CONSTRUCTION + inspection** ΓÇö all new motion rides existing Skeleton/Spinner CSS classes covered by the global `*`-selector kill-switch (index.css:596-601); no new framer-motion in primitives. OS-toggle pass deferred with #1. |
+| 6 | Keyboard: Tab reaches input/send/chips/panel close; Enter sends; screen-reader announcer reads completed answer once | **PARTIAL** ΓÇö chips are native buttons (aria-labels verified in Storybook: "Citation 1: CWE-89: SQL Injection"); Enter-to-send + aria-live single-announcement unit-tested; full Tab-order walk deferred with #1. |
+| 7 | Storybook: `AI/AIStateBlock`, `AI/QuotaNotice`, `AI/CitationChip` stories render all variants | **PASS** ΓÇö verified in browser (Storybook 6006): AIStateBlock Loading (role=status + skeleton), QuotaNotice With Countdown actively ticking, CitationChip Hydrated with correct aria-label; 0 console errors. |
+
+## Follow-ups recorded
+
+1. Live visual-QA pass for checklist items 1-6 in an environment with a warm API, auth session, existing scan, and configured AI provider ΓÇö required before UX Track sign-off (spec success criterion 6).
+2. Prettier-baseline-reset chore (`prettier --write` ~2951 auto-fixable errors) so the lint gate can return to strict 0-errors (user-approved deferral 2026-10-16).
+3. Backend cold-start: threat-feed ingestion blocks first-boot `/docs` availability >2.5 min in offline-ish environments (pre-existing, out of plan scope).
diff --git a/docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md b/docs/superpowers/specs/2026-10-16-ai-surfaces-ux-design.md
index 439e9c5..3963dc9 100644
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
diff --git a/frontend/src/components/common/AIStateBlock.jsx b/frontend/src/components/common/AIStateBlock.jsx
new file mode 100644
index 0000000..0de6cfc
--- /dev/null
+++ b/frontend/src/components/common/AIStateBlock.jsx
@@ -0,0 +1,102 @@
+import {
+  ArrowPathIcon,
+  ExclamationTriangleIcon,
+  InformationCircleIcon,
+  SparklesIcon,
+} from "@heroicons/react/24/outline";
+import { Alert, Button, EmptyState, Skeleton, Spinner } from "../ui/StyleComponents";
+import { QuotaNotice } from "./QuotaNotice";
+
+export const AIStateBlock = ({
+  variant = "loading",
+  title,
+  description,
+  detail,
+  onRetry,
+  retryLabel = "Retry",
+  quotaRetryAfter = null,
+  onQuotaRetry,
+  className = "",
+}) => {
+  if (variant === "loading") {
+    return (
+      <div className={`flex items-start gap-3 p-4 ${className}`} role="status" aria-live="polite">
+        <Spinner size="sm" />
+        <div className="flex-1 space-y-2">
+          <p className="text-sm text-gray-400">{title || "Working..."}</p>
+          <Skeleton variant="text" />
+          <Skeleton variant="text" className="w-3/4" />
+        </div>
+      </div>
+    );
+  }
+
+  if (variant === "empty") {
+    return (
+      <div className={className}>
+        <EmptyState
+          icon={<SparklesIcon className="w-10 h-10 text-gray-500" />}
+          title={title || "Nothing here yet"}
+          description={description}
+        />
+      </div>
+    );
+  }
+
+  if (variant === "error") {
+    return (
+      <div role="alert" className={className}>
+        <Alert variant="danger" title={title || "Something went wrong"}>
+          {description}
+          {detail && <span className="block mt-1 font-mono text-xs opacity-75">{detail}</span>}
+          {onRetry && (
+            <Button
+              variant="outline"
+              size="sm"
+              className="mt-3"
+              onClick={onRetry}
+              leftIcon={<ArrowPathIcon className="w-4 h-4" />}
+            >
+              {retryLabel}
+            </Button>
+          )}
+        </Alert>
+      </div>
+    );
+  }
+
+  if (variant === "degraded") {
+    return (
+      <div className={className} role="status" aria-live="polite">
+        <Alert
+          variant="warning"
+          title={title || "Running in degraded mode"}
+          icon={<ExclamationTriangleIcon className="w-5 h-5" />}
+        >
+          {description || "A fallback is handling this request; results may be limited."}
+        </Alert>
+      </div>
+    );
+  }
+
+  if (variant === "disabled") {
+    return (
+      <div className={className} role="status" aria-live="polite">
+        <Alert
+          variant="info"
+          title={title || "Feature disabled"}
+          icon={<InformationCircleIcon className="w-5 h-5" />}
+        >
+          {description || "This feature is turned off by an administrator."}
+        </Alert>
+      </div>
+    );
+  }
+
+  // rate_limited
+  return (
+    <div className={className}>
+      <QuotaNotice retryAfter={quotaRetryAfter} onRetry={onQuotaRetry} />
+    </div>
+  );
+};
diff --git a/frontend/src/components/common/AIStateBlock.test.jsx b/frontend/src/components/common/AIStateBlock.test.jsx
new file mode 100644
index 0000000..c99bcd3
--- /dev/null
+++ b/frontend/src/components/common/AIStateBlock.test.jsx
@@ -0,0 +1,44 @@
+import { describe, it, expect, vi } from "vitest";
+import { render, screen } from "@testing-library/react";
+import userEvent from "@testing-library/user-event";
+import { AIStateBlock } from "./AIStateBlock";
+
+describe("AIStateBlock", () => {
+  it("loading renders polite status region with title", () => {
+    render(<AIStateBlock variant="loading" title="Analyzing scan data..." />);
+    const region = screen.getByRole("status");
+    expect(region).toHaveAttribute("aria-live", "polite");
+    expect(screen.getByText("Analyzing scan data...")).toBeInTheDocument();
+  });
+
+  it("error is an alert with working retry", async () => {
+    const onRetry = vi.fn();
+    render(
+      <AIStateBlock
+        variant="error"
+        title="Connection lost"
+        detail="stream ended"
+        onRetry={onRetry}
+      />
+    );
+    expect(screen.getByRole("alert")).toBeInTheDocument();
+    expect(screen.getByText("stream ended")).toBeInTheDocument();
+    await userEvent.click(screen.getByRole("button", { name: /retry/i }));
+    expect(onRetry).toHaveBeenCalledTimes(1);
+  });
+
+  it("degraded and disabled map to titled alerts", () => {
+    const { unmount } = render(
+      <AIStateBlock variant="degraded" description="provider fell back" />
+    );
+    expect(screen.getByRole("status")).toBeTruthy();
+    unmount();
+    render(<AIStateBlock variant="disabled" description="feature off" />);
+    expect(screen.getByText("feature off")).toBeInTheDocument();
+  });
+
+  it("empty uses EmptyState title", () => {
+    render(<AIStateBlock variant="empty" title="No results" />);
+    expect(screen.getByText("No results")).toBeInTheDocument();
+  });
+});
diff --git a/frontend/src/components/common/QuotaNotice.jsx b/frontend/src/components/common/QuotaNotice.jsx
new file mode 100644
index 0000000..d65791d
--- /dev/null
+++ b/frontend/src/components/common/QuotaNotice.jsx
@@ -0,0 +1,34 @@
+import { useEffect, useState } from "react";
+import { ClockIcon } from "@heroicons/react/24/outline";
+import { Alert, Button } from "../ui/StyleComponents";
+
+export const QuotaNotice = ({ retryAfter = null, onRetry }) => {
+  const [secondsLeft, setSecondsLeft] = useState(retryAfter ?? null);
+
+  useEffect(() => {
+    setSecondsLeft(retryAfter ?? null);
+    if (retryAfter == null) return undefined;
+    const timer = setInterval(() => {
+      setSecondsLeft((s) => (s == null ? null : Math.max(0, s - 1)));
+    }, 1000);
+    return () => clearInterval(timer);
+  }, [retryAfter]);
+
+  const ready = secondsLeft === 0;
+
+  return (
+    <div role="status" aria-live="polite">
+      <Alert variant="warning" title="Rate limit reached" icon={<ClockIcon className="w-5 h-5" />}>
+        {secondsLeft != null
+          ? `AI requests are limited ΓÇö retry in ${secondsLeft}s.`
+          : "AI requests are limited right now. Try again shortly."}
+        {onRetry && secondsLeft === 0 && (
+          <Button variant="outline" size="sm" className="mt-3" onClick={onRetry}>
+            Try again
+          </Button>
+        )}
+      </Alert>
+      {!ready && secondsLeft != null && <span className="sr-only">{secondsLeft}s remaining</span>}
+    </div>
+  );
+};
diff --git a/frontend/src/components/common/QuotaNotice.test.jsx b/frontend/src/components/common/QuotaNotice.test.jsx
new file mode 100644
index 0000000..2279b81
--- /dev/null
+++ b/frontend/src/components/common/QuotaNotice.test.jsx
@@ -0,0 +1,27 @@
+import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
+import { render, screen, act, fireEvent } from "@testing-library/react";
+import { QuotaNotice } from "./QuotaNotice";
+
+describe("QuotaNotice", () => {
+  beforeEach(() => vi.useFakeTimers());
+  afterEach(() => vi.useRealTimers());
+
+  it("counts down from retryAfter then enables retry", () => {
+    const onRetry = vi.fn();
+    render(<QuotaNotice retryAfter={3} onRetry={onRetry} />);
+    expect(screen.getByRole("status")).toHaveAttribute("aria-live", "polite");
+    expect(screen.getByText(/retry in 3s/i)).toBeInTheDocument();
+    act(() => vi.advanceTimersByTime(1000));
+    expect(screen.getByText(/retry in 2s/i)).toBeInTheDocument();
+    act(() => vi.advanceTimersByTime(2000));
+    expect(screen.getByRole("button", { name: /try again/i })).not.toBeDisabled();
+    fireEvent.click(screen.getByRole("button", { name: /try again/i }));
+    expect(onRetry).toHaveBeenCalledTimes(1);
+  });
+
+  it("indeterminate when retryAfter is null", () => {
+    render(<QuotaNotice retryAfter={null} />);
+    expect(screen.getByText(/rate limit reached/i)).toBeInTheDocument();
+    expect(screen.queryByRole("button")).toBeNull();
+  });
+});
diff --git a/frontend/src/components/reports/AIChatPanel.jsx b/frontend/src/components/reports/AIChatPanel.jsx
index a846c77..925a171 100644
--- a/frontend/src/components/reports/AIChatPanel.jsx
+++ b/frontend/src/components/reports/AIChatPanel.jsx
@@ -1,212 +1,313 @@
-import { useState, useRef, useEffect } from "react";
+import { useEffect, useRef, useState } from "react";
 import { motion, AnimatePresence } from "framer-motion";
 import {
-  SparklesIcon,
-  PaperAirplaneIcon,
   ChatBubbleLeftRightIcon,
-  ExclamationTriangleIcon,
-  ArrowPathIcon,
-  ShieldCheckIcon,
   CodeBracketIcon,
+  ExclamationTriangleIcon,
   LightBulbIcon,
+  PaperAirplaneIcon,
+  ShieldCheckIcon,
+  SparklesIcon,
+  XMarkIcon,
 } from "@heroicons/react/24/outline";
-import { reportsAPI } from "../../services/api";
+import { Button, Input, Spinner } from "../ui/StyleComponents";
+import { AIStateBlock } from "../common/AIStateBlock";
+import { QuotaNotice } from "../common/QuotaNotice";
+import { MessageContent } from "./MessageContent";
+import { CitationPanel } from "./CitationPanel";
+import { useConversation } from "../../hooks/useConversation";
+import { useSSEStream } from "../../hooks/useSSEStream";
 
 const SUGGESTED_QUESTIONS = [
   "What are the most critical vulnerabilities in this scan?",
   "How can I fix the SQL injection vulnerabilities found?",
   "What's the overall security posture of this project?",
   "Which compliance frameworks are impacted?",
   "Show me the riskiest finding and how to remediate it.",
 ];
 
 const getIconForText = (text) => {
   const lower = text.toLowerCase();
-  if (lower.includes("critical") || lower.includes("risk")) return <ExclamationTriangleIcon className="w-4 h-4 text-red-400" />;
-  if (lower.includes("fix") || lower.includes("remediat") || lower.includes("secure")) return <ShieldCheckIcon className="w-4 h-4 text-green-400" />;
-  if (lower.includes("code") || lower.includes("sql") || lower.includes("xss")) return <CodeBracketIcon className="w-4 h-4 text-cyan-400" />;
-  if (lower.includes("compliance") || lower.includes("framework")) return <LightBulbIcon className="w-4 h-4 text-amber-400" />;
+  if (lower.includes("critical") || lower.includes("risk"))
+    return <ExclamationTriangleIcon className="w-4 h-4 text-red-400" />;
+  if (lower.includes("fix") || lower.includes("remediat") || lower.includes("secure"))
+    return <ShieldCheckIcon className="w-4 h-4 text-green-400" />;
+  if (lower.includes("code") || lower.includes("sql") || lower.includes("xss"))
+    return <CodeBracketIcon className="w-4 h-4 text-cyan-400" />;
+  if (lower.includes("compliance") || lower.includes("framework"))
+    return <LightBulbIcon className="w-4 h-4 text-amber-400" />;
   return <SparklesIcon className="w-4 h-4 text-violet-400" />;
 };
 
 export const AIChatPanel = ({ scanId }) => {
-  const [messages, setMessages] = useState([]);
   const [input, setInput] = useState("");
-  const [isLoading, setIsLoading] = useState(false);
-  const [error, setError] = useState(null);
-  const [showSuggestions, setShowSuggestions] = useState(true);
+  const [streamError, setStreamError] = useState(null);
+  const [rateLimit, setRateLimit] = useState(null); // number | null (null = inactive)
+  const [citation, setCitation] = useState(null); // {n, citation} | null
   const messagesEndRef = useRef(null);
+  const {
+    messages,
+    pushUser,
+    beginAssistant,
+    appendDelta,
+    finishAssistant,
+    settleAssistant,
+    failAssistant,
+    removeMessage,
+    getMessage,
+  } = useConversation(scanId);
+  const { status, send, abort } = useSSEStream();
+
+  const active = status === "connecting" || status === "streaming";
 
   useEffect(() => {
     messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
-  }, [messages]);
+  }, [messages, status]);
 
-  const sendMessage = async (text) => {
-    const userMessage = text || input;
-    if (!userMessage.trim() || isLoading) return;
-
-    setShowSuggestions(false);
-    setError(null);
-    setInput("");
+  const runStream = async (userMessage, baseMessages) => {
+    const prior = baseMessages || messages;
+    const history = [...prior, { role: "user", content: userMessage }]
+      .slice(-20)
+      .map((m) => ({ role: m.role, content: m.content }));
+    const id = beginAssistant();
+    const outcome = await send({
+      scanId,
+      message: userMessage,
+      history,
+      onEvent: (event) => {
+        if (event.type === "delta") appendDelta(id, event.text);
+        if (event.type === "done") finishAssistant(id, event);
+      },
+    });
 
-    const updatedMessages = [...messages, { role: "user", content: userMessage }];
-    setMessages(updatedMessages);
-    setIsLoading(true);
-
-    try {
-      const history = updatedMessages.slice(-20).map((m) => ({
-        role: m.role,
-        content: m.content,
-      }));
-
-      const data = await reportsAPI.aiChat(scanId, userMessage, history);
-      setMessages((prev) => [
-        ...prev,
-        { role: "assistant", content: data.reply, model: data.model_used },
-      ]);
-    } catch (err) {
-      const detail = err?.response?.data?.detail || err.message || "AI chat service unavailable";
-      setError(detail);
-      setMessages((prev) => [
-        ...prev,
-        {
-          role: "assistant",
-          content: `Error: ${detail}`,
-          isError: true,
-        },
-      ]);
-    } finally {
-      setIsLoading(false);
+    if (outcome.status === "done") {
+      settleAssistant(id); // no-op when finishAssistant already ran
+      return;
+    }
+    if (outcome.status === "aborted") {
+      settleAssistant(id);
+      return;
+    }
+    const detail = outcome.error?.message || "AI chat service unavailable";
+    const partial = getMessage(id)?.text;
+    if (outcome.status === "rate_limited") {
+      setRateLimit(outcome.error?.retryAfter ?? null);
+      if (partial) settleAssistant(id);
+      else failAssistant(id, detail);
+      return;
+    }
+    if (partial) {
+      settleAssistant(id);
+      setStreamError(detail);
+    } else {
+      failAssistant(id, detail);
+      setStreamError(null);
     }
   };
 
-  const handleKeyDown = (e) => {
-    if (e.key === "Enter" && !e.shiftKey) {
-      e.preventDefault();
-      sendMessage();
+  const sendMessage = async (text, baseMessages) => {
+    const userMessage = text || input;
+    if (!userMessage.trim() || active) return;
+    setStreamError(null);
+    setRateLimit(null);
+    setInput("");
+    pushUser(userMessage);
+    await runStream(userMessage, baseMessages);
+  };
+
+  const retryLast = () => {
+    if (active) return;
+    const list = [...messages];
+    const staleIds = [];
+    while (list.length > 0 && list[list.length - 1].role === "assistant") {
+      staleIds.push(list.pop().id);
     }
+    const lastUser = list.pop();
+    if (!lastUser || lastUser.role !== "user") return;
+    staleIds.push(lastUser.id);
+    staleIds.forEach((id) => removeMessage(id));
+    sendMessage(lastUser.content, list);
   };
 
+  const lastCompleted = [...messages]
+    .reverse()
+    .find((m) => m.role === "assistant" && !m.streaming && !m.isError);
+
   return (
     <motion.div
       initial={{ opacity: 0, y: 10 }}
       animate={{ opacity: 1, y: 0 }}
       className="bg-gray-800/40 backdrop-blur-xl border border-gray-700/50 rounded-2xl overflow-hidden"
     >
       <div className="flex items-center justify-between px-6 py-4 border-b border-gray-700/50 bg-gradient-to-r from-gray-800/80 to-gray-800/40">
         <div className="flex items-center gap-3">
           <div className="p-2 rounded-xl bg-gradient-to-r from-violet-500 to-cyan-500 shadow-lg">
             <ChatBubbleLeftRightIcon className="w-5 h-5 text-white" />
           </div>
           <div>
             <h3 className="text-lg font-semibold text-white">AI Security Chat</h3>
             <p className="text-xs text-gray-400">Ask questions about your scan results</p>
           </div>
         </div>
+        {active && (
+          <span className="flex items-center gap-2 text-xs text-cyan-300">
+            <Spinner size="sm" />
+            {status === "streaming" ? "Responding" : "Connecting"}
+          </span>
+        )}
       </div>
 
       <div className="h-80 overflow-y-auto p-4 space-y-4">
-        {messages.length === 0 && !isLoading && (
+        {messages.length === 0 && !active && (
           <div className="flex flex-col items-center justify-center h-full text-center">
             <ChatBubbleLeftRightIcon className="w-12 h-12 text-gray-600 mb-3" />
             <p className="text-gray-400 text-sm mb-4">
               Ask anything about this security scan ΓÇö vulnerabilities, fixes, compliance, or risks.
             </p>
-            {showSuggestions && (
-              <div className="space-y-2 w-full max-w-md">
-                {SUGGESTED_QUESTIONS.map((q, i) => (
-                  <button
-                    key={i}
-                    onClick={() => sendMessage(q)}
-                    className="w-full text-left px-4 py-2.5 rounded-xl bg-gray-700/30 border border-gray-700/50 text-sm text-gray-300 hover:bg-gray-700/50 hover:border-gray-600/50 transition-all flex items-center gap-2"
-                  >
-                    {getIconForText(q)}
-                    {q}
-                  </button>
-                ))}
-              </div>
-            )}
+            <div className="space-y-2 w-full max-w-md">
+              {SUGGESTED_QUESTIONS.map((q, i) => (
+                <button
+                  key={i}
+                  type="button"
+                  onClick={() => sendMessage(q)}
+                  className="w-full text-left px-4 py-2.5 rounded-xl bg-gray-700/30 border border-gray-700/50 text-sm text-gray-300 hover:bg-gray-700/50 hover:border-gray-600/50 transition-all flex items-center gap-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:ring-offset-gray-900"
+                >
+                  {getIconForText(q)}
+                  {q}
+                </button>
+              ))}
+            </div>
           </div>
         )}
 
         <AnimatePresence>
-          {messages.map((msg, i) => (
-            <motion.div
-              key={i}
-              initial={{ opacity: 0, y: 10 }}
-              animate={{ opacity: 1, y: 0 }}
-              className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
-            >
-              <div
-                className={`max-w-[85%] rounded-2xl px-4 py-3 ${
-                  msg.role === "user"
-                    ? "bg-gradient-to-r from-cyan-500 to-violet-600 text-white"
-                    : msg.isError
-                      ? "bg-red-900/30 border border-red-800/50 text-red-300"
-                      : "bg-gray-700/50 border border-gray-600/50 text-gray-200"
-                }`}
+          {messages.map((msg) =>
+            msg.role === "user" ? (
+              <motion.div
+                key={msg.id}
+                initial={{ opacity: 0, y: 10 }}
+                animate={{ opacity: 1, y: 0 }}
+                className="flex justify-end"
               >
-                {msg.role === "assistant" && msg.model && (
-                  <div className="flex items-center gap-1 mb-1">
-                    <SparklesIcon className="w-3 h-3 text-violet-400" />
-                    <span className="text-[10px] text-violet-400 uppercase tracking-wider font-medium">
-                      {msg.model}
-                    </span>
+                <div className="max-w-[85%] rounded-2xl px-4 py-3 bg-gradient-to-r from-cyan-500 to-violet-600 text-white">
+                  <p className="text-sm whitespace-pre-wrap break-words">{msg.content}</p>
+                </div>
+              </motion.div>
+            ) : (
+              <motion.div
+                key={msg.id}
+                initial={{ opacity: 0, y: 10 }}
+                animate={{ opacity: 1, y: 0 }}
+                className="flex justify-start"
+              >
+                {msg.isError ? (
+                  <AIStateBlock
+                    variant="error"
+                    title="The assistant could not respond"
+                    description={msg.content}
+                    className="w-full max-w-[85%]"
+                  />
+                ) : (
+                  <div className="max-w-[85%] rounded-2xl px-4 py-3 bg-gray-700/50 border border-gray-600/50 text-gray-200">
+                    {msg.model && (
+                      <div className="flex items-center gap-1 mb-1">
+                        <SparklesIcon className="w-3 h-3 text-violet-400" />
+                        <span className="text-[10px] text-violet-400 uppercase tracking-wider font-medium">
+                          {msg.model}
+                        </span>
+                      </div>
+                    )}
+                    <MessageContent
+                      text={msg.streaming ? msg.text : (msg.content ?? msg.text)}
+                      streaming={msg.streaming}
+                      citations={msg.citations}
+                      onCitationClick={(n, cite) => setCitation({ n, citation: cite })}
+                    />
+                    {msg.partial && !msg.streaming && !msg.isError && (
+                      <p className="mt-1 text-[10px] text-amber-300/80">
+                        Partial response ΓÇö connection ended early.
+                      </p>
+                    )}
                   </div>
                 )}
-                <p className="text-sm whitespace-pre-wrap break-words">{msg.content}</p>
-              </div>
-            </motion.div>
-          ))}
+              </motion.div>
+            )
+          )}
         </AnimatePresence>
 
-        {isLoading && (
-          <motion.div
-            initial={{ opacity: 0 }}
-            animate={{ opacity: 1 }}
-            className="flex justify-start"
-          >
-            <div className="bg-gray-700/50 border border-gray-600/50 rounded-2xl px-4 py-3 flex items-center gap-2">
-              <ArrowPathIcon className="w-4 h-4 text-cyan-400 animate-spin" />
-              <span className="text-sm text-gray-400">Analyzing scan data...</span>
-            </div>
-          </motion.div>
+        {status === "connecting" && (
+          <div className="flex justify-start">
+            <AIStateBlock
+              variant="loading"
+              title="Analyzing scan data..."
+              className="w-full max-w-md"
+            />
+          </div>
         )}
 
-        {error && !isLoading && messages[messages.length - 1]?.isError && (
-          <div className="text-center">
-            <button
-              onClick={() => sendMessage(messages[messages.length - 2]?.content || "")}
-              className="text-xs text-cyan-400 hover:text-cyan-300 underline"
-            >
-              Retry
-            </button>
-          </div>
+        {rateLimit != null && !active && <QuotaNotice retryAfter={rateLimit} onRetry={retryLast} />}
+
+        {streamError && rateLimit == null && !active && (
+          <AIStateBlock
+            variant="error"
+            title="Response interrupted"
+            description={streamError}
+            onRetry={retryLast}
+          />
         )}
 
         <div ref={messagesEndRef} />
+        <div className="sr-only" aria-live="polite">
+          {lastCompleted?.content ? `Answer: ${lastCompleted.content}` : ""}
+        </div>
       </div>
 
       <div className="border-t border-gray-700/50 p-4">
         <div className="flex items-center gap-2">
-          <input
+          <Input
             type="text"
             value={input}
             onChange={(e) => setInput(e.target.value)}
-            onKeyDown={handleKeyDown}
+            onKeyDown={(e) => {
+              if (e.key === "Enter" && !e.shiftKey) {
+                e.preventDefault();
+                sendMessage();
+              }
+            }}
             placeholder="Ask about vulnerabilities, fixes, compliance..."
-            disabled={isLoading}
-            className="flex-1 bg-gray-700/50 border border-gray-600/50 rounded-xl px-4 py-2.5 text-sm text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-cyan-500/50 focus:border-cyan-500/50 disabled:opacity-50"
+            disabled={active}
+            aria-label="Chat message"
           />
-          <button
-            onClick={() => sendMessage()}
-            disabled={!input.trim() || isLoading}
-            className="p-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-violet-600 text-white hover:from-cyan-400 hover:to-violet-500 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
-          >
-            <PaperAirplaneIcon className="w-5 h-5" />
-          </button>
+          {active ? (
+            <Button
+              variant="danger"
+              size="md"
+              onClick={abort}
+              leftIcon={<XMarkIcon className="w-5 h-5" />}
+              aria-label="Stop response"
+            >
+              Stop
+            </Button>
+          ) : (
+            <Button
+              variant="primary"
+              size="md"
+              gradient
+              onClick={() => sendMessage()}
+              disabled={!input.trim()}
+              aria-label="Send message"
+              leftIcon={<PaperAirplaneIcon className="w-5 h-5" />}
+            />
+          )}
         </div>
       </div>
+
+      <CitationPanel
+        isOpen={citation != null}
+        onClose={() => setCitation(null)}
+        n={citation?.n ?? 1}
+        citation={citation?.citation ?? null}
+      />
     </motion.div>
   );
 };
diff --git a/frontend/src/components/reports/AIChatPanel.test.jsx b/frontend/src/components/reports/AIChatPanel.test.jsx
new file mode 100644
index 0000000..12c7c7e
--- /dev/null
+++ b/frontend/src/components/reports/AIChatPanel.test.jsx
@@ -0,0 +1,110 @@
+import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
+import { render, screen, fireEvent } from "@testing-library/react";
+
+vi.mock("@services/aiClient", async (importOriginal) => {
+  const actual = await importOriginal();
+  return { ...actual, streamChat: vi.fn() };
+});
+
+const { streamChat, AIStreamError } = await import("@services/aiClient");
+import { AIChatPanel } from "./AIChatPanel";
+
+function deferred() {
+  let resolve, reject;
+  const promise = new Promise((res, rej) => {
+    resolve = res;
+    reject = rej;
+  });
+  return { promise, resolve, reject };
+}
+
+describe("AIChatPanel", () => {
+  beforeEach(() => {
+    vi.clearAllMocks();
+    Element.prototype.scrollIntoView = vi.fn();
+    localStorage.setItem("access_token", "t");
+  });
+  afterEach(() => vi.restoreAllMocks());
+
+  it("streams a reply: user bubble, caret during stream, final answer with model label", async () => {
+    const d = deferred();
+    streamChat.mockImplementation(async ({ onEvent }) => {
+      onEvent({ type: "delta", text: "The crit" });
+      await d.promise;
+      onEvent({ type: "delta", text: "ical finding" });
+      onEvent({
+        type: "done",
+        reply: "The critical finding",
+        citations: [],
+        model_used: "groq/llama",
+      });
+    });
+
+    render(<AIChatPanel scanId="scan-1" />);
+    expect(screen.getByText(/ask anything about this security scan/i)).toBeInTheDocument();
+
+    fireEvent.change(screen.getByPlaceholderText(/ask about vulnerabilities/i), {
+      target: { value: "what is critical?" },
+    });
+    fireEvent.keyDown(screen.getByPlaceholderText(/ask about vulnerabilities/i), { key: "Enter" });
+
+    expect(await screen.findByText("what is critical?")).toBeInTheDocument();
+    expect(await screen.findByText("The crit")).toBeInTheDocument();
+    // Stop button replaces Send while streaming
+    expect(screen.getByRole("button", { name: /stop/i })).toBeInTheDocument();
+
+    d.resolve();
+    expect(await screen.findByText("The critical finding")).toBeInTheDocument();
+    expect(screen.getByText("groq/llama")).toBeInTheDocument();
+    expect(screen.queryByRole("button", { name: /stop/i })).toBeNull();
+  });
+
+  it("keeps partial text on mid-stream error and offers retry", async () => {
+    streamChat.mockImplementation(async ({ onEvent }) => {
+      onEvent({ type: "delta", text: "partial answer" });
+      throw new AIStreamError("Connection lost mid-stream.", { kind: "stream" });
+    });
+    render(<AIChatPanel scanId="scan-2" />);
+    fireEvent.change(screen.getByPlaceholderText(/ask about vulnerabilities/i), {
+      target: { value: "q" },
+    });
+    fireEvent.keyDown(screen.getByPlaceholderText(/ask about vulnerabilities/i), { key: "Enter" });
+
+    expect(await screen.findByText("partial answer")).toBeInTheDocument();
+    expect(await screen.findByRole("alert")).toBeInTheDocument();
+    expect(screen.getByText(/connection lost mid-stream/i)).toBeInTheDocument();
+  });
+
+  it("renders AIStateBlock error (no retry) when zero deltas arrived", async () => {
+    streamChat.mockRejectedValue(
+      new AIStreamError("Scan not found or access denied.", { status: 404, kind: "not_found" })
+    );
+    render(<AIChatPanel scanId="scan-3" />);
+    fireEvent.change(screen.getByPlaceholderText(/ask about vulnerabilities/i), {
+      target: { value: "q" },
+    });
+    fireEvent.keyDown(screen.getByPlaceholderText(/ask about vulnerabilities/i), { key: "Enter" });
+
+    expect(await screen.findByRole("alert")).toBeInTheDocument();
+    expect(screen.getByText("Scan not found or access denied.")).toBeInTheDocument();
+    expect(screen.queryByText("partial answer")).toBeNull();
+  });
+
+  it("shows QuotaNotice with countdown on 429", async () => {
+    streamChat.mockRejectedValue(
+      new AIStreamError("Rate limit exceeded.", {
+        status: 429,
+        kind: "rate_limited",
+        retryAfter: 42,
+      })
+    );
+    render(<AIChatPanel scanId="scan-4" />);
+    fireEvent.change(screen.getByPlaceholderText(/ask about vulnerabilities/i), {
+      target: { value: "q" },
+    });
+    fireEvent.keyDown(screen.getByPlaceholderText(/ask about vulnerabilities/i), { key: "Enter" });
+
+    expect(await screen.findByText(/rate limit reached/i)).toBeInTheDocument();
+    expect(screen.getByText(/retry in 42s/i)).toBeInTheDocument();
+  });
+});
diff --git a/frontend/src/components/reports/CitationChip.jsx b/frontend/src/components/reports/CitationChip.jsx
new file mode 100644
index 0000000..9807243
--- /dev/null
+++ b/frontend/src/components/reports/CitationChip.jsx
@@ -0,0 +1,18 @@
+import { Badge } from "../ui/StyleComponents";
+
+export const CitationChip = ({ n, citation, pending = false, onClick }) => {
+  const label = pending ? `${n}ΓÇª` : citation?.header || citation?.source_id || `[${n}]`;
+  return (
+    <button
+      type="button"
+      disabled={pending}
+      onClick={onClick}
+      aria-label={pending ? `Citation ${n} loading` : `Citation ${n}: ${label}`}
+      className="mx-0.5 inline-block max-w-[12rem] align-baseline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:ring-offset-gray-900 rounded-full disabled:cursor-default"
+    >
+      <Badge variant="info" className="max-w-full truncate block">
+        {label}
+      </Badge>
+    </button>
+  );
+};
diff --git a/frontend/src/components/reports/CitationPanel.jsx b/frontend/src/components/reports/CitationPanel.jsx
new file mode 100644
index 0000000..edc4654
--- /dev/null
+++ b/frontend/src/components/reports/CitationPanel.jsx
@@ -0,0 +1,21 @@
+import { Badge, Modal } from "../ui/StyleComponents";
+
+export const CitationPanel = ({ isOpen, onClose, n, citation }) => (
+  <Modal
+    isOpen={isOpen}
+    onClose={onClose}
+    size="xl"
+    title={citation?.header ? `Citation [${n}] ΓÇö ${citation.header}` : `Citation [${n}]`}
+  >
+    <div className="space-y-4">
+      <div className="flex flex-wrap items-center gap-2">
+        {citation?.source_id && <Badge variant="info">{citation.source_id}</Badge>}
+        {citation?.cwe_id && <Badge variant="warning">{citation.cwe_id}</Badge>}
+        {citation?.source && <Badge>{citation.source}</Badge>}
+      </div>
+      <p className="text-sm text-gray-300 whitespace-pre-wrap">
+        {citation?.text || "No source text available."}
+      </p>
+    </div>
+  </Modal>
+);
diff --git a/frontend/src/components/reports/CitationPanel.test.jsx b/frontend/src/components/reports/CitationPanel.test.jsx
new file mode 100644
index 0000000..fbf2fb1
--- /dev/null
+++ b/frontend/src/components/reports/CitationPanel.test.jsx
@@ -0,0 +1,30 @@
+import { describe, it, expect, vi } from "vitest";
+import { render, screen, fireEvent } from "@testing-library/react";
+import { CitationPanel } from "./CitationPanel";
+
+const CITATION = {
+  n: 1,
+  header: "CWE-89: SQL Injection",
+  source: "cwe",
+  source_id: "CWE-89",
+  cwe_id: "89",
+  text: "Use parameterized queries.",
+};
+
+describe("CitationPanel", () => {
+  it("renders citation body and closes via onClose", () => {
+    const onClose = vi.fn();
+    render(<CitationPanel isOpen onClose={onClose} n={1} citation={CITATION} />);
+    expect(screen.getByRole("dialog")).toBeTruthy();
+    expect(screen.getByText(/CWE-89: SQL Injection/)).toBeInTheDocument();
+    expect(screen.getByText("Use parameterized queries.")).toBeInTheDocument();
+    expect(screen.getByText("CWE-89")).toBeInTheDocument();
+    fireEvent.keyDown(document, { key: "Escape" });
+    expect(onClose).toHaveBeenCalled();
+  });
+
+  it("handles missing citation gracefully", () => {
+    render(<CitationPanel isOpen onClose={() => {}} n={3} citation={null} />);
+    expect(screen.getByText("No source text available.")).toBeInTheDocument();
+  });
+});
diff --git a/frontend/src/components/reports/MessageContent.jsx b/frontend/src/components/reports/MessageContent.jsx
new file mode 100644
index 0000000..cff9947
--- /dev/null
+++ b/frontend/src/components/reports/MessageContent.jsx
@@ -0,0 +1,60 @@
+import { CitationChip } from "./CitationChip";
+
+// eslint-disable-next-line react-refresh/only-export-components
+export function parseSegments(text, citations) {
+  if (!text) return [];
+  const segments = [];
+  if (!citations || citations.length === 0) {
+    const re = /\[\[(\d+)\]\]/g;
+    let last = 0;
+    let match;
+    while ((match = re.exec(text)) !== null) {
+      if (match.index > last) segments.push({ type: "text", value: text.slice(last, match.index) });
+      segments.push({ type: "chip", n: parseInt(match[1], 10), citation: null, pending: true });
+      last = match.index + match[0].length;
+    }
+    if (last < text.length) segments.push({ type: "text", value: text.slice(last) });
+    return segments;
+  }
+  const byN = new Map(citations.map((c) => [c.n, c]));
+  const re = /\[(\d+)\]/g;
+  let last = 0;
+  let match;
+  while ((match = re.exec(text)) !== null) {
+    const n = parseInt(match[1], 10);
+    const citation = byN.get(n);
+    if (!citation) continue; // unknown [n] stays inside the next text slice
+    if (match.index > last) segments.push({ type: "text", value: text.slice(last, match.index) });
+    segments.push({ type: "chip", n, citation, pending: false });
+    last = match.index + match[0].length;
+  }
+  if (last < text.length) segments.push({ type: "text", value: text.slice(last) });
+  return segments;
+}
+
+export const MessageContent = ({ text, citations = null, streaming = false, onCitationClick }) => {
+  const segments = parseSegments(text, citations);
+  return (
+    <p className="text-sm whitespace-pre-wrap break-words">
+      {segments.map((seg, i) =>
+        seg.type === "text" ? (
+          <span key={i}>{seg.value}</span>
+        ) : (
+          <CitationChip
+            key={i}
+            n={seg.n}
+            citation={seg.citation}
+            pending={seg.pending}
+            onClick={() => onCitationClick?.(seg.n, seg.citation)}
+          />
+        )
+      )}
+      {streaming && (
+        <span
+          className="inline-block w-2 h-4 ml-0.5 bg-cyan-400 align-middle animate-pulse"
+          aria-hidden="true"
+        />
+      )}
+    </p>
+  );
+};
diff --git a/frontend/src/components/reports/MessageContent.test.jsx b/frontend/src/components/reports/MessageContent.test.jsx
new file mode 100644
index 0000000..0ac7493
--- /dev/null
+++ b/frontend/src/components/reports/MessageContent.test.jsx
@@ -0,0 +1,69 @@
+import { describe, it, expect, vi } from "vitest";
+import { render, screen, fireEvent } from "@testing-library/react";
+import { MessageContent, parseSegments } from "./MessageContent";
+
+const CITATIONS = [
+  {
+    n: 1,
+    header: "CWE-89: SQL Injection",
+    source: "cwe",
+    source_id: "CWE-89",
+    cwe_id: "89",
+    text: "Use parameterized queries.",
+  },
+  {
+    n: 2,
+    header: "Remediation guidance",
+    source: "guidance",
+    source_id: "G-2",
+    cwe_id: null,
+    text: "Escape output.",
+  },
+];
+
+describe("parseSegments", () => {
+  it("turns streaming [[n]] markers into pending chips", () => {
+    const segments = parseSegments("See [[2]] now.", null);
+    expect(segments).toEqual([
+      { type: "text", value: "See " },
+      { type: "chip", n: 2, citation: null, pending: true },
+      { type: "text", value: " now." },
+    ]);
+  });
+
+  it("hydrates final [n] markers against citations", () => {
+    const segments = parseSegments("See [1] and [2].", CITATIONS);
+    expect(segments.filter((s) => s.type === "chip").map((s) => s.citation.header)).toEqual([
+      "CWE-89: SQL Injection",
+      "Remediation guidance",
+    ]);
+  });
+
+  it("leaves unknown [n] as plain text", () => {
+    const segments = parseSegments("See [9].", CITATIONS);
+    expect(segments.every((s) => s.type === "text")).toBe(true);
+    expect(segments.map((s) => s.value).join("")).toBe("See [9].");
+  });
+});
+
+describe("MessageContent", () => {
+  it("renders hydrated chips as buttons and streams pending chips", () => {
+    render(<MessageContent text="See [[1]]." streaming citations={null} />);
+    const chip = screen.getByRole("button", { name: /citation 1/i });
+    expect(chip).toBeDisabled();
+
+    const onClick = vi.fn();
+    const { unmount } = render(
+      <MessageContent text="See [1]." citations={CITATIONS} onCitationClick={onClick} />
+    );
+    unmount();
+    render(<MessageContent text="See [1]." citations={CITATIONS} onCitationClick={onClick} />);
+    fireEvent.click(screen.getByRole("button", { name: /CWE-89/i }));
+    expect(onClick).toHaveBeenCalledWith(1, CITATIONS[0]);
+  });
+
+  it("shows caret while streaming", () => {
+    const { container } = render(<MessageContent text="abc" streaming />);
+    expect(container.querySelector('[aria-hidden="true"].animate-pulse')).toBeTruthy();
+  });
+});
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
 
diff --git a/frontend/src/stories/AIStateBlock.stories.jsx b/frontend/src/stories/AIStateBlock.stories.jsx
new file mode 100644
index 0000000..4cc1d0d
--- /dev/null
+++ b/frontend/src/stories/AIStateBlock.stories.jsx
@@ -0,0 +1,33 @@
+import { AIStateBlock } from "../components/common/AIStateBlock";
+
+export default {
+  title: "AI/AIStateBlock",
+  component: AIStateBlock,
+  argTypes: {
+    variant: {
+      control: "select",
+      options: ["loading", "empty", "error", "degraded", "rate_limited", "disabled"],
+    },
+    title: { control: "text" },
+    description: { control: "text" },
+    detail: { control: "text" },
+  },
+};
+
+export const Loading = { args: { variant: "loading", title: "Analyzing scan data..." } };
+export const Empty = { args: { variant: "empty", title: "No results" } };
+export const ErrorWithRetry = {
+  args: {
+    variant: "error",
+    title: "Connection lost",
+    detail: "stream ended mid-answer",
+    onRetry: () => {},
+  },
+};
+export const Degraded = {
+  args: { variant: "degraded", description: "Falling back to the smaller model." },
+};
+export const Disabled = {
+  args: { variant: "disabled", description: "Investigate agent is disabled." },
+};
+export const RateLimited = { args: { variant: "rate_limited", quotaRetryAfter: 30 } };
diff --git a/frontend/src/stories/CitationChip.stories.jsx b/frontend/src/stories/CitationChip.stories.jsx
new file mode 100644
index 0000000..f61adce
--- /dev/null
+++ b/frontend/src/stories/CitationChip.stories.jsx
@@ -0,0 +1,24 @@
+import { CitationChip } from "../components/reports/CitationChip";
+
+export default {
+  title: "AI/CitationChip",
+  component: CitationChip,
+  argTypes: {
+    pending: { control: "boolean" },
+  },
+};
+
+const CITATION = {
+  n: 1,
+  header: "CWE-89: SQL Injection",
+  source: "cwe",
+  source_id: "CWE-89",
+  cwe_id: "89",
+  text: "Use parameterized queries.",
+};
+
+export const Hydrated = { args: { n: 1, citation: CITATION, onClick: () => {} } };
+export const Pending = { args: { n: 2, citation: null, pending: true } };
+export const NoHeader = {
+  args: { n: 3, citation: { ...CITATION, header: null }, onClick: () => {} },
+};
diff --git a/frontend/src/stories/QuotaNotice.stories.jsx b/frontend/src/stories/QuotaNotice.stories.jsx
new file mode 100644
index 0000000..995d5a8
--- /dev/null
+++ b/frontend/src/stories/QuotaNotice.stories.jsx
@@ -0,0 +1,12 @@
+import { QuotaNotice } from "../components/common/QuotaNotice";
+
+export default {
+  title: "AI/QuotaNotice",
+  component: QuotaNotice,
+  argTypes: {
+    retryAfter: { control: "number" },
+  },
+};
+
+export const WithCountdown = { args: { retryAfter: 30, onRetry: () => {} } };
+export const Indeterminate = { args: { retryAfter: null } };
