"""Report detail, findings, code context, and summary endpoints."""
import logging
from typing import Any, Dict, List, Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query

from models.report import ScanReport, ScanStatus
from models.user import User
from routes.dependencies import get_current_user
from routes.reports.report_dependencies import get_user_project_ids
from utils.code_links import report_source_url
from utils.error_handling import get_safe_error_detail
from utils.log_sanitization import sanitize_log_value
from utils.report_metadata import redacted_report_metadata
from utils.scan_scoring import report_security_score
from utils.url_redaction import strip_url_credentials

logger = logging.getLogger(__name__)

router = APIRouter()


def _extract_risk_level(risk_assessment: str) -> Optional[str]:
    """Extract risk level from AI risk assessment text"""
    if not risk_assessment:
        return None
    risk_assessment_lower = risk_assessment.lower()
    if "critical" in risk_assessment_lower:
        return "CRITICAL"
    elif "high" in risk_assessment_lower:
        return "HIGH"
    elif "medium" in risk_assessment_lower:
        return "MEDIUM"
    elif "low" in risk_assessment_lower:
        return "LOW"
    return None


async def _load_report_with_access(report_id: str, user_id: str):
    """Fetch a report by ObjectId or scan_id and enforce ownership/team access."""
    report = None
    if ObjectId.is_valid(report_id):
        try:
            report = await ScanReport.get(ObjectId(report_id))
        except Exception as db_error:
            logger.warning(
                f"Database error when fetching report by ObjectId {sanitize_log_value(report_id)}: {sanitize_log_value(db_error)}"
            )
    if not report:
        try:
            report = await ScanReport.find_one({"scan_id": report_id})
        except Exception as db_error:
            logger.warning(
                f"Database error when fetching report by scan_id {sanitize_log_value(report_id)}: {sanitize_log_value(db_error)}"
            )
    if not report:
        raise HTTPException(status_code=404, detail=f"Report {report_id} not found")

    accessible_project_ids = await get_user_project_ids(user_id)
    report_user_id = getattr(report, "user_id", None)
    report_project_id = getattr(report, "project_id", None)
    has_access = report_user_id == user_id or (
        report_project_id and report_project_id in accessible_project_ids
    )
    if not has_access:
        raise HTTPException(status_code=403, detail="Access denied to this report")
    return report


def _value(enum_value: Any) -> Any:
    return enum_value.value if hasattr(enum_value, "value") else enum_value


def _finding_scanner(scan_result) -> str:
    return _value(getattr(scan_result, "scanner", "")) or ""


def _serialize_finding(
    finding,
    scanner_name: str,
    *,
    include_code_context: bool = False,
    source_url: Optional[str] = None,
) -> Dict[str, Any]:
    location = getattr(finding, "location", None)
    metadata = getattr(finding, "metadata", None)
    if not isinstance(metadata, dict):
        metadata = {}
    safe_metadata = {
        key: value
        for key, value in metadata.items()
        if key not in ("code_context", "pending_fix")
    }
    file_path = getattr(finding, "file_path", "") or (
        location.file_path if location else ""
    )
    line_number = getattr(finding, "line_start", None) or (
        location.line_number if location else None
    )
    finding_data = {
        "id": finding.id,
        "scanner": scanner_name,
        "title": finding.title,
        "description": finding.description,
        "severity": _value(getattr(finding, "severity", None)),
        "confidence": _value(getattr(finding, "confidence", None)),
        "category": getattr(finding, "category", None),
        "file_path": file_path,
        "line_number": line_number,
        "column_number": getattr(finding, "column_start", None)
        or (location.column_number if location else None),
        "code_snippet": getattr(finding, "code_snippet", "")
        or (location.code_snippet if location else ""),
        "remediation": getattr(finding, "remediation", None),
        "source_url": source_url,
        "cwe_id": getattr(finding, "cwe_id", None),
        "cve_id": getattr(finding, "cve_id", None),
        "owasp_category": getattr(finding, "owasp_category", None),
        "references": getattr(finding, "references", []) or [],
        "triage_label": getattr(finding, "triage_label", None),
        "cvss_score": (
            finding.cvss_score.model_dump()
            if getattr(finding, "cvss_score", None)
            else None
        ),
        "metadata": safe_metadata,
    }
    if include_code_context:
        code_context = metadata.get("code_context")
        finding_data["code_context"] = (
            code_context if isinstance(code_context, dict) else None
        )
    return finding_data


