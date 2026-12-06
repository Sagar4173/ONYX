9a465ea Phase 4 T8: real-data IsolationForest with activation gate + /api/ml endpoints
 backend/app.py                                     |   2 +
 backend/routes/ml.py                               |  70 +++++
 backend/services/ai/ml_anomaly_detection_engine.py | 289 ++++++++++++---------
 backend/tests/test_ml_engine.py                    | 279 ++++++++++++++++++++
 backend/tests/test_ml_routes.py                    | 163 ++++++++++++
 5 files changed, 683 insertions(+), 120 deletions(-)
diff --git a/backend/app.py b/backend/app.py
index 23540db..73b46be 100644
--- a/backend/app.py
+++ b/backend/app.py
@@ -55,20 +55,21 @@ from routes.finding_labels import router as finding_labels_router
 from routes.analytics import router as analytics_router
 from routes.reports import router as reports_router
 from routes.scanners import router as scanners_router
 from routes.security import router as security_router
 from routes.stats import router as stats_router
 from routes.users import router as users_router
 from routes.webhook import router as webhook_router
 from routes.triage import router as triage_router
 from routes.schedules import router as schedules_router
 from routes.secret_history import router as secret_history_router
+from routes.ml import router as ml_router
 
 # Import WebSocket manager for real-time notifications
 from services.notifications.websocket_manager import ws_manager
 
 # Import centralized service registry
 from services.service_registry import ServiceRegistry
 
 # Import scheduler service for lifespan management
 from services.scheduling.scheduler_service import ScanSchedulerService
 
@@ -204,20 +205,21 @@ app.include_router(enterprise_security_router, prefix="/api")
 app.include_router(auto_fix_router, prefix="/api")
 app.include_router(finding_labels_router, prefix="/api")
 app.include_router(ai_chat_router, prefix="/api")
 app.include_router(ai_investigate_router, prefix="/api")
 app.include_router(analytics_router, prefix="/api")
 app.include_router(scanners_router, prefix="/api")
 app.include_router(stats_router, prefix="/api")
 app.include_router(triage_router, prefix="/api")
 app.include_router(schedules_router, prefix="/api")
 app.include_router(secret_history_router, prefix="/api")
+app.include_router(ml_router, prefix="/api")
 
 # Add trailing slash redirect middleware
 from fastapi.responses import RedirectResponse
 
 
 @app.middleware("http")
 async def redirect_trailing_slash(request: Request, call_next):
     """Handle trailing slash redirects properly"""
     url = str(request.url)
     path = request.url.path
diff --git a/backend/routes/ml.py b/backend/routes/ml.py
new file mode 100644
index 0000000..30a2b3e
--- /dev/null
+++ b/backend/routes/ml.py
@@ -0,0 +1,70 @@
+"""ML triage endpoints (Phase 4, spec 5.1 P4). Operator-driven; no scan-path coupling."""
+import logging
+
+from fastapi import APIRouter, Depends, HTTPException
+
+from config import settings
+from models.user import User, UserRole
+from routes.dependencies import get_current_user
+from services.ai.ml_anomaly_detection_engine import get_ml_engine
+
+logger = logging.getLogger(__name__)
+
+router = APIRouter(prefix="/ml", tags=["ML"])
+
+
+def _sklearn_available() -> bool:
+    try:
+        import sklearn  # noqa: F401
+        return True
+    except ImportError:
+        return False
+
+
+@router.get("/status")
+async def ml_status(user: User = Depends(get_current_user)):
+    engine = get_ml_engine()
+    active = engine.models.get("anomaly_detector")
+    return {
+        "isolation_forest_enabled": settings.ml_isolation_forest_enabled,
+        "min_training_scans": settings.ml_min_training_scans,
+        "training_window_days": settings.ml_training_window_days,
+        "model_trained": active is not None,
+        "sklearn_available": _sklearn_available(),
+        "active_model": (
+            {
+                "model_id": active["metrics"].model_id,
+                "training_data_size": active["metrics"].training_data_size,
+                "anomaly_rate": active["metrics"].anomaly_rate,
+                "last_trained": active["metrics"].last_trained,
+            }
+            if active
+            else None
+        ),
+    }
+
+
+@router.post("/train")
+async def ml_train(user: User = Depends(get_current_user)):
+    if user.role != UserRole.ADMIN:
+        raise HTTPException(status_code=403, detail="Admin access required")
+    if not settings.ml_isolation_forest_enabled:
+        raise HTTPException(status_code=409, detail="IsolationForest is disabled (ML_ISOLATION_FOREST_ENABLED=false)")
+    metrics = await get_ml_engine().train_anomaly_model()
+    if metrics is None:
+        raise HTTPException(status_code=409, detail="Training skipped: insufficient scan history or sklearn unavailable")
+    return {
+        "model_id": metrics.model_id,
+        "training_data_size": metrics.training_data_size,
+        "anomaly_rate": metrics.anomaly_rate,
+        "score_mean": metrics.score_mean,
+        "score_std": metrics.score_std,
+        "last_trained": metrics.last_trained,
+    }
+
+
+@router.get("/anomalies")
+async def ml_anomalies(user: User = Depends(get_current_user)):
+    if user.role != UserRole.ADMIN:
+        raise HTTPException(status_code=403, detail="Admin access required")
+    return await get_ml_engine().get_anomaly_dashboard()
diff --git a/backend/services/ai/ml_anomaly_detection_engine.py b/backend/services/ai/ml_anomaly_detection_engine.py
index 2afd1c6..f904d05 100644
--- a/backend/services/ai/ml_anomaly_detection_engine.py
+++ b/backend/services/ai/ml_anomaly_detection_engine.py
@@ -11,21 +11,21 @@ Date: August 2025
 
 import json
 import logging
 import pickle
 import sqlite3
 import statistics
 from collections import Counter
 from dataclasses import dataclass
 from datetime import datetime, timedelta
 from pathlib import Path
