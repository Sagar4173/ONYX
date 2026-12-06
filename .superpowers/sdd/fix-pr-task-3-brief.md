### Task 3: GET state endpoint

**Files:**
- Modify: `backend/routes/auto_fix.py` (imports line 9; append route + model after `approve_auto_fix`, current line 58)
- Test: `backend/tests/test_auto_fix_routes.py` (append methods inside `TestAutoFixRoute` class, after `test_auto_fix_unauthenticated`, current line 161)

**Interfaces:**
- Consumes: `get_fix_state` (Task 1); `_report_or_404` (auto_fix.py:30); `_setup_client` / `_patch_access` / `_make_report` helpers (test file).
- Produces: `GET /api/reports/{scan_id}/auto-fix/{finding_id}` â†’ `FixStateResponse{status, finding_id, file_path: Optional[str]=None, diff: str="", pr_url: Optional[str]=None, model_used: str="", created_at: Optional[str]=None}`; 404 via `_report_or_404`; 401 unauthenticated.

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

Expected: FAIL â€” 405/404 responses (`request` method GET not allowed / route missing).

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

Expected: all pass (7 â†’ 13 in this file).

- [ ] **Step 5: Commit**

```powershell
git add backend/routes/auto_fix.py backend/tests/test_auto_fix_routes.py
git commit -m "feat(fix-pr): GET endpoint for persisted fix state"
```

---


