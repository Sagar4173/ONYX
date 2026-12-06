a2cb543 Phase 4 T3: labels drive triage ranking (exclusion, accepted FP halving, cache)
 backend/models/triage.py                  |   2 +
 backend/services/triage/triage_service.py |  72 ++++++++++++-------
 backend/tests/test_triage_routes.py       |   2 +
 backend/tests/test_triage_service.py      | 114 ++++++++++++++++++++++++++++++
 4 files changed, 164 insertions(+), 26 deletions(-)
diff --git a/backend/models/triage.py b/backend/models/triage.py
index bcd6f59..16953af 100644
--- a/backend/models/triage.py
+++ b/backend/models/triage.py
@@ -24,21 +24,23 @@ class ScoreBreakdown(BaseModel):
 class RankedFinding(BaseModel):
     finding_id: str
     title: str
     severity: str
     file_path: str
     composite_score: float
     priority: str
     score_breakdown: ScoreBreakdown
     ai_triage_summary: Optional[str] = None
     sla_deadline: Optional[str] = None
+    triage_label: Optional[str] = None
 
 
 class TriageResult(BaseModel):
     scan_id: str
     project_name: str
     total_findings: int
     ranked_findings: list[RankedFinding]
     priority_counts: dict[str, int]
     executive_summary: Optional[str] = None
     business_context: BusinessContext
     generated_at: str
+    excluded_by_label: int = 0
diff --git a/backend/services/triage/triage_service.py b/backend/services/triage/triage_service.py
index af5f1bd..2a8b87c 100644
--- a/backend/services/triage/triage_service.py
+++ b/backend/services/triage/triage_service.py
@@ -91,39 +91,32 @@ class TriageService:
         if not findings:
             result = TriageResult(
                 scan_id=scan_id,
                 project_name=report.project_name or "Unknown",
                 total_findings=0,
                 ranked_findings=[],
                 priority_counts={"immediate": 0, "high": 0, "medium": 0, "low": 0, "informational": 0},
                 business_context=context,
                 generated_at=datetime.now(timezone.utc).isoformat(),
                 executive_summary="No findings to triage.",
+                excluded_by_label=0,
             )
             return result
 
         ranked = []
+        excluded_by_label = 0
         for finding in findings:
-            score, breakdown = self._compute_composite_score(finding, context)
-            priority_label, sla = _get_priority_label(score)
-            ranked.append(
-                RankedFinding(
-                    finding_id=finding.id or "",
-                    title=finding.title or "Untitled finding",
-                    severity=finding.severity.value if hasattr(finding.severity, "value") else str(finding.severity),
-                    file_path=finding.file_path or "",
-                    composite_score=round(score, 1),
-                    priority=priority_label,
-                    score_breakdown=breakdown,
-                    sla_deadline=sla,
-                )
-            )
+            rf = self._build_ranked(finding, context)
+            if rf is None:
+                excluded_by_label += 1
+                continue
+            ranked.append(rf)
 
         ranked.sort(key=lambda rf: (-rf.composite_score, SEVERITY_ORDER.get(rf.severity.lower(), 99)))
 
         await self._generate_ai_triage_summaries(ranked, report)
 
         priority_counts = {"immediate": 0, "high": 0, "medium": 0, "low": 0, "informational": 0}
         for rf in ranked:
             key = rf.priority.lower()
             if key in priority_counts:
                 priority_counts[key] += 1
@@ -135,40 +128,69 @@ class TriageService:
 
         result = TriageResult(
             scan_id=scan_id,
             project_name=report.project_name or "Unknown",
             total_findings=len(findings),
             ranked_findings=ranked,
             priority_counts=priority_counts,
             executive_summary=executive,
             business_context=context,
             generated_at=datetime.now(timezone.utc).isoformat(),
+            excluded_by_label=excluded_by_label,
         )
 
         await self._cache_result(report, result, ch)
         return result
 