def _finding_source_url(report, finding) -> Optional[str]:
    location = getattr(finding, "location", None)
    file_path = getattr(finding, "file_path", "") or (
        location.file_path if location else ""
    )
    line_number = getattr(finding, "line_start", None) or (
        location.line_number if location else None
    )
    return report_source_url(report, file_path, line_number)


def _finding_matches(
    finding,
    scanner_name: str,
    *,
    severity: Optional[str],
    search: Optional[str],
) -> bool:
    if severity and str(_value(getattr(finding, "severity", ""))).lower() != severity.lower():
        return False
    if search and search.strip():
        needle = search.strip().lower()
        haystack = " ".join(
            str(part or "")
            for part in (
                getattr(finding, "title", ""),
                getattr(finding, "description", ""),
                getattr(finding, "file_path", ""),
                getattr(finding, "rule_id", ""),
                scanner_name,
            )
        ).lower()
        if needle not in haystack:
            return False
    return True


def _find_finding(report, finding_id: str):
    for scan_result in report.scan_results or []:
        for finding in scan_result.findings or []:
            if str(finding.id) == str(finding_id):
                return scan_result, finding
    return None, None


@router.get("/{report_id}/findings")
async def list_report_findings(
    report_id: str,
    limit: int = Query(50, ge=1, le=200, description="Findings per page"),
    offset: int = Query(0, ge=0),
    severity: Optional[str] = Query(None, description="Filter by severity"),
    search: Optional[str] = Query(None, max_length=200, description="Search findings"),
    scanner: Optional[str] = Query(None, description="Filter by scanner"),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Return a bounded page of findings for a report."""
    try:
        report = await _load_report_with_access(report_id, str(current_user.id))
        total_matching = 0
        page_findings: List[Dict[str, Any]] = []
        page_end = offset + limit
        for scan_result in report.scan_results or []:
            scanner_name = _finding_scanner(scan_result)
            if scanner and scanner_name.lower() != scanner.strip().lower():
                continue
            for finding in scan_result.findings or []:
                if not _finding_matches(
                    finding, scanner_name, severity=severity, search=search
                ):
                    continue
                if offset <= total_matching < page_end:
                    page_findings.append(
                        _serialize_finding(
                            finding,
                            scanner_name,
                            source_url=_finding_source_url(report, finding),
                        )
                    )
                total_matching += 1
        return {
            "report_id": str(report.id),
            "scan_id": report.scan_id,
            "project_name": report.project_name,
            "project_id": getattr(report, "project_id", None),
            "total": total_matching,
            "report_total_findings": report.total_findings or 0,
            "findings_by_severity": report.findings_by_severity or {},
            "offset": offset,
            "limit": limit,
            "has_more": offset + len(page_findings) < total_matching,
            "findings": page_findings,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing findings for report {sanitize_log_value(report_id)}: {sanitize_log_value(e)}")
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e))


@router.get("/{report_id}/findings/{finding_id}")
async def get_report_finding(
    report_id: str,
    finding_id: str,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Fetch one finding plus compact navigation context for its detail page."""
    try:
        report = await _load_report_with_access(report_id, str(current_user.id))
        scan_result, finding = _find_finding(report, finding_id)
        if finding is None:
            raise HTTPException(status_code=404, detail="Finding not found")
        finding_ids = [
            str(item.id)
            for result in (report.scan_results or [])
            for item in (result.findings or [])
        ]
        return {
            "report_id": str(report.id),
            "scan_id": report.scan_id,
            "project_name": report.project_name,
            "project_id": getattr(report, "project_id", None),
            "total_findings": report.total_findings or 0,
            "finding": _serialize_finding(
                finding,
                _finding_scanner(scan_result),
                include_code_context=True,
                source_url=_finding_source_url(report, finding),
            ),
            "finding_ids": finding_ids,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching finding {sanitize_log_value(finding_id)} for report {sanitize_log_value(report_id)}: {sanitize_log_value(e)}")
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e))


