"""Analytics overview endpoint."""
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from models.report import ScanReport
from models.user import User
from routes.dependencies import get_current_user
from routes.reports.report_dependencies import get_user_project_ids
from utils.error_handling import get_safe_error_detail
from utils.report_analytics import (
    compute_analytics_metrics,
    load_projected_report_docs,
    serialize_report_for_analytics,
)

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/analytics/overview")
async def get_analytics_overview(
    days_back: int = Query(30, ge=1, le=365, description="Number of days to analyze"),
    project_name: Optional[str] = Query(None, description="Filter by project name"),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Get analytics overview for the specified time period"""
    try:
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_back)
        user_id = str(current_user.id)
        accessible_project_ids = await get_user_project_ids(user_id)

        from beanie.operators import In, Or

        user_access_conditions = [ScanReport.user_id == user_id]
        if accessible_project_ids:
            user_access_conditions.append(In(ScanReport.project_id, accessible_project_ids))

        extra_match = {
            "$or": [
                {"user_id": user_id},
                *(
                    [{"project_id": {"$in": accessible_project_ids}}]
                    if accessible_project_ids
                    else []
                ),
            ]
        }
        if project_name:
            extra_match = {
                "$and": [extra_match, {"project_name": project_name}]
            }

        try:
            docs = await load_projected_report_docs(
                cutoff_date, extra_match=extra_match
            )
        except Exception:
            query = ScanReport.find(
                ScanReport.created_at >= cutoff_date,
                Or(*user_access_conditions),
            )
            if project_name:
                query = query.find(ScanReport.project_name == project_name)
            reports = await query.to_list()
            docs = [serialize_report_for_analytics(report) for report in reports]

        metrics = compute_analytics_metrics(docs)
        total_scans = metrics["total_scans"]
        top_projects = sorted(
            metrics["project_findings"].values(),
            key=lambda x: x["total_findings"],
            reverse=True,
        )[:10]

        return {
            "period": {
                "days_back": days_back,
                "start_date": cutoff_date,
                "end_date": datetime.now(timezone.utc),
            },
            "scan_summary": {
                "total_scans": total_scans,
                "completed_scans": metrics["completed_scans"],
                "partial_scans": metrics["partial_scans"],
                "failed_scans": metrics["failed_scans"],
                "success_rate": (metrics["completed_scans"] / total_scans * 100)
                if total_scans > 0
                else 0,
            },
            "vulnerability_summary": metrics["vulnerability_summary"],
            "scanner_performance": metrics["scanner_performance"],
            "top_projects": [
                {
                    "project_name": project,
                    "total_findings": stats["total_findings"],
                    "scans_count": stats["scans_count"],
                    "critical_findings": stats["critical_findings"],
                    "high_findings": stats["high_findings"],
                    "avg_findings_per_scan": stats["total_findings"] / stats["scans_count"]
                    if stats["scans_count"] > 0
                    else 0,
                }
                for project, stats in top_projects
            ],
        }

    except Exception as e:
        logger.error(f"Error generating analytics overview: {e}")
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e))
