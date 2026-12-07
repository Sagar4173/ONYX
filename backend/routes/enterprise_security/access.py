"""Shared authorization helpers for enterprise security routes."""
from fastapi import HTTPException, status

from routes.reports.report_dependencies import (
    get_accessible_scan_report,
    get_user_project_ids,
)


async def ensure_project_access(project_id: str, user) -> None:
    """Raise 403 unless the user owns or belongs to the project."""
    if not project_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="project_id is required",
        )

    accessible = await get_user_project_ids(str(user.id))
    if project_id not in accessible:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this project",
        )


async def ensure_scan_access(scan_id: str, user):
    """Return the scan report or raise 404 when absent/inaccessible."""
    report = await get_accessible_scan_report(scan_id, str(user.id))
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scan not found",
        )
    return report
