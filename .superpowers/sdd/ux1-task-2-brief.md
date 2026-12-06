### Task 2: Backend â€” `GET /api/ai/features`

**Files:**
- Create: `backend/routes/ai_features.py`
- Modify: `backend/app.py` (import + `include_router` next to the other AI routers)
- Test: `backend/tests/test_ai_features.py`

**Interfaces:**
- Consumes: `config.settings` flags; `routes.dependencies.get_current_user`.
- Produces: `GET /api/ai/features` â†’ 200 JSON `{"investigate_agent_enabled": bool, "ml_isolation_forest_enabled": bool, "ml_min_training_scans": int, "ml_training_window_days": int, "auto_fix_requires_approval": bool, "ai_rate_limit_rpd": int}` (authed, any role). Frontend Task 3 `getAIFeatures()` consumes this verbatim.

- [ ] **Step 1: Write the failing test** â€” create `backend/tests/test_ai_features.py`:

```python
"""AI feature-flag discovery endpoint (UX Track Phase 0)."""
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app import app
from config import settings
from models.user import User, UserRole
from routes.dependencies import get_current_user


def _setup_client(role=UserRole.DEVELOPER):
    app.dependency_overrides.clear()
    user = MagicMock(spec=User)
    user.id = "user-test-123"
    user.user_id = "user-test-123"
    user.email = "test@example.com"
    user.role = role

    async def _override():
        return user

    app.dependency_overrides[get_current_user] = _override
    return TestClient(app)


def test_features_returns_contract():
    client = _setup_client()
    try:
        resp = client.get("/api/ai/features")
        assert resp.status_code == 200
        data = resp.json()
        assert set(data) == {
            "investigate_agent_enabled",
            "ml_isolation_forest_enabled",
            "ml_min_training_scans",
            "ml_training_window_days",
            "auto_fix_requires_approval",
            "ai_rate_limit_rpd",
        }
        assert data["investigate_agent_enabled"] == settings.investigate_agent_enabled
        assert data["ml_isolation_forest_enabled"] == settings.ml_isolation_forest_enabled
        assert data["ml_min_training_scans"] == settings.ml_min_training_scans
        assert data["ml_training_window_days"] == settings.ml_training_window_days
        assert data["auto_fix_requires_approval"] == settings.auto_fix_requires_approval
        assert data["ai_rate_limit_rpd"] == settings.ai_rate_limit_rpd
    finally:
        app.dependency_overrides.clear()


def test_features_requires_auth():
    app.dependency_overrides.clear()
    try:
        resp = TestClient(app).get("/api/ai/features")
        assert resp.status_code == 401
    finally:
        app.dependency_overrides.clear()
```

- [ ] **Step 2: Run test to verify it fails**

Run (workdir `E:\Projects\ONYX\backend`): `& ".venv\Scripts\python.exe" -m pytest tests/test_ai_features.py -q`
Expected: FAIL â€” 404 (`Not Found`) on `/api/ai/features`.

- [ ] **Step 3: Implement the route** â€” create `backend/routes/ai_features.py`:

```python
"""AI feature-flag/config discovery for the frontend (UX Track, spec Phase 0)."""
from fastapi import APIRouter, Depends

from config import settings
from models.user import User
from routes.dependencies import get_current_user

router = APIRouter(prefix="/ai", tags=["AI Features"])


@router.get("/features")
async def ai_features(user: User = Depends(get_current_user)) -> dict:
    return {
        "investigate_agent_enabled": settings.investigate_agent_enabled,
        "ml_isolation_forest_enabled": settings.ml_isolation_forest_enabled,
        "ml_min_training_scans": settings.ml_min_training_scans,
        "ml_training_window_days": settings.ml_training_window_days,
        "auto_fix_requires_approval": settings.auto_fix_requires_approval,
        "ai_rate_limit_rpd": settings.ai_rate_limit_rpd,
    }
```

In `backend/app.py`, next to the existing AI router wiring (after the `ai_investigate_router` include):

```python
from routes.ai_features import router as ai_features_router
```
```python
app.include_router(ai_features_router, prefix="/api")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `& ".venv\Scripts\python.exe" -m pytest tests/test_ai_features.py -q`
Expected: PASS (2 tests).

- [ ] **Step 5: Import smoke + wiring regression**

Run: `& ".venv\Scripts\python.exe" -c "import app"` then `& ".venv\Scripts\python.exe" -m pytest tests/test_investigate_route.py tests/test_ai_chat.py -q`
Expected: smoke exits 0 (webhook-secret warning only); route tests PASS (no route-order interference).

- [ ] **Step 6: Commit**

```powershell
git add backend/routes/ai_features.py backend/tests/test_ai_features.py backend/app.py
git commit -m "feat: AI features discovery endpoint"
```

---

