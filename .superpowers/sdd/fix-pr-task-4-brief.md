### Task 4: DELETE discard endpoint

**Files:**
- Modify: `backend/routes/auto_fix.py` (import line again; append after `get_auto_fix_state`)
- Test: `backend/tests/test_auto_fix_routes.py` (append after Task 3's tests)

**Interfaces:**
- Consumes: `discard_pending` (Task 2); `_report_or_404`.
- Produces: `DELETE /api/reports/{scan_id}/auto-fix/{finding_id}` â†’ `200 {"status": "discarded"}` always (idempotent).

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

Expected: FAIL â€” 405 Method Not Allowed.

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

Expected: all pass (13 â†’ 17 in this file).

- [ ] **Step 5: Commit**

```powershell
git add backend/routes/auto_fix.py backend/tests/test_auto_fix_routes.py
git commit -m "feat(fix-pr): DELETE endpoint to discard pending proposals"
```

---


