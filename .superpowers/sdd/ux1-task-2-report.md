# Task 2 Report — Backend `GET /api/ai/features`

**Status: DONE**

## What was implemented

- New FastAPI router `backend/routes/ai_features.py` exposing `GET /ai/features` (mounted at `/api/ai/features`), authenticated via `get_current_user` (any role, no admin requirement). Returns the exact 6-key contract: `investigate_agent_enabled`, `ml_isolation_forest_enabled`, `ml_min_training_scans`, `ml_training_window_days`, `auto_fix_requires_approval`, `ai_rate_limit_rpd` — values sourced from `config.settings`.
- Wired into `backend/app.py` with import and `include_router` immediately after the `ai_investigate_router` wiring (per brief).
- Auth test file `backend/tests/test_ai_features.py` using the existing `dependency_overrides[get_current_user]` pattern.

All code and tests were taken verbatim from `.superpowers/sdd/ux1-task-2-brief.md`. Verified all six settings keys exist in `backend/config.py` before implementing (lines 88, 205, 219, 223–225).

## TDD Evidence

### RED (Step 2)

Command (workdir `E:\Projects\ONYX\backend`):
`& ".venv\Scripts\python.exe" -m pytest tests/test_ai_features.py -q`

```
tests\test_ai_features.py FF                                             [100%]
...
tests\test_ai_features.py:31: in test_features_returns_contract
    assert resp.status_code == 200
E   assert 404 == 200
tests\test_ai_features.py:55: in test_features_requires_auth
    assert resp.status_code == 401
E   assert 404 == 401
============================= 2 failed in 4.03s ==============================
```

Expected failure mode confirmed: both tests 404 because the route did not exist yet. Test written before any implementation code.

### GREEN (Step 4)

Same command, after creating `routes/ai_features.py` and wiring `app.py`:

```
tests\test_ai_features.py ..                                             [100%]
============================== 2 passed in 3.37s ==============================
```

## Smoke / regression (Step 5)

- Import smoke: `& ".venv\Scripts\python.exe" -c "import app"` → exit 0; only the expected `WEBHOOK_SECRET is not set` warning.
- Wiring regression: `pytest tests/test_investigate_route.py tests/test_ai_chat.py -q` → **26 passed** (no route-order interference from the new `/api/ai/*` router).
- Extra verification (beyond brief): full backend suite `pytest -q` → **712 passed** (710 baseline after Task 1 + 2 new tests). No regressions.

## Files changed / commit

| File | Change |
|---|---|
| `backend/routes/ai_features.py` | created (20 lines) |
| `backend/tests/test_ai_features.py` | created (57 lines) |
| `backend/app.py` | +2 lines (import + include_router) |

Commit: `e299650` — `feat: AI features discovery endpoint` (exactly the 3 task files staged; no push; unrelated dirty files left untouched).

## Self-review findings

- Contract keys match the exact set (test asserts `set(data) == {...}`, so no extras allowed — passes).
- Auth: `Depends(get_current_user)`; unauthenticated call returns 401 (verified by test with no override).
- No route-order conflict: `/api/ai/features` does not collide with `/api/ai/chat` or `/api/ai/investigate` prefixes; regression tests pass.
- LSP reported unresolved imports (`fastapi`, etc.) in this and pre-existing files — editor environment not using the `.venv`; runtime tests via the venv all pass. Not a code issue.
- Commit used exact brief message; only the 3 task files staged.

## Issues or concerns

None.
