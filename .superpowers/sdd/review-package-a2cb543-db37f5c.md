db37f5c Phase 4 T4: path-based FP heuristics + fix dead EPSS term (async manager API)
 backend/services/triage/triage_service.py | 83 +++++++++++++++++++++++----
 backend/tests/test_fp_heuristics.py       | 88 +++++++++++++++++++++++++++++
 backend/tests/test_triage_service.py      | 94 +++++++++++++++++++++++--------
 3 files changed, 229 insertions(+), 36 deletions(-)
diff --git a/backend/services/triage/triage_service.py b/backend/services/triage/triage_service.py
index 2a8b87c..cc32417 100644
--- a/backend/services/triage/triage_service.py
+++ b/backend/services/triage/triage_service.py
@@ -31,20 +31,75 @@ SEVERITY_SCORES = {
     "low": 25,
     "info": 5,
 }
 
 SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
 
 CRITICALITY_MAP = {"critical": 80, "high": 60, "medium": 40, "low": 20}
 
 CACHE_KEY = "triage"
 
+# Deterministic FP odds per scanner (spec 5.1 P4). Applied at scoring time
+# when a finding carries no stored false_positive_score.
+SCANNER_FP_RATES = {
+    "semgrep": 0.1,
+    "safety": 0.05,
+    "trivy": 0.1,
+    "gitleaks": 0.15,
+    "bandit": 0.25,
+    "lynis": 0.3,
+}
+_FP_PATH_TEST_DIRS = {"test", "tests", "spec", "specs", "__tests__", "testdata", "fixtures"}
+_FP_PATH_VENDOR_DIRS = {"vendor", "third_party", "thirdparty", "node_modules", "dist", "generated"}
+_FP_THREAT_MULTIPLIERS = {
+    "very_low": 0.5,
+    "low": 0.7,
+    "medium": 1.0,
+    "high": 1.3,
+    "very_high": 1.5,
+}
+
+
+def deterministic_fp_score(finding: VulnerabilityFinding) -> float:
+    """Deterministic false-positive odds (0-1) for a finding.
+
+    Combines scanner reliability, reported confidence, threat analysis, and
+    path-based noise heuristics (tests/vendor/generated inflate the odds).
+    """
+    scanner = str(getattr(getattr(finding, "scanner", None), "value", getattr(finding, "scanner", ""))).lower()
+    base_fp = SCANNER_FP_RATES.get(scanner, 0.2)
+
+    conf = getattr(finding, "confidence", None)
+    if conf is not None:
+        conf_s = str(getattr(conf, "value", conf)).lower()
+        if conf_s in ("high", "certain"):
+            base_fp *= 0.5
+        elif conf_s in ("low", "uncertain"):
+            base_fp *= 1.5
+
+    threat = getattr(finding, "threat_analysis", None)
+    if threat is not None:
+        likelihood = getattr(threat, "false_positive_likelihood", None)
+        if likelihood:
+            base_fp *= _FP_THREAT_MULTIPLIERS.get(str(likelihood), 1.0)
+
+    fp_path = str(getattr(finding, "file_path", "") or "").replace("\\", "/").lower()
+    parts = set(fp_path.split("/"))
+    if parts & _FP_PATH_TEST_DIRS:
+        base_fp = min(base_fp * 1.5, 0.95)
+    if parts & _FP_PATH_VENDOR_DIRS:
+        base_fp = min(base_fp * 1.4, 0.95)
+    if "generated" in fp_path or fp_path.endswith(".min.js"):
+        base_fp = min(base_fp * 1.3, 0.95)
+
+    return round(min(base_fp, 1.0), 2)
+
 
 def _context_hash(context: BusinessContext) -> str:
     raw = f"{context.asset_criticality}|{context.data_classification}|{context.exposure_level}|{sorted(context.compliance_frameworks)}"
     return md5(raw.encode()).hexdigest()[:12]
 
 
 def _get_severity_score(finding: VulnerabilityFinding) -> float:
     raw = finding.severity.value if hasattr(finding.severity, "value") else str(finding.severity)
     return SEVERITY_SCORES.get(raw.lower(), 5)
 
