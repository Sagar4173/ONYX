"""Report listing endpoints."""
import logging
import re
from datetime import datetime, timedelta, timezone
from math import ceil
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from models.report import ScanReport, ScanStatus, SeverityLevel
from models.user import User
from routes.dependencies import get_current_user
from routes.reports.report_dependencies import get_user_project_ids
from utils.error_handling import SafeHTTPException
from utils.log_sanitization import sanitize_log_value
from utils.scan_scoring import report_security_score
from utils.url_redaction import strip_url_credentials

logger = logging.getLogger(__name__)

router = APIRouter()

_SORT_FIELDS = {
    "created_at": "created_at",
    "started_at": "started_at",
    "completed_at": "completed_at",
    "project_name": "project_name",
    "status": "status",
    "total_findings": "total_findings",
    "duration_seconds": "duration_seconds",
    "security_score": "metadata.security_score",
}


def _format_report_row(report: ScanReport) -> Dict[str, Any]:
    metadata = report.metadata if isinstance(getattr(report, "metadata", None), dict) else {}
    git_metadata = getattr(report, "git_metadata", None)
    score = report_security_score(report)
    created_at = getattr(report, "created_at", None)
    return {
        "id": str(report.id),
        "project_name": report.project_name,
        "scan_id": report.scan_id,
        "repository_url": strip_url_credentials(git_metadata.repository_url) if git_metadata else "",
        "branch": (getattr(git_metadata, "branch", None) or "main") if git_metadata else "main",
        "status": report.status.value if hasattr(report.status, "value") else report.status,
        "created_at": created_at.isoformat() if created_at else datetime.now(timezone.utc).isoformat(),
        "total_findings": report.total_findings or 0,
        "findings_by_severity": report.findings_by_severity or {},
        "duration_seconds": report.duration_seconds or 0,
        "commit_hash": (getattr(git_metadata, "commit_hash", "") or "") if git_metadata else "",
        "security_score": round(score, 2) if score is not None else None,
        "scan_types": metadata.get("scan_types", []) or [],
        "tools_used": metadata.get("tools_used", []) or [],
        "failed_tools": metadata.get("failed_tools", []) or [],
        "failed_stages": metadata.get("failed_stages", []) or [],
    }


