# Fix-PR Re-hydration - Global Constraints


- Design spec is source of truth; do not expand scope (no list badges, no `branch`/`pr_number`/`verification`/`gate_failures` persistence, no propose/approve changes, no `GET /reports/{id}` metadata cleanup).
- New endpoints never return `patched_content` or `base_sha`; auth identical to propose/approve (`get_current_user` + `get_accessible_scan_report` via `_report_or_404`).
- `GET` absent state â†’ `200` with `status: "none"` (no 404 for unknown finding state).
- `DELETE` is idempotent â†’ always `200 {"status": "discarded"}`.
- Frontend: no polling / no refetch (`staleTime: Infinity`, `retry: false`, `refetchInterval: false`, `refetchOnReconnect: false`); a failed state GET must NOT map to the `fix.error` state (that state renders "Last attempt failed").
- Backend run command (workdir `E:\Projects\ONYX\backend`): `.\.venv\Scripts\python.exe -m pytest <paths> -v` â€” TDD: write test, see it FAIL, implement, see it PASS, then commit.
- Frontend run command (workdir `E:\Projects\ONYX\frontend`): `cmd /c "npx vitest run <file>"`
- Run `cmd /c "npx prettier --write <touched files>"` before every frontend commit; `cmd /c "npm run lint"` must stay at 0 errors / 10 warnings.
- PowerShell only: chain with `;`, no `&&`; never `git push`.
- Plan docs stay untracked (`docs/superpowers/plans/`); gates doc is committed.
- LSP import-warning noise (numpy/sklearn/fastapi) and pydantic missing-args warnings in `test_ml_engine.py` are pre-existing â€” ignore.
- Backend baseline before this plan: **734 passed**; frontend baseline: **396 passed (58 files)**; lint 0 err / 10 warn; build exit 0.

