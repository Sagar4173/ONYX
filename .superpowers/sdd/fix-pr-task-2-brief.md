### Task 2: `discard_pending` service (persistent reject)

**Files:**
- Modify: `backend/services/ai/fix_runner.py` (add function directly after `get_fix_state` from Task 1)
- Test: `backend/tests/test_fix_runner.py` (append after Task 1's tests)

**Interfaces:**
- Produces: `async def discard_pending(scan_report, finding_id) -> bool` â€” pops `metadata.pending_fixes[finding_id]`; drops the `pending_fixes` key entirely when the map empties; saves only when an entry was removed; returns whether one existed. Mirrors `_store_pending` mutation style (`scan_report.metadata = {**metadata, ...}` then `await scan_report.save()`).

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

Expected: FAIL â€” `AttributeError: module 'services.ai.fix_runner' has no attribute 'discard_pending'`.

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

Expected: all pass (21 â†’ 24 in this file).

- [ ] **Step 6: Commit**

```powershell
git add backend/services/ai/fix_runner.py backend/tests/test_fix_runner.py
git commit -m "feat(fix-pr): persistent discard for pending proposals"
```

---


