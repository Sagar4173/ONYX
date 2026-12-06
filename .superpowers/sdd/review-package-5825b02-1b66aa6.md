1b66aa6 Phase 4 T2: finding triage_label schema + label API + report-detail exposure
 backend/app.py                       |   2 +
 backend/models/report.py             |   6 +-
 backend/routes/finding_labels.py     |  62 ++++++++++++
 backend/routes/reports/detail.py     |   1 +
 backend/tests/test_finding_labels.py | 188 +++++++++++++++++++++++++++++++++++
 5 files changed, 258 insertions(+), 1 deletion(-)
diff --git a/backend/app.py b/backend/app.py
index 3a61425..c94e151 100644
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
 from routes.auto_fix import router as auto_fix_router
+from routes.finding_labels import router as finding_labels_router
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
@@ -193,20 +194,21 @@ app.include_router(security_router, prefix="/api")
 app.include_router(advanced_security_router, prefix="/api")
 app.include_router(advanced_scanning_router, prefix="/api")
 
 # Compliance and Enterprise routes
 app.include_router(compliance_router, prefix="/api")
 app.include_router(enterprise_router, prefix="/api")
 app.include_router(enterprise_security_router, prefix="/api")
 
 # Analytics, scanners, stats
 app.include_router(auto_fix_router, prefix="/api")
+app.include_router(finding_labels_router, prefix="/api")
 app.include_router(ai_chat_router, prefix="/api")
 app.include_router(analytics_router, prefix="/api")
 app.include_router(scanners_router, prefix="/api")
 app.include_router(stats_router, prefix="/api")
 app.include_router(triage_router, prefix="/api")
 app.include_router(schedules_router, prefix="/api")
 app.include_router(secret_history_router, prefix="/api")
 
 # Add trailing slash redirect middleware
 from fastapi.responses import RedirectResponse
diff --git a/backend/models/report.py b/backend/models/report.py
index 3ae752b..25d4daa 100644
--- a/backend/models/report.py
+++ b/backend/models/report.py
@@ -1,15 +1,15 @@
 """
 MongoDB models for ONYX Platform - Scan Reports and Findings
 """
 from datetime import datetime, timezone
-from typing import Any, Dict, List, Optional
+from typing import Any, Dict, List, Literal, Optional
 
 from beanie import Document
 from pydantic import BaseModel, ConfigDict, Field
 
 # Import shared enums and base models from the single source of truth
 from .base import (
     BusinessImpact,
     ComplianceFramework,
     ComplianceMapping,
     ComplianceStatus,
@@ -74,20 +74,24 @@ class VulnerabilityFinding(BaseModel):
         description="Calculated remediation priority"
     )
     exploitability_score: Optional[float] = Field(
         None, 
         description="Exploitability score (0-10)"
     )
     false_positive_score: Optional[float] = Field(
         None, 
         description="False positive likelihood score (0-1)"
     )
