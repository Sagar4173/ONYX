"""
Tests for real scan comparison service backed by ScanReport data.
"""
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bson import ObjectId


def _mock_scan_report(
    scan_id: str,
    project_id: str,
    findings: list,
    branch: str = "main",
    commit: str = "abc123",
    started_at: datetime | None = None,
    completed_at: datetime | None = None,
):
    """Create a mock ScanReport object for testing."""
    severity_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
    for f in findings:
        severity_counts[f.severity.value] += 1

    mock_report = MagicMock()
    mock_report.scan_id = scan_id
    mock_report.project_id = project_id
    mock_report.project_name = "test-project"
    mock_report.user_id = "user-1"
    mock_report.status = "completed"
    mock_report.started_at = started_at or datetime.now(timezone.utc) - timedelta(minutes=5)
    mock_report.completed_at = completed_at or datetime.now(timezone.utc)
    mock_report.findings_by_severity = severity_counts
    mock_report.total_findings = len(findings)

    # Mock git_metadata
    mock_git = MagicMock()
    mock_git.branch = branch
    mock_git.commit_hash = commit
    mock_git.repository_url = "https://github.com/org/repo"
    mock_report.git_metadata = mock_git

    # Mock scan_results
    mock_result = MagicMock()
    mock_result.scanner = MagicMock()
    mock_result.scanner.value = "semgrep"
    mock_result.findings = findings
    mock_report.scan_results = [mock_result]

    return mock_report


def _mock_finding(
    finding_id: str,
    rule_id: str,
    file_path: str,
    line_start: int,
    severity: str = "medium",
):
    """Create a mock VulnerabilityFinding object for testing."""
    mock = MagicMock()
    mock.id = finding_id
    mock.rule_id = rule_id
    mock.title = f"{rule_id} issue"
    mock.description = "desc"
    mock.severity = MagicMock()
    mock.severity.value = severity
    mock.file_path = file_path
    mock.line_start = line_start
    mock.line_end = None
    mock.code_snippet = None
    mock.scanner = MagicMock()
    mock.scanner.value = "semgrep"
    mock.owasp_category = ""
    mock.cwe_id = None
    mock.remediation = None
    mock.metadata = {}
    return mock


