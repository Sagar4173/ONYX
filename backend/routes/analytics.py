import logging
import traceback
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter

from models.report import ScanReport
from utils.report_analytics import (
    compute_analytics_metrics,
    load_projected_report_docs,
    serialize_report_for_analytics,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Analytics"])


@router.get("/analytics/overview")
async def get_analytics_overview(days_back: int = 30):
    """Get analytics overview from database - fetches real scan data"""
    try:
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_back)
        try:
            docs = await load_projected_report_docs(cutoff_date)
        except Exception:
            reports = await ScanReport.find(
                ScanReport.created_at >= cutoff_date
            ).to_list()
            docs = [serialize_report_for_analytics(report) for report in reports]

        metrics = compute_analytics_metrics(docs)
        total_scans = metrics["total_scans"]
        completed_scans = metrics["completed_scans"]
        top_projects = sorted(
            metrics["project_findings"].values(),
            key=lambda x: x["total_findings"],
            reverse=True,
        )[:10]

        return {
            "period": {
                "days_back": days_back,
                "start_date": cutoff_date.isoformat(),
                "end_date": datetime.now(timezone.utc).isoformat(),
            },
            "scan_summary": {
                "total_scans": total_scans,
                "completed_scans": completed_scans,
                "partial_scans": metrics["partial_scans"],
                "failed_scans": metrics["failed_scans"],
                "success_rate": (completed_scans / total_scans * 100)
                if total_scans > 0
                else 0,
            },
            "vulnerability_summary": metrics["vulnerability_summary"],
            "scanner_performance": metrics["scanner_performance"],
            "top_projects": top_projects,
        }

    except Exception as e:
        logger.error(f"Error getting analytics: {e}")
        logger.error(f"Analytics error traceback: {traceback.format_exc()}")
        return {
            "period": {"days_back": days_back},
            "scan_summary": {
                "total_scans": 0,
                "completed_scans": 0,
                "partial_scans": 0,
                "failed_scans": 0,
                "success_rate": 0,
            },
            "vulnerability_summary": {
                "critical": 0,
                "high": 0,
                "medium": 0,
                "low": 0,
                "info": 0,
            },
            "scanner_performance": {},
            "top_projects": [],
        }