@router.get("/{report_id}/findings/{finding_id}/code")
async def get_finding_code(
    report_id: str,
    finding_id: str,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Return the captured, secret-scrubbed code context for a finding."""
    try:
        report = await _load_report_with_access(report_id, str(current_user.id))
        _, finding = _find_finding(report, finding_id)
        if finding is None:
            raise HTTPException(status_code=404, detail="Finding not found")
        metadata = getattr(finding, "metadata", None)
        if not isinstance(metadata, dict):
            metadata = {}
        code_context = metadata.get("code_context")
        file_path = getattr(finding, "file_path", "") or ""
        line_number = getattr(finding, "line_start", None)
        source_url = _finding_source_url(report, finding)
        if isinstance(code_context, dict) and code_context.get("lines"):
            return {
                "available": True,
                "source": "captured_context",
                "finding_id": finding.id,
                "file_path": file_path,
                "line_number": line_number,
                "source_url": source_url,
                "start_line": code_context.get("start_line"),
                "end_line": code_context.get("end_line"),
                "language": code_context.get("language") or "text",
                "lines": code_context.get("lines", []),
            }
        snippet = getattr(finding, "code_snippet", None)
        if snippet:
            return {
                "available": True,
                "source": "snippet",
                "finding_id": finding.id,
                "file_path": file_path,
                "line_number": line_number,
                "source_url": source_url,
                "start_line": line_number or 1,
                "end_line": line_number or 1,
                "language": "text",
                "lines": [{"number": line_number or 1, "text": snippet}],
            }
        return {
            "available": False,
            "source": "none",
            "finding_id": finding.id,
            "file_path": file_path,
            "line_number": line_number,
            "source_url": source_url,
            "message": "Source context was not captured for this finding.",
            "lines": [],
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching code context for finding {sanitize_log_value(finding_id)}: {sanitize_log_value(e)}")
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e))


@router.get("/{report_id}")
async def get_report(
    report_id: str,
    findings_limit: int = Query(
        100, ge=0, le=500, description="Maximum findings included in scan_results"
    ),
    findings_offset: int = Query(0, ge=0, description="Findings offset"),
    severity: Optional[str] = Query(None),
    search: Optional[str] = Query(None, max_length=200),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Get detailed scan report by ID with bounded findings payload."""
    try:
        report = await _load_report_with_access(report_id, str(current_user.id))
        metadata = report.metadata if isinstance(getattr(report, "metadata", None), dict) else {}

        response_metadata = redacted_report_metadata(report.metadata)
        # Detailed findings are paginated through /findings; drop the duplicate
        # full array persisted by the scan pipeline from the detail payload.
        response_metadata.pop("findings", None)

        response_data = {
            "id": str(report.id),
            "project_id": getattr(report, "project_id", None),
            "project_name": report.project_name,
            "scan_id": report.scan_id,
            "status": _value(report.status),
            "created_at": report.created_at.isoformat() if report.created_at else None,
            "started_at": report.started_at.isoformat() if report.started_at else None,
            "completed_at": report.completed_at.isoformat() if report.completed_at else None,
            "updated_at": report.updated_at.isoformat() if report.updated_at else None,
            "duration_seconds": report.duration_seconds,
            "total_findings": report.total_findings or 0,
            "findings_by_severity": report.findings_by_severity or {},
            "security_score": report_security_score(report),
            "stage_coverage": metadata.get("stage_coverage", {}),
            "scan_types": metadata.get("scan_types", []),
            "git_metadata": {
                "repository_url": strip_url_credentials(report.git_metadata.repository_url) if report.git_metadata else "",
                "branch": report.git_metadata.branch if report.git_metadata else "",
                "commit_hash": report.git_metadata.commit_hash if report.git_metadata else "",
                "commit_message": report.git_metadata.commit_message if report.git_metadata else "",
                "commit_author": report.git_metadata.commit_author if report.git_metadata else "",
                "commit_timestamp": report.git_metadata.commit_timestamp.isoformat() if report.git_metadata and report.git_metadata.commit_timestamp else None,
                "pr_number": report.git_metadata.pr_number if report.git_metadata else None,
                "event_type": report.git_metadata.event_type if report.git_metadata else "",
            },
            "summary": {
                "total_findings": report.total_findings or 0,
                "findings_by_severity": report.findings_by_severity or {},
                "scanners_run": len(report.scan_results) if report.scan_results else 0,
                "successful_scans": len([r for r in report.scan_results if r.status == ScanStatus.COMPLETED]) if report.scan_results else 0,
                "partial_scans": len([r for r in report.scan_results if r.status == ScanStatus.PARTIAL]) if report.scan_results else 0,
                "failed_scans": len([r for r in report.scan_results if r.status == ScanStatus.FAILED]) if report.scan_results else 0,
            },
            "scan_results": [],
            "tags": report.tags if report.tags else [],
            "metadata": response_metadata,
        }

        remaining_skip = findings_offset
        remaining_take = findings_limit
        total_matching = 0
        if report.scan_results:
            for scan_result in report.scan_results:
                scanner_name = _finding_scanner(scan_result)
                all_findings = scan_result.findings or []
                selected_findings: List[Dict[str, Any]] = []
                for finding in all_findings:
                    if not _finding_matches(
                        finding, scanner_name, severity=severity, search=search
                    ):
                        continue
                    total_matching += 1
                    if remaining_skip > 0:
                        remaining_skip -= 1
                        continue
                    if remaining_take > 0:
                        selected_findings.append(
                            _serialize_finding(
                                finding,
                                scanner_name,
                                source_url=_finding_source_url(report, finding),
                            )
                        )
                        remaining_take -= 1

                scanner_data = {
                    "scanner": scanner_name,
                    "status": _value(scan_result.status),
                    "started_at": scan_result.started_at.isoformat() if scan_result.started_at else None,
                    "completed_at": scan_result.completed_at.isoformat() if scan_result.completed_at else None,
                    "duration_seconds": scan_result.duration_seconds,
                    "summary": scan_result.summary,
                    "error_message": scan_result.error_message,
                    "findings_count": len(all_findings),
                    "findings": selected_findings,
                }
                response_data["scan_results"].append(scanner_data)

        response_data["findings_pagination"] = {
            "total": total_matching,
            "offset": findings_offset,
            "limit": findings_limit,
            "has_more": findings_offset + (findings_limit - remaining_take) < total_matching,
        }
        return response_data

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving report {sanitize_log_value(report_id)}: {sanitize_log_value(e)}")
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e))


