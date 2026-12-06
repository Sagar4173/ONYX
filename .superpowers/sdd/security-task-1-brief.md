# Security Task 1 Brief — Auto-fix write authorization

## Context

ONYX repo root `E:\Projects\ONYX` (Windows, PowerShell 5.1). Track: security follow-ups
(spec `docs/superpowers/specs/2026-10-20-security-followups-design.md`). Source finding:
project `viewer` can currently call auto-fix write endpoints because they authorize with
report read access.

Read these first:
- `backend/routes/auto_fix.py`
- `backend/routes/reports/report_dependencies.py`
- `backend/services/infrastructure/project_service.py` (`user_has_permission`)
- `backend/tests/test_auto_fix_routes.py`
- `frontend/src/hooks/useFixRun.js` (`classifyFixError`)
- `frontend/src/components/reports/FixReviewSection.jsx` (`ERROR_COPY`)
- `frontend/src/hooks/useFixRun.test.jsx`

## Objective

Require project `scan` permission for all auto-fix write actions (propose, approve, discard).
Keep GET state on read access. Map 403 to a new `forbidden` frontend kind with clear copy.

## Backend changes

1. `backend/routes/reports/report_dependencies.py`
   - Add `AUTO_FIX_WRITE_PERMISSION = "scan"`.
   - Add `async def user_can_write_auto_fix(report, user_id: str) -> bool`:
     - `project_id = getattr(report, "project_id", None)`.
     - If falsy: return `getattr(report, "user_id", None) == user_id`.
     - Fetch project: if `ObjectId.is_valid(str(project_id))` → `await Project.get(ObjectId(...))`
       (catch exceptions → None); else → `Project.find_one({"project_id": str(project_id)})`.
     - If project is None: return only `report.user_id == user_id`.
     - Return `project.has_permission(user_id, AUTO_FIX_WRITE_PERMISSION)`.
2. `backend/routes/auto_fix.py`
   - Module-level import `user_can_write_auto_fix`.
   - Add helper:
     ```python
     async def _write_report_or_403(scan_id: str, user):
         report = await _report_or_404(scan_id, user)
         if not await user_can_write_auto_fix(report, str(user.id)):
             raise HTTPException(
                 status_code=403,
                 detail="Auto-fix requires scan permission on this project",
             )
         return report
     ```
   - Use it in `trigger_auto_fix`, `approve_auto_fix`, `discard_auto_fix`; `get_auto_fix_state`
     keeps `_report_or_404`.

## Frontend changes

1. `frontend/src/hooks/useFixRun.js` — in `classifyFixError`, `status === 403` → kind
   `"forbidden"`, before the 400/409 race and 400 rejected branches.
2. `frontend/src/components/reports/FixReviewSection.jsx` — add:
   ```js
   forbidden: {
     title: "Auto-fix not permitted",
     description: "You need scan permission on this project to run auto-fix.",
   },
   ```

## Tests (TDD: add, see fail, then implement)

Backend — new `backend/tests/test_auto_fix_authz.py`:
- Helper unit tests (patch `routes.reports.report_dependencies.Project.get` /
  `.find_one`, MagicMock project with `has_permission`):
  - owner of personal report (`project_id=None`, matching `user_id`) → True;
  - personal report other user → False;
  - project report, viewer permission False → False;
  - project report, scanner permission True → True;
  - valid-ObjectId project that is missing → True only for report owner.
- Route tests using `TestClient` and patterns from `test_auto_fix_routes.py`
  (`_make_report`, `_patch_access`, dependency override, autouse cleanup):
  - patch `routes.auto_fix.user_can_write_auto_fix` with `AsyncMock(return_value=False)`:
    - POST `.../auto-fix?finding_id=...` → 403 with exact detail;
    - POST `.../approve` → 403;
    - DELETE `.../auto-fix/...` → 403;
    - assert `routes.auto_fix.propose_fix` / `approve_fix` / `discard_fix` were NOT called;
  - same patch False but GET state → 200 (read remains allowed).

Frontend — `frontend/src/hooks/useFixRun.test.jsx`:
- `classifyFixError(axiosError(403, "Auto-fix requires scan permission on this project")).kind`
  is `"forbidden"`.

## Verification

From `E:\Projects\ONYX\backend`:
- `.\\.venv\\Scripts\\python.exe -m pytest tests/test_auto_fix_authz.py -q`
- `.\\.venv\\Scripts\\python.exe -m pytest tests/test_auto_fix_routes.py -q`
- new file must pass; no regressions in touched suites.

From `E:\Projects\ONYX\frontend`:
- `cmd /c "npx vitest run src/hooks/useFixRun.test.jsx"`
- `cmd /c "npx prettier --write src/hooks/useFixRun.js src/hooks/useFixRun.test.jsx src/components/reports/FixReviewSection.jsx"`

## Constraints

- Do not commit, push, or modify unrelated files.
- Preserve existing behavior/messages for 400/409/404 paths.
- Do not weaken access checks elsewhere.
- Keep changes minimal and match existing style.

## Report back

- Files changed; tests added and exact commands/results (counts).
- Any deviations or residual concerns.
