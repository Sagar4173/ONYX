# Fix-PR Re-hydration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Persisted fix state (pending proposal or opened/verified PR) is restored into the finding detail UI after a page reload, and rejecting a pending proposal is persisted so it does not resurrect on reload.

**Architecture:** Read-only backend state endpoint (`GET /api/reports/{scan_id}/auto-fix/{finding_id}`) returns a safe subset of `ScanReport.metadata` (outcome `findings` entry first, then `pending_fixes`); an idempotent `DELETE` on the same path discards a pending proposal. The frontend `useFixRun` react-query entry becomes fetch-once (`enabled: !!scanId && !!findingId`, `staleTime: Infinity`, fail-soft) instead of cache-only, and `reject` becomes a delete mutation. No component changes needed — hydrated run shapes match the existing `FixRunResponse`-derived shapes.

**Tech Stack:** FastAPI + Pydantic v2 + Beanie (backend), React 18 + TanStack Query v5 + Vitest/RTL (frontend), pytest (backend tests).

**Spec:** `docs/superpowers/specs/2026-10-19-fix-pr-rehydration-design.md`

## Global Constraints

- Design spec is source of truth; do not expand scope (no list badges, no `branch`/`pr_number`/`verification`/`gate_failures` persistence, no propose/approve changes, no `GET /reports/{id}` metadata cleanup).
- New endpoints never return `patched_content` or `base_sha`; auth identical to propose/approve (`get_current_user` + `get_accessible_scan_report` via `_report_or_404`).
- `GET` absent state → `200` with `status: "none"` (no 404 for unknown finding state).
- `DELETE` is idempotent → always `200 {"status": "discarded"}`.
- Frontend: no polling / no refetch (`staleTime: Infinity`, `retry: false`, `refetchInterval: false`, `refetchOnReconnect: false`); a failed state GET must NOT map to the `fix.error` state (that state renders "Last attempt failed").
- Backend run command (workdir `E:\Projects\ONYX\backend`): `.\.venv\Scripts\python.exe -m pytest <paths> -v` — TDD: write test, see it FAIL, implement, see it PASS, then commit.
- Frontend run command (workdir `E:\Projects\ONYX\frontend`): `cmd /c "npx vitest run <file>"`
- Run `cmd /c "npx prettier --write <touched files>"` before every frontend commit; `cmd /c "npm run lint"` must stay at 0 errors / 10 warnings.
- PowerShell only: chain with `;`, no `&&`; never `git push`.
- Plan docs stay untracked (`docs/superpowers/plans/`); gates doc is committed.
- LSP import-warning noise (numpy/sklearn/fastapi) and pydantic missing-args warnings in `test_ml_engine.py` are pre-existing — ignore.
- Backend baseline before this plan: **734 passed**; frontend baseline: **396 passed (58 files)**; lint 0 err / 10 warn; build exit 0.

---

### Task 1: `get_fix_state` service (safe-subset read)

**Files:**
- Modify: `backend/services/ai/fix_runner.py` (add function after `_record_fix_outcome`, i.e. after current line 132)
- Test: `backend/tests/test_fix_runner.py` (append after `test_concurrent_approve_claims_pending_before_open_pr`, before the `from services.ai.fix_runner import verification_markdown, verify_fix` line at current line 280)

**Interfaces:**
- Consumes: `PENDING_FIXES = "pending_fixes"` (fix_runner.py:26); metadata layout `pending_fixes[finding_id] = {file_path, patched_content, base_sha, diff, model_used, created_at}` and `findings[*].fix_pr_url` / `findings[*].fix_status ∈ {pr_created, verified}`.
- Produces: `get_fix_state(scan_report, finding_id) -> Dict[str, Any]` — sync, pure read of `scan_report.metadata`. Returned dicts (Task 3 wraps them in `FixStateResponse`):
  - `{"status": "none", "finding_id": <id>}`
  - `{"status": "awaiting_approval", "finding_id": <id>, "file_path": <str|None>, "diff": <str>, "model_used": <str>, "created_at": <str|None>}`
  - `{"status": "pr_created"|"verified", "finding_id": <id>, "file_path": <str|None>, "pr_url": <str|None>}`

- [ ] **Step 1: Update the fix_runner import in the test file**

`backend/tests/test_fix_runner.py` line 20 currently:

```python
from services.ai.fix_runner import FixRunResult, approve_fix, propose_fix
```

