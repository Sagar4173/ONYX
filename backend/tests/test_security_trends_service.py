"""
Tests for security trends service using real ScanReport data.
"""
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from models.base import TrendPeriod


def _mock_scan_report(
    project_id: str,
    scan_id: str,
    severity_counts: dict,
    completed_at: datetime | None = None,
    branch: str = "main",
):
    """Create a mock ScanReport object for testing."""
    mock_report = MagicMock()
    mock_report.scan_id = scan_id
    mock_report.project_id = project_id
    mock_report.project_name = "test-project"
    mock_report.user_id = "user-1"
    mock_report.status = "completed"
    mock_report.started_at = completed_at - timedelta(minutes=5) if completed_at else datetime.now(timezone.utc) - timedelta(minutes=5)
    mock_report.completed_at = completed_at or datetime.now(timezone.utc)
    mock_report.findings_by_severity = severity_counts
    mock_report.total_findings = sum(severity_counts.values())

    # Mock git_metadata
    mock_git = MagicMock()
    mock_git.branch = branch
    mock_git.commit_hash = "abc123"
    mock_git.repository_url = "https://github.com/org/repo"
    mock_report.git_metadata = mock_git

    # Mock scan_results
    mock_result = MagicMock()
    mock_result.scanner = MagicMock()
    mock_result.scanner.value = "semgrep"
    mock_result.findings = []
    mock_report.scan_results = [mock_result]

    return mock_report


class TestSecurityTrendsServiceRealData:
    @pytest.fixture
    def service(self):
        from services.security.security_trends import SecurityTrendsService
        return SecurityTrendsService()

    @pytest.mark.asyncio
    async def test_get_current_severity_counts_from_latest_scan(self, service):
        report = _mock_scan_report("proj-1", "scan-latest", {"critical": 2, "high": 5, "medium": 10, "low": 15, "info": 8})

        mock_query = MagicMock()
        mock_query.sort = MagicMock(return_value=mock_query)
        mock_query.first_or_none = AsyncMock(return_value=report)

        with patch("services.security.security_trends.ScanReport.find", return_value=mock_query):
            counts = await service._get_current_severity_counts("proj-1")

        assert counts.critical == 2
        assert counts.high == 5
        assert counts.medium == 10
        assert counts.low == 15
        assert counts.info == 8

    @pytest.mark.asyncio
    async def test_get_current_severity_counts_no_scans_returns_zero(self, service):
        mock_query = MagicMock()
        mock_query.sort = MagicMock(return_value=mock_query)
        mock_query.first_or_none = AsyncMock(return_value=None)

        with patch("services.security.security_trends.ScanReport.find", return_value=mock_query):
            counts = await service._get_current_severity_counts("proj-1")

        assert counts.total == 0

    @pytest.mark.asyncio
    async def test_security_score_calculation(self, service):
        from services.security.security_trends import SeverityCount

        # No findings = perfect score
        counts = SeverityCount()
        score = service._calculate_security_score(counts)
        assert score == 100.0

        # Critical findings reduce score
        counts = SeverityCount(critical=5, high=0, medium=0, low=0, info=0)
        score = service._calculate_security_score(counts)
        assert score < 100.0

    @pytest.mark.asyncio
    async def test_risk_score_calculation(self, service):
        from services.security.security_trends import SeverityCount

        counts = SeverityCount()
        score = service._calculate_risk_score(counts)
        assert score == 0.0

        counts = SeverityCount(critical=2, high=5, medium=10, low=0, info=0)
        score = service._calculate_risk_score(counts)
        assert score > 0.0

    @pytest.mark.asyncio
    async def test_trend_direction_calculation(self, service):
        from services.security.security_trends import TrendDataPoint, SeverityCount, TrendDirection

        # Improving trend
        points = [
            TrendDataPoint(timestamp=datetime.now(timezone.utc) - timedelta(days=14), severity_counts=SeverityCount(critical=5), security_score=60.0, risk_score=40.0),
            TrendDataPoint(timestamp=datetime.now(timezone.utc) - timedelta(days=7), severity_counts=SeverityCount(critical=3), security_score=70.0, risk_score=30.0),
            TrendDataPoint(timestamp=datetime.now(timezone.utc), severity_counts=SeverityCount(critical=1), security_score=85.0, risk_score=15.0),
        ]
        direction = service._calculate_trend_direction(points)
        assert direction == TrendDirection.IMPROVING

        # Degrading trend
        points = [
            TrendDataPoint(timestamp=datetime.now(timezone.utc) - timedelta(days=14), severity_counts=SeverityCount(critical=1), security_score=85.0, risk_score=15.0),
            TrendDataPoint(timestamp=datetime.now(timezone.utc) - timedelta(days=7), severity_counts=SeverityCount(critical=3), security_score=70.0, risk_score=30.0),
            TrendDataPoint(timestamp=datetime.now(timezone.utc), severity_counts=SeverityCount(critical=5), security_score=60.0, risk_score=40.0),
        ]
        direction = service._calculate_trend_direction(points)
        assert direction == TrendDirection.DEGRADING

        # Stable trend
        points = [
            TrendDataPoint(timestamp=datetime.now(timezone.utc) - timedelta(days=14), severity_counts=SeverityCount(critical=2), security_score=75.0, risk_score=25.0),
            TrendDataPoint(timestamp=datetime.now(timezone.utc) - timedelta(days=7), severity_counts=SeverityCount(critical=2), security_score=76.0, risk_score=24.0),
            TrendDataPoint(timestamp=datetime.now(timezone.utc), severity_counts=SeverityCount(critical=2), security_score=75.5, risk_score=24.5),
        ]
        direction = service._calculate_trend_direction(points)
        assert direction == TrendDirection.STABLE

    @pytest.mark.asyncio
    async def test_improvement_calculation(self, service):
        from services.security.security_trends import TrendDataPoint, SeverityCount

        points = [
            TrendDataPoint(timestamp=datetime.now(timezone.utc) - timedelta(days=14), severity_counts=SeverityCount(), security_score=50.0, risk_score=50.0),
            TrendDataPoint(timestamp=datetime.now(timezone.utc), severity_counts=SeverityCount(), security_score=75.0, risk_score=25.0),
        ]
        improvement = service._calculate_improvement(points)
        assert improvement == 50.0  # (75-50)/50 * 100 = 50%

    @pytest.mark.asyncio
    async def test_project_future_score(self, service):
        from services.security.security_trends import TrendDataPoint, SeverityCount

        points = [
            TrendDataPoint(timestamp=datetime.now(timezone.utc) - timedelta(weeks=2), severity_counts=SeverityCount(), security_score=60.0, risk_score=40.0),
            TrendDataPoint(timestamp=datetime.now(timezone.utc) - timedelta(weeks=1), severity_counts=SeverityCount(), security_score=70.0, risk_score=30.0),
            TrendDataPoint(timestamp=datetime.now(timezone.utc), severity_counts=SeverityCount(), security_score=80.0, risk_score=20.0),
        ]
        projected = service._project_future_score(points, days=30)
        # Should project based on trend
        assert projected >= 80.0