@@ -75,21 +130,21 @@ class TriageService:
         report = await self._load_scan_report(scan_id)
         if not report:
             return None
 
         context = business_context or BusinessContext()
         ch = _context_hash(context)
 
         cached = report.metadata.get(CACHE_KEY, {}) if report.metadata else {}
         if cached.get("context_hash") == ch:
             logger.info(f"Returning cached triage for scan {scan_id}")
-            return self._from_cache(report, context, cached)
+            return await self._from_cache(report, context, cached)
 
         findings: list[VulnerabilityFinding] = []
         for scan_result in report.scan_results:
             findings.extend(scan_result.findings)
 
         if not findings:
             result = TriageResult(
                 scan_id=scan_id,
                 project_name=report.project_name or "Unknown",
                 total_findings=0,
@@ -98,21 +153,21 @@ class TriageService:
                 business_context=context,
                 generated_at=datetime.now(timezone.utc).isoformat(),
                 executive_summary="No findings to triage.",
                 excluded_by_label=0,
             )
             return result
 
         ranked = []
         excluded_by_label = 0
         for finding in findings:
-            rf = self._build_ranked(finding, context)
+            rf = await self._build_ranked(finding, context)
             if rf is None:
                 excluded_by_label += 1
                 continue
             ranked.append(rf)
 
         ranked.sort(key=lambda rf: (-rf.composite_score, SEVERITY_ORDER.get(rf.severity.lower(), 99)))
 
         await self._generate_ai_triage_summaries(ranked, report)
 
         priority_counts = {"immediate": 0, "high": 0, "medium": 0, "low": 0, "informational": 0}
@@ -136,58 +191,62 @@ class TriageService:
             business_context=context,
             generated_at=datetime.now(timezone.utc).isoformat(),
             excluded_by_label=excluded_by_label,
         )
 
         await self._cache_result(report, result, ch)
         return result
 
     _LABEL_EXCLUDED = ("false_positive", "dismissed")
 