-from typing import Any, Dict, List, Tuple
+from typing import Any, Dict, List, Optional, Tuple
 
 import numpy as np
 
 from utils.datetime_utils import utc_now
 
 # Configure logger (logging.basicConfig is called in app.py)
 logger = logging.getLogger(__name__)
 
 @dataclass
 class FindingPattern:
@@ -49,28 +49,27 @@ class AnomalyAlert:
     description: str
     current_value: float
     baseline_value: float
     deviation_percentage: float
     confidence_score: float
     timestamp: str
     recommended_actions: List[str]
 
 @dataclass
 class MLModelMetrics:
-    """ML model performance metrics"""
+    """Honest IsolationForest training metrics (no invented precision/recall)."""
     model_id: str
     model_type: str
     training_data_size: int
-    accuracy: float
-    precision: float
-    recall: float
-    f1_score: float
+    anomaly_rate: float          # fraction of training scans flagged -1
+    score_mean: float            # mean decision_function over training data
+    score_std: float
     last_trained: str
     feature_importance: Dict[str, float]
 
 class MLAnomalyDetectionEngine:
     """Machine learning anomaly detection for security findings"""
     
     def __init__(self, db_path: str = "ml_anomaly_detection.db",
                  models_path: str = "ml_models"):
         self.db_path = db_path
         self.models_path = Path(models_path)