class TestSecurityTrendsServiceIntegration:
    @pytest.mark.asyncio
    async def test_get_current_metrics_integrates_all_components(self):
        """Test that get_current_metrics aggregates all sub-metrics correctly."""
        from services.security.security_trends import SecurityTrendsService, SeverityCount
        service = SecurityTrendsService()

        report = _mock_scan_report("proj-1", "scan-1", {"critical": 1, "high": 2, "medium": 5, "low": 10, "info": 3})

        mock_query = MagicMock()
        mock_query.sort = MagicMock(return_value=mock_query)
        mock_query.first_or_none = AsyncMock(return_value=report)

        with (
            patch("services.security.security_trends.ScanReport.find", return_value=mock_query),
            patch.object(service, "_count_fixed_findings", new=AsyncMock(return_value=10)),
            patch.object(service, "_count_new_findings", new=AsyncMock(return_value=5)),
            patch.object(service, "_calculate_mttr", new=AsyncMock(return_value=48.0)),
            patch.object(service, "_calculate_compliance_rate", new=AsyncMock(return_value=0.85)),
            patch.object(service, "_calculate_coverage", new=AsyncMock(return_value=0.9)),
        ):
            metrics = await service.get_current_metrics("proj-1")

        assert metrics.security_score > 0
        assert metrics.risk_score >= 0
        assert metrics.open_findings == 21  # 1+2+5+10+3 (includes info)
        assert metrics.fixed_last_7d == 10
        assert metrics.new_last_7d == 5
        assert metrics.mttr_hours == 48.0
        assert metrics.compliance_rate == 0.85
        assert metrics.coverage_percentage == 0.9


if __name__ == "__main__":
    pytest.main([__file__, "-v"])