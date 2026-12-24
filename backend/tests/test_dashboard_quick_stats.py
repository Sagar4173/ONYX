from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from routes.dashboard import (
    _compute_latest_posture,
    _compute_trends,
    get_dashboard_quick_stats,
)


class _FakeCursor:
    def __init__(self, docs):
        self._docs = docs

    async def to_list(self, length=None):
        return self._docs


class _FakeCollection:
    def __init__(self, aggregates=None, counts=None):
        self._aggregates = list(aggregates or [])
        self._counts = list(counts or [])
        self.aggregate_pipelines = []
        self.count_filters = []

    async def count_documents(self, query):
        self.count_filters.append(query)
        return self._counts.pop(0)

    def aggregate(self, pipeline):
        self.aggregate_pipelines.append(pipeline)
        return _FakeCursor(self._aggregates.pop(0))


def test_compute_latest_posture_uses_all_latest_reports():
    posture = _compute_latest_posture(
        [
            {
                "findings_by_severity": {
                    "critical": 1,
                    "high": 2,
                    "medium": 3,
                    "low": 4,
                    "info": 1,
                },
                "metadata": {"security_score": 30},
            },
            {
                "findings_by_severity": {
                    "critical": 0,
                    "high": 1,
                    "medium": 0,
                    "low": 0,
                },
                "metadata": {},
            },
        ]
    )

    assert posture["open_issues"] == 4
    assert posture["critical_issues"] == 1
    assert posture["severity_distribution"] == {
        "critical": 1,
        "high": 3,
        "medium": 3,
        "low": 4,
        "info": 1,
    }
    assert posture["avg_security_score"] == pytest.approx((30 + 87.0) / 2)
    assert posture["scored_projects"] == 2


def test_compute_latest_posture_no_scans_has_null_average():
    posture = _compute_latest_posture([])
    assert posture["open_issues"] == 0
    assert posture["avg_security_score"] is None
    assert posture["severity_distribution"] == {
        "critical": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
        "info": 0,
    }


def test_compute_trends_percentages():
    trends = _compute_trends(
        {"scan_count": 4, "issues": 2, "avg_score": 80},
        {"scan_count": 2, "issues": 4, "avg_score": 100},
        projects_recent=2,
        projects_previous=1,
    )
    assert trends == {
        "scans_trend": 100,
        "issues_trend": -50,
        "score_trend": -20,
        "projects_trend": 100,
    }


@pytest.mark.asyncio
async def test_quick_stats_route_aggregates_full_scope():
    reports_collection = _FakeCollection(
        aggregates=[
            [
                {
                    "findings_by_severity": {
                        "critical": 2,
                        "high": 1,
                        "medium": 0,
                        "low": 0,
                    },
                    "metadata": {"security_score": 35},
                },
                {
                    "findings_by_severity": {
                        "critical": 0,
                        "high": 0,
                        "medium": 0,
                        "low": 0,
                    },
                    "metadata": {},
                },
            ],
            [
                {"_id": "recent", "scan_count": 3, "issues": 2, "avg_score": 60},
                {"_id": "previous", "scan_count": 1, "issues": 1, "avg_score": 80},
            ],
        ],
        counts=[12, 4, 7],
    )
    projects_collection = _FakeCollection(
        aggregates=[[{"_id": "recent", "count": 2}]],
        counts=[5],
    )

    with (
        patch(
            "routes.dashboard.get_user_project_ids",
            AsyncMock(return_value=["p1", "p2"]),
        ),
        patch(
            "routes.dashboard.ScanReport.get_motor_collection",
            return_value=reports_collection,
        ),
        patch(
            "routes.dashboard.Project.get_motor_collection",
            return_value=projects_collection,
        ),
    ):
        result = await get_dashboard_quick_stats(
            current_user=SimpleNamespace(id="user-1")
        )

    assert result["totalProjects"] == 5
    assert result["totalScans"] == 12
    assert result["openIssues"] == 3
    assert result["criticalIssues"] == 2
    assert result["avgSecurityScore"] == pytest.approx((35 + 100) / 2)
    assert result["severityDistribution"]["critical"] == 2
    assert result["scansTrend"] == 200
    assert result["issuesTrend"] == 100
    assert result["scoreTrend"] == -25
    assert result["scansToday"] == 4
    assert result["issuesFixed"] == 7
    access_filter = reports_collection.count_filters[0]["$or"]
    assert {"project_id": {"$in": ["p1", "p2"]}} in access_filter
    assert {"user_id": "user-1"} in access_filter
