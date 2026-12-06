### Task 8: Gates, live QA, gates doc, security review

**Files:**
- Create: `docs/superpowers/plans/2026-10-19-fix-pr-rehydration-gates.md` (committed)
- Temp QA seed script: `C:\Users\sagar\AppData\Local\Temp\opencode\onyx-qa-fix-seed.py` (not committed)

**Interfaces:**
- Consumes: all prior tasks; servers: backend uvicorn on :8000, Vite on :5173; Mongo running; QA user `qa.admin@example.com`.
- Produces: gates evidence record + security review verdict.

- [ ] **Step 1: Full backend suite**

Run (workdir `backend`): `.\.venv\Scripts\python.exe -m pytest -q`

Expected: all pass â€” baseline 734 + 17 new = **751 passed** (file counts: test_fix_runner.py 24, test_auto_fix_routes.py 17).

- [ ] **Step 2: Full frontend suite, lint, build**

Run (workdir `frontend`):

```powershell
cmd /c "npx vitest run"
cmd /c "npm run lint"
cmd /c "npm run build"
```

Expected: vitest all pass (baseline 396 + ~10 new â‰ˆ 406, 58+ files); lint 0 errors / 10 warnings; build exit 0.

- [ ] **Step 3: Live QA â€” seed script**

Create `C:\Users\sagar\AppData\Local\Temp\opencode\onyx-qa-fix-seed.py` (run with backend venv python from `backend` workdir; mirrors `backend/config` DB settings via engine â€” reuse the connection style from `ml_anomaly_detection_engine`'s `_db_path()` if it is SQLite, otherwise use the Beanie/Motor init pattern from `backend/app.py`):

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

Note: check the exact settings attribute names (`mongodb_url`/`mongodb_db_name` or similar) in `backend/config.py` before running â€” use the same names as `backend/app.py`'s Beanie init.

- [ ] **Step 4: Live QA â€” scenarios (Playwright, logged in as QA admin)**

For each scenario use the finding page for the seeded `finding_id`:

1. `python onyx-qa-fix-seed.py seed pending` â†’ open finding page â†’ expect "Fix-PR review" with diff + Approve/Reject, "Awaiting approval" badge, no propose call; click Reject â†’ Review section disappears â†’ reload â†’ still gone (server pending removed).
2. `... seed pending` â†’ reload â†’ Approve & open PR is NOT clicked (real PR needs SCM token; instead verify hydrated review renders and then `... clear`).
3. `... seed pr` â†’ reload page â†’ PR link `PR #open` + `https://github.com/example/repo/pull/999` renders without verification notice; "Fix-PR" trigger card badge shows "PR opened".
4. `... clear` â†’ reload â†’ idle state ("Propose fix", no review section).
5. Optional full path (only if provider keys + `AUTO_FIX_REQUIRES_APPROVAL=true` are configured): real propose â†’ reload â†’ review restored â†’ reject â†’ reload â†’ gone.

- [ ] **Step 5: Write the gates doc**

Create `docs/superpowers/plans/2026-10-19-fix-pr-rehydration-gates.md` mirroring `docs/superpowers/plans/2026-10-19-ml-model-persistence-gates.md` structure: baseline vs final gate numbers (backend 751, frontend count, lint, build), QA scenario evidence (URLs, screenshots refs, observations), seeded-state note, remaining risks (hydrated PR lacks branch/pr_number/verification; metadata side-channel follow-up), and the security review verdict placeholder to be filled after Step 7.

- [ ] **Step 6: Commit the gates doc**

```powershell
git add docs/superpowers/plans/2026-10-19-fix-pr-rehydration-gates.md
git commit -m "docs: fix-PR re-hydration gates and QA record"
```

- [ ] **Step 7: Security review of the track diff**

Dispatch the `security` subagent over the track commits (`d7fd218..HEAD`, i.e. the 7 feature/test commits + gates doc) with focus: new GET/DELETE authz + IDOR, safe-subset guarantee (`patched_content`/`base_sha` never serialized), DELETE idempotency semantics, frontend fail-soft not masking errors, no new secret exposure. Resolve any critical/high findings with follow-up commits; record the verdict in the gates doc (amend the doc commit only if it has not been pushed â€” it hasn't; use a new `docs:` commit for the addendum per repo pattern).

---