@@ -134,20 +133,27 @@ class MLAnomalyDetectionEngine:
                 precision_score REAL,
                 recall_score REAL,
                 f1_score REAL,
                 last_trained TEXT,
                 feature_importance_json TEXT,
                 model_file_path TEXT,
                 status TEXT DEFAULT 'active'
             )
         ''')
         
+        # Legacy-safe: databases created before honest metrics lack these columns.
+        for col, col_type in (("anomaly_rate", "REAL"), ("score_mean", "REAL"), ("score_std", "REAL")):
+            try:
+                cursor.execute(f"ALTER TABLE ml_models ADD COLUMN {col} {col_type}")
+            except sqlite3.OperationalError:
+                pass  # column already exists
+
         # Historical features table for training
         cursor.execute('''
             CREATE TABLE IF NOT EXISTS historical_features (
                 feature_id TEXT PRIMARY KEY,
                 date_period TEXT,
                 finding_type TEXT,
                 total_findings INTEGER,
                 severity_distribution_json TEXT,
                 cwe_distribution_json TEXT,
                 tool_distribution_json TEXT,
@@ -333,115 +339,129 @@ class MLAnomalyDetectionEngine:
         total_score = 0
         total_count = 0
         
         for severity, count in severity_counts.items():
             weight = weights.get(severity.upper(), 1)
             total_score += weight * count
             total_count += count
         
         return total_score / total_count if total_count > 0 else 0
     
-    async def train_anomaly_model(self, historical_data_days: int = 90) -> MLModelMetrics:
-        """Train anomaly detection model on historical data"""
-        logger.info(f"≡ƒñû Training anomaly detection model on {historical_data_days} days of data")
-        
-        # Collect historical features (simulated for demo)
-        training_features = await self._collect_training_data(historical_data_days)
-        
-        if len(training_features) < 10:
-            logger.warning("ΓÜá∩╕Å Insufficient training data for ML model")
+    async def train_anomaly_model(self, historical_data_days: Optional[int] = None) -> Optional[MLModelMetrics]:
+        """Train IsolationForest on real scan history (activation-gated, spec 5.1 P4)."""
+        from config import settings
+        days = historical_data_days or settings.ml_training_window_days
+
+        if not settings.ml_isolation_forest_enabled:
+            logger.info("IsolationForest training skipped: ML_ISOLATION_FOREST_ENABLED=false")
             return None
-        
-        # Prepare feature matrix
+
+        training_features = await self._collect_training_data(days)
+        if len(training_features) < settings.ml_min_training_scans:
+            logger.warning(
+                "Insufficient scan history for IsolationForest: %d < %d",
+                len(training_features), settings.ml_min_training_scans,
+            )
+            return None
+
         feature_matrix, feature_names = self._prepare_feature_matrix(training_features)
-        
-        # Train isolation forest for anomaly detection
-        from sklearn.ensemble import IsolationForest
-        from sklearn.preprocessing import StandardScaler
-        
-        # Scale features
+
+        try:
+            from sklearn.ensemble import IsolationForest
+            from sklearn.preprocessing import StandardScaler
+        except ImportError as e:
+            logger.error("scikit-learn not installed; cannot train IsolationForest: %s", e)
+            return None
+
         scaler = StandardScaler()
-        scaled_features = scaler.fit_transform(feature_matrix)
-        
-        # Train model
+        scaled = scaler.fit_transform(feature_matrix)
         model = IsolationForest(contamination=0.1, random_state=42)
-        predictions = model.fit_predict(scaled_features)
-        
-        # Calculate metrics (using synthetic labels for demo)
-        normal_count = np.sum(predictions == 1)
-        anomaly_count = np.sum(predictions == -1)
-        
-        # Create model metrics
+        predictions = model.fit_predict(scaled)
+        scores = model.decision_function(scaled)
+
+        anomaly_rate = float((predictions == -1).sum()) / len(predictions)
+        importances = getattr(model, "feature_importances_", None)
+        if importances is None:
+            importances = [0.0] * len(feature_names)
+
         model_id = f"anomaly_model_{utc_now().strftime('%Y%m%d_%H%M%S')}"
         metrics = MLModelMetrics(
             model_id=model_id,
             model_type="IsolationForest",
             training_data_size=len(training_features),
-            accuracy=normal_count / len(predictions),
-            precision=0.85,  # Simulated for demo
-            recall=0.78,     # Simulated for demo
-            f1_score=0.81,   # Simulated for demo
+            anomaly_rate=round(anomaly_rate, 4),
+            score_mean=round(float(scores.mean()), 4),
+            score_std=round(float(scores.std()), 4),
             last_trained=utc_now().isoformat(),
-            feature_importance=dict(zip(feature_names, [0.2, 0.15, 0.13, 0.12, 0.1, 0.3]))
+            feature_importance=dict(zip(feature_names, [round(float(v), 4) for v in importances])),
         )
-        
-        # Save model
+
+        self.models_path.mkdir(parents=True, exist_ok=True)
         model_file = self.models_path / f"{model_id}.pkl"
-        with open(model_file, 'wb') as f:
-            pickle.dump({'model': model, 'scaler': scaler, 'features': feature_names}, f)
-        
-        # Store in database
+        with open(model_file, "wb") as f:
+            pickle.dump({"model": model, "scaler": scaler, "features": feature_names}, f)
+
         await self._store_model_metrics(metrics, str(model_file))
-        
-        # Update active model
-        self.models['anomaly_detector'] = {
-            'model': model,
-            'scaler': scaler,
-            'features': feature_names,
-            'metrics': metrics
+        self.models["anomaly_detector"] = {
+            "model": model, "scaler": scaler, "features": feature_names, "metrics": metrics,
         }
-        
-        logger.info(f"Γ£à Anomaly detection model trained: {anomaly_count} anomalies detected in training data")
+        logger.info(
+            "IsolationForest trained on %d scans (anomaly_rate=%.2f%%)",
+            len(training_features), anomaly_rate * 100,
+        )
         return metrics
     
     async def _collect_training_data(self, days: int) -> List[Dict[str, Any]]:
-        """Collect historical training data (simulated for demo)"""
-        # In a real implementation, this would query actual historical findings
-        # For demo, we'll generate realistic training data
-        
-        training_data = []
-        start_date = utc_now() - timedelta(days=days)
-        
-        for i in range(days):
-            date = start_date + timedelta(days=i)
-            
-            # Simulate varying finding patterns
-            base_findings = 10 + int(5 * np.sin(i * 0.1))  # Seasonal pattern
-            
-            # Add some anomalies
-            if i % 20 == 0:  # Anomaly every 20 days
-                base_findings += 50  # Spike
-            
-            features = {
-                'date_period': date.strftime('%Y-%m-%d'),
-                'total_findings': base_findings,
-                'critical_ratio': 0.1 + 0.05 * np.random.random(),
-                'high_ratio': 0.2 + 0.1 * np.random.random(),
-                'avg_cvss_score': 5.0 + 2.0 * np.random.random(),
-                'unique_cwe_count': 3 + int(2 * np.random.random()),
-                'findings_per_hour': base_findings / 24,
-                'is_anomaly': base_findings > 30  # Label anomalies
-            }
-            
-            training_data.append(features)
-        
-        return training_data
+        """One feature vector per completed scan in the window (REAL data, A10)."""
+        from models.base import ScanStatus
+        from models.report import ScanReport
+
+        cutoff = utc_now() - timedelta(days=days)
+        try:
+            reports = await ScanReport.find(
+                ScanReport.started_at >= cutoff,
+                ScanReport.status == ScanStatus.COMPLETED,
+            ).to_list()
+        except Exception as e:
+            logger.error("Failed to load scan history for ML training: %s", e)
+            return []
+
+        rows: List[Dict[str, Any]] = []
+        for rep in reports:
+            findings = [f for sr in rep.scan_results for f in (sr.findings or [])]
+            total = len(findings)
+            if total == 0:
+                continue
+
+            def _sev(f):
+                s = f.severity.value if hasattr(f.severity, "value") else str(f.severity)
+                return s.lower()
+
+            crit = sum(1 for f in findings if _sev(f) == "critical")
+            high = sum(1 for f in findings if _sev(f) == "high")
+            cvss_vals = [
+                f.cvss_score.base_score
+                for f in findings
+                if f.cvss_score and f.cvss_score.base_score
+            ]
+            cwes = {f.cwe_id for f in findings if f.cwe_id}
+            hours = max((rep.duration_seconds or 3600.0) / 3600.0, 0.1)
+            rows.append({
+                "scan_id": rep.scan_id,
+                "total_findings": total,
+                "critical_ratio": crit / total,
+                "high_ratio": high / total,
+                "avg_cvss_score": (sum(cvss_vals) / len(cvss_vals)) if cvss_vals else 0.0,
+                "unique_cwe_count": len(cwes),
+                "findings_per_hour": total / hours,
+            })
+        return rows
     
     def _prepare_feature_matrix(self, training_data: List[Dict[str, Any]]) -> Tuple[np.ndarray, List[str]]:
         """Prepare feature matrix for ML training"""
         feature_names = [
             'total_findings', 'critical_ratio', 'high_ratio', 
             'avg_cvss_score', 'unique_cwe_count', 'findings_per_hour'
         ]
         
         feature_matrix = []
         for data_point in training_data:
@@ -595,27 +615,27 @@ class MLAnomalyDetectionEngine:
     
     async def _store_model_metrics(self, metrics: MLModelMetrics, model_file_path: str):
         """Store ML model metrics in database"""
         conn = sqlite3.connect(self.db_path)
         cursor = conn.cursor()
         
         cursor.execute('''
             INSERT OR REPLACE INTO ml_models
             (model_id, model_type, training_data_size, accuracy, precision_score,
              recall_score, f1_score, last_trained, feature_importance_json,
-             model_file_path, status)
-            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
+             model_file_path, status, anomaly_rate, score_mean, score_std)
+            VALUES (?, ?, ?, NULL, NULL, NULL, NULL, ?, ?, ?, ?, ?, ?, ?)
         ''', (
             metrics.model_id, metrics.model_type, metrics.training_data_size,
-            metrics.accuracy, metrics.precision, metrics.recall, metrics.f1_score,
             metrics.last_trained, json.dumps(metrics.feature_importance),
-            model_file_path, 'active'
+            model_file_path, 'active',
+            metrics.anomaly_rate, metrics.score_mean, metrics.score_std,
         ))
         
         conn.commit()
         conn.close()
     
     async def _store_anomaly_alert(self, alert: AnomalyAlert):
         """Store anomaly alert in database"""
         conn = sqlite3.connect(self.db_path)
         cursor = conn.cursor()
         
@@ -629,61 +649,90 @@ class MLAnomalyDetectionEngine:
             alert.alert_id, alert.anomaly_type, alert.finding_type, alert.severity,
             alert.description, alert.current_value, alert.baseline_value,
             alert.deviation_percentage, alert.confidence_score, alert.timestamp,
             json.dumps(alert.recommended_actions)
         ))
         
         conn.commit()
         conn.close()
     
     async def get_anomaly_dashboard(self) -> Dict[str, Any]:
-        """Generate anomaly detection dashboard"""
-        conn = sqlite3.connect(self.db_path)
-        cursor = conn.cursor()
-        
-        # Get recent alerts
-        cursor.execute('''
-            SELECT * FROM anomaly_alerts
-            WHERE timestamp > datetime('now', '-7 days')
-            ORDER BY timestamp DESC
-        ''')
-        recent_alerts = cursor.fetchall()
-        
-        # Get alert statistics
-        cursor.execute('''
-            SELECT severity, COUNT(*) FROM anomaly_alerts
-            WHERE timestamp > datetime('now', '-30 days')
-            GROUP BY severity
-        ''')
-        alert_stats = dict(cursor.fetchall())
-        
-        # Get model performance
-        cursor.execute('''
-            SELECT * FROM ml_models WHERE status = 'active'
-            ORDER BY last_trained DESC LIMIT 1
-        ''')
-        active_model = cursor.fetchone()
-        
-        conn.close()
-        
+        """Generate anomaly detection dashboard (degrades on legacy schema)."""
+        conn = None
+        try:
+            conn = sqlite3.connect(self.db_path)
+            cursor = conn.cursor()
+
+            # Get recent alerts
+            cursor.execute('''
+                SELECT * FROM anomaly_alerts
+                WHERE timestamp > datetime('now', '-7 days')
+                ORDER BY timestamp DESC
+            ''')
+            recent_alerts = cursor.fetchall()
+
+            # Get alert statistics
+            cursor.execute('''
+                SELECT severity, COUNT(*) FROM anomaly_alerts
+                WHERE timestamp > datetime('now', '-30 days')
+                GROUP BY severity
+            ''')
+            alert_stats = dict(cursor.fetchall())
+
+            # Get active model (honest metrics columns)
+            cursor.execute('''
+                SELECT model_id, model_type, training_data_size, last_trained,
+                       anomaly_rate, score_mean, score_std
+                FROM ml_models WHERE status = 'active'
+                ORDER BY last_trained DESC LIMIT 1
+            ''')
+            active_model = cursor.fetchone()
+
+            conn.close()
+        except sqlite3.Error as e:
+            logger.error("Anomaly dashboard query failed (legacy schema?): %s", e)
+            if conn is not None:
+                conn.close()
+            return {
+                "recent_alerts": [],
+                "alert_statistics": {},
+                "active_model": None,
+                "error": str(e),
+            }
+
         dashboard = {
             "recent_alerts": [
                 {
                     "alert_id": row[0],
                     "anomaly_type": row[1],
                     "severity": row[3],
                     "description": row[4],
                     "timestamp": row[9]
                 }
                 for row in recent_alerts[:10]
             ],
             "alert_statistics": alert_stats,
             "active_model": {
-                "model_id": active_model[0] if active_model else None,
-                "accuracy": active_model[3] if active_model else None,
-                "last_trained": active_model[7] if active_model else None
+                "model_id": active_model[0],
+                "model_type": active_model[1],
+                "training_data_size": active_model[2],
+                "last_trained": active_model[3],
+                "anomaly_rate": active_model[4],
+                "score_mean": active_model[5],
+                "score_std": active_model[6],
             } if active_model else None,
             "total_recent_alerts": len(recent_alerts),
             "anomaly_detection_status": "active" if 'anomaly_detector' in self.models else "training_required"
         }
         
         return dashboard