+    triage_label: Optional[Literal["accepted", "false_positive", "dismissed"]] = Field(
+        None,
+        description="Human triage label; None = untriaged (spec 5.1 P4)",
+    )
     remediation: Optional[str] = Field(
         None,
         description="Specific remediation guidance for this vulnerability"
     )
     remediation_code: Optional[str] = Field(
         None,
         description="Secure code example to fix this vulnerability"
     )
     fix_effort: Optional[str] = Field(
         None,
diff --git a/backend/routes/finding_labels.py b/backend/routes/finding_labels.py
new file mode 100644
index 0000000..8575f08
--- /dev/null
+++ b/backend/routes/finding_labels.py
@@ -0,0 +1,62 @@
+"""Per-finding triage labels (spec 5.1 P4; UX-track triage UI backend)."""
+import logging
+from typing import Literal, Optional
+
+from fastapi import APIRouter, Depends, HTTPException
+from pydantic import BaseModel
+
+from models.report import ScanReport
+from models.user import User
+from routes.dependencies import get_current_user
+from routes.reports.report_dependencies import get_accessible_scan_report
+
+logger = logging.getLogger(__name__)
+
+router = APIRouter(prefix="/reports", tags=["Finding Labels"])
+
+TRIAGE_CACHE_KEY = "triage"
+
+
+class LabelRequest(BaseModel):
+    label: Optional[Literal["accepted", "false_positive", "dismissed", "untriaged"]] = None
+
+
+class LabelResponse(BaseModel):
+    scan_id: str
+    finding_id: str
+    triage_label: Optional[str] = None
+
+
+def _find_finding(report: ScanReport, finding_id: str):
+    for scan_result in report.scan_results:
+        for finding in scan_result.findings:
+            if finding.id == finding_id:
+                return finding
+    return None
+
+
+@router.post("/{scan_id}/findings/{finding_id}/label", response_model=LabelResponse)
+async def set_finding_label(
+    scan_id: str,
+    finding_id: str,
+    body: LabelRequest,
+    user: User = Depends(get_current_user),
+):
+    report = await get_accessible_scan_report(scan_id, str(user.id))
+    if not report:
+        raise HTTPException(status_code=404, detail="Scan not found")
+    finding = _find_finding(report, finding_id)
+    if not finding:
+        raise HTTPException(status_code=404, detail="Finding not found")
+
+    new_label = None if body.label in (None, "untriaged") else body.label
+    finding.triage_label = new_label
+
+    # Cached triage was computed without this label - drop it so the next
+    # GET /triage re-ranks with the new signal (A3).
+    metadata = report.metadata if isinstance(report.metadata, dict) else {}
+    if TRIAGE_CACHE_KEY in metadata:
+        report.metadata = {k: v for k, v in metadata.items() if k != TRIAGE_CACHE_KEY}
+    await report.save()
+    logger.info("Finding %s on scan %s labeled %r", finding_id, scan_id, new_label)
+    return LabelResponse(scan_id=scan_id, finding_id=finding_id, triage_label=new_label)
diff --git a/backend/routes/reports/detail.py b/backend/routes/reports/detail.py
index fb69285..94cd024 100644
--- a/backend/routes/reports/detail.py
+++ b/backend/routes/reports/detail.py
@@ -126,20 +126,21 @@ async def get_report(
                             "category": getattr(finding, "category", None),
                             "file_path": getattr(finding, "file_path", "") or (finding.location.file_path if hasattr(finding, "location") and finding.location else ""),
                             "line_number": getattr(finding, "line_start", None) or (finding.location.line_number if hasattr(finding, "location") and finding.location else None),
                             "column_number": getattr(finding, "column_start", None) or (finding.location.column_number if hasattr(finding, "location") and finding.location else None),
                             "code_snippet": getattr(finding, "code_snippet", "") or (finding.location.code_snippet if hasattr(finding, "location") and finding.location else ""),
                             "remediation": getattr(finding, "remediation", None),
                             "cwe_id": getattr(finding, "cwe_id", None),
                             "cve_id": getattr(finding, "cve_id", None),
                             "owasp_category": getattr(finding, "owasp_category", None),
                             "references": getattr(finding, "references", []),
+                            "triage_label": getattr(finding, "triage_label", None),
                         }
                         scanner_data["findings"].append(finding_data)
 
                 response_data["scan_results"].append(scanner_data)
 
         return response_data
 
     except HTTPException:
         raise
     except Exception as e:
diff --git a/backend/tests/test_finding_labels.py b/backend/tests/test_finding_labels.py
new file mode 100644
index 0000000..8279118
--- /dev/null
+++ b/backend/tests/test_finding_labels.py
@@ -0,0 +1,188 @@
+"""Tests for per-finding triage labels (spec 5.1 P4)."""
+from unittest.mock import AsyncMock, MagicMock, patch
+
+import pytest
+from fastapi.testclient import TestClient
+from pydantic import ValidationError
+
+from app import app
+from models.base import ScannerType, ScanStatus, SeverityLevel
+from models.report import GitMetadata, ScanReport, ScanResult, VulnerabilityFinding
+from models.user import User, UserRole
+from routes.dependencies import get_current_user
+
+# Valid ObjectId -> detail route resolves via ScanReport.get (patched in tests).
+SCAN_ID = "64b7f1a2c3d4e5f6a7b8c9d0"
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
+def _make_finding(**overrides):
+    data = dict(
+        id="f-1",
+        scanner=ScannerType.SEMGREP,
+        rule_id="rule-1",
+        title="SQL Injection",
+        description="User input flows into query",
+        severity=SeverityLevel.HIGH,
+        file_path="app.py",
+    )
+    data.update(overrides)
+    return VulnerabilityFinding(**data)
+
+
+def _make_report(finding=None):
+    if finding is None:
+        finding = _make_finding()
+    report = ScanReport.model_construct(
+        project_name="test-project",
+        user_id="user-test-123",
+        scan_id=SCAN_ID,
+        git_metadata=GitMetadata(
+            repository_url="https://github.com/test/repo.git",
+            branch="main",
+            commit_hash="abc123",
+            event_type="push",
+        ),
+        status=ScanStatus.COMPLETED,
+        scan_results=[
+            ScanResult(
+                scanner=ScannerType.SEMGREP,
+                status=ScanStatus.COMPLETED,
+                findings=[finding],
+            )
+        ],
+        metadata={"triage": {"cached": True}},
+        total_findings=1,
+    )
+    object.__setattr__(report, "save", AsyncMock())
+    return report
+
+
+class TestFindingLabelEndpoint:
+    async def test_set_label_persists_and_clears(self, monkeypatch):
+        client = _setup_client()
+        report = _make_report()
+        monkeypatch.setattr(
+            "routes.finding_labels.get_accessible_scan_report",
+            AsyncMock(return_value=report),
+        )
+
+        resp = client.post(
+            f"/api/reports/{SCAN_ID}/findings/f-1/label",
+            json={"label": "false_positive"},
+        )
+
+        assert resp.status_code == 200
+        data = resp.json()
+        assert data["scan_id"] == SCAN_ID
+        assert data["finding_id"] == "f-1"
+        assert data["triage_label"] == "false_positive"
+
+        finding = report.scan_results[0].findings[0]
+        assert finding.triage_label == "false_positive"
+        assert "triage" not in report.metadata
+        report.save.assert_awaited()
+
+        resp2 = client.post(
+            f"/api/reports/{SCAN_ID}/findings/f-1/label",
+            json={"label": "untriaged"},
+        )
+        assert resp2.status_code == 200
+        assert resp2.json()["triage_label"] is None
+        assert finding.triage_label is None
+
+    async def test_label_unknown_finding_404(self, monkeypatch):
+        client = _setup_client()
+        report = _make_report()
+        monkeypatch.setattr(
+            "routes.finding_labels.get_accessible_scan_report",
+            AsyncMock(return_value=report),
+        )
+
+        resp = client.post(
+            f"/api/reports/{SCAN_ID}/findings/nope/label",
+            json={"label": "accepted"},
+        )
+
+        assert resp.status_code == 404
+        assert resp.json()["detail"] == "Finding not found"
+
+    async def test_label_inaccessible_scan_404(self, monkeypatch):
+        client = _setup_client()
+        monkeypatch.setattr(
+            "routes.finding_labels.get_accessible_scan_report",
+            AsyncMock(return_value=None),
+        )
+
+        resp = client.post(
+            f"/api/reports/{SCAN_ID}/findings/f-1/label",
+            json={"label": "accepted"},
+        )
+
+        assert resp.status_code == 404
+        assert resp.json()["detail"] == "Scan not found"
+
+    async def test_label_unauthenticated_401(self):
+        app.dependency_overrides.clear()
+        client = TestClient(app)
+
+        resp = client.post(
+            f"/api/reports/{SCAN_ID}/findings/f-1/label",
+            json={"label": "accepted"},
+        )
+
+        assert resp.status_code == 401
+
+
+class TestReportDetailExposesLabel:
+    async def test_report_detail_includes_label(self):
+        client = _setup_client()
+        report = _make_report(finding=_make_finding(triage_label="accepted"))
+
+        with patch.object(
+            ScanReport, "get", AsyncMock(return_value=report)
+        ), patch(
+            "routes.reports.detail.get_user_project_ids", AsyncMock(return_value=[])
+        ):
+            resp = client.get(f"/api/reports/{SCAN_ID}")
+
+        assert resp.status_code == 200
+        findings = resp.json()["scan_results"][0]["findings"]
+        assert findings[0]["id"] == "f-1"
+        assert "triage_label" in findings[0]
+        assert findings[0]["triage_label"] == "accepted"
+
+
+class TestVulnerabilityFindingTriageLabelSchema:
+    def test_vulnerability_finding_accepts_label(self):
+        f = _make_finding(triage_label="accepted")
+        assert f.triage_label == "accepted"
+
+        with pytest.raises(ValidationError):
+            _make_finding(triage_label="banana")