class TestScanComparisonServiceRealData:
    @pytest.fixture
    def service(self):
        from services.scanning.utils.comparison import ScanComparisonService
        return ScanComparisonService()

    @pytest.mark.asyncio
    async def test_load_scan_from_scanreport(self, service):
        base_findings = [
            _mock_finding("f1", "sql-injection", "src/app.py", 10, "critical"),
            _mock_finding("f2", "xss-stored", "src/app.py", 20, "high"),
        ]
        report = _mock_scan_report("scan-1", "proj-1", base_findings)

        with patch("services.scanning.utils.comparison.ScanReport.find_one", new=AsyncMock(return_value=report)):
            summary = await service._load_scan("scan-1")

        assert summary is not None
        assert summary.scan_id == "scan-1"
        assert summary.project_id == "proj-1"
        assert summary.branch == "main"
        assert summary.commit_sha == "abc123"
        assert summary.total_findings == 2
        assert summary.critical == 1
        assert summary.high == 1

    @pytest.mark.asyncio
    async def test_load_scan_missing_returns_none(self, service):
        with patch("services.scanning.utils.comparison.ScanReport.find_one", new=AsyncMock(return_value=None)):
            summary = await service._load_scan("does-not-exist")

        assert summary is None

    @pytest.mark.asyncio
    async def test_load_findings_from_scanreport(self, service):
        base_findings = [
            _mock_finding("f1", "sql-injection", "src/app.py", 10, "critical"),
            _mock_finding("f2", "xss-stored", "src/app.py", 20, "high"),
            _mock_finding("f3", "hardcoded-secret", "src/config.py", 5, "medium"),
        ]
        report = _mock_scan_report("scan-1", "proj-1", base_findings)

        with patch("services.scanning.utils.comparison.ScanReport.find_one", new=AsyncMock(return_value=report)):
            findings = await service._load_findings("scan-1")

        assert len(findings) == 3
        fps = {f.fingerprint for f in findings}
        assert len(fps) == 3
        for f in findings:
            assert f.rule_id in {"sql-injection", "xss-stored", "hardcoded-secret"}

    @pytest.mark.asyncio
    async def test_compare_scans_fixed_and_new(self, service):
        base_report = _mock_scan_report(
            "scan-base",
            "proj-1",
            [
                _mock_finding("f1", "sql-injection", "src/app.py", 10, "critical"),
                _mock_finding("f2", "xss-stored", "src/app.py", 20, "high"),
            ],
        )
        compare_report = _mock_scan_report(
            "scan-compare",
            "proj-1",
            [
                _mock_finding("f3", "hardcoded-secret", "src/config.py", 5, "medium"),
            ],
        )

        async def _find_one(query):
            if query.get("scan_id") == "scan-base":
                return base_report
            if query.get("scan_id") == "scan-compare":
                return compare_report
            return None

        with patch("services.scanning.utils.comparison.ScanReport.find_one", new=AsyncMock(side_effect=_find_one)):
            result = await service.compare_scans("scan-base", "scan-compare")

        from services.scanning.utils.comparison import ComparisonResult
        assert isinstance(result, ComparisonResult)
        assert result.fixed_count == 2
        assert result.new_count == 1
        assert result.fixed_by_severity.get("critical") == 1
        assert result.fixed_by_severity.get("high") == 1
        assert result.new_by_severity.get("medium") == 1

    @pytest.mark.asyncio
    async def test_compare_scans_modified_severity(self, service):
        base_report = _mock_scan_report(
            "scan-base",
            "proj-1",
            [_mock_finding("f1", "weak-crypto", "src/crypto.py", 100, "medium")],
        )
        compare_report = _mock_scan_report(
            "scan-compare",
            "proj-1",
            [_mock_finding("f1", "weak-crypto", "src/crypto.py", 100, "high")],
        )

        async def _find_one(query):
            if query.get("scan_id") == "scan-base":
                return base_report
            if query.get("scan_id") == "scan-compare":
                return compare_report
            return None

        with patch("services.scanning.utils.comparison.ScanReport.find_one", new=AsyncMock(side_effect=_find_one)):
            result = await service.compare_scans("scan-base", "scan-compare")

        assert result.modified_count == 1
        mod = result.modified[0]
        assert mod.severity_change == ("medium", "high")

    @pytest.mark.asyncio
    async def test_compare_scans_unchanged_when_requested(self, service):
        base_report = _mock_scan_report(
            "scan-base",
            "proj-1",
            [_mock_finding("f1", "sql-injection", "src/app.py", 10, "critical")],
        )
        compare_report = _mock_scan_report(
            "scan-compare",
            "proj-1",
            [_mock_finding("f1", "sql-injection", "src/app.py", 10, "critical")],
        )

        async def _find_one(query):
            if query.get("scan_id") == "scan-base":
                return base_report
            if query.get("scan_id") == "scan-compare":
                return compare_report
            return None

        with (
            patch("services.scanning.utils.comparison.ScanReport.find_one", new=AsyncMock(side_effect=_find_one)),
            patch.object(service, "_get_historical_fixed", new=AsyncMock(return_value=set())),
        ):
            result = await service.compare_scans("scan-base", "scan-compare", include_unchanged=True)

        assert result.unchanged_count == 1
        assert result.fixed_count == 0
        assert result.new_count == 0


class TestScanComparisonServiceEdgeCases:
    @pytest.mark.asyncio
    async def test_compare_scans_missing_scan_raises(self):
        from services.scanning.utils.comparison import ScanComparisonService
        service = ScanComparisonService()

        with patch("services.scanning.utils.comparison.ScanReport.find_one", new=AsyncMock(return_value=None)):
            with pytest.raises(ValueError, match="not found"):
                await service.compare_scans("missing", "also-missing")

    @pytest.mark.asyncio
    async def test_reintroduced_detection(self):
        from services.scanning.utils.comparison import ScanComparisonService
        import hashlib
        service = ScanComparisonService()

        # Base scan does NOT have the finding (it was fixed)
        base_report = _mock_scan_report(
            "scan-base",
            "proj-1",
            [],  # Empty - finding was fixed
        )
        # Compare scan HAS the finding (reintroduced)
        compare_report = _mock_scan_report(
            "scan-compare",
            "proj-1",
            [_mock_finding("f1", "sql-injection", "src/app.py", 10, "critical")],
        )

        # Compute the actual fingerprint that will be generated
        fp = hashlib.sha256(b"sql-injection:src/app.py:10").hexdigest()[:16]

        async def _find_one(query):
            if query.get("scan_id") == "scan-base":
                return base_report
            if query.get("scan_id") == "scan-compare":
                return compare_report
            return None

        with (
            patch("services.scanning.utils.comparison.ScanReport.find_one", new=AsyncMock(side_effect=_find_one)),
            patch.object(service, "_get_historical_fixed", new=AsyncMock(return_value={fp})),
        ):
            result = await service.compare_scans("scan-base", "scan-compare")

        assert result.reintroduced_count == 1
        assert result.new_count == 0
        assert result.fixed_count == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])