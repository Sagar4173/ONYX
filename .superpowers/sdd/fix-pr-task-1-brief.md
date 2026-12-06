### Task 1: `get_fix_state` service (safe-subset read)

**Files:**
- Modify: `backend/services/ai/fix_runner.py` (add function after `_record_fix_outcome`, i.e. after current line 132)
- Test: `backend/tests/test_fix_runner.py` (append after `test_concurrent_approve_claims_pending_before_open_pr`, before the `from services.ai.fix_runner import verification_markdown, verify_fix` line at current line 280)

**Interfaces:**
- Consumes: `PENDING_FIXES = "pending_fixes"` (fix_runner.py:26); metadata layout `pending_fixes[finding_id] = {file_path, patched_content, base_sha, diff, model_used, created_at}` and `findings[*].fix_pr_url` / `findings[*].fix_status âˆˆ {pr_created, verified}`.
- Produces: `get_fix_state(scan_report, finding_id) -> Dict[str, Any]` â€” sync, pure read of `scan_report.metadata`. Returned dicts (Task 3 wraps them in `FixStateResponse`):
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

Expected: all pass (17 â†’ 21 in this file).

- [ ] **Step 6: Commit**

```powershell
git add backend/services/ai/fix_runner.py backend/tests/test_fix_runner.py
git commit -m "feat(fix-pr): expose persisted fix state as a safe subset"
```

---