+    _LABEL_EXCLUDED = ("false_positive", "dismissed")
+
+    def _build_ranked(
+        self,
+        finding: VulnerabilityFinding,
+        context: BusinessContext,
+        summary: Optional[str] = None,
+    ) -> Optional[RankedFinding]:
+        if getattr(finding, "triage_label", None) in self._LABEL_EXCLUDED:
+            return None
+        score, breakdown = self._compute_composite_score(finding, context)
+        priority_label, sla = _get_priority_label(score)
+        return RankedFinding(
+            finding_id=finding.id or "",
+            title=finding.title or "Untitled finding",
+            severity=finding.severity.value if hasattr(finding.severity, "value") else str(finding.severity),
+            file_path=finding.file_path or "",
+            composite_score=round(score, 1),
+            priority=priority_label,
+            score_breakdown=breakdown,
+            sla_deadline=sla,
+            ai_triage_summary=summary,
+            triage_label=getattr(finding, "triage_label", None),
+        )
+
     def _compute_composite_score(
         self,
         finding: VulnerabilityFinding,
         context: BusinessContext,
     ) -> tuple[float, ScoreBreakdown]:
         sev = _get_severity_score(finding)
         cvss = 0.0
         if finding.cvss_score and finding.cvss_score.base_score:
             cvss = finding.cvss_score.base_score * 10
         exploitable = finding.exploitability_score or 0.0
 
         business_raw = self._compute_business_impact_score(finding, context)
         compliance_raw = 100.0 if self._compute_compliance_risk_score(finding) > 0 else 0.0
         epss_raw = self._compute_epss_score(finding)
         fp_raw = finding.false_positive_score or 0.0
+        if getattr(finding, "triage_label", None) == "accepted":
+            # Human says this is real: trust the scanner's FP odds only half as much.
+            fp_raw *= 0.5
 
         raw = (
             sev * 0.20
             + cvss * 0.15
             + exploitable * 0.15
             + business_raw * 0.20
             + compliance_raw * 0.10
             + epss_raw * 0.10
         ) * (1.0 - fp_raw * 0.10)
 
@@ -324,44 +346,42 @@ class TriageService:
     def _from_cache(
         self,
         report: ScanReport,
         context: BusinessContext,
         cached: dict,
     ) -> TriageResult:
         findings: list[VulnerabilityFinding] = []
         for scan_result in report.scan_results:
             findings.extend(scan_result.findings)
         ranked = []
+        excluded_by_label = 0
+        summaries = cached.get("summaries", {})
         for finding in findings:
-            score, breakdown = self._compute_composite_score(finding, context)
-            priority_label, sla = _get_priority_label(score)
-            rf = RankedFinding(
-                finding_id=finding.id or "",
-                title=finding.title or "Untitled finding",
-                severity=finding.severity.value if hasattr(finding.severity, "value") else str(finding.severity),
-                file_path=finding.file_path or "",
-                composite_score=round(score, 1),
-                priority=priority_label,
-                score_breakdown=breakdown,
-                sla_deadline=sla,
-                ai_triage_summary=cached.get("summaries", {}).get(finding.id),
+            rf = self._build_ranked(
+                finding,
+                context,
+                summary=summaries.get(finding.id),
             )
+            if rf is None:
+                excluded_by_label += 1
+                continue
             ranked.append(rf)
         ranked.sort(key=lambda rf: (-rf.composite_score, SEVERITY_ORDER.get(rf.severity.lower(), 99)))
         priority_counts = {"immediate": 0, "high": 0, "medium": 0, "low": 0, "informational": 0}
         for rf in ranked:
             k = rf.priority.lower()
             if k in priority_counts:
                 priority_counts[k] += 1
         return TriageResult(
             scan_id=report.scan_id,
             project_name=report.project_name or "Unknown",
             total_findings=len(findings),
             ranked_findings=ranked,
             priority_counts=priority_counts,
             executive_summary=cached.get("executive_summary"),
             business_context=context,
             generated_at=cached.get("generated_at", datetime.now(timezone.utc).isoformat()),
+            excluded_by_label=excluded_by_label,
         )
 
 
 triage_service = TriageService()
diff --git a/backend/tests/test_triage_routes.py b/backend/tests/test_triage_routes.py
index 140b8f1..8de6583 100644
--- a/backend/tests/test_triage_routes.py
+++ b/backend/tests/test_triage_routes.py
@@ -56,38 +56,40 @@ class TestGetTriage:
                         business_impact=70, compliance_risk=100, epss=75,
                         false_positive_adjustment=0.1,
                     ),
                     sla_deadline="24h",
                 )
             ],
             priority_counts={"immediate": 1, "high": 0, "medium": 0, "low": 0, "informational": 2},
             business_context=BusinessContext(),
             executive_summary="Triage summary",
             generated_at="2026-07-27T00:00:00",