@router.get("/{report_id}/summary")
async def get_report_summary(
    report_id: str,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Get summary information for a specific report"""
    try:
        if not ObjectId.is_valid(report_id):
            raise HTTPException(status_code=400, detail="Invalid report ID format")

        report = await ScanReport.get(ObjectId(report_id))
        if not report:
            raise HTTPException(status_code=404, detail="Report not found")

        user_id = str(current_user.id)
        accessible_project_ids = await get_user_project_ids(user_id)
        report_user_id = getattr(report, "user_id", None)
        report_project_id = getattr(report, "project_id", None)

        has_access = (
            report_user_id == user_id
            or (report_project_id and report_project_id in accessible_project_ids)
        )

        if not has_access:
            raise HTTPException(status_code=403, detail="Access denied to this report")

        return {
            "id": str(report.id),
            "project_name": report.project_name,
            "scan_id": report.scan_id,
            "status": report.status.value,
            "repository_url": strip_url_credentials(report.git_metadata.repository_url),
            "branch": report.git_metadata.branch,
            "commit_hash": report.git_metadata.commit_hash,
            "created_at": report.created_at,
            "completed_at": report.completed_at,
            "duration_seconds": report.duration_seconds,
            "total_findings": report.total_findings,
            "findings_by_severity": report.findings_by_severity,
            "scanners_summary": [
                {
                    "scanner": result.scanner.value,
                    "status": result.status.value,
                    "findings_count": len(result.findings),
                    "duration_seconds": result.duration_seconds,
                }
                for result in report.scan_results
            ],
            "has_ai_analysis": report.ai_analysis is not None,
            "ai_risk_level": _extract_risk_level(report.ai_analysis.risk_assessment) if report.ai_analysis else None,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving report summary {sanitize_log_value(report_id)}: {sanitize_log_value(e)}")
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e))
