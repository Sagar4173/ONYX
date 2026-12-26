"""Dashboard posture aggregation endpoints."""
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends

from models.project import Project
from models.report import ScanReport
from models.user import User
from routes.dependencies import get_current_user
from routes.reports.report_dependencies import get_user_project_ids
from utils.error_handling import SafeHTTPException
from utils.scan_scoring import report_security_score

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Dashboard"])


def _pct_change(recent: float, previous: float) -> int:
    if previous > 0:
        return round(((recent - previous) / previous) * 100)
    return 100 if recent > 0 else 0


def _compute_latest_posture(latest_docs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate open issues, severity mix, and average score from latest scans."""
    distribution = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
    open_issues = 0
    scores: List[float] = []
    for doc in latest_docs:
        severities = doc.get("findings_by_severity") or {}
        for key in distribution:
            try:
                distribution[key] += int(severities.get(key) or 0)
            except (TypeError, ValueError):
                # Intentional fallback for this recoverable condition.
                pass
        try:
            open_issues += int(severities.get("critical") or 0) + int(
                severities.get("high") or 0
            )
        except (TypeError, ValueError):
            # Intentional fallback for this recoverable condition.
            pass
        score = report_security_score(doc)
        if score is not None:
            scores.append(score)
    avg_security_score = sum(scores) / len(scores) if scores else None
    return {
        "open_issues": open_issues,
        "critical_issues": distribution["critical"],
        "severity_distribution": distribution,
        "avg_security_score": avg_security_score,
        "scored_projects": len(scores),
    }


def _compute_trends(
    recent: Dict[str, Any],
    previous: Dict[str, Any],
    projects_recent: int = 0,
    projects_previous: int = 0,
) -> Dict[str, Optional[int]]:
    recent_scans = int(recent.get("scan_count") or 0)
    previous_scans = int(previous.get("scan_count") or 0)
    recent_issues = float(recent.get("issues") or 0)
    previous_issues = float(previous.get("issues") or 0)
    recent_score = recent.get("avg_score")
    previous_score = previous.get("avg_score")
    score_trend = (
        round(((recent_score - previous_score) / previous_score) * 100)
        if recent_score is not None
        and previous_score is not None
        and previous_score > 0
        else 0
    )
    return {
        "scans_trend": _pct_change(recent_scans, previous_scans),
        "issues_trend": _pct_change(recent_issues, previous_issues),
        "score_trend": score_trend,
        "projects_trend": _pct_change(projects_recent, projects_previous),
    }


def _score_expression() -> Dict[str, Any]:
    """Mongo expression deriving a score when metadata.security_score is absent."""
    def severity(field: str) -> Dict[str, Any]:
        return {"$ifNull": [f"$findings_by_severity.{field}", 0]}

    penalty = {
        "$add": [
            {"$multiply": [severity("critical"), 25]},
            {"$multiply": [severity("high"), 15]},
            {"$multiply": [severity("medium"), 5]},
            {"$multiply": [severity("low"), 1]},
        ]
    }
    return {
        "$ifNull": [
            "$metadata.security_score",
            {
                "$round": [
                    {
                        "$divide": [
                            100,
                            {"$add": [1, {"$divide": [penalty, 100]}]},
                        ]
                    },
                    1,
                ]
            },
        ]
    }


@router.get("/dashboard/quick-stats")
async def get_dashboard_quick_stats(
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Return full-scope posture stats aggregated in MongoDB (no page slices)."""
    try:
        user_id = str(current_user.id)
        accessible_project_ids = await get_user_project_ids(user_id)
        reports_collection = ScanReport.get_motor_collection()
        projects_collection = Project.get_motor_collection()

        access_conditions: List[Dict[str, Any]] = [{"user_id": user_id}]
        if accessible_project_ids:
            access_conditions.append(
                {"project_id": {"$in": accessible_project_ids}}
            )
        access_filter = {"$or": access_conditions}

        project_scope: Dict[str, Any] = {
            "$or": [
                {"owner_id": user_id},
                {"team_members.user_id": user_id},
            ],
            "status": {"$ne": "deleted"},
        }
        total_projects = await projects_collection.count_documents(project_scope)
        total_scans = await reports_collection.count_documents(access_filter)

        now = datetime.now(timezone.utc)
        seven_days_ago = now - timedelta(days=7)
        fourteen_days_ago = now - timedelta(days=14)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

        latest_docs = await reports_collection.aggregate(
            [
                {
                    "$match": {
                        "$and": [
                            access_filter,
                            {"status": {"$in": ["completed", "partial"]}},
                        ]
                    }
                },
                {"$sort": {"created_at": -1}},
                {
                    "$group": {
                        "_id": {
                            "$ifNull": [
                                "$project_id",
                                {"$ifNull": ["$project_name", "$scan_id"]},
                            ]
                        },
                        "findings_by_severity": {"$first": "$findings_by_severity"},
                        "total_findings": {"$first": "$total_findings"},
                        "metadata": {"$first": "$metadata"},
                        "created_at": {"$first": "$created_at"},
                    }
                },
            ]
        ).to_list(length=None)
        posture = _compute_latest_posture(latest_docs)

        trend_docs = await reports_collection.aggregate(
            [
                {
                    "$match": {
                        "$and": [
                            access_filter,
                            {"created_at": {"$gte": fourteen_days_ago}},
                        ]
                    }
                },
                {
                    "$project": {
                        "bucket": {
                            "$cond": [
                                {"$gte": ["$created_at", seven_days_ago]},
                                "recent",
                                "previous",
                            ]
                        },
                        "critical_high": {
                            "$add": [
                                {"$ifNull": ["$findings_by_severity.critical", 0]},
                                {"$ifNull": ["$findings_by_severity.high", 0]},
                            ]
                        },
                        "score": _score_expression(),
                    }
                },
                {
                    "$group": {
                        "_id": "$bucket",
                        "scan_count": {"$sum": 1},
                        "issues": {"$sum": "$critical_high"},
                        "avg_score": {"$avg": "$score"},
                    }
                },
            ]
        ).to_list(length=None)
        trend_by_bucket = {doc.get("_id"): doc for doc in trend_docs}
        project_trend_docs = await projects_collection.aggregate(
            [
                {
                    "$match": {
                        "$and": [
                            project_scope,
                            {"created_at": {"$gte": fourteen_days_ago}},
                        ]
                    }
                },
                {
                    "$project": {
                        "bucket": {
                            "$cond": [
                                {"$gte": ["$created_at", seven_days_ago]},
                                "recent",
                                "previous",
                            ]
                        }
                    }
                },
                {"$group": {"_id": "$bucket", "count": {"$sum": 1}}},
            ]
        ).to_list(length=None)
        project_trend_by_bucket = {doc.get("_id"): doc for doc in project_trend_docs}
        trends = _compute_trends(
            trend_by_bucket.get("recent", {}),
            trend_by_bucket.get("previous", {}),
            int(project_trend_by_bucket.get("recent", {}).get("count") or 0),
            int(project_trend_by_bucket.get("previous", {}).get("count") or 0),
        )

        scans_today = await reports_collection.count_documents(
            {"$and": [access_filter, {"created_at": {"$gte": today_start}}]}
        )
        completed_scans = await reports_collection.count_documents(
            {"$and": [access_filter, {"status": "completed"}]}
        )

        return {
            "totalProjects": total_projects,
            "totalScans": total_scans,
            "openIssues": posture["open_issues"],
            "avgSecurityScore": posture["avg_security_score"],
            "projectsTrend": trends["projects_trend"],
            "scansTrend": trends["scans_trend"],
            "issuesTrend": trends["issues_trend"],
            "scoreTrend": trends["score_trend"],
            "severityDistribution": posture["severity_distribution"],
            "scoredProjects": posture["scored_projects"],
            # Legacy aliases
            "projects": total_projects,
            "scansToday": scans_today,
            "issuesFixed": completed_scans,
            "criticalIssues": posture["critical_issues"],
        }
    except Exception as e:
        logger.error(f"Error aggregating dashboard quick stats: {e}")
        raise SafeHTTPException.internal_error("Failed to load dashboard statistics", e)