+            excluded_by_label=2,
         )
 
         with patch(
             "services.triage.triage_service.TriageService.triage_scan",
             AsyncMock(return_value=mock_result),
         ), patch(
             "routes.triage.get_accessible_scan_report",
             AsyncMock(return_value=MagicMock()),
         ):
             resp = client.get("/api/triage/scan-001")
 
         assert resp.status_code == 200
         data = resp.json()
         assert data["scan_id"] == "scan-001"
         assert data["project_name"] == "test-project"
         assert data["total_findings"] == 3
         assert len(data["ranked_findings"]) == 1
         assert data["ranked_findings"][0]["finding_id"] == "f-1"
+        assert data["excluded_by_label"] == 2
 
     def test_get_triage_not_found(self):
         client = _setup_client()
         with patch(
             "services.triage.triage_service.TriageService.triage_scan",
             AsyncMock(return_value=None),
         ), patch(
             "routes.triage.get_accessible_scan_report",
             AsyncMock(return_value=None),
         ):
diff --git a/backend/tests/test_triage_service.py b/backend/tests/test_triage_service.py
index 97f3218..a1d89e3 100644
--- a/backend/tests/test_triage_service.py
+++ b/backend/tests/test_triage_service.py
@@ -1,17 +1,18 @@
 from unittest.mock import AsyncMock, MagicMock, patch
 
 import pytest
 
 from models.triage import BusinessContext
 from services.triage.triage_service import (
     TriageService,
+    _context_hash,
     _get_severity_score,
     _get_priority_label,
     PRIORITY_MAP,
 )
 
 
 @pytest.fixture
 def service():
     return TriageService()
 
@@ -20,40 +21,54 @@ def _make_finding(
     finding_id="f-1",
     severity="critical",
     title="Test finding",
     file_path="src/app.py",
     cvss_base=None,
     exploitability=None,
     false_positive=None,
     cve_id=None,
     compliance_mappings=None,
     business_impact=None,
+    triage_label=None,
 ):
     mock = MagicMock()
     mock.id = finding_id
     mock.severity = MagicMock()
     mock.severity.value = severity
     mock.title = title
     mock.file_path = file_path
     mock.cvss_score = None
     if cvss_base is not None:
         mock.cvss_score = MagicMock()
         mock.cvss_score.base_score = cvss_base
     mock.exploitability_score = exploitability
     mock.false_positive_score = false_positive
     mock.cve_id = cve_id
     mock.compliance_mappings = compliance_mappings or []
     mock.business_impact = business_impact
+    mock.triage_label = triage_label
     mock.metadata = {}
     return mock
 
 
+def _make_report(findings, metadata=None):
+    mock_report = MagicMock()
+    mock_report.scan_id = "scan-001"
+    mock_report.project_name = "test-project"
+    mock_report.total_findings = len(findings)
+    mock_report.metadata = metadata if metadata is not None else {}
+    scan_result = MagicMock()
+    scan_result.findings = findings
+    mock_report.scan_results = [scan_result]
+    return mock_report
+
+
 class TestGetSeverityScore:
     def test_critical_returns_100(self):
         finding = _make_finding(severity="critical")
         assert _get_severity_score(finding) == 100
 
     def test_high_returns_75(self):
         finding = _make_finding(severity="high")
         assert _get_severity_score(finding) == 75
 
     def test_info_returns_5(self):
@@ -284,10 +299,109 @@ class TestComputeEpssScore:
         with patch(
             "services.service_registry.ServiceRegistry.get_vulnerability_manager",
             return_value=mock_vm,
         ):
             score = service._compute_epss_score(finding)
         assert score == 75.0
 
     def test_without_cve_returns_0(self, service):
         finding = _make_finding(cve_id=None)
         assert service._compute_epss_score(finding) == 0.0
