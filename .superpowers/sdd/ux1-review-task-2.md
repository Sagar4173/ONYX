## Commits
e299650 feat: AI features discovery endpoint

## Diff stat
 backend/app.py                    |  2 ++
 backend/routes/ai_features.py     | 20 ++++++++++++++
 backend/tests/test_ai_features.py | 57 +++++++++++++++++++++++++++++++++++++++
 3 files changed, 79 insertions(+)

## Full diff (U10)
diff --git a/backend/app.py b/backend/app.py
index 73b46be..d777405 100644
--- a/backend/app.py
+++ b/backend/app.py
@@ -43,20 +43,21 @@ from routes.advanced_scanning import router as advanced_scanning_router
 from routes.advanced_security import router as advanced_security_router  # Consolidated security routes
 from routes.auth import router as auth_router
 from routes.compliance import router as compliance_router
 from routes.enterprise import router as enterprise_router
 from routes.enterprise_security import router as enterprise_security_router
 from routes.projects import router as projects_router
 
 # Import route modules
 from routes.ai_chat import router as ai_chat_router
 from routes.ai_investigate import router as ai_investigate_router
+from routes.ai_features import router as ai_features_router
 from routes.auto_fix import router as auto_fix_router
 from routes.finding_labels import router as finding_labels_router
 from routes.analytics import router as analytics_router
 from routes.reports import router as reports_router
 from routes.scanners import router as scanners_router
 from routes.security import router as security_router
 from routes.stats import router as stats_router
 from routes.users import router as users_router
 from routes.webhook import router as webhook_router
 from routes.triage import router as triage_router
@@ -199,20 +200,21 @@ app.include_router(advanced_scanning_router, prefix="/api")
 # Compliance and Enterprise routes
 app.include_router(compliance_router, prefix="/api")
 app.include_router(enterprise_router, prefix="/api")
 app.include_router(enterprise_security_router, prefix="/api")
 
 # Analytics, scanners, stats
 app.include_router(auto_fix_router, prefix="/api")
 app.include_router(finding_labels_router, prefix="/api")
 app.include_router(ai_chat_router, prefix="/api")
 app.include_router(ai_investigate_router, prefix="/api")
+app.include_router(ai_features_router, prefix="/api")
 app.include_router(analytics_router, prefix="/api")
 app.include_router(scanners_router, prefix="/api")
 app.include_router(stats_router, prefix="/api")
 app.include_router(triage_router, prefix="/api")
 app.include_router(schedules_router, prefix="/api")
 app.include_router(secret_history_router, prefix="/api")
 app.include_router(ml_router, prefix="/api")
 
 # Add trailing slash redirect middleware
 from fastapi.responses import RedirectResponse
diff --git a/backend/routes/ai_features.py b/backend/routes/ai_features.py
new file mode 100644
index 0000000..c270f2a
--- /dev/null
+++ b/backend/routes/ai_features.py
@@ -0,0 +1,20 @@
+"""AI feature-flag/config discovery for the frontend (UX Track, spec Phase 0)."""
+from fastapi import APIRouter, Depends
+
+from config import settings
+from models.user import User
+from routes.dependencies import get_current_user
+
+router = APIRouter(prefix="/ai", tags=["AI Features"])
+
+
+@router.get("/features")
+async def ai_features(user: User = Depends(get_current_user)) -> dict:
+    return {
+        "investigate_agent_enabled": settings.investigate_agent_enabled,
+        "ml_isolation_forest_enabled": settings.ml_isolation_forest_enabled,
+        "ml_min_training_scans": settings.ml_min_training_scans,
+        "ml_training_window_days": settings.ml_training_window_days,
+        "auto_fix_requires_approval": settings.auto_fix_requires_approval,
+        "ai_rate_limit_rpd": settings.ai_rate_limit_rpd,
+    }
diff --git a/backend/tests/test_ai_features.py b/backend/tests/test_ai_features.py
new file mode 100644
index 0000000..d3a0e77
--- /dev/null
+++ b/backend/tests/test_ai_features.py
@@ -0,0 +1,57 @@
+"""AI feature-flag discovery endpoint (UX Track Phase 0)."""
+from unittest.mock import MagicMock
+
+from fastapi.testclient import TestClient
+
+from app import app
+from config import settings
+from models.user import User, UserRole
+from routes.dependencies import get_current_user
+
+
+def _setup_client(role=UserRole.DEVELOPER):
+    app.dependency_overrides.clear()
+    user = MagicMock(spec=User)
+    user.id = "user-test-123"
+    user.user_id = "user-test-123"
+    user.email = "test@example.com"
+    user.role = role
+
+    async def _override():
+        return user
+
+    app.dependency_overrides[get_current_user] = _override
+    return TestClient(app)
+
+
+def test_features_returns_contract():
+    client = _setup_client()
+    try:
+        resp = client.get("/api/ai/features")
+        assert resp.status_code == 200
+        data = resp.json()
+        assert set(data) == {
+            "investigate_agent_enabled",
+            "ml_isolation_forest_enabled",
+            "ml_min_training_scans",
+            "ml_training_window_days",
+            "auto_fix_requires_approval",
+            "ai_rate_limit_rpd",
+        }
+        assert data["investigate_agent_enabled"] == settings.investigate_agent_enabled
+        assert data["ml_isolation_forest_enabled"] == settings.ml_isolation_forest_enabled
+        assert data["ml_min_training_scans"] == settings.ml_min_training_scans
+        assert data["ml_training_window_days"] == settings.ml_training_window_days
+        assert data["auto_fix_requires_approval"] == settings.auto_fix_requires_approval
+        assert data["ai_rate_limit_rpd"] == settings.ai_rate_limit_rpd
+    finally:
+        app.dependency_overrides.clear()
+
+
+def test_features_requires_auth():
+    app.dependency_overrides.clear()
+    try:
+        resp = TestClient(app).get("/api/ai/features")
+        assert resp.status_code == 401
+    finally:
+        app.dependency_overrides.clear()