Change to (this task only adds `get_fix_state`; Task 2's Step 1 adds `discard_pending` to the same import):

```python
from services.ai.fix_runner import FixRunResult, approve_fix, get_fix_state, propose_fix
```

- [ ] **Step 2: Write the failing tests**

Append to `backend/tests/test_fix_runner.py` (before the module-level `from services.ai.fix_runner import verification_markdown, verify_fix` line):

```python
def test_get_fix_state_none(scan_report):
    assert get_fix_state(scan_report, "finding-001") == {
        "status": "none",
        "finding_id": "finding-001",
    }


def test_get_fix_state_pending_returns_safe_subset(scan_report):
    scan_report.metadata = {
        "pending_fixes": {
            "finding-001": {
                "file_path": "app/run.py",
                "patched_content": GOOD,
                "base_sha": "sha",
                "diff": "--- a\n+++ b\n",
                "model_used": "groq/m",
                "created_at": "2026-10-19T00:00:00+00:00",
            }
        }
    }
    state = get_fix_state(scan_report, "finding-001")
    assert state == {
        "status": "awaiting_approval",
        "finding_id": "finding-001",
        "file_path": "app/run.py",
        "diff": "--- a\n+++ b\n",
        "model_used": "groq/m",
        "created_at": "2026-10-19T00:00:00+00:00",
    }
    assert "patched_content" not in state and "base_sha" not in state


def test_get_fix_state_outcome_pr_created(scan_report):
    scan_report.metadata = {
        "findings": [
            {
                "id": "finding-001",
                "file_path": "app/run.py",
                "fix_pr_url": "https://x/pull/1",
                "fix_status": "pr_created",
            }
        ]
    }
    assert get_fix_state(scan_report, "finding-001") == {
        "status": "pr_created",
        "finding_id": "finding-001",
        "file_path": "app/run.py",
        "pr_url": "https://x/pull/1",
    }


def test_get_fix_state_outcome_wins_over_pending(scan_report):
    scan_report.metadata = {
        "findings": [
            {"id": "finding-001", "fix_pr_url": "https://x/pull/2", "fix_status": "verified"}
        ],
        "pending_fixes": {"finding-001": {"diff": "old", "file_path": "app/run.py"}},
    }
    state = get_fix_state(scan_report, "finding-001")
    assert state["status"] == "verified"
    assert state["pr_url"] == "https://x/pull/2"
```

- [ ] **Step 3: Run the tests to verify they fail**

Run (workdir `backend`): `.\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py -k get_fix_state -v`

Expected: collection error `ImportError: cannot import name 'get_fix_state'`.

- [ ] **Step 4: Implement `get_fix_state`**

In `backend/services/ai/fix_runner.py`, insert after `_record_fix_outcome` (after its `await scan_report.save()` / `return` block ends, currently line 132):

```python
def get_fix_state(scan_report: ScanReport, finding_id: str) -> Dict[str, Any]:
    """Persisted fix state as a safe subset (never patched_content/base_sha).

    Outcome (findings entry fix_status) wins over a still-present pending key.
    """
    metadata = scan_report.metadata if isinstance(scan_report.metadata, dict) else {}
    entries = metadata.get("findings")
    if isinstance(entries, list):
        for entry in entries:
            if isinstance(entry, dict) and entry.get("id") == finding_id:
                status = entry.get("fix_status")
                if status in ("pr_created", "verified"):
                    return {
                        "status": status,
                        "finding_id": finding_id,
                        "file_path": entry.get("file_path"),
                        "pr_url": entry.get("fix_pr_url"),
                    }
    pending = metadata.get(PENDING_FIXES)
    if isinstance(pending, dict) and finding_id in pending:
        entry = pending[finding_id] if isinstance(pending[finding_id], dict) else {}
        return {
            "status": "awaiting_approval",
            "finding_id": finding_id,
            "file_path": entry.get("file_path"),
            "diff": entry.get("diff") or "",
            "model_used": entry.get("model_used") or "",
            "created_at": entry.get("created_at"),
        }
    return {"status": "none", "finding_id": finding_id}
```

- [ ] **Step 5: Run the tests to verify they pass**

Run (workdir `backend`): `.\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py -v`

Expected: all pass (17 → 21 in this file).

- [ ] **Step 6: Commit**

```powershell
git add backend/services/ai/fix_runner.py backend/tests/test_fix_runner.py
git commit -m "feat(fix-pr): expose persisted fix state as a safe subset"
```

---

### Task 2: `discard_pending` service (persistent reject)

**Files:**
- Modify: `backend/services/ai/fix_runner.py` (add function directly after `get_fix_state` from Task 1)
- Test: `backend/tests/test_fix_runner.py` (append after Task 1's tests)

**Interfaces:**
- Produces: `async def discard_pending(scan_report, finding_id) -> bool` — pops `metadata.pending_fixes[finding_id]`; drops the `pending_fixes` key entirely when the map empties; saves only when an entry was removed; returns whether one existed. Mirrors `_store_pending` mutation style (`scan_report.metadata = {**metadata, ...}` then `await scan_report.save()`).

- [ ] **Step 1: Add the import**

In `backend/tests/test_fix_runner.py`, change the `get_fix_state` import line to:

```python
from services.ai.fix_runner import (
    FixRunResult,
    approve_fix,
    discard_pending,
    get_fix_state,
    propose_fix,
)
```

- [ ] **Step 2: Write the failing tests**

Append to `backend/tests/test_fix_runner.py` after the Task 1 tests:

```python
async def test_discard_pending_removes_entry_and_saves(scan_report):
    scan_report.metadata = {"pending_fixes": {"finding-001": {"diff": "d"}, "other": {"diff": "x"}}}
    assert await discard_pending(scan_report, "finding-001") is True
    assert scan_report.metadata["pending_fixes"] == {"other": {"diff": "x"}}
    scan_report.save.assert_awaited()


async def test_discard_pending_absent_is_noop(scan_report):
    scan_report.metadata = {"pending_fixes": {"other": {"diff": "x"}}}
    assert await discard_pending(scan_report, "finding-001") is False
    assert scan_report.metadata["pending_fixes"] == {"other": {"diff": "x"}}
    scan_report.save.assert_not_awaited()


async def test_discard_pending_drops_empty_map(scan_report):
    scan_report.metadata = {"pending_fixes": {"finding-001": {"diff": "d"}}, "findings": []}
    assert await discard_pending(scan_report, "finding-001") is True
    assert "pending_fixes" not in scan_report.metadata
    assert scan_report.metadata["findings"] == []
```

- [ ] **Step 3: Run the tests to verify they fail**

Run (workdir `backend`): `.\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py -k discard_pending -v`

Expected: FAIL — `AttributeError: module 'services.ai.fix_runner' has no attribute 'discard_pending'`.

- [ ] **Step 4: Implement `discard_pending`**

In `backend/services/ai/fix_runner.py`, insert directly after `get_fix_state`:

```python
async def discard_pending(scan_report: ScanReport, finding_id: str) -> bool:
    """Remove a pending proposal (idempotent). Returns True when one existed."""
    metadata = scan_report.metadata if isinstance(scan_report.metadata, dict) else {}
    pending = metadata.get(PENDING_FIXES)
    if not isinstance(pending, dict) or finding_id not in pending:
        return False
    remaining = {k: v for k, v in pending.items() if k != finding_id}
    updated = {**metadata}
    if remaining:
        updated[PENDING_FIXES] = remaining
    else:
        updated.pop(PENDING_FIXES, None)
    scan_report.metadata = updated
    await scan_report.save()
    return True
```

- [ ] **Step 5: Run the tests to verify they pass**

Run (workdir `backend`): `.\.venv\Scripts\python.exe -m pytest tests/test_fix_runner.py -v`

Expected: all pass (21 → 24 in this file).

- [ ] **Step 6: Commit**

```powershell
git add backend/services/ai/fix_runner.py backend/tests/test_fix_runner.py
git commit -m "feat(fix-pr): persistent discard for pending proposals"
```

---

### Task 3: GET state endpoint

**Files:**
- Modify: `backend/routes/auto_fix.py` (imports line 9; append route + model after `approve_auto_fix`, current line 58)
- Test: `backend/tests/test_auto_fix_routes.py` (append methods inside `TestAutoFixRoute` class, after `test_auto_fix_unauthenticated`, current line 161)

**Interfaces:**
- Consumes: `get_fix_state` (Task 1); `_report_or_404` (auto_fix.py:30); `_setup_client` / `_patch_access` / `_make_report` helpers (test file).
- Produces: `GET /api/reports/{scan_id}/auto-fix/{finding_id}` → `FixStateResponse{status, finding_id, file_path: Optional[str]=None, diff: str="", pr_url: Optional[str]=None, model_used: str="", created_at: Optional[str]=None}`; 404 via `_report_or_404`; 401 unauthenticated.

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_auto_fix_routes.py` inside `TestAutoFixRoute` (same class, after `test_auto_fix_unauthenticated`):

```python
    state_url = "/api/reports/scan-001/auto-fix/finding-001"

    def test_get_state_none(self):
        mock_report = self._make_report()
        mock_report.metadata = {}
        client = _setup_client()
        patchers = self._patch_access(mock_report)
        try:
            resp = client.get(self.state_url)
        finally:
            self._stop(patchers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "none"
        assert body["finding_id"] == "finding-001"
        assert body["pr_url"] is None and body["diff"] == ""

    def test_get_state_pending_omits_sensitive_fields(self):
        mock_report = self._make_report()
        mock_report.metadata = {
            "pending_fixes": {
                "finding-001": {
                    "file_path": "app/run.py",
                    "patched_content": "SECRET PATCH",
                    "base_sha": "s",
                    "diff": "--- a\n+++ b\n",
                    "model_used": "groq/m",
                    "created_at": "2026-10-19T00:00:00+00:00",
                }
            }
        }
        client = _setup_client()
        patchers = self._patch_access(mock_report)
        try:
            resp = client.get(self.state_url)
        finally:
            self._stop(patchers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "awaiting_approval"
        assert body["diff"] == "--- a\n+++ b\n"
        assert body["model_used"] == "groq/m"
        assert "SECRET PATCH" not in resp.text
        assert "patched_content" not in body and "base_sha" not in body

    def test_get_state_outcome(self):
        mock_report = self._make_report()
        mock_report.metadata = {
            "findings": [
                {
                    "id": "finding-001",
                    "file_path": "app/run.py",
                    "fix_pr_url": "https://x/pull/1",
                    "fix_status": "pr_created",
                }
            ]
        }
        client = _setup_client()
        patchers = self._patch_access(mock_report)
        try:
            resp = client.get(self.state_url)
        finally:
            self._stop(patchers)
        assert resp.status_code == 200
        assert resp.json()["pr_url"] == "https://x/pull/1"
        assert resp.json()["status"] == "pr_created"

    def test_get_state_scan_not_found(self):
        from models.report import ScanReport as SR

        client = _setup_client()
        with patch.object(SR, "find_one", AsyncMock(return_value=None)):
            response = client.get(self.state_url)
        assert response.status_code == 404

    def test_get_state_access_denied_for_foreign_scan(self):
        foreign_report = self._make_report()
        foreign_report.user_id = "someone-else"
        client = _setup_client()
        patchers = self._patch_access(foreign_report)
        try:
            response = client.get(self.state_url)
        finally:
            self._stop(patchers)
        assert response.status_code == 404

    def test_get_state_unauthenticated(self):
        app.dependency_overrides.clear()
        client = TestClient(app)
        response = client.get(self.state_url)
        assert response.status_code == 401
```

- [ ] **Step 2: Run the tests to verify they fail**

Run (workdir `backend`): `.\.venv\Scripts\python.exe -m pytest tests/test_auto_fix_routes.py -k get_state -v`

Expected: FAIL — 405/404 responses (`request` method GET not allowed / route missing).

- [ ] **Step 3: Implement the endpoint**

In `backend/routes/auto_fix.py` change line 9:

```python
from services.ai.fix_runner import approve_fix, get_fix_state, propose_fix
```

Append at the end of the file:

```python
class FixStateResponse(BaseModel):
    status: str  # none | awaiting_approval | pr_created | verified
    finding_id: str
    file_path: Optional[str] = None
    diff: str = ""
    pr_url: Optional[str] = None
    model_used: str = ""
    created_at: Optional[str] = None


@router.get("/{scan_id}/auto-fix/{finding_id}", response_model=FixStateResponse)
async def get_auto_fix_state(scan_id: str, finding_id: str, user=Depends(get_current_user)):
    report = await _report_or_404(scan_id, user)
    return FixStateResponse(**get_fix_state(report, finding_id))
```

- [ ] **Step 4: Run the tests to verify they pass**

Run (workdir `backend`): `.\.venv\Scripts\python.exe -m pytest tests/test_auto_fix_routes.py -v`

Expected: all pass (7 → 13 in this file).

- [ ] **Step 5: Commit**

```powershell
git add backend/routes/auto_fix.py backend/tests/test_auto_fix_routes.py
git commit -m "feat(fix-pr): GET endpoint for persisted fix state"
```

---

### Task 4: DELETE discard endpoint

**Files:**
- Modify: `backend/routes/auto_fix.py` (import line again; append after `get_auto_fix_state`)
- Test: `backend/tests/test_auto_fix_routes.py` (append after Task 3's tests)

**Interfaces:**
- Consumes: `discard_pending` (Task 2); `_report_or_404`.
- Produces: `DELETE /api/reports/{scan_id}/auto-fix/{finding_id}` → `200 {"status": "discarded"}` always (idempotent).

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_auto_fix_routes.py` inside `TestAutoFixRoute`:

```python
    def test_discard_removes_pending(self):
        mock_report = self._make_report()
        mock_report.metadata = {"pending_fixes": {"finding-001": {"diff": "d"}}}
        mock_report.save = AsyncMock()
        client = _setup_client()
        patchers = self._patch_access(mock_report)
        try:
            resp = client.delete(self.state_url)
        finally:
            self._stop(patchers)
        assert resp.status_code == 200
        assert resp.json() == {"status": "discarded"}
        assert "pending_fixes" not in mock_report.metadata
        mock_report.save.assert_awaited()

    def test_discard_is_idempotent(self):
        mock_report = self._make_report()
        mock_report.metadata = {}
        mock_report.save = AsyncMock()
        client = _setup_client()
        patchers = self._patch_access(mock_report)
        try:
            first = client.delete(self.state_url)
            second = client.delete(self.state_url)
        finally:
            self._stop(patchers)
        assert first.status_code == 200 and second.status_code == 200
        mock_report.save.assert_not_awaited()

    def test_discard_scan_not_found(self):
        from models.report import ScanReport as SR

        client = _setup_client()
        with patch.object(SR, "find_one", AsyncMock(return_value=None)):
            response = client.delete(self.state_url)
        assert response.status_code == 404

    def test_discard_unauthenticated(self):
        app.dependency_overrides.clear()
        client = TestClient(app)
        response = client.delete(self.state_url)
        assert response.status_code == 401
```

- [ ] **Step 2: Run the tests to verify they fail**

Run (workdir `backend`): `.\.venv\Scripts\python.exe -m pytest tests/test_auto_fix_routes.py -k discard -v`

Expected: FAIL — 405 Method Not Allowed.

- [ ] **Step 3: Implement the endpoint**

In `backend/routes/auto_fix.py` change the import line to:

```python
from services.ai.fix_runner import approve_fix, discard_pending, get_fix_state, propose_fix
```

Append after `get_auto_fix_state`:

```python
class DiscardResponse(BaseModel):
    status: str = "discarded"


@router.delete("/{scan_id}/auto-fix/{finding_id}", response_model=DiscardResponse)
async def discard_auto_fix(scan_id: str, finding_id: str, user=Depends(get_current_user)):
    report = await _report_or_404(scan_id, user)
    await discard_pending(report, finding_id)
    return DiscardResponse()
```

- [ ] **Step 4: Run the tests to verify they pass**

Run (workdir `backend`): `.\.venv\Scripts\python.exe -m pytest tests/test_auto_fix_routes.py -v`

Expected: all pass (13 → 17 in this file).

- [ ] **Step 5: Commit**

```powershell
git add backend/routes/auto_fix.py backend/tests/test_auto_fix_routes.py
git commit -m "feat(fix-pr): DELETE endpoint to discard pending proposals"
```

---

### Task 5: `aiClient` state read + discard calls

**Files:**
- Modify: `frontend/src/services/aiClient.js` (append after `autoFixApprove`, current line 154)
- Test: `frontend/src/services/aiClient.test.js` (append describes after `autoFixApprove`, current line 335; add exports to the import at line 2-9)

**Interfaces:**
- Consumes: `api` (axios instance from `./api`).
- Produces: `autoFixGetState({scanId, findingId})` → `GET /reports/{scanId}/auto-fix/{findingId}` returns `response.data`; `autoFixDiscard({scanId, findingId})` → `DELETE` same path returns `response.data`. Both use the default axios instance timeout (no override).

- [ ] **Step 1: Write the failing tests**

In `frontend/src/services/aiClient.test.js` add to the import block (after `autoFixApprove,` at line 7):

```js
  autoFixGetState,
  autoFixDiscard,
```

Append at end of file:

```js
describe("autoFixGetState", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("gets the state endpoint and returns the payload", async () => {
    const state = { status: "awaiting_approval", finding_id: "f-1", diff: "d", file_path: "a.py" };
    const getSpy = vi.spyOn(api, "get").mockResolvedValue({ data: state });

    await expect(autoFixGetState({ scanId: "s1", findingId: "f-1" })).resolves.toEqual(state);
    expect(getSpy).toHaveBeenCalledWith("/reports/s1/auto-fix/f-1");
  });
});

describe("autoFixDiscard", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("deletes the state endpoint and returns the payload", async () => {
    const deleteSpy = vi.spyOn(api, "delete").mockResolvedValue({ data: { status: "discarded" } });

    await expect(autoFixDiscard({ scanId: "s1", findingId: "f-1" })).resolves.toEqual({
      status: "discarded",
    });
    expect(deleteSpy).toHaveBeenCalledWith("/reports/s1/auto-fix/f-1");
  });
});
```

- [ ] **Step 2: Run the tests to verify they fail**

Run (workdir `frontend`): `cmd /c "npx vitest run src/services/aiClient.test.js"`

Expected: FAIL — `autoFixGetState is not a function` / import undefined.

- [ ] **Step 3: Implement the client calls**

Append to `frontend/src/services/aiClient.js`:

```js
export async function autoFixGetState({ scanId, findingId }) {
  const response = await api.get(`/reports/${scanId}/auto-fix/${findingId}`);
  return response.data;
}

export async function autoFixDiscard({ scanId, findingId }) {
  const response = await api.delete(`/reports/${scanId}/auto-fix/${findingId}`);
  return response.data;
}
```

- [ ] **Step 4: Run the tests to verify they pass**

Run (workdir `frontend`): `cmd /c "npx vitest run src/services/aiClient.test.js"`

Expected: all pass (pre-existing count + 2).

- [ ] **Step 5: Prettier + commit**

```powershell
cmd /c "npx prettier --write src/services/aiClient.js src/services/aiClient.test.js"
git add frontend/src/services/aiClient.js frontend/src/services/aiClient.test.js
git commit -m "feat(fix-pr): client calls for state read and discard"
```

---

### Task 6: `useFixRun` hydration + persisted reject

**Files:**
- Modify: `frontend/src/hooks/useFixRun.js`
- Test: `frontend/src/hooks/useFixRun.test.jsx`

**Interfaces:**
- Consumes: `autoFixGetState`, `autoFixDiscard` (Task 5); server states `none | awaiting_approval | pr_created | verified`.
- Produces: hook behavior — `run` hydrates once from server on mount when cache is empty; `reject()` now calls `autoFixDiscard` (success → clear run/error + success toast; failure → keep run + `toast.error("Could not discard the proposal")`); GET failures resolve to `EMPTY_STATE` (no `error`).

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
    expect(toast.success).toHaveBeenCalledWith("Proposal rejected — nothing was applied");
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

Expected: FAIL — `autoFixGetState` never called / `autoFixDiscard` undefined.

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
      toast.success("Proposal rejected — nothing was applied");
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

Expected: all pass (12 → 16 in this file).

- [ ] **Step 6: Prettier + commit**

```powershell
cmd /c "npx prettier --write src/hooks/useFixRun.js src/hooks/useFixRun.test.jsx"
git add frontend/src/hooks/useFixRun.js frontend/src/hooks/useFixRun.test.jsx
git commit -m "feat(fix-pr): hydrate fix state into useFixRun and persist reject"
```

---

### Task 7: Hydrated render coverage (section + finding page)

**Files:**
- Test: `frontend/src/components/reports/FixReviewSection.test.jsx`
- Test: `frontend/src/pages/FindingDetail.test.jsx`

**Interfaces:**
- Consumes: Task 6 hook behavior; existing components (`FixReviewSection`, `FixTriggerCard`, `VerifiedBadge`, `PrCard` — all null-safe for missing `verification`/`pr_number`/`branch`; `FixReviewSection.jsx:135` guards `Array.isArray(run.gate_failures)`, `:174-179` PR branch, `VerifiedBadge.jsx:6` `verification?.total_findings`).
- Produces: regression coverage that a reload-style hydrate renders the review UI with no propose call.

- [ ] **Step 1: Update FixReviewSection test mocks**

In `frontend/src/components/reports/FixReviewSection.test.jsx` replace the mock factory (lines 6-10) with:

```js
vi.mock("../../services/aiClient", () => ({
  autoFixPropose: vi.fn(),
  autoFixApprove: vi.fn(),
  autoFixGetState: vi.fn(),
  autoFixDiscard: vi.fn(),
  getAIFeatures: vi.fn(),
}));
```

Replace the import (line 21) with:

```js
import { autoFixPropose, autoFixApprove, autoFixGetState, getAIFeatures } from "../../services/aiClient";
```

Replace `beforeEach` (lines 54-57) with:

```js
beforeEach(() => {
  vi.clearAllMocks();
  getAIFeatures.mockResolvedValue({ auto_fix_requires_approval: true });
  autoFixGetState.mockResolvedValue({ status: "none", finding_id: "f-1" });
});
```

- [ ] **Step 2: Add the hydrated render tests**

Append inside the `describe("fix-PR flow", ...)` block of `FixReviewSection.test.jsx`:

```js
  it("renders a hydrated pending proposal with review actions and no propose call", async () => {
    autoFixGetState.mockResolvedValue({
      status: "awaiting_approval",
      finding_id: "f-1",
      file_path: "src/app.py",
      diff: "@@ -1,1 +1,1 @@\n-old line\n+new line",
      model_used: "groq/openai/gpt-oss-120b",
      created_at: "2026-10-19T00:00:00Z",
    });
    renderHarness();

    await screen.findByText("Fix-PR review");
    expect(screen.getByTestId("rdv").textContent).toContain("new line");
    expect(screen.getByRole("button", { name: /Approve & open PR/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject" })).toBeInTheDocument();
    expect(autoFixPropose).not.toHaveBeenCalled();
  });

  it("renders a hydrated opened PR without verification details", async () => {
    autoFixGetState.mockResolvedValue({
      status: "verified",
      finding_id: "f-1",
      file_path: "src/app.py",
      pr_url: "https://x/pull/7",
    });
    renderHarness();

    await screen.findByText("Fix-PR review");
    expect(screen.getByRole("link", { name: /PR #open/ })).toHaveAttribute(
      "href",
      "https://x/pull/7"
    );
    expect(screen.getByText(/re-scan no longer detects/)).toBeInTheDocument();
    expect(screen.queryByText("Verification could not run")).toBeNull();
    expect(autoFixPropose).not.toHaveBeenCalled();
  });
```

- [ ] **Step 3: Update FindingDetail test mocks**

In `frontend/src/pages/FindingDetail.test.jsx` add to the mock factory (after `autoFixApprove: vi.fn(),` at line 25):

```js
    autoFixGetState: vi.fn(),
    autoFixDiscard: vi.fn(),
```

Update the import (line 7):

```js
import {
  getAIFeatures,
  runInvestigate,
  autoFixPropose,
  autoFixApprove,
  autoFixGetState,
} from "@services/aiClient";
```

Add to `beforeEach` (after line 115 `autoFixPropose.mockResolvedValue(FIX_AWAITING);`):

```js
  autoFixGetState.mockResolvedValue({ status: "none", finding_id: "f-1" });
```

- [ ] **Step 4: Add the reload integration test**

Append inside the `describe("FindingDetail", ...)` block:

```js
  it("re-hydrates a persisted pending proposal on load", async () => {
    autoFixGetState.mockResolvedValue({
      status: "awaiting_approval",
      finding_id: "f-1",
      file_path: "app.py",
      diff: "@@ -1,1 +1,1 @@\n-old\n+new",
      model_used: "groq/openai/gpt-oss-120b",
      created_at: "2026-10-19T00:00:00Z",
    });
    renderPage();

    await screen.findByText("Fix-PR review");
    expect(screen.getByRole("button", { name: /Approve & open PR/ })).toBeInTheDocument();
    expect(autoFixPropose).not.toHaveBeenCalled();
  });
```

- [ ] **Step 5: Run both test files**

Run (workdir `frontend`): `cmd /c "npx vitest run src/components/reports/FixReviewSection.test.jsx src/pages/FindingDetail.test.jsx"`

Expected: FAIL first (before Step 2/4 code is present the tests don't exist yet — add tests first, run to see failure due to `autoFixGetState` not being wired → actually these are pure test additions; run after adding to confirm they FAIL before Task 6 hook changes only if Task 6 not yet done. Since Task 6 is a prerequisite and already done, expect all to PASS; if they fail, fix mock defaults).

- [ ] **Step 6: Prettier + commit**

```powershell
cmd /c "npx prettier --write src/components/reports/FixReviewSection.test.jsx src/pages/FindingDetail.test.jsx"
git add frontend/src/components/reports/FixReviewSection.test.jsx frontend/src/pages/FindingDetail.test.jsx
git commit -m "test(fix-pr): hydrated render coverage for review section and finding page"
```

---

### Task 8: Gates, live QA, gates doc, security review

**Files:**
- Create: `docs/superpowers/plans/2026-10-19-fix-pr-rehydration-gates.md` (committed)
- Temp QA seed script: `C:\Users\sagar\AppData\Local\Temp\opencode\onyx-qa-fix-seed.py` (not committed)

**Interfaces:**
- Consumes: all prior tasks; servers: backend uvicorn on :8000, Vite on :5173; Mongo running; QA user `qa.admin@example.com`.
- Produces: gates evidence record + security review verdict.

- [ ] **Step 1: Full backend suite**

Run (workdir `backend`): `.\.venv\Scripts\python.exe -m pytest -q`

Expected: all pass — baseline 734 + 17 new = **751 passed** (file counts: test_fix_runner.py 24, test_auto_fix_routes.py 17).

- [ ] **Step 2: Full frontend suite, lint, build**

Run (workdir `frontend`):

```powershell
cmd /c "npx vitest run"
cmd /c "npm run lint"
cmd /c "npm run build"
```

Expected: vitest all pass (baseline 396 + ~10 new ≈ 406, 58+ files); lint 0 errors / 10 warnings; build exit 0.

- [ ] **Step 3: Live QA — seed script**

Create `C:\Users\sagar\AppData\Local\Temp\opencode\onyx-qa-fix-seed.py` (run with backend venv python from `backend` workdir; mirrors `backend/config` DB settings via engine — reuse the connection style from `ml_anomaly_detection_engine`'s `_db_path()` if it is SQLite, otherwise use the Beanie/Motor init pattern from `backend/app.py`):

```python
"""Seed/clear persisted fix state on the newest completed scan for live QA."""
import asyncio
import sys

sys.path.insert(0, ".")


async def main(action: str, kind: str):
    from motor.motor_asyncio import AsyncIOMotorClient
    import beanie

    from config import settings
    from models.report import ScanReport, ScanStatus

    client = AsyncIOMotorClient(settings.mongodb_url)
    await beanie.init_beanie(
        database=client[settings.mongodb_db_name], document_models=[ScanReport]
    )

    report = (
        await ScanReport.find(ScanReport.status == ScanStatus.COMPLETED)
        .sort(-ScanReport.scan_id)
        .first_or_none()
    )
    if not report:
        print("no completed report")
        return
    finding_id = None
    for sr in report.scan_results or []:
        for f in sr.findings or []:
            finding_id = f.id
            break
        if finding_id:
            break
    meta = dict(report.metadata or {})
    pending = dict(meta.get("pending_fixes") or {})
    findings = list(meta.get("findings") or [])

    if action == "clear":
        pending.pop(finding_id, None)
        if not pending:
            meta.pop("pending_fixes", None)
        for entry in findings:
            if isinstance(entry, dict) and entry.get("id") == finding_id:
                entry.pop("fix_pr_url", None)
                entry.pop("fix_status", None)
    elif kind == "pending":
        pending[finding_id] = {
            "file_path": "app.py",
            "patched_content": "print('patched')",
            "base_sha": "seeded",
            "diff": "@@ -1,1 +1,1 @@\n-old line\n+new line",
            "model_used": "qa/seed",
            "created_at": "2026-10-19T00:00:00+00:00",
        }
        meta["pending_fixes"] = pending
    elif kind == "pr":
        for entry in findings:
            if isinstance(entry, dict) and entry.get("id") == finding_id:
                entry["fix_pr_url"] = "https://github.com/example/repo/pull/999"
                entry["fix_status"] = "pr_created"
        meta["findings"] = findings

    report.metadata = meta
    await report.save()
    print(f"{action} {kind}: scan={report.scan_id} finding={finding_id}")
    client.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""))
```

Note: check the exact settings attribute names (`mongodb_url`/`mongodb_db_name` or similar) in `backend/config.py` before running — use the same names as `backend/app.py`'s Beanie init.

- [ ] **Step 4: Live QA — scenarios (Playwright, logged in as QA admin)**

For each scenario use the finding page for the seeded `finding_id`:

1. `python onyx-qa-fix-seed.py seed pending` → open finding page → expect "Fix-PR review" with diff + Approve/Reject, "Awaiting approval" badge, no propose call; click Reject → Review section disappears → reload → still gone (server pending removed).
2. `... seed pending` → reload → Approve & open PR is NOT clicked (real PR needs SCM token; instead verify hydrated review renders and then `... clear`).
3. `... seed pr` → reload page → PR link `PR #open` + `https://github.com/example/repo/pull/999` renders without verification notice; "Fix-PR" trigger card badge shows "PR opened".
4. `... clear` → reload → idle state ("Propose fix", no review section).
5. Optional full path (only if provider keys + `AUTO_FIX_REQUIRES_APPROVAL=true` are configured): real propose → reload → review restored → reject → reload → gone.

- [ ] **Step 5: Write the gates doc**

Create `docs/superpowers/plans/2026-10-19-fix-pr-rehydration-gates.md` mirroring `docs/superpowers/plans/2026-10-19-ml-model-persistence-gates.md` structure: baseline vs final gate numbers (backend 751, frontend count, lint, build), QA scenario evidence (URLs, screenshots refs, observations), seeded-state note, remaining risks (hydrated PR lacks branch/pr_number/verification; metadata side-channel follow-up), and the security review verdict placeholder to be filled after Step 7.

- [ ] **Step 6: Commit the gates doc**

```powershell
git add docs/superpowers/plans/2026-10-19-fix-pr-rehydration-gates.md
git commit -m "docs: fix-PR re-hydration gates and QA record"
```

- [ ] **Step 7: Security review of the track diff**

Dispatch the `security` subagent over the track commits (`d7fd218..HEAD`, i.e. the 7 feature/test commits + gates doc) with focus: new GET/DELETE authz + IDOR, safe-subset guarantee (`patched_content`/`base_sha` never serialized), DELETE idempotency semantics, frontend fail-soft not masking errors, no new secret exposure. Resolve any critical/high findings with follow-up commits; record the verdict in the gates doc (amend the doc commit only if it has not been pushed — it hasn't; use a new `docs:` commit for the addendum per repo pattern).

---

## Self-Review (completed during authoring)

- **Spec coverage:** GET endpoint (Task 3), DELETE endpoint (Task 4), `get_fix_state` (Task 1), `discard_pending` (Task 2), aiClient fns (Task 5), hook hydration + reject (Task 6), render coverage + FindingDetail integration (Task 7), gates/QA/security (Task 8) — all spec sections mapped.
- **Placeholder scan:** no TBD/TODO; all steps contain exact code/commands; the only conditional note is the settings-attribute check in Task 8 Step 3, which points at exact files to mirror.
- **Type consistency:** `get_fix_state` dict keys match `FixStateResponse` fields match `mapStateToRun` reads; `discard_pending`'s bool return is unused by the route (idempotent 200) — consistent with spec; toast copy and action names (`reject`/`dismissed`) match existing hook semantics.