+
+
+class TestLabelIntegration:
+    @pytest.mark.asyncio
+    async def test_false_positive_label_excludes_from_ranking(self, service):
+        findings = [
+            _make_finding("f-1", "critical", "Real bug", "a.py", 9.0, 8.0),
+            _make_finding(
+                "f-2", "high", "Noise", "b.py", 7.0, 5.0, triage_label="false_positive"
+            ),
+            _make_finding(
+                "f-3", "medium", "Ignored", "c.py", 5.0, 3.0, triage_label="dismissed"
+            ),
+        ]
+        mock_report = _make_report(findings)
+
+        with (
+            patch.object(service, "_load_scan_report", AsyncMock(return_value=mock_report)),
+            patch.object(service, "_call_ai", AsyncMock(return_value=None)),
+            patch.object(service, "_cache_result", AsyncMock()),
+        ):
+            result = await service.triage_scan("scan-001")
+
+        assert result is not None
+        assert result.total_findings == 3
+        assert len(result.ranked_findings) == 1
+        assert result.ranked_findings[0].finding_id == "f-1"
+        assert result.excluded_by_label == 2
+
+    def test_accepted_label_halves_fp_multiplier(self, service):
+        plain = _make_finding(
+            severity="high", cvss_base=7.0, exploitability=6.0, false_positive=0.8
+        )
+        accepted = _make_finding(
+            severity="high",
+            cvss_base=7.0,
+            exploitability=6.0,
+            false_positive=0.8,
+            triage_label="accepted",
+        )
+        context = BusinessContext(asset_criticality="medium")
+
+        score_plain, bd_plain = service._compute_composite_score(plain, context)
+        score_accepted, bd_accepted = service._compute_composite_score(accepted, context)
+
+        assert bd_plain.false_positive_adjustment == 0.8
+        assert bd_accepted.false_positive_adjustment == 0.4
+        assert score_accepted > score_plain
+
+    @pytest.mark.asyncio
+    async def test_from_cache_applies_same_exclusion(self, service):
+        findings = [
+            _make_finding("f-1", "critical", "Real bug", "a.py", 9.0, 8.0),
+            _make_finding(
+                "f-2", "high", "Noise", "b.py", 7.0, 5.0, triage_label="false_positive"
+            ),
+        ]
+        context = BusinessContext()
+        cached = {
+            "context_hash": _context_hash(context),
+            "summaries": {"f-1": "cached summary"},
+            "executive_summary": "cached exec",
+            "generated_at": "2026-01-01T00:00:00+00:00",
+        }
+        mock_report = _make_report(findings, metadata={"triage": cached})
+
+        with patch.object(
+            service, "_load_scan_report", AsyncMock(return_value=mock_report)
+        ):
+            result = await service.triage_scan("scan-001")
+
+        assert result is not None
+        assert result.total_findings == 2
+        assert len(result.ranked_findings) == 1
+        assert result.ranked_findings[0].finding_id == "f-1"
+        assert result.ranked_findings[0].ai_triage_summary == "cached summary"
+        assert result.excluded_by_label == 1
+        assert result.executive_summary == "cached exec"
+
+    @pytest.mark.asyncio
+    async def test_ranked_finding_carries_label(self, service):
+        findings = [
+            _make_finding(
+                "f-1", "critical", "Real bug", "a.py", 9.0, 8.0, triage_label="accepted"
+            ),
+            _make_finding("f-2", "low", "Debug log", "b.py", 2.0, 1.0),
+        ]
+        mock_report = _make_report(findings)
+
+        with (
+            patch.object(service, "_load_scan_report", AsyncMock(return_value=mock_report)),
+            patch.object(service, "_call_ai", AsyncMock(return_value=None)),
+            patch.object(service, "_cache_result", AsyncMock()),
+        ):
+            result = await service.triage_scan("scan-001")
+
+        labels = {rf.finding_id: rf.triage_label for rf in result.ranked_findings}
+        assert labels["f-1"] == "accepted"
+        assert labels["f-2"] is None