@router.get("/")
async def list_reports(
    limit: int = Query(50, ge=1, le=1000, description="Number of reports to return"),
    skip: int = Query(0, ge=0, description="Number of reports to skip"),
    page: Optional[int] = Query(None, ge=1, description="1-based page number (overrides skip)"),
    per_page: Optional[int] = Query(None, ge=1, le=100, description="Page size (overrides limit)"),
    search: Optional[str] = Query(None, max_length=200, description="Search project, scan, branch, or commit"),
    sort_by: str = Query("created_at", description="Sort field"),
    sort_order: str = Query("desc", pattern="^(asc|desc)$", description="Sort direction"),
    project_id: Optional[str] = Query(None, description="Filter by project ID"),
    project_name: Optional[str] = Query(None, description="Filter by project name"),
    status: Optional[ScanStatus] = Query(None, description="Filter by scan status"),
    branch: Optional[str] = Query(None, description="Filter by branch"),
    severity_filter: Optional[SeverityLevel] = Query(None, description="Filter by minimum severity"),
    days_back: Optional[int] = Query(None, ge=1, le=365, description="Filter by days back from now"),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """List scan reports with filtering, search, sorting, and pagination."""
    try:
        user_id = str(current_user.id)
        accessible_project_ids = await get_user_project_ids(user_id)
        effective_limit = per_page if per_page is not None else limit
        effective_skip = (page - 1) * effective_limit if page is not None else skip

        conditions: List[Dict[str, Any]] = []
        if project_id:
            if project_id not in accessible_project_ids:
                raise HTTPException(status_code=403, detail="You don't have access to this project")
            conditions.append({"project_id": project_id})
        else:
            access_conditions: List[Dict[str, Any]] = [{"user_id": user_id}]
            if accessible_project_ids:
                access_conditions.append({"project_id": {"$in": accessible_project_ids}})
            conditions.append({"$or": access_conditions})

        if project_name:
            conditions.append({
                "project_name": {"$regex": re.escape(project_name), "$options": "i"}
            })
        if status:
            conditions.append({
                "status": status.value if hasattr(status, "value") else status
            })
        if branch:
            conditions.append({"git_metadata.branch": branch})
        if days_back:
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_back)
            conditions.append({"created_at": {"$gte": cutoff_date}})
        if severity_filter:
            severity_value = (
                severity_filter.value if hasattr(severity_filter, "value") else severity_filter
            )
            conditions.append({f"findings_by_severity.{severity_value}": {"$gt": 0}})
        if search and search.strip():
            pattern = {"$regex": re.escape(search.strip()), "$options": "i"}
            conditions.append({
                "$or": [
                    {"project_name": pattern},
                    {"scan_id": pattern},
                    {"git_metadata.branch": pattern},
                    {"git_metadata.commit_hash": pattern},
                ]
            })

        if len(conditions) > 1:
            filters: Dict[str, Any] = {"$and": conditions}
        elif conditions:
            filters = conditions[0]
        else:
            filters = {}

        sort_field = _SORT_FIELDS.get(sort_by, "created_at")
        sort_direction = 1 if sort_order.lower() == "asc" else -1
        sort_spec = [(sort_field, sort_direction)]
        if sort_field != "created_at":
            sort_spec.append(("created_at", -1))

        try:
            db_reports = await (
                ScanReport.find(filters)
                .sort(sort_spec)
                .skip(effective_skip)
                .limit(effective_limit)
                .to_list()
            )
            total = await ScanReport.find(filters).count()

            formatted_reports = [_format_report_row(report) for report in db_reports]
            total_pages = (
                ceil(total / effective_limit) if total > 0 and effective_limit else 0
            )
            page_number = (
                page
                if page is not None
                else (effective_skip // effective_limit + 1 if effective_limit else 1)
            )
            return {
                "reports": formatted_reports,
                "pagination": {
                    "total": total,
                    "skip": effective_skip,
                    "limit": effective_limit,
                    "has_more": effective_skip + len(formatted_reports) < total,
                    "page": page_number,
                    "per_page": effective_limit,
                    "total_pages": total_pages,
                },
                "filters": {
                    "project_id": project_id,
                    "project_name": project_name,
                    "status": status.value if hasattr(status, "value") else status,
                    "branch": branch,
                    "severity_filter": (
                        severity_filter.value
                        if hasattr(severity_filter, "value")
                        else severity_filter
                    ),
                    "days_back": days_back,
                    "search": search,
                    "sort_by": sort_by,
                    "sort_order": sort_order,
                },
            }
        except Exception as db_error:
            logger.warning(f"Database error: {db_error}")

        return {
            "reports": [],
            "pagination": {
                "total": 0,
                "skip": effective_skip,
                "limit": effective_limit,
                "has_more": False,
                "page": page or 1,
                "per_page": effective_limit,
                "total_pages": 0,
            },
            "filters": {
                "project_id": project_id,
                "project_name": project_name,
                "status": status.value if hasattr(status, "value") else status,
                "branch": branch,
                "severity_filter": (
                    severity_filter.value
                    if hasattr(severity_filter, "value")
                    else severity_filter
                ),
                "days_back": days_back,
                "search": search,
                "sort_by": sort_by,
                "sort_order": sort_order,
            },
        }
    except HTTPException:
        raise
    except Exception as e:
        raise SafeHTTPException.internal_error("Failed to retrieve reports", e)


@router.get("/project/{project_name}")
async def get_project_reports(
    project_name: str,
    limit: int = Query(20, ge=1, le=100),
    skip: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Get all reports for a specific project"""
    try:
        user_id = str(current_user.id)
        accessible_project_ids = await get_user_project_ids(user_id)

        from beanie.operators import In, Or

        user_access_conditions = [ScanReport.user_id == user_id]
        if accessible_project_ids:
            user_access_conditions.append(In(ScanReport.project_id, accessible_project_ids))

        query = ScanReport.find(
            ScanReport.project_name == project_name,
            Or(*user_access_conditions),
        )

        total = await query.count()
        reports = await query.sort(-ScanReport.created_at).skip(skip).limit(limit).to_list()

        if not reports:
            raise HTTPException(status_code=404, detail="No reports found for this project")

        latest_report = reports[0]
        recent_reports = reports[:10]
        trend_data = []
        for report in recent_reports:
            trend_data.append({
                "scan_date": report.created_at,
                "total_findings": report.total_findings,
                "critical_count": (report.findings_by_severity or {}).get("critical", 0),
                "high_count": (report.findings_by_severity or {}).get("high", 0),
                "security_score": report_security_score(report),
            })

        formatted_reports = []
        for report in reports:
            git_metadata = getattr(report, "git_metadata", None)
            formatted_reports.append({
                "id": str(report.id),
                "scan_id": report.scan_id,
                "created_at": report.created_at,
                "status": report.status.value if hasattr(report.status, "value") else report.status,
                "branch": getattr(git_metadata, "branch", None) if git_metadata else None,
                "commit_hash": getattr(git_metadata, "commit_hash", None) if git_metadata else None,
                "total_findings": report.total_findings,
                "findings_by_severity": report.findings_by_severity,
                "security_score": report_security_score(report),
            })

        return {
            "project_name": project_name,
            "project_statistics": {
                "total_scans": total,
                "latest_scan": {
                    "id": str(latest_report.id),
                    "created_at": latest_report.created_at,
                    "status": latest_report.status.value,
                    "total_findings": latest_report.total_findings,
                    "findings_by_severity": latest_report.findings_by_severity,
                    "security_score": report_security_score(latest_report),
                },
            },
            "recent_trend": trend_data,
            "reports": formatted_reports,
            "pagination": {
                "total": total,
                "limit": limit,
                "skip": skip,
                "total_pages": ceil(total / limit) if total > 0 else 0,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving project reports for {sanitize_log_value(project_name)}: {sanitize_log_value(e)}")
        raise SafeHTTPException.internal_error("Failed to retrieve project reports", e)