-    def _build_ranked(
+    async def _build_ranked(
         self,
         finding: VulnerabilityFinding,
         context: BusinessContext,
         summary: Optional[str] = None,
     ) -> Optional[RankedFinding]:
         if getattr(finding, "triage_label", None) in self._LABEL_EXCLUDED:
             return None
-        score, breakdown = self._compute_composite_score(finding, context)
+        score, breakdown = await self._compute_composite_score(finding, context)
         priority_label, sla = _get_priority_label(score)
         return RankedFinding(
             finding_id=finding.id or "",
             title=finding.title or "Untitled finding",
             severity=finding.severity.value if hasattr(finding.severity, "value") else str(finding.severity),
             file_path=finding.file_path or "",
             composite_score=round(score, 1),
             priority=priority_label,
             score_breakdown=breakdown,
             sla_deadline=sla,
             ai_triage_summary=summary,
             triage_label=getattr(finding, "triage_label", None),
         )
 
-    def _compute_composite_score(
+    async def _compute_composite_score(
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
-        epss_raw = self._compute_epss_score(finding)
-        fp_raw = finding.false_positive_score or 0.0
+        epss_raw = await self._compute_epss_score(finding)
+        # Stored score wins; otherwise compute deterministic odds at scoring time.
+        if finding.false_positive_score is not None:
+            fp_raw = finding.false_positive_score
+        else:
+            fp_raw = deterministic_fp_score(finding)
         if getattr(finding, "triage_label", None) == "accepted":
             # Human says this is real: trust the scanner's FP odds only half as much.
             fp_raw *= 0.5
 
         raw = (
             sev * 0.20
             + cvss * 0.15
             + exploitable * 0.15
             + business_raw * 0.20
             + compliance_raw * 0.10
@@ -225,32 +284,32 @@ class TriageService:
             if bi.business_criticality and str(bi.business_criticality).lower() in ("critical", "high"):
                 score += 25.0
         ctx_score = CRITICALITY_MAP.get(context.asset_criticality.lower(), 40)
         return (score + ctx_score) / 2.0
 
     def _compute_compliance_risk_score(self, finding: VulnerabilityFinding) -> float:
         if finding.compliance_mappings and len(finding.compliance_mappings) > 0:
             return 100.0
         return 0.0
 
-    def _compute_epss_score(self, finding: VulnerabilityFinding) -> float:
+    async def _compute_epss_score(self, finding: VulnerabilityFinding) -> float:
         if not finding.cve_id:
             return 0.0
         try:
             from services.service_registry import ServiceRegistry
             vm = ServiceRegistry.get_vulnerability_manager()
             if vm:
-                epss = vm.epss_service.get_epss_score(finding.cve_id)
+                epss = await vm.get_epss_score(finding.cve_id)
                 if epss:
                     return epss.epss_score * 100.0
         except Exception:
-            pass
+            logger.debug("EPSS lookup failed for %s", finding.cve_id, exc_info=True)
         return 0.0
 
     async def _generate_ai_triage_summaries(
         self,
         ranked: list[RankedFinding],
         report: ScanReport,
     ):
         top = ranked[:10]
         if not top:
             return
@@ -336,34 +395,34 @@ class TriageService:
                 "generated_at": result.generated_at,
             }
             meta = dict(report.metadata or {})
             meta[CACHE_KEY] = cache
             await ScanReport.find_one(ScanReport.scan_id == report.scan_id).update(
                 {"$set": {"metadata": meta}}
             )
         except Exception as e:
             logger.warning(f"Failed to cache triage result: {e}")
 
-    def _from_cache(
+    async def _from_cache(
         self,
         report: ScanReport,
         context: BusinessContext,
         cached: dict,
     ) -> TriageResult:
         findings: list[VulnerabilityFinding] = []
         for scan_result in report.scan_results:
             findings.extend(scan_result.findings)
         ranked = []
         excluded_by_label = 0
         summaries = cached.get("summaries", {})
         for finding in findings:
-            rf = self._build_ranked(
+            rf = await self._build_ranked(
                 finding,
                 context,
                 summary=summaries.get(finding.id),
             )
             if rf is None:
                 excluded_by_label += 1
                 continue
             ranked.append(rf)
         ranked.sort(key=lambda rf: (-rf.composite_score, SEVERITY_ORDER.get(rf.severity.lower(), 99)))
         priority_counts = {"immediate": 0, "high": 0, "medium": 0, "low": 0, "informational": 0}
diff --git a/backend/tests/test_fp_heuristics.py b/backend/tests/test_fp_heuristics.py
new file mode 100644
index 0000000..7d49cc3
--- /dev/null
+++ b/backend/tests/test_fp_heuristics.py
@@ -0,0 +1,88 @@
+"""Path-based false-positive heuristics (Phase 4 Task 4).
+
+Tests, vendored and generated code produce systematically noisier findings;
+`deterministic_fp_score` (used by triage when a finding carries no stored
+false_positive_score) must raise FP odds for those paths and cap at 0.95.
+"""
+
+from models.report import ScannerType, SeverityLevel, ThreatAnalysis, VulnerabilityFinding
+from services.triage.triage_service import deterministic_fp_score
+
+
+def _finding(
+    scanner=ScannerType.BANDIT,
+    file_path="src/app.py",
+    confidence="high",
+    false_positive_likelihood=None,
+):
+    threat = None
+    if false_positive_likelihood is not None:
+        threat = ThreatAnalysis(
+            exploitability="high",
+            impact_assessment="high",
+            mitigation_priority="high",
+            remediation_effort="medium",
+            false_positive_likelihood=false_positive_likelihood,
+        )
+    return VulnerabilityFinding(
+        id="f-1",
+        scanner=scanner,
+        rule_id="RULE-1",
+        title="Test finding",
+        description="description",
+        severity=SeverityLevel.MEDIUM,
+        confidence=confidence,
+        file_path=file_path,
+        threat_analysis=threat,
+    )
+
+
+def test_test_path_increases_fp_score():
+    # bandit baseline 0.25 * confidence high x0.5 = 0.125
+    baseline = deterministic_fp_score(_finding(file_path="src/app.py"))
+    # tests/ path multiplies by 1.5 -> 0.1875 -> rounds to 0.19
+    test_path = deterministic_fp_score(_finding(file_path="tests/test_scanner.py"))
+    assert baseline == 0.12
+    assert test_path == 0.19
+    assert test_path > baseline
+    assert test_path < 0.95
+
+
+def test_vendor_path_increases_fp_score():
+    baseline = deterministic_fp_score(_finding(file_path="src/app.py"))
+    # vendor/ path multiplies by 1.4 -> 0.175 -> rounds to 0.17
+    vendor_path = deterministic_fp_score(_finding(file_path="vendor/lib/helper.py"))
+    assert vendor_path == 0.17
+    assert vendor_path > baseline
+    assert vendor_path < 0.95
+
+
+def test_min_js_path_increases_fp_score():
+    baseline = deterministic_fp_score(_finding(file_path="src/app.js"))
+    # .min.js path multiplies by 1.3 -> 0.1625 -> rounds to 0.16
+    minified = deterministic_fp_score(_finding(file_path="static/app.min.js"))
+    assert minified == 0.16
+    assert minified > baseline
+    assert minified < 0.95
+
+
+def test_production_path_unchanged():
+    finding = _finding(file_path="src/api/handler.py")
+    # Pre-Phase-4 formula: scanner 0.25 * confidence high x0.5
+    expected = round(min(0.25 * 0.5, 1.0), 2)
+    assert expected == 0.12
+    assert deterministic_fp_score(finding) == expected
+
+
+def test_cap_at_095():
+    # lynis 0.3 * low confidence x1.5 * very_high threat x1.5 * test path x1.5
+    # = 1.0125 -> capped at 0.95
+    capped = deterministic_fp_score(
+        _finding(
+            scanner=ScannerType.LYNIS,
+            file_path="tests/test_audit.py",
+            confidence="low",
+            false_positive_likelihood="very_high",
+        )
+    )
+    assert capped == 0.95
diff --git a/backend/tests/test_triage_service.py b/backend/tests/test_triage_service.py
index a1d89e3..0388c36 100644
--- a/backend/tests/test_triage_service.py
+++ b/backend/tests/test_triage_service.py
@@ -1,15 +1,18 @@
+from datetime import datetime
 from unittest.mock import AsyncMock, MagicMock, patch
 
 import pytest
 
 from models.triage import BusinessContext
+from services.scanning.vulnerability.manager import EPSSData
+from services.service_registry import ServiceRegistry
 from services.triage.triage_service import (
     TriageService,
     _context_hash,
     _get_severity_score,
     _get_priority_label,
     PRIORITY_MAP,
 )
 
 
 @pytest.fixture
@@ -34,21 +37,23 @@ def _make_finding(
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
-    mock.false_positive_score = false_positive
+    # Stored score wins over the deterministic heuristic (heuristics are
+    # covered separately in test_fp_heuristics.py with real findings).
+    mock.false_positive_score = false_positive if false_positive is not None else 0.0
     mock.cve_id = cve_id
     mock.compliance_mappings = compliance_mappings or []
     mock.business_impact = business_impact
     mock.triage_label = triage_label
     mock.metadata = {}
     return mock
 
 
 def _make_report(findings, metadata=None):
     mock_report = MagicMock()
@@ -101,104 +106,104 @@ class TestGetPriorityLabel:
         assert label == "LOW"
         assert sla == "90d"
 
     def test_0_is_informational(self):
         label, sla = _get_priority_label(0)
         assert label == "INFORMATIONAL"
         assert sla is None
 
 
 class TestComputeCompositeScore:
-    def test_critical_cvss_exploitable_high_criticality(self, service):
+    async def test_critical_cvss_exploitable_high_criticality(self, service):
         bi = MagicMock()
         bi.confidentiality_impact = "high"
         bi.integrity_impact = "high"
         bi.availability_impact = "high"
         bi.business_criticality = "critical"
         finding = _make_finding(
             severity="critical",
             cvss_base=9.0,
             exploitability=8.5,
             business_impact=bi,
             cve_id="CVE-2024-1234",
             compliance_mappings=[MagicMock()],
         )
         context = BusinessContext(asset_criticality="critical")
 
         mock_vm = MagicMock()
         mock_epss = MagicMock()
         mock_epss.epss_score = 0.75
-        mock_vm.epss_service.get_epss_score.return_value = mock_epss
+        mock_vm.get_epss_score = AsyncMock(return_value=mock_epss)
 
         with patch(
             "services.service_registry.ServiceRegistry.get_vulnerability_manager",
             return_value=mock_vm,
         ):
-            score, breakdown = service._compute_composite_score(finding, context)
+            score, breakdown = await service._compute_composite_score(finding, context)
         assert score >= 70
         assert score < 80  # HIGH (not IMMEDIATE) without yet more factors
         assert breakdown.severity == 100
         assert breakdown.cvss == 90
 
-    def test_low_severity_low_criticality(self, service):
+    async def test_low_severity_low_criticality(self, service):
         finding = _make_finding(severity="low", cvss_base=2.0, exploitability=1.0)
         context = BusinessContext(asset_criticality="low")
-        score, breakdown = service._compute_composite_score(finding, context)
+        score, breakdown = await service._compute_composite_score(finding, context)
         assert score < 40
 
-    def test_false_positive_reduces_score(self, service):
+    async def test_false_positive_reduces_score(self, service):
         finding_low_fp = _make_finding(
             severity="high", cvss_base=7.0, exploitability=6.0, false_positive=0.1
         )
         finding_high_fp = _make_finding(
             severity="high", cvss_base=7.0, exploitability=6.0, false_positive=0.8
         )
         context = BusinessContext(asset_criticality="medium")
-        score_low, _ = service._compute_composite_score(finding_low_fp, context)
-        score_high, _ = service._compute_composite_score(finding_high_fp, context)
+        score_low, _ = await service._compute_composite_score(finding_low_fp, context)
+        score_high, _ = await service._compute_composite_score(finding_high_fp, context)
         assert score_high < score_low
 
-    def test_compliance_mapped_gets_boost(self, service):
+    async def test_compliance_mapped_gets_boost(self, service):
         finding_no = _make_finding(
             severity="medium", cvss_base=5.0, exploitability=4.0,
         )
         finding_yes = _make_finding(
             severity="medium",
             cvss_base=5.0,
             exploitability=4.0,
             compliance_mappings=[MagicMock()],
         )
         context = BusinessContext(asset_criticality="medium")
-        score_no, _ = service._compute_composite_score(finding_no, context)
-        score_yes, _ = service._compute_composite_score(finding_yes, context)
+        score_no, _ = await service._compute_composite_score(finding_no, context)
+        score_yes, _ = await service._compute_composite_score(finding_yes, context)
         assert score_yes > score_no
 
-    def test_missing_scoring_fields_does_not_crash(self, service):
+    async def test_missing_scoring_fields_does_not_crash(self, service):
         finding = _make_finding(severity="info")
         context = BusinessContext()
-        score, breakdown = service._compute_composite_score(finding, context)
+        score, breakdown = await service._compute_composite_score(finding, context)
         assert score >= 0
         assert score < 20
 
-    def test_business_impact_adds_to_score(self, service):
+    async def test_business_impact_adds_to_score(self, service):
         bi = MagicMock()
         bi.confidentiality_impact = True
         bi.integrity_impact = True
         bi.availability_impact = False
         bi.business_criticality = "critical"
 
         bi.availability_impact = "high"
         finding = _make_finding(
             severity="medium", cvss_base=5.0, exploitability=4.0, business_impact=bi
         )
         context = BusinessContext()
-        score_with, _ = service._compute_composite_score(finding, context)
+        score_with, _ = await service._compute_composite_score(finding, context)
         assert score_with > 0
         assert score_with >= 30
 
 
 class TestTriageScan:
     @pytest.mark.asyncio
     async def test_scan_not_found_returns_none(self, service):
         with patch.object(
             service, "_load_scan_report", AsyncMock(return_value=None)
         ):
@@ -282,37 +287,76 @@ class TestComplianceRiskScore:
     def test_with_mappings_returns_100(self, service):
         finding = _make_finding(compliance_mappings=[MagicMock()])
         assert service._compute_compliance_risk_score(finding) == 100.0
 
     def test_without_mappings_returns_0(self, service):
         finding = _make_finding(compliance_mappings=[])
         assert service._compute_compliance_risk_score(finding) == 0.0
 
 
 class TestComputeEpssScore:
-    def test_with_cve_and_epss_data(self, service):
+    async def test_with_cve_and_epss_data(self, service):
         mock_epss = MagicMock()
         mock_epss.epss_score = 0.75
         mock_vm = MagicMock()
-        mock_vm.epss_service.get_epss_score.return_value = mock_epss
+        mock_vm.get_epss_score = AsyncMock(return_value=mock_epss)
 
         finding = _make_finding(cve_id="CVE-2024-1234")
         with patch(
             "services.service_registry.ServiceRegistry.get_vulnerability_manager",
             return_value=mock_vm,
         ):
-            score = service._compute_epss_score(finding)
+            score = await service._compute_epss_score(finding)
         assert score == 75.0
+        mock_vm.get_epss_score.assert_awaited_once_with("CVE-2024-1234")
 
-    def test_without_cve_returns_0(self, service):
+    async def test_without_cve_returns_0(self, service):
         finding = _make_finding(cve_id=None)
-        assert service._compute_epss_score(finding) == 0.0
+        assert await service._compute_epss_score(finding) == 0.0
+
+    async def test_epss_term_uses_manager_api(self, service, monkeypatch):
+        epss_data = EPSSData(
+            cve_id="CVE-2024-0001",
+            epss_score=0.7,
+            percentile=0.9,
+            date=datetime(2026, 1, 1),
+        )
+        mock_vm = MagicMock()
+        mock_vm.get_epss_score = AsyncMock(return_value=epss_data)
+        monkeypatch.setattr(
+            ServiceRegistry,
+            "get_vulnerability_manager",
+            classmethod(lambda cls: mock_vm),
+        )
+
+        finding = _make_finding(cve_id="CVE-2024-0001")
+        score, breakdown = await service._compute_composite_score(
+            finding, BusinessContext()
+        )
+        assert breakdown.epss == 70.0
+        mock_vm.get_epss_score.assert_awaited_once_with("CVE-2024-0001")
+
+    async def test_epss_failure_scores_zero(self, service, monkeypatch):
+        mock_vm = MagicMock()
+        mock_vm.get_epss_score = AsyncMock(side_effect=RuntimeError("EPSS API down"))
+        monkeypatch.setattr(
+            ServiceRegistry,
+            "get_vulnerability_manager",
+            classmethod(lambda cls: mock_vm),
+        )
+
+        finding = _make_finding(cve_id="CVE-2024-0001")
+        score, breakdown = await service._compute_composite_score(
+            finding, BusinessContext()
+        )
+        assert breakdown.epss == 0.0
+        mock_vm.get_epss_score.assert_awaited_once_with("CVE-2024-0001")
 
 
 class TestLabelIntegration:
     @pytest.mark.asyncio
     async def test_false_positive_label_excludes_from_ranking(self, service):
         findings = [
             _make_finding("f-1", "critical", "Real bug", "a.py", 9.0, 8.0),
             _make_finding(
                 "f-2", "high", "Noise", "b.py", 7.0, 5.0, triage_label="false_positive"
             ),
@@ -328,35 +372,37 @@ class TestLabelIntegration:
             patch.object(service, "_cache_result", AsyncMock()),
         ):
             result = await service.triage_scan("scan-001")
 
         assert result is not None
         assert result.total_findings == 3
         assert len(result.ranked_findings) == 1
         assert result.ranked_findings[0].finding_id == "f-1"
         assert result.excluded_by_label == 2
 
-    def test_accepted_label_halves_fp_multiplier(self, service):
+    async def test_accepted_label_halves_fp_multiplier(self, service):
         plain = _make_finding(
             severity="high", cvss_base=7.0, exploitability=6.0, false_positive=0.8
         )
         accepted = _make_finding(
             severity="high",
             cvss_base=7.0,
             exploitability=6.0,
             false_positive=0.8,
             triage_label="accepted",
         )
         context = BusinessContext(asset_criticality="medium")
 
-        score_plain, bd_plain = service._compute_composite_score(plain, context)
-        score_accepted, bd_accepted = service._compute_composite_score(accepted, context)
+        score_plain, bd_plain = await service._compute_composite_score(plain, context)
+        score_accepted, bd_accepted = await service._compute_composite_score(
+            accepted, context
+        )
 
         assert bd_plain.false_positive_adjustment == 0.8
         assert bd_accepted.false_positive_adjustment == 0.4
         assert score_accepted > score_plain
 
     @pytest.mark.asyncio
     async def test_from_cache_applies_same_exclusion(self, service):
         findings = [
             _make_finding("f-1", "critical", "Real bug", "a.py", 9.0, 8.0),
             _make_finding(