+
+
+_engine: Optional[MLAnomalyDetectionEngine] = None
+
+
+def get_ml_engine() -> MLAnomalyDetectionEngine:
+    """Lazy singleton: no sqlite/mkdir side effects until first use."""
+    global _engine
+    if _engine is None:
+        _engine = MLAnomalyDetectionEngine()
+    return _engine
diff --git a/backend/tests/test_ml_engine.py b/backend/tests/test_ml_engine.py
new file mode 100644
index 0000000..b351214
--- /dev/null
+++ b/backend/tests/test_ml_engine.py
@@ -0,0 +1,279 @@
+"""IsolationForest hardening (Phase 4, spec 5.1 P4): activation gate, real data, honest metrics."""
+import sqlite3
+from unittest.mock import AsyncMock, MagicMock
+
+import pytest
+
+from config import settings
+from models.base import CVSSScore, ScanStatus, ScannerType, SeverityLevel
+from models.report import ScanReport, ScanResult, VulnerabilityFinding
+from services.ai.ml_anomaly_detection_engine import (
+    MLAnomalyDetectionEngine,
+    MLModelMetrics,
+)
+
+FEATURE_KEYS = {
+    "total_findings",
+    "critical_ratio",
+    "high_ratio",
+    "avg_cvss_score",
+    "unique_cwe_count",
+    "findings_per_hour",
+}
+
+
+@pytest.fixture
+def engine(tmp_path):
+    return MLAnomalyDetectionEngine(
+        db_path=str(tmp_path / "ml.db"), models_path=str(tmp_path / "models")
+    )
+
+
+def _rows(n):
+    rows = []
+    for i in range(n):
+        rows.append({
+            "scan_id": f"scan-{i}",
+            "total_findings": 20 if i != n - 1 else 120,  # last row = outlier
+            "critical_ratio": 0.1,
+            "high_ratio": 0.2,
+            "avg_cvss_score": 5.5,
+            "unique_cwe_count": 4,
+            "findings_per_hour": 1.5 if i != n - 1 else 12.0,
+        })
+    return rows
+
+
+def _train_settings(monkeypatch, enabled=True, min_scans=10):
+    monkeypatch.setattr(settings, "ml_isolation_forest_enabled", enabled)
+    monkeypatch.setattr(settings, "ml_min_training_scans", min_scans)
+
+
+async def test_train_refuses_when_disabled(engine, monkeypatch):
+    monkeypatch.setattr(settings, "ml_isolation_forest_enabled", False)
+    collect = AsyncMock(return_value=_rows(40))
+    monkeypatch.setattr(engine, "_collect_training_data", collect)
+
+    assert await engine.train_anomaly_model() is None
+    collect.assert_not_awaited()
+    assert engine.models == {}
+
+
+async def test_train_refuses_below_min_scans(engine, monkeypatch):
+    _train_settings(monkeypatch, min_scans=30)
+    monkeypatch.setattr(engine, "_collect_training_data", AsyncMock(return_value=_rows(5)))
+
+    assert await engine.train_anomaly_model() is None
+    assert engine.models == {}
+
+
+async def test_train_happy_path_honest_metrics(engine, monkeypatch):
+    _train_settings(monkeypatch, min_scans=10)
+    monkeypatch.setattr(engine, "_collect_training_data", AsyncMock(return_value=_rows(40)))
+
+    metrics = await engine.train_anomaly_model()
+
+    assert isinstance(metrics, MLModelMetrics)
+    # Fake demo metrics are gone entirely.
+    for fake in ("accuracy", "precision", "recall", "f1_score"):
+        assert not hasattr(metrics, fake)
+    assert metrics.model_type == "IsolationForest"
+    assert metrics.training_data_size == 40
+    assert 0.0 < metrics.anomaly_rate <= 0.5
+    assert isinstance(metrics.score_mean, float)
+    assert isinstance(metrics.score_std, float)
+    assert set(metrics.feature_importance) == FEATURE_KEYS
+    assert metrics.last_trained
+
+    assert "anomaly_detector" in engine.models
+    entry = engine.models["anomaly_detector"]
+    assert entry["features"] == [
+        "total_findings", "critical_ratio", "high_ratio",
+        "avg_cvss_score", "unique_cwe_count", "findings_per_hour",
+    ]
+    assert entry["model"] is not None
+    assert entry["scaler"] is not None
+    assert (engine.models_path / f"{metrics.model_id}.pkl").exists()
+
+    # Balanced insert: legacy metric columns stay NULL, honest columns populated.
+    conn = sqlite3.connect(engine.db_path)
+    row = conn.execute(
+        "SELECT accuracy, precision_score, recall_score, f1_score, "
+        "training_data_size, anomaly_rate, score_mean, score_std, status "
+        "FROM ml_models WHERE model_id = ?",
+        (metrics.model_id,),
+    ).fetchone()
+    conn.close()
+    assert row[:4] == (None, None, None, None)
+    assert row[4] == 40
+    assert row[5] == pytest.approx(metrics.anomaly_rate)
+    assert row[6] == pytest.approx(metrics.score_mean)
+    assert row[7] == pytest.approx(metrics.score_std)
+    assert row[8] == "active"
+
+
+class _FieldExpr:
+    """Offline stand-in for Beanie query expressions (class attr access)."""
+
+    def __ge__(self, other) -> bool:
+        return True
+
+    def __eq__(self, other) -> bool:
+        return True
+
+
+def _finding(finding_id, severity, cwe_id, base_score):
+    return VulnerabilityFinding(
+        id=finding_id,
+        scanner=ScannerType.SEMGREP,
+        rule_id="rule-1",
+        title="Issue",
+        description="Issue description",
+        severity=severity,
+        file_path="app.py",
+        cwe_id=cwe_id,
+        cvss_score=CVSSScore(base_score=base_score),
+    )
+
+
+async def test_collect_training_data_uses_mongo(engine, monkeypatch):
+    from datetime import datetime, timedelta, timezone
+
+    report_a = ScanReport.model_construct(
+        project_name="test-project",
+        user_id="user-test-123",
+        scan_id="scan-a",
+        status=ScanStatus.COMPLETED,
+        started_at=datetime.now(timezone.utc) - timedelta(days=1),
+        duration_seconds=3600.0,
+        scan_results=[
+            ScanResult(
+                scanner=ScannerType.SEMGREP,
+                status=ScanStatus.COMPLETED,
+                findings=[
+                    _finding("f-1", SeverityLevel.HIGH, "89", 7.5),
+                    _finding("f-2", SeverityLevel.CRITICAL, "79", 9.8),
+                ],
+            )
+        ],
+        total_findings=2,
+    )
+    report_empty = ScanReport.model_construct(
+        project_name="test-project",
+        user_id="user-test-123",
+        scan_id="scan-empty",
+        status=ScanStatus.COMPLETED,
+        started_at=datetime.now(timezone.utc) - timedelta(days=2),
+        duration_seconds=600.0,
+        scan_results=[
+            ScanResult(scanner=ScannerType.SEMGREP, status=ScanStatus.COMPLETED, findings=[])
+        ],
+        total_findings=0,
+    )
+
+    stub = MagicMock()
+    stub.to_list = AsyncMock(return_value=[report_a, report_empty])
+    find_mock = MagicMock(return_value=stub)
+
+    # Beanie is not initialized offline: class-level query operands and find()
+    # are replaced with offline stand-ins.
+    monkeypatch.setattr(ScanReport, "started_at", _FieldExpr(), raising=False)
+    monkeypatch.setattr(ScanReport, "status", _FieldExpr(), raising=False)
+    monkeypatch.setattr(ScanReport, "find", find_mock, raising=False)
+
+    rows = await engine._collect_training_data(90)
+
+    find_mock.assert_called_once()
+    stub.to_list.assert_awaited_once()
+
+    assert len(rows) == 1  # empty scan skipped
+    row = rows[0]
+    assert set(row) == FEATURE_KEYS | {"scan_id"}
+    assert row["scan_id"] == "scan-a"
+    assert row["total_findings"] == 2
+    assert row["critical_ratio"] == pytest.approx(0.5)
+    assert row["high_ratio"] == pytest.approx(0.5)
+    assert row["avg_cvss_score"] == pytest.approx(8.65)
+    assert row["unique_cwe_count"] == 2
+    assert row["findings_per_hour"] == pytest.approx(2.0)
+
+
+async def test_collect_training_data_returns_empty_on_query_error(engine, monkeypatch):
+    monkeypatch.setattr(ScanReport, "started_at", _FieldExpr(), raising=False)
+    monkeypatch.setattr(ScanReport, "status", _FieldExpr(), raising=False)
+    monkeypatch.setattr(ScanReport, "find", MagicMock(side_effect=RuntimeError("no db")), raising=False)
+
+    assert await engine._collect_training_data(90) == []
+
+
+async def test_detect_ml_alerts_on_outlier(engine, monkeypatch):
+    _train_settings(monkeypatch, min_scans=10)
+    monkeypatch.setattr(engine, "_collect_training_data", AsyncMock(return_value=_rows(40)))
+    metrics = await engine.train_anomaly_model()
+    assert metrics is not None
+
+    outlier = {
+        "total_findings": 400,
+        "critical_ratio": 0.1,
+        "high_ratio": 0.2,
+        "avg_cvss_score": 5.5,
+        "unique_cwe_count": 4,
+        "findings_per_hour": 80.0,
+    }
+    alerts = await engine._detect_ml_based_anomalies(outlier)
+
+    assert isinstance(alerts, list)
+    assert len(alerts) >= 1
+    assert alerts[0].anomaly_type == "ml_detected"
+    assert alerts[0].confidence_score > 0
+
+
+def test_init_database_adds_and_survives_new_columns(tmp_path):
+    db = tmp_path / "legacy.db"
+    conn = sqlite3.connect(db)
+    conn.execute(
+        """
+        CREATE TABLE ml_models (
+            model_id TEXT PRIMARY KEY,
+            model_type TEXT NOT NULL,
+            training_data_size INTEGER,
+            accuracy REAL,
+            precision_score REAL,
+            recall_score REAL,
+            f1_score REAL,
+            last_trained TEXT,
+            feature_importance_json TEXT,
+            model_file_path TEXT,
+            status TEXT DEFAULT 'active'
+        )
+        """
+    )
+    conn.commit()
+    conn.close()
+
+    # First init ALTERs a legacy table; second init must swallow "duplicate column".
+    for _ in range(2):
+        MLAnomalyDetectionEngine(db_path=str(db), models_path=str(tmp_path / "models"))
+
+    conn = sqlite3.connect(db)
+    cols = {row[1] for row in conn.execute("PRAGMA table_info(ml_models)")}
+    conn.close()
+    assert {"anomaly_rate", "score_mean", "score_std"} <= cols
+
+
+async def test_dashboard_degrades_on_missing_new_columns(engine):
+    conn = sqlite3.connect(engine.db_path)
+    conn.execute("DROP TABLE ml_models")
+    conn.execute(
+        "CREATE TABLE ml_models (model_id TEXT, model_type TEXT, "
+        "training_data_size INTEGER, last_trained TEXT, status TEXT)"
+    )
+    conn.commit()
+    conn.close()
+
+    dashboard = await engine.get_anomaly_dashboard()
+
+    assert dashboard["recent_alerts"] == []
+    assert dashboard["alert_statistics"] == {}
+    assert dashboard["active_model"] is None
+    assert "error" in dashboard
diff --git a/backend/tests/test_ml_routes.py b/backend/tests/test_ml_routes.py
new file mode 100644
index 0000000..4c53bb7
--- /dev/null
+++ b/backend/tests/test_ml_routes.py
@@ -0,0 +1,163 @@
+"""ML triage endpoints (/api/ml, Phase 4 spec 5.1 P4)."""
+from unittest.mock import AsyncMock, MagicMock
+
+import pytest
+from fastapi.testclient import TestClient
+
+from app import app
+from config import settings
+from models.user import User, UserRole
+from routes.dependencies import get_current_user
+from services.ai.ml_anomaly_detection_engine import MLModelMetrics
+
+FEATURE_KEYS = [
+    "total_findings", "critical_ratio", "high_ratio",
+    "avg_cvss_score", "unique_cwe_count", "findings_per_hour",
+]
+
+
+def _make_mock_user(role=UserRole.DEVELOPER):
+    user = MagicMock(spec=User)
+    user.id = "user-test-123"
+    user.user_id = "user-test-123"
+    user.email = "test@example.com"
+    user.role = role
+    return user
+
+
+def _setup_client(mock_user=None):
+    app.dependency_overrides.clear()
+    if mock_user is None:
+        mock_user = _make_mock_user()
+
+    async def _override():
+        return mock_user
+
+    app.dependency_overrides[get_current_user] = _override
+    return TestClient(app)
+
+
+@pytest.fixture(autouse=True)
+def _clear_overrides():
+    yield
+    app.dependency_overrides.clear()
+
+
+def _metrics():
+    return MLModelMetrics(
+        model_id="anomaly_model_20260101_000000",
+        model_type="IsolationForest",
+        training_data_size=40,
+        anomaly_rate=0.1,
+        score_mean=0.0123,
+        score_std=0.0456,
+        last_trained="2026-01-01T00:00:00+00:00",
+        feature_importance={name: 0.0 for name in FEATURE_KEYS},
+    )
+
+
+def _stub_engine(monkeypatch, metrics=None, dashboard=None):
+    stub = MagicMock()
+    stub.models = {}
+    stub.train_anomaly_model = AsyncMock(return_value=metrics)
+    stub.get_anomaly_dashboard = AsyncMock(
+        return_value=dashboard
+        if dashboard is not None
+        else {"recent_alerts": [], "alert_statistics": {}, "active_model": None}
+    )
+    monkeypatch.setattr("routes.ml.get_ml_engine", lambda: stub)
+    return stub
+
+
+class TestMLRoutes:
+    def test_status_ok(self, monkeypatch):
+        monkeypatch.setattr(settings, "ml_isolation_forest_enabled", False)
+        _stub_engine(monkeypatch)
+        client = _setup_client(_make_mock_user(UserRole.DEVELOPER))
+
+        resp = client.get("/api/ml/status")
+
+        assert resp.status_code == 200
+        data = resp.json()
+        assert data["isolation_forest_enabled"] is False
+        assert data["sklearn_available"] is True
+        assert data["model_trained"] is False
+        assert data["active_model"] is None
+        assert data["min_training_scans"] == settings.ml_min_training_scans
+        assert data["training_window_days"] == settings.ml_training_window_days
+
+    def test_train_requires_admin(self, monkeypatch):
+        stub = _stub_engine(monkeypatch, metrics=_metrics())
+        client = _setup_client(_make_mock_user(UserRole.DEVELOPER))
+
+        resp = client.post("/api/ml/train")
+
+        assert resp.status_code == 403
+        assert resp.json()["detail"] == "Admin access required"
+        stub.train_anomaly_model.assert_not_awaited()
+
+    def test_train_409_when_disabled(self, monkeypatch):
+        monkeypatch.setattr(settings, "ml_isolation_forest_enabled", False)
+        stub = _stub_engine(monkeypatch, metrics=_metrics())
+        client = _setup_client(_make_mock_user(UserRole.ADMIN))
+
+        resp = client.post("/api/ml/train")
+
+        assert resp.status_code == 409
+        assert "disabled" in resp.json()["detail"]
+        stub.train_anomaly_model.assert_not_awaited()
+
+    def test_train_409_when_gate_unmet(self, monkeypatch):
+        monkeypatch.setattr(settings, "ml_isolation_forest_enabled", True)
+        stub = _stub_engine(monkeypatch, metrics=None)
+        client = _setup_client(_make_mock_user(UserRole.ADMIN))
+
+        resp = client.post("/api/ml/train")
+
+        assert resp.status_code == 409
+        assert "insufficient scan history" in resp.json()["detail"]
+        stub.train_anomaly_model.assert_awaited_once()
+
+    def test_train_ok_when_gate_passes(self, monkeypatch):
+        monkeypatch.setattr(settings, "ml_isolation_forest_enabled", True)
+        stub = _stub_engine(monkeypatch, metrics=_metrics())
+        client = _setup_client(_make_mock_user(UserRole.ADMIN))
+
+        resp = client.post("/api/ml/train")
+
+        assert resp.status_code == 200
+        data = resp.json()
+        assert data["model_id"] == "anomaly_model_20260101_000000"
+        assert data["training_data_size"] == 40
+        assert data["anomaly_rate"] == 0.1
+        assert data["score_mean"] == 0.0123
+        assert data["score_std"] == 0.0456
+        assert data["last_trained"] == "2026-01-01T00:00:00+00:00"
+        stub.train_anomaly_model.assert_awaited_once()
+
+    def test_anomalies_requires_admin(self, monkeypatch):
+        stub = _stub_engine(monkeypatch)
+        client = _setup_client(_make_mock_user(UserRole.DEVELOPER))
+
+        resp = client.get("/api/ml/anomalies")
+
+        assert resp.status_code == 403
+        assert resp.json()["detail"] == "Admin access required"
+        stub.get_anomaly_dashboard.assert_not_awaited()
+
+    def test_anomalies_ok_for_admin(self, monkeypatch):
+        dashboard = {
+            "recent_alerts": [],
+            "alert_statistics": {"HIGH": 2},
+            "active_model": None,
+            "total_recent_alerts": 0,
+            "anomaly_detection_status": "training_required",
+        }
+        stub = _stub_engine(monkeypatch, dashboard=dashboard)
+        client = _setup_client(_make_mock_user(UserRole.ADMIN))
+
+        resp = client.get("/api/ml/anomalies")
+
+        assert resp.status_code == 200
+        assert resp.json() == dashboard
+        stub.get_anomaly_dashboard.assert_awaited_once()
